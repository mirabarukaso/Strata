"""Exercise the rebuild transaction with temporary outputs, no model or GPU."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

PROFILE = Path(__file__).resolve().parents[3] / "profile-configuration"
if str(PROFILE) not in sys.path:
    sys.path.insert(0, str(PROFILE))

import catalog  # noqa: E402
import generate  # noqa: E402
import rebuild as rb  # noqa: E402


def write(path, text="old"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def snapshot(root):
    return {p.relative_to(root): p.read_bytes() for p in root.rglob("*")
            if p.is_file() and ".rebuild" not in p.parts}


class RebuildTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / "output with spaces"
        self.job = self.root / ".rebuild/20270102-123456-123456"
        self.stage = self.job / "candidate"
        for core in ("vision", "q4-lite"):
            exe = write(Path(temp.name) / catalog.engine(core)["exe"])
            with mock.patch.object(generate, "copy_cuda_dlls"):
                generate.pack_core(core, "75", exe, self.root / "engines" / core)
        for label in ("first", "second"):
            write(self.root / "models" / label / "config.json", json.dumps({
                "portable_core": "q4-lite", "exe": "engines/q4-lite/strata.exe",
                "vision": {"exe": "engines/vision/strata-vision.exe"}, "unknown": 123,
            }))
        for name in ("ui.json", "models/first/START.bat", "models/first/prepare/pack", "tools.json",
                     "models/first/profile.json", "models/first/tokenizer/chat_template.jinja",
                     "portable/profiles/custom.json", "state/other", "skills/local/x", "chats/message",
                     "data/custom.json", "config/settings.json", "web/custom", "serve/web/old.html"):
            write(self.root / name, "{}")
        write(self.root / "state/backends.json", "broken optional history")
        write(self.root / "ENV.bat")
        self.args = ["--output", str(self.root)]

    def test_plan_cancel_and_busy_write_nothing(self):
        before = snapshot(self.root)
        with mock.patch.object(rb, "cuda_files", return_value=[]), \
                mock.patch.object(rb, "check_idle", side_effect=RuntimeError("busy")) as idle, \
                mock.patch("builtins.input", return_value="n") as confirm:
            self.assertEqual(rb.main(self.args + ["--plan"]), 0)
            self.assertEqual(rb.main(self.args), 0)
            confirm.assert_called_once()
            idle.assert_not_called()
            self.assertEqual(rb.main(self.args + ["--yes"]), 1)
            idle.assert_called_once()
        self.assertFalse(self.job.parent.exists())
        self.assertEqual(snapshot(self.root), before)

    def test_inventory_is_by_stamp_not_label_or_old_build_dir(self):
        cores, count = rb.discover(self.root)
        self.assertEqual(count, 2)
        self.assertEqual([c.name for c in cores], ["q4-lite", "vision"])
        self.assertEqual(cores[1].cache, "new")
        folder = self.root / "engines/vision"
        stamp = folder / "BUILD.json"
        data = rb.read_object(stamp)
        for key, value in (("backend", "hip"), ("geometry", "q4_lite"), ("vision_cuda", "OFF"),
                           ("core", "q4-lite"), ("cuda_arch", "75 & bad"), ("exe", "../escape")):
            write(stamp, json.dumps({**data, key: value}))
            with self.assertRaises(RuntimeError):
                rb.discover(self.root)
        write(stamp, "broken")
        with self.assertRaisesRegex(RuntimeError, "BUILD.json"):
            rb.discover(self.root)
        stamp.unlink()
        with self.assertRaisesRegex(RuntimeError, "Missing"):
            rb.discover(self.root)
        folder.rename(self.root / "unknown")
        with self.assertRaisesRegex(RuntimeError, "vision reference"):
            rb.discover(self.root)
        write(folder / "BUILD.json", "{}")
        folder.rename(self.root / "engines/unknown")
        with self.assertRaisesRegex(RuntimeError, "Unsupported"):
            rb.discover(self.root)

    def test_reject_profile_disagreement(self):
        profile = self.root / "models/first/profile.json"
        for fields in ({"core": "glimmer"}, {"cuda_arch": "86"}):
            write(profile, json.dumps(fields))
            with self.assertRaisesRegex(RuntimeError, "Conflicting"):
                rb.discover(self.root)

    def test_probe_requires_current_version_and_vision_identity(self):
        cores, _ = rb.discover(self.root)
        for core in cores:
            for dll in generate.CUDA_DLLS:
                write(self.root / "engines" / core.name / dll)
        rows = [{"core": "q4-lite", "ok": True, "error": "", "version": "strata 0.0.0"},
                {"core": "vision", "ok": True, "error": "", "version": "strata-vision"}]
        with mock.patch.object(rb.portable_host, "check_backends", return_value={"backends": rows}):
            with self.assertRaisesRegex(RuntimeError, "Wrong engine version"):
                rb.probe(self.root, cores, stage=True)
            rows[0]["version"] = "strata " + rb.engine_version()
            rb.probe(self.root, cores, stage=True)
            rows[1]["version"] = "strata"
            with self.assertRaisesRegex(RuntimeError, "vision --version"):
                rb.probe(self.root, cores, stage=True)

    def test_cache_and_strict_vision_layout(self):
        build = self.root / "build-vision"
        fields = dict(CMAKE_GENERATOR="Ninja", CMAKE_BUILD_TYPE="Release", CMAKE_CUDA_ARCHITECTURES="75",
                      CMAKE_HOME_DIRECTORY=generate.checkout_root() / "terminal/tools/vision",
                      CMAKE_CACHEFILE_DIR=build, CMAKE_CUDA_COMPILER=generate.cuda_bin() / "nvcc.exe",
                      CMAKE_CXX_COMPILER=sys.executable, CMAKE_MAKE_PROGRAM=sys.executable)
        cache = write(build / "CMakeCache.txt", "".join(f"{k}:STRING={v}\n" for k, v in fields.items()))
        self.assertEqual(rb.build_settings(self.root, "vision", "75").cache, "incremental")
        self.assertEqual(rb.build_settings(self.root, "vision", "86").cache, "separate")
        write(cache, "wrong toolchain")
        write(build / "unrelated/strata-vision.exe")
        with self.assertRaises(FileNotFoundError):
            generate.find_built_exe("vision", build=build)
        exe = write(build / "bin/strata-vision.exe")
        self.assertEqual(generate.find_built_exe("vision", build=build), exe)
        self.job.mkdir(parents=True)
        core = rb.build_settings(self.root, "vision", "75")
        with mock.patch.object(rb.subprocess, "run", return_value=mock.Mock(returncode=1)), \
                self.assertRaisesRegex(RuntimeError, "build failed"):
            rb.compile_core(self.root, self.job, core)
        self.assertTrue((self.job / "old-build-vision/CMakeCache.txt").is_file())
        script = (self.job / "build-vision.bat").read_text()
        self.assertIn(f'-B "{build}"', script)
        self.assertNotIn("stage --core", script)
        self.assertIn("--target strata-vision", script)

    def test_legacy_marker_is_verified_offline(self):
        repo = self.root.parent / "repo"
        req = write(repo / "terminal/requirements.txt", 'demo==1.0; python_version >= "3.10"\n')
        write(self.root / "requirements.txt", "# older comment\n" + req.read_text())
        marker = write(self.root / ".venv/.requirements-ok", "ok")
        write(generate.venv_python(self.root))
        write(self.root / ".venv/pyvenv.cfg", "version_info = 3.13.9")
        info = write(self.root / ".venv/Lib/site-packages/demo-1.0.dist-info/METADATA", "Name: demo\nVersion: 1.0\n")
        with mock.patch.object(generate, "checkout_root", return_value=repo), mock.patch.object(generate, "find_uv") as uv:
            self.assertEqual(rb.dependencies(self.root), rb.MARKER)
            write(marker, generate.requirements_stamp(req))
            self.assertEqual(rb.dependencies(self.root), rb.REUSE)
            write(info, "Name: demo\nVersion: 2.0\n")
            self.assertEqual(rb.dependencies(self.root), rb.INSTALL)
            uv.assert_not_called()

    def test_failed_second_core_never_publishes(self):
        before = snapshot(self.root)
        self.job.parent.mkdir()
        with mock.patch.object(rb, "compile_core", side_effect=[None, RuntimeError("failed")]), \
                mock.patch.object(rb, "deploy") as deploy, self.assertRaisesRegex(RuntimeError, "failed"):
            rb.rebuild(self.root, rb.discover(self.root)[0], rb.REUSE)
        deploy.assert_not_called()
        self.assertEqual(snapshot(self.root), before)

    def test_install_prepares_a_separate_environment_and_tries_offline_first(self):
        self.stage.mkdir(parents=True)
        old = write(self.root / ".venv/.requirements-ok", "ok")
        write(generate.venv_python(self.stage))
        req = write(self.stage / "requirements.txt", "demo==1.0")
        with mock.patch.object(generate, "find_uv", return_value="uv"), \
                mock.patch.object(generate.subprocess, "run", return_value=mock.Mock(returncode=0)) as run:
            py = generate.ensure_uv_venv(self.stage, req, cache=self.root / "cache/uv")
        run.assert_called_once()
        self.assertIn("--offline", run.call_args.args[0])
        self.assertEqual(py, generate.venv_python(self.stage))
        self.assertEqual(old.read_text(), "ok")
        self.assertEqual(rb.entries(self.root, self.stage), {".venv": True, "requirements.txt": False, "serve/web": True})

    def payload(self):
        for name in ("ENV.bat", "START.bat", "web/app.js", "portable/generate.py", "state/backends.json",
                     ".venv/.requirements-ok", "engines/q4-lite/strata.exe"):
            write(self.stage / name, "new")

    def test_success_and_rollback_do_not_revert_new_chats_or_settings(self):
        before = snapshot(self.root)
        self.payload()
        with mock.patch.object(rb, "check_idle"), mock.patch.object(rb, "probe"), \
                mock.patch.object(rb, "smoke"), mock.patch.object(generate, "prepared_python"):
            rb.deploy(self.root, self.job, [], rb.protected(self.root))
            self.assertEqual((self.root / "ENV.bat").read_text(), "new")
            self.assertFalse((self.root / "serve/web").exists())
            self.assertTrue((self.root / "portable/profiles/custom.json").exists())
            self.assertTrue((self.root / "data/custom.json").exists())
            for name in ("chats/new", "ui.json"):
                write(self.root / name, "later")
                before[Path(name)] = b"later"
            self.assertEqual(rb.main(self.args + ["--rollback", "--plan"]), 0)
            self.assertEqual(rb.main(self.args + ["--rollback", "--yes"]), 0)
        self.assertEqual(snapshot(self.root), before)
        self.assertIsNone(rb.restore_job(self.root, False))

    def test_interrupted_rename_and_interrupted_restore_are_repeatable(self):
        self.payload()
        before = snapshot(self.root)
        files = rb.entries(self.root, self.stage)
        rb.journal(self.job, "switching", files)
        rb.move(self.root / "ENV.bat", self.job / "backup/ENV.bat")
        rb.move(self.stage / "START.bat", self.root / "START.bat")
        self.assertEqual(rb.restore_job(self.root, False), self.job)
        with mock.patch.object(rb, "move", side_effect=OSError("interrupted")), self.assertRaises(OSError):
            rb.undo(self.root, self.job)
        with mock.patch.object(rb, "check_idle"), mock.patch.object(rb, "rebuild") as build:
            self.assertEqual(rb.main(self.args + ["--yes"]), 0)
            build.assert_not_called()
        self.assertEqual(snapshot(self.root), before)

    def test_post_switch_failure_restores_all_program_files(self):
        before = snapshot(self.root)
        self.payload()
        with mock.patch.object(rb, "check_idle"), mock.patch.object(rb, "probe", side_effect=RuntimeError("bad")), \
                self.assertRaisesRegex(RuntimeError, "bad"):
            rb.deploy(self.root, self.job, [], rb.protected(self.root))
        self.assertEqual(snapshot(self.root), before)

    def test_reject_user_paths_and_invalid_journal(self):
        with mock.patch.object(rb.settings, "output_dir", return_value=self.root), self.assertRaises(RuntimeError):
            rb.workspace("", False)
        with self.assertRaises(ValueError):
            rb.workspace(str(PROFILE), False)
        for rel in ("ui.json", "portable/profiles/custom.json", "../ENV.bat", "data/custom.json", "models/x"):
            self.assertFalse(rb.managed(rel))
        self.job.mkdir(parents=True)
        rb.journal(self.job, "switching", {"ui.json": False})
        with self.assertRaisesRegex(RuntimeError, "Invalid restore"):
            rb.undo(self.root, self.job)
        self.assertTrue((self.root / "ui.json").is_file())

    @unittest.skipUnless(os.name == "nt", "Windows process inventory")
    def test_detect_python_using_this_workspace_only(self):
        script = write(self.root / "portable/portable_host.py", "input()")
        with subprocess.Popen([sys.executable, str(script)], stdin=subprocess.PIPE) as child:
            try:
                rb.check_idle(self.root.parent / "other")
                with self.assertRaisesRegex(RuntimeError, f"PID {child.pid}"):
                    rb.check_idle(self.root)
            finally:
                child.communicate(b"\n", timeout=10)

    @unittest.skipUnless(os.name == "nt", "Windows workspace lock")
    def test_lock_excludes_second_rebuild(self):
        with rb.workspace_lock(self.root), self.assertRaisesRegex(RuntimeError, "Another rebuild"):
            with rb.workspace_lock(self.root):
                self.fail("lock was acquired twice")
