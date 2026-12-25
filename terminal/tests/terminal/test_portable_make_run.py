"""Profile catalog, compile bats, start bats, and core-setting checks for the portable branch."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[3]
PROFILE = REPO / "profile-configuration"
if str(PROFILE) not in sys.path:
    sys.path.insert(0, str(PROFILE))

import catalog  # noqa: E402
import check  # noqa: E402
import generate  # noqa: E402
import settings  # noqa: E402


def _stamp(core: str, **extra) -> dict:
    spec = catalog.engine(core)
    stamp = {
        "core": core,
        "program": spec["program"],
        "exe": spec["exe"],
        "geometry": spec["geometry"],
        "cuda_arch": "75",
        "backend": "cuda",
        "vision_cuda": "ON" if core == "vision" else "",
    }
    stamp.update(extra)
    return stamp


def _plant_core(dist: Path, core: str, **extra) -> None:
    spec = catalog.engine(core)
    folder = dist / "engines" / core
    folder.mkdir(parents=True, exist_ok=True)
    (folder / spec["exe"]).write_bytes(b"exe")
    (folder / "BUILD.json").write_text(json.dumps(_stamp(core, **extra)), encoding="utf-8")


class PortableProfiles(unittest.TestCase):
    def test_catalog_lists_cuda_cores_and_engine_fields(self):
        ids = catalog.engine_ids()
        for core in (
            "flash-next",
            "q4-lite",
            "q4-mid",
            "q4-deep",
            "q4-big",
            "vision",
            "inkling",
            "hy4",
            "ling32",
            "nemochonk",
            "glimmer",
            "dsv41",
        ):
            self.assertIn(core, ids)
        q4 = catalog.engine("q4-lite")
        self.assertEqual(q4["geometry"], "q4_lite")
        self.assertTrue(q4["qwen4"])
        self.assertIn("effort", q4["start_fields"])
        self.assertIn("mtp", q4["start_fields"])
        flash = catalog.engine("flash-next")
        self.assertEqual(flash["geometry"], "flash_next")
        vision = catalog.engine("vision")
        self.assertEqual(vision["program"], "strata-vision")
        self.assertEqual(vision["start_fields"], ())
        defaults = catalog.compile_defaults("q4-lite")
        self.assertEqual(defaults["cuda_arch"], "75")
        self.assertEqual(defaults["cuda_toolkit"], "13.5")
        self.assertEqual(defaults["vs"], "2022")
        self.assertEqual(defaults["with_vision"], "OFF")
        self.assertTrue(catalog.can_use_mmproj("q4-lite"))
        self.assertTrue(any(field["key"] == "with_vision" for field in catalog.engine("q4-lite")["compile_fields"]))
        self.assertFalse(any(field["key"] == "with_vision" for field in catalog.engine("vision")["compile_fields"]))
        self.assertIn("Qwen4-35B-A3B", catalog.engine("q4-lite")["summary"])
        self.assertIn("122B-A10B", catalog.engine("q4-mid")["summary"])
        self.assertIn("64 layers", catalog.engine("q4-deep")["summary"])
        self.assertIn("397B-A17B", catalog.engine("q4-big")["summary"])
        for field in catalog.engine("q4-lite")["compile_fields"]:
            self.assertTrue(field.get("help"), field["key"])
        self.assertEqual(generate.parse_context("128k"), 131072)
        self.assertEqual(generate.parse_context("32k"), 32768)
        self.assertEqual(settings.parse_port("18080"), 18080)
        with self.assertRaises(ValueError):
            settings.parse_port("nope")

    def test_default_port_is_saved_and_a_busy_port_moves_on(self):
        with tempfile.TemporaryDirectory() as raw:
            path = Path(raw) / "settings.json"
            with mock.patch.object(settings, "SETTINGS_PATH", path):
                self.assertEqual(settings.default_port(), 8080)
                self.assertEqual(catalog.start_defaults("q4-lite")["port"], "8080")
                self.assertEqual(settings.save_default_port("18080"), 18080)
                self.assertEqual(settings.default_port(), 18080)
                self.assertEqual(catalog.start_defaults("flash-next")["port"], "18080")
                outside = Path(raw) / "portable-out"
                self.assertEqual(settings.save_output_dir(str(outside)), outside.resolve())
                self.assertEqual(settings.output_dir(), outside.resolve())
                with self.assertRaises(ValueError):
                    settings.save_output_dir(str(REPO / "dist"))
            sock = settings.socket.socket(settings.socket.AF_INET, settings.socket.SOCK_STREAM)
            sock.bind(("127.0.0.1", 0))
            busy = sock.getsockname()[1]
            try:
                self.assertFalse(settings.port_is_free(busy))
                free = settings.next_free_port(busy)
                self.assertGreater(free, busy)
                self.assertTrue(settings.port_is_free(free))
            finally:
                sock.close()

    def test_generated_build_bat_pins_cuda_and_does_not_call_setup(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            out = root / "out"
            with mock.patch.object(generate, "checkout_root", return_value=root), \
                    mock.patch.object(generate, "default_dist", return_value=out), \
                    mock.patch.object(generate, "save_profile"):
                path = generate.write_build_bat("q4-lite", {"cuda_arch": "75"})
                text = path.read_text(encoding="utf-8")
                self.assertEqual(path.name, "BUILD-q4-lite.bat")
                self.assertIn("v13.5", text)
                self.assertIn("CMAKE_CUDA_ARCHITECTURES=75", text)
                self.assertIn("STRATA_GEOMETRY=q4_lite", text)
                self.assertIn("profile-configuration\\generate.py", text.replace("/", "\\"))
                self.assertIn("stage --core q4-lite", text)
                self.assertIn("STRATA_PORTABLE_DIST", text)
                self.assertIn(str(out / "build-q4-lite"), text)
                self.assertNotIn(str(root / "build-q4-lite"), text)
                self.assertNotIn("BUILD-vision.bat", text)
                self.assertFalse((root / "BUILD-vision.bat").exists())
                self.assertNotIn("setup.py", text)
                with_vision = generate.write_build_bat("q4-lite", {"cuda_arch": "75", "with_vision": "ON"})
                with_vision_text = with_vision.read_text(encoding="utf-8")
                self.assertIn("BUILD-vision.bat", with_vision_text)
                self.assertTrue((root / "BUILD-vision.bat").is_file())
                vision = generate.write_build_bat("vision", {"cuda_arch": "75"})
                vision_text = vision.read_text(encoding="utf-8")
                self.assertIn("STRATA_VISION_CUDA=ON", vision_text)
                self.assertIn("terminal\\tools\\vision", vision_text.replace("/", "\\"))
                self.assertNotIn("setup.py", vision_text)

    def test_core_check_is_settings_only(self):
        with tempfile.TemporaryDirectory() as raw:
            dist = Path(raw) / "dist"
            dist.mkdir()
            profile = {**catalog.start_defaults("q4-lite"), "cuda_arch": "75"}
            missing = check.check_core(dist, profile)
            self.assertTrue(any("BUILD-q4-lite.bat" in line for line in missing))
            _plant_core(dist, "q4-lite", geometry="flash_next")
            mismatch = check.check_core(dist, profile)
            self.assertTrue(any("geometry" in line and "BUILD-q4-lite.bat" in line for line in mismatch))
            _plant_core(dist, "q4-lite")
            self.assertEqual(check.check_core(dist, {**profile, "vision": "gpu"}), [])
            no_vision = check.check_core(dist, {**profile, "vision": "gpu", "mmproj": "mmproj.gguf"})
            self.assertTrue(any("BUILD-vision.bat" in line for line in no_vision))
            _plant_core(dist, "vision")
            self.assertEqual(check.check_core(dist, {**profile, "vision": "gpu", "mmproj": "mmproj.gguf"}), [])
            self.assertEqual(check.check_core(dist, {**profile, "cuda_arch": "86"})[0].count("BUILD-q4-lite.bat"), 1)

    def test_start_check_writes_vision_bat_when_picture_reader_is_missing(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            dist = root / "dist"
            dist.mkdir()
            _plant_core(dist, "q4-lite")
            profile = {
                **catalog.start_defaults("q4-lite"),
                "cuda_arch": "75",
                "vision": "gpu",
                "mmproj": "mmproj.gguf",
            }
            with mock.patch.object(generate, "checkout_root", return_value=root), \
                    mock.patch.object(generate, "default_dist", return_value=root / "out"), \
                    mock.patch.object(generate, "save_profile"):
                written = generate.ensure_start_vision_bat(dist, profile)
            self.assertIsNotNone(written)
            self.assertEqual(written.name, "BUILD-vision.bat")
            self.assertTrue(written.is_file())
            problems = check.check_core(dist, profile)
            self.assertTrue(any("BUILD-vision.bat" in line for line in problems))
            text_only = generate.ensure_start_vision_bat(dist, {**profile, "mmproj": ""})
            self.assertIsNone(text_only)

    def test_start_generation_writes_release_bats_inside_dist(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            model = root / "models" / "demo.gguf"
            mmproj = root / "models" / "mmproj-demo.gguf"
            template = root / "models" / "chat_template.jinja"
            dist = root / "dist"
            model.parent.mkdir()
            model.write_bytes(b"gguf")
            mmproj.write_bytes(b"mmproj")
            template.write_text("mine", encoding="utf-8")
            _plant_core(dist, "flash-next")
            _plant_core(dist, "vision")

            def fake_extract(model_path, dest):
                tok = Path(dest) / "tokenizer"
                tok.mkdir(parents=True, exist_ok=True)
                (tok / "vocab.json").write_text("{}", encoding="utf-8")
                (tok / "chat_template.jinja").write_text("from-gguf", encoding="utf-8")
                return tok

            def fake_runtime(dist_path):
                Path(dist_path).mkdir(parents=True, exist_ok=True)
                for name in ("serve", "release", "config", "tokenizer", "state"):
                    (Path(dist_path) / name).mkdir(exist_ok=True)
                (Path(dist_path) / "serve" / "server.py").write_text("# serve\n", encoding="utf-8")

            profile = {
                **catalog.start_defaults("flash-next"),
                "model": str(model),
                "label": "demo",
                "context": "128k",
                "mmproj": str(mmproj),
                "chat_template": str(template),
                "vision": "gpu",
                "port": "8090",
                "cuda_arch": "75",
            }
            with mock.patch.object(generate, "extract_tokenizer", side_effect=fake_extract), \
                    mock.patch.object(generate, "ensure_runtime", side_effect=fake_runtime), \
                    mock.patch.object(generate, "save_profile"):
                written = generate.write_start_files(dist, profile)
            cfg = json.loads((dist / "config" / "demo.json").read_text(encoding="utf-8"))
            self.assertEqual(cfg["exe"], "engines/flash-next/strata.exe")
            self.assertEqual(cfg["cwd"], ".")
            self.assertEqual(cfg["tokenizer"], "tokenizer/demo/tokenizer")
            self.assertEqual(cfg["vision"]["mmproj"], str(mmproj.resolve()))
            self.assertEqual(cfg["vision"]["exe"], "engines/vision/strata-vision.exe")
            self.assertNotIn("--serve", cfg["args"])
            self.assertIn("131072", cfg["args"])
            self.assertEqual((dist / "tokenizer" / "demo" / "tokenizer" / "chat_template.jinja").read_text(encoding="utf-8"), "mine")
            start = written["start"].read_text(encoding="utf-8")
            env = (dist / "release" / "ENV.bat").read_text(encoding="utf-8")
            engine = written["engine"].read_text(encoding="utf-8")
            offline = written["offline"].read_text(encoding="utf-8")
            self.assertEqual(written["start"].parent, dist / "release")
            self.assertIn("STRATA_PORTABLE_ROOT=%STRATA_DIST%", env)
            self.assertIn(r"%STRATA_DIST%\.venv\Scripts\python.exe", start)
            self.assertNotIn("site-packages", env)
            self.assertIn(r"%STRATA_DIST%\.venv", env)
            self.assertIn(r"%STRATA_DIST%\engines\flash-next\strata.exe", engine)
            self.assertIn(str(model.resolve()), engine)
            self.assertIn("--serve", engine)
            self.assertNotIn("setup.py", start)
            self.assertNotIn("setup.py", engine)
            for key in ("STRATA_NO_ACQUIRE=1", "STRATA_NO_AUTO_UPDATE=1", "STRATA_UPDATE_CHECK=0", "STRATA_FEED_MODELS=0"):
                self.assertIn(key, offline)
            self.assertTrue((dist / "engines" / "flash-next" / "strata.exe").is_file())

            text_profile = {
                **catalog.start_defaults("flash-next"),
                "model": str(model),
                "label": "plain",
                "mmproj": "",
                "vision": "gpu",
                "cuda_arch": "75",
            }
            with mock.patch.object(generate, "extract_tokenizer", side_effect=fake_extract), \
                    mock.patch.object(generate, "ensure_runtime", side_effect=fake_runtime), \
                    mock.patch.object(generate, "save_profile"):
                generate.write_start_files(dist, text_profile)
            text_cfg = json.loads((dist / "config" / "plain.json").read_text(encoding="utf-8"))
            self.assertNotIn("vision", text_cfg)
            self.assertNotIn("--vision", text_cfg["args"])

    def test_qwen4_start_uses_local_prepare_and_blocks_on_core_mismatch(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            model = root / "models" / "qwen4.gguf"
            dist = root / "dist"
            model.parent.mkdir()
            model.write_bytes(b"gguf")
            _plant_core(dist, "q4-lite", geometry="flash_next")
            profile = {
                **catalog.start_defaults("q4-lite"),
                "model": str(model),
                "label": "qwen4",
                "vision": "off",
                "cuda_arch": "75",
            }
            with self.assertRaises(RuntimeError) as raised:
                generate.write_start_files(dist, profile)
            self.assertIn("BUILD-q4-lite.bat", str(raised.exception))

            _plant_core(dist, "q4-lite")
            prep = dist / "prepare" / "qwen4"
            prep.mkdir(parents=True)
            trunk = prep / "trunk40.gguf"
            pack = prep / "pack"
            profile_file = prep / "expert-profile-40x256.bin"
            mtp = prep / "mtp-rt"
            trunk.write_bytes(b"trunk")
            pack.mkdir()
            profile_file.write_bytes(b"profile")
            mtp.mkdir()

            def fake_extract(model_path, dest):
                tok = Path(dest) / "tokenizer"
                tok.mkdir(parents=True, exist_ok=True)
                (tok / "vocab.json").write_text("{}", encoding="utf-8")
                return tok

            def fake_runtime(dist_path):
                Path(dist_path).mkdir(parents=True, exist_ok=True)
                (Path(dist_path) / "release").mkdir(exist_ok=True)
                (Path(dist_path) / "config").mkdir(exist_ok=True)

            def fake_prepare(model_path, dist_path, label, mtp_mode):
                return {"trunk": trunk, "ple": model, "pack": pack, "profile": profile_file, "mtp_rt": mtp}

            with mock.patch.object(generate, "extract_tokenizer", side_effect=fake_extract), \
                    mock.patch.object(generate, "ensure_runtime", side_effect=fake_runtime), \
                    mock.patch.object(generate, "prepare_qwen4", side_effect=fake_prepare), \
                    mock.patch.object(generate, "save_profile"):
                written = generate.write_start_files(dist, {**profile, "mtp": "auto"})
            cfg = json.loads((dist / "config" / "qwen4.json").read_text(encoding="utf-8"))
            self.assertEqual(cfg["exe"], "engines/q4-lite/strata.exe")
            self.assertNotIn("--serve", cfg["args"])
            self.assertIn("--ple-gguf", cfg["args"])
            self.assertIn("qwen4_mtp", cfg)
            engine = written["engine"].read_text(encoding="utf-8")
            self.assertIn("--mtp", engine)
            self.assertNotIn("setup.py", engine)

    def test_ensure_runtime_makes_a_uv_venv(self):
        try:
            generate.find_uv()
        except FileNotFoundError:
            self.skipTest("uv is not installed")
        with tempfile.TemporaryDirectory() as raw:
            dist = Path(raw) / "dist"
            generate.ensure_runtime(dist)
            py = generate.venv_python(dist)
            self.assertTrue(py.is_file(), py)
            self.assertTrue((dist / ".venv" / ".requirements-ok").is_file())
            self.assertFalse((dist / "site-packages").exists())
            done = subprocess.run(
                [str(py), "-c", "import jinja2, numpy, yaml; print('ok')"],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertIn("ok", done.stdout)

    def test_find_mmproj_and_chat_template_beside_the_model(self):
        with tempfile.TemporaryDirectory() as raw:
            folder = Path(raw)
            model = folder / "model.gguf"
            mmproj = folder / "mmproj-model.gguf"
            template = folder / "chat_template.jinja"
            model.write_bytes(b"gguf")
            mmproj.write_bytes(b"mmproj")
            template.write_text("{{ messages }}", encoding="utf-8")
            self.assertEqual(generate.find_mmproj(model, None), mmproj.resolve())
            self.assertEqual(generate.find_chat_template(model, None), template.resolve())

    def test_start_copies_legacy_engines_into_the_output_directory(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            legacy = root / "dist"
            output = root / "portable-out"
            _plant_core(legacy, "q4-lite")
            with mock.patch.object(generate, "checkout_root", return_value=root):
                generate.adopt_legacy_engines(output)
            self.assertTrue((output / "engines" / "q4-lite" / "strata.exe").is_file())
            self.assertTrue((output / "engines" / "q4-lite" / "BUILD.json").is_file())


if __name__ == "__main__":
    unittest.main()
