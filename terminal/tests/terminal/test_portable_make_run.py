"""Profile catalog, compile bats, start bats, and core-setting checks for the portable branch."""

import json
import os
import struct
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
import portable_host  # noqa: E402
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


def _write_gguf(path: Path, tensors: tuple[str, ...] = (), metadata: dict | None = None) -> Path:
    buf = bytearray(b"GGUF")
    kv = metadata or {}
    buf += struct.pack("<IQQ", 3, len(tensors), len(kv))

    def put_str(text: str) -> None:
        raw = text.encode("utf-8")
        buf.extend(struct.pack("<Q", len(raw)))
        buf.extend(raw)

    for key, value in kv.items():
        put_str(key)
        if isinstance(value, str):
            buf += struct.pack("<I", 8)
            put_str(value)
        elif isinstance(value, int):
            buf += struct.pack("<II", 4, value)
        else:
            raise TypeError(key)
    for index, name in enumerate(tensors):
        put_str(name)
        buf += struct.pack("<IQQIQ", 2, 16, 16, 0, index * 1024)
    path.write_bytes(bytes(buf))
    return path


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
            "hy4-flash",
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
        self.assertTrue(any(field["key"] == "with_vision" for field in catalog.engine("flash-next")["compile_fields"]))
        self.assertFalse(any(field["key"] == "with_vision" for field in catalog.engine("glimmer")["compile_fields"]))
        self.assertFalse(any(field["key"] == "with_vision" for field in catalog.engine("nemochonk")["compile_fields"]))
        self.assertFalse(any(field["key"] == "with_vision" for field in catalog.engine("vision")["compile_fields"]))
        self.assertEqual(catalog.engine("glimmer")["program"], "strata-glimmer")
        self.assertEqual(catalog.engine("nemochonk")["program"], "strata-nemochonk")
        self.assertEqual(catalog.engine("flash-next")["program"], "strata")
        self.assertIn("q8_0", catalog.start_choices("glimmer")["kv"])
        self.assertNotIn("int8", catalog.start_choices("glimmer")["kv"])
        self.assertIn("bf16", catalog.start_choices("nemochonk")["kv"])
        self.assertEqual(catalog.launch_of("glimmer")["model_flag"], "--model")
        self.assertEqual(catalog.launch_of("nemochonk")["context_flag"], "--ctx")
        self.assertEqual(catalog.launch_of("flash-next")["vision_style"], "reader")
        self.assertIn("kv", catalog.engine("glimmer")["start_fields"])
        self.assertIn("kv", catalog.engine("nemochonk")["start_fields"])
        self.assertIn("mtp", catalog.engine("nemochonk")["start_fields"])
        self.assertEqual(catalog.engine("hy4")["arch"], "hy4flash")
        self.assertEqual(catalog.engine("hy4-flash")["arch"], "hy4-flash")
        self.assertEqual(catalog.engine("hy4-flash")["program"], "strata-hy4")
        self.assertEqual(catalog.launch_of("hy4-flash")["context_flag"], "--context")
        self.assertEqual(catalog.launch_of("hy4-flash")["vision_style"], "shard")
        self.assertIn("int8", catalog.start_choices("hy4-flash")["kv"])
        self.assertNotIn("q8_0", catalog.start_choices("hy4-flash")["kv"])
        self.assertEqual(catalog.engine("inkling")["arch"], "inkling2_loop")
        self.assertIn("Qwen4-35B-A3B", catalog.engine("q4-lite")["summary"])
        self.assertIn("122B-A10B", catalog.engine("q4-mid")["summary"])
        self.assertIn("64 layers", catalog.engine("q4-deep")["summary"])
        self.assertIn("397B-A17B", catalog.engine("q4-big")["summary"])
        for field in catalog.engine("q4-lite")["compile_fields"]:
            self.assertTrue(field.get("help"), field["key"])
        self.assertEqual(generate.parse_context("128k"), 131072)
        self.assertEqual(generate.parse_context("32k"), 32768)
        self.assertEqual(generate.parse_context("256K"), 262144)
        self.assertEqual(generate.parse_context("1M"), 1048576)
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
            home = dist / "models" / "demo"
            cfg = json.loads((home / "config.json").read_text(encoding="utf-8"))
            self.assertEqual(cfg["exe"], "engines/flash-next/strata.exe")
            self.assertEqual(cfg["cwd"], ".")
            self.assertEqual(cfg["tokenizer"], "models/demo/tokenizer")
            self.assertEqual(cfg["vision"]["mmproj"], str(mmproj.resolve()))
            self.assertEqual(cfg["vision"]["exe"], "engines/vision/strata-vision.exe")
            self.assertNotIn("--serve", cfg["args"])
            self.assertIn("131072", cfg["args"])
            self.assertEqual((home / "tokenizer" / "chat_template.jinja").read_text(encoding="utf-8"), "mine")
            start = written["start"].read_text(encoding="utf-8")
            env = (dist / "ENV.bat").read_text(encoding="utf-8")
            engine = written["engine"].read_text(encoding="utf-8")
            offline = written["offline"].read_text(encoding="utf-8")
            self.assertEqual(written["start"].parent, home)
            self.assertIn("STRATA_PORTABLE_ROOT=%STRATA_DIST%", env)
            self.assertIn(r"..\..\ENV.bat", start)
            self.assertNotIn("site-packages", env)
            self.assertIn(r"%STRATA_DIST%\.venv", env)
            self.assertIn(r"%STRATA_DIST%\engines\flash-next\strata.exe", start)
            self.assertIn(r"%STRATA_DIST%\engines\flash-next\strata.exe", engine)
            self.assertIn(str(model.resolve()), start)
            self.assertIn(str(model.resolve()), engine)
            self.assertIn("--serve", start)
            self.assertIn("--serve", engine)
            self.assertNotIn("server.py", start)
            self.assertNotIn("server.py", engine)
            self.assertEqual(start, engine)
            self.assertNotIn("setup.py", start)
            self.assertNotIn("setup.py", engine)
            for key in ("STRATA_NO_ACQUIRE=1", "STRATA_NO_AUTO_UPDATE=1", "STRATA_UPDATE_CHECK=0", "STRATA_FEED_MODELS=0"):
                self.assertIn(key, offline)
                self.assertIn(key, env)
            self.assertIn(r'call "%~dp0ENV.bat"', written["workspace_start"].read_text(encoding="utf-8"))
            self.assertIn(r'if not defined STRATA_CACHE_DIR set "STRATA_CACHE_DIR=%STRATA_DIST%\cache"', env)
            self.assertIn(r'CUDA_CACHE_PATH=%STRATA_DIST%\cache\cuda', env)
            self.assertIn(r'TMPDIR=%STRATA_DIST%\tmp', env)
            self.assertTrue((dist / "engines" / "flash-next" / "strata.exe").is_file())
            text_cfg = json.loads((home / "config-text.json").read_text(encoding="utf-8"))
            self.assertNotIn("vision", text_cfg)
            self.assertNotIn("--vision", text_cfg["args"])
            self.assertEqual(text_cfg["port"], cfg["port"])
            self.assertEqual(text_cfg["tokenizer"], cfg["tokenizer"])
            text_start = written["text_start"].read_text(encoding="utf-8")
            self.assertIn("--serve", text_start)
            self.assertNotIn("server.py", text_start)
            self.assertNotIn(str(mmproj.resolve()), text_start)
            self.assertTrue((home / "START-TEXT.bat").is_file())
            self.assertTrue((home / "START-TEXT-ENGINE.bat").is_file())
            self.assertTrue((home / "START-TEXT-OFFLINE.bat").is_file())
            self.assertNotIn(str(mmproj.resolve()), (home / "START-TEXT-ENGINE.bat").read_text(encoding="utf-8"))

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
            plain = dist / "models" / "plain"
            text_cfg = json.loads((plain / "config.json").read_text(encoding="utf-8"))
            self.assertNotIn("vision", text_cfg)
            self.assertNotIn("--vision", text_cfg["args"])
            self.assertFalse((plain / "START-TEXT.bat").exists())
            self.assertTrue((home / "START.bat").is_file())
            self.assertTrue((plain / "START.bat").is_file())
            workspace = (dist / "START.bat").read_text(encoding="utf-8")
            self.assertIn("portable_host.py", workspace)
            self.assertNotIn("serve\\server.py", workspace)
            self.assertTrue((home / "chat-defaults.json").is_file())
            self.assertTrue((plain / "chat-defaults.json").is_file())
            self.assertTrue((dist / "web" / "index.html").is_file())
            self.assertTrue((dist / "portable" / "portable_host.py").is_file())
            self.assertTrue((dist / "portable" / "portable_tools.py").is_file())
            self.assertTrue((dist / "portable" / "generate.py").is_file())
            self.assertTrue((dist / "portable" / "catalog.py").is_file())
            self.assertTrue((dist / "portable" / "check.py").is_file())
            self.assertTrue((dist / "portable" / "settings.py").is_file())
            self.assertFalse((dist / "serve" / "web").exists())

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

            def fake_prepare(model_path, dist_path, label, mtp_mode, ple=None):
                prep_now = Path(dist_path) / "models" / label / "prepare"
                return {
                    "trunk": prep_now / "trunk40.gguf",
                    "ple": Path(ple) if ple is not None else model,
                    "pack": prep_now / "pack",
                    "profile": prep_now / "expert-profile-40x256.bin",
                    "mtp_rt": prep_now / "mtp-rt",
                }

            with mock.patch.object(generate, "extract_tokenizer", side_effect=fake_extract), \
                    mock.patch.object(generate, "ensure_runtime", side_effect=fake_runtime), \
                    mock.patch.object(generate, "prepare_qwen4", side_effect=fake_prepare), \
                    mock.patch.object(generate, "save_profile"):
                written = generate.write_start_files(dist, {**profile, "mtp": "auto"})
            home = dist / "models" / "qwen4"
            self.assertTrue((home / "prepare" / "trunk40.gguf").is_file())
            cfg = json.loads((home / "config.json").read_text(encoding="utf-8"))
            self.assertEqual(cfg["exe"], "engines/q4-lite/strata.exe")
            self.assertNotIn("--serve", cfg["args"])
            self.assertIn("--ple-gguf", cfg["args"])
            self.assertIn("qwen4_mtp", cfg)
            self.assertEqual(cfg["qwen4_mtp_mode"], "auto")
            self.assertEqual(written["start"].parent, home)
            start = written["start"].read_text(encoding="utf-8")
            engine = written["engine"].read_text(encoding="utf-8")
            self.assertIn("--mtp", start)
            self.assertIn("--serve", start)
            self.assertNotIn("server.py", start)
            self.assertEqual(start, engine)
            self.assertIn("--mtp", engine)
            self.assertNotIn("setup.py", engine)
            self.assertFalse((home / "START-TEXT.bat").exists())

    def test_ensure_runtime_makes_a_uv_venv(self):
        try:
            generate.find_uv()
        except FileNotFoundError:
            self.skipTest("uv is not installed")
        with tempfile.TemporaryDirectory() as raw:
            dist = Path(raw) / "portable output"
            generate.ensure_runtime(dist)
            generate.copy_portable_chat(dist)
            py = generate.prepared_python(dist)
            self.assertTrue(py.is_file(), py)
            self.assertTrue((dist / ".venv" / ".requirements-ok").is_file())
            self.assertFalse((dist / "site-packages").exists())
            self.assertTrue((dist / "serve" / "server.py").is_file())
            self.assertFalse((dist / "serve" / "web").exists())
            self.assertTrue((REPO / "terminal" / "serve" / "web" / "index.html").is_file())
            self.assertFalse((dist / "app").exists())
            env = {**os.environ, "PYTHONUTF8": "1", "STRATA_PORTABLE_ROOT": str(dist),
                   "PYTHONPATH": os.pathsep.join((str(dist), str(dist / "tools")))}
            for args, expected in (
                (["-c", "import jinja2, numpy, yaml; from portable import portable_host as host; "
                        "print(host.prepared_python(host.output_root()))"], str(py)),
                (["serve/server.py", "--help"], "--offline"),
            ):
                done = subprocess.run([str(py), *args], cwd=dist, env=env, timeout=60,
                                      capture_output=True, encoding="utf-8", errors="replace")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn(expected, done.stdout)

    def test_split_gguf_writes_the_ple_shard_into_the_start_config(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            folder = root / "models"
            folder.mkdir()
            shard1 = folder / "qwen4-00001-of-00002.gguf"
            shard2 = folder / "qwen4-00002-of-00002.gguf"
            _write_gguf(shard1, ("blk.0.attn_q.weight", "blk.40.nextn.eh_proj.weight"))
            _write_gguf(shard2, ("per_layer_token_embd.weight",))
            dist = root / "dist"
            _plant_core(dist, "q4-lite")
            self.assertEqual(generate.resolve_model(shard2), shard1.resolve())
            self.assertEqual(generate.gguf_shards(shard1), [shard1.resolve(), shard2.resolve()])
            self.assertEqual(generate.find_ple_shard(generate.gguf_shards(shard2)), shard2.resolve())
            with self.assertRaises(FileNotFoundError):
                generate.gguf_shards(folder / "missing-00001-of-00002.gguf")

            def fake_extract(model_path, dest):
                tok = Path(dest) / "tokenizer"
                tok.mkdir(parents=True, exist_ok=True)
                (tok / "vocab.json").write_text("{}", encoding="utf-8")
                return tok

            def fake_runtime(dist_path):
                Path(dist_path).mkdir(parents=True, exist_ok=True)
                (Path(dist_path) / "release").mkdir(exist_ok=True)
                (Path(dist_path) / "config").mkdir(exist_ok=True)

            def fake_prepare(model_path, dist_path, label, mtp_mode, ple=None):
                self.assertEqual(Path(model_path), shard1.resolve())
                self.assertEqual(Path(ple), shard2.resolve())
                prep = Path(dist_path) / "models" / label / "prepare"
                prep.mkdir(parents=True, exist_ok=True)
                trunk = prep / "trunk40.gguf"
                pack = prep / "pack"
                profile_file = prep / "expert-profile-40x256.bin"
                mtp = prep / "mtp-rt"
                trunk.write_bytes(b"trunk")
                pack.mkdir(exist_ok=True)
                profile_file.write_bytes(b"profile")
                mtp.mkdir(exist_ok=True)
                return {"trunk": trunk, "ple": Path(ple), "pack": pack, "profile": profile_file, "mtp_rt": mtp}

            profile = {
                **catalog.start_defaults("q4-lite"),
                "model": str(shard2),
                "label": "splitq4",
                "vision": "off",
                "cuda_arch": "75",
                "mtp": "auto",
            }
            with mock.patch.object(generate, "extract_tokenizer", side_effect=fake_extract), \
                    mock.patch.object(generate, "ensure_runtime", side_effect=fake_runtime), \
                    mock.patch.object(generate, "prepare_qwen4", side_effect=fake_prepare), \
                    mock.patch.object(generate, "save_profile"):
                generate.write_start_files(dist, profile)
            cfg = json.loads((dist / "models" / "splitq4" / "config.json").read_text(encoding="utf-8"))
            self.assertIn(str(shard2.resolve()), cfg["args"])
            self.assertEqual(cfg["args"][cfg["args"].index("--ple-gguf") + 1], str(shard2.resolve()))
            saved = json.loads((dist / "models" / "splitq4" / "profile.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["ple"], str(shard2.resolve()))
            self.assertEqual(saved["shards"], [str(shard1.resolve()), str(shard2.resolve())])

    def test_start_core_follows_the_output_directory_and_the_model_header(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            dist = root / "out"
            _plant_core(dist, "q4-lite", cuda_arch="75")
            _plant_core(dist, "vision")
            model = root / "qwen4.gguf"
            _write_gguf(
                model,
                ("blk.0.attn_q.weight",),
                {
                    "general.architecture": "qwen4exp",
                    "qwen4exp.embedding_length": 2048,
                    "qwen4exp.expert_count": 256,
                    "qwen4exp.block_count": 41,
                },
            )
            detected = check.detect_model_core(model)
            self.assertEqual(detected["core"], "q4-lite")
            choice = check.choose_start_core(dist, str(model), "flash-next")
            self.assertEqual(choice["cores"], ["q4-lite"])
            self.assertEqual(choice["core"], "q4-lite")
            self.assertEqual(choice["cuda_arch"], "75")
            empty = check.choose_start_core(dist, "", "flash-next")
            self.assertEqual(empty["core"], "q4-lite")

    def test_config_log_is_overwritten_on_each_call(self):
        sys.path.insert(0, str(PROFILE))
        import config_log

        with tempfile.TemporaryDirectory() as raw:
            path = Path(raw) / "config.log"
            with mock.patch.object(config_log, "LOG_PATH", path), mock.patch.object(config_log, "_STARTED", False):
                config_log.begin_log("first")
                config_log.log("keep me")
                self.assertIn("keep me", path.read_text(encoding="utf-8"))
                config_log.begin_log("second")
                text = path.read_text(encoding="utf-8")
                self.assertIn("second", text)
                self.assertNotIn("keep me", text)
                self.assertNotIn("first", text)

    def test_runtime_copy_omits_the_official_chat_page(self):
        with tempfile.TemporaryDirectory() as raw:
            dist = Path(raw) / "out"
            official = dist / "serve" / "web"
            official.mkdir(parents=True)
            (official / "index.html").write_text("official page", encoding="utf-8")
            (dist / "serve" / "server.py").write_text("# copied server\n", encoding="utf-8")
            generate.drop_copied_web(dist)
            self.assertFalse((dist / "serve" / "web").exists())
            self.assertEqual((dist / "serve" / "server.py").read_text(encoding="utf-8"), "# copied server\n")
            copied = Path(raw) / "serve-copy"
            generate.copy_runtime_tree(REPO / "terminal" / "serve", copied)
            self.assertTrue((copied / "server.py").is_file())
            self.assertFalse((copied / "web").exists())
            self.assertTrue((REPO / "terminal" / "serve" / "web" / "index.html").is_file())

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

    def test_shape_engines_write_their_own_launch_flags(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            dist = root / "dist"
            model = root / "models" / "demo.gguf"
            mmproj = root / "models" / "mmproj-demo.gguf"
            model.parent.mkdir()
            model.write_bytes(b"gguf")
            mmproj.write_bytes(b"mmproj")

            def fake_extract(model_path, dest):
                tok = Path(dest) / "tokenizer"
                tok.mkdir(parents=True, exist_ok=True)
                (tok / "vocab.json").write_text("{}", encoding="utf-8")
                return tok

            def fake_runtime(dist_path):
                Path(dist_path).mkdir(parents=True, exist_ok=True)
                for name in ("serve", "release", "config", "tokenizer", "state"):
                    (Path(dist_path) / name).mkdir(exist_ok=True)
                (Path(dist_path) / "serve" / "server.py").write_text("# serve\n", encoding="utf-8")

            cases = (
                (
                    "glimmer",
                    {
                        "args": ["--model", str(model.resolve()), "--ctx", "131072", "--parallel", "1", "--kv", "auto", "--mmproj", str(mmproj.resolve()), "--vision-mode", "gpu"],
                        "forbidden": ["--native", "--prefill", "--vision"],
                    },
                ),
                (
                    "nemochonk",
                    {
                        "args": ["--model", str(model.resolve()), "--ctx", "131072", "--gpus", "1", "--gpu-ids", "0", "--promote", "3", "--mtp", "0", "--mmproj", str(mmproj.resolve())],
                        "forbidden": ["--native", "--prefill", "--vision"],
                    },
                ),
                (
                    "flash-next",
                    {
                        "args": ["--native", str(model.resolve()), "--max-context", "131072", "--prefill", "auto", "--kv", "int8", "--vision"],
                        "forbidden": ["--model", "--ctx", "--mmproj"],
                    },
                ),
            )
            for core, expect in cases:
                _plant_core(dist, core)
                if core == "flash-next":
                    _plant_core(dist, "vision")
                profile = {
                    **catalog.start_defaults(core),
                    "model": str(model),
                    "label": core,
                    "context": "128k",
                    "mmproj": str(mmproj),
                    "vision": "gpu",
                    "cuda_arch": "75",
                }
                with mock.patch.object(generate, "extract_tokenizer", side_effect=fake_extract), \
                        mock.patch.object(generate, "ensure_runtime", side_effect=fake_runtime), \
                        mock.patch.object(generate, "save_profile"):
                    generate.write_start_files(dist, profile)
                cfg = json.loads((dist / "models" / core / "config.json").read_text(encoding="utf-8"))
                self.assertEqual(cfg["exe"], f"engines/{core}/{catalog.engine(core)['exe']}")
                self.assertEqual(cfg["portable_program"], catalog.engine(core)["program"])
                for item in expect["args"]:
                    self.assertIn(item, cfg["args"], core)
                for item in expect["forbidden"]:
                    self.assertNotIn(item, cfg["args"], core)
                start = (dist / "models" / core / "START.bat").read_text(encoding="utf-8")
                self.assertIn(catalog.engine(core)["exe"], start)
                self.assertNotIn("server.py", start)
                if core == "flash-next":
                    self.assertEqual(cfg["vision"]["exe"], "engines/vision/strata-vision.exe")
                else:
                    self.assertNotIn("vision", cfg)
                    self.assertEqual(cfg["arch"], catalog.engine(core)["arch"])
                    if core == "glimmer":
                        self.assertEqual(cfg["glimmer_mmproj"], str(mmproj.resolve()))
                    self.assertNotIn("nemochonk_vision", cfg)
                    problems = check.check_core(dist, {**profile, "core": core})
                    self.assertFalse(any("BUILD-vision.bat" in line for line in problems), problems)

    def test_hy4_flash_start_keeps_pack_in_the_output_folder(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            folder = root / "models"
            folder.mkdir()
            model = folder / "Hy4.1-flash-Q4_K_M.gguf"
            engram = folder / "ngram.gguf"
            dfly = folder / "dfly-Q8_0.gguf"
            mmproj = folder / "mmproj-hy4.gguf"
            _write_gguf(model, ("blk.0.attn_q.weight",), {"general.architecture": "hy_v4_flash"})
            engram.write_bytes(b"engram")
            dfly.write_bytes(b"dfly")
            mmproj.write_bytes(b"mmproj")
            dist = root / "dist"
            _plant_core(dist, "hy4-flash")
            detected = check.detect_model_core(model)
            self.assertEqual(detected["core"], "hy4-flash")
            strata = folder / "Hy4-Flash-SQ-64.strata"
            strata.write_bytes(b"strata")
            self.assertEqual(check.detect_model_core(strata)["core"], "hy4")

            def fake_extract(model_path, dest):
                tok = Path(dest) / "tokenizer"
                tok.mkdir(parents=True, exist_ok=True)
                (tok / "vocab.json").write_text("{}", encoding="utf-8")
                return tok

            def fake_runtime(dist_path):
                Path(dist_path).mkdir(parents=True, exist_ok=True)
                (Path(dist_path) / "release").mkdir(exist_ok=True)
                (Path(dist_path) / "config").mkdir(exist_ok=True)

            profile = {
                **catalog.start_defaults("hy4-flash"),
                "model": str(model),
                "label": "hy41",
                "context": "128k",
                "kv": "int8",
                "mmproj": str(mmproj),
                "vision": "gpu",
                "cuda_arch": "75",
            }
            with mock.patch.object(generate, "extract_tokenizer", side_effect=fake_extract), \
                    mock.patch.object(generate, "ensure_runtime", side_effect=fake_runtime), \
                    mock.patch.object(generate, "save_profile"):
                generate.write_start_files(dist, profile)
            home = dist / "models" / "hy41"
            cfg = json.loads((home / "config.json").read_text(encoding="utf-8"))
            self.assertEqual(cfg["exe"], "engines/hy4-flash/strata-hy4.exe")
            self.assertEqual(cfg["portable_core"], "hy4-flash")
            self.assertEqual(cfg["arch"], "hy4-flash")
            self.assertIn("--native", cfg["args"])
            self.assertIn("--engram", cfg["args"])
            self.assertEqual(cfg["args"][cfg["args"].index("--engram") + 1], str(engram.resolve()))
            self.assertEqual(cfg["args"][cfg["args"].index("--pack") + 1], "models/hy41/pack")
            self.assertEqual(cfg["args"][cfg["args"].index("--context") + 1], "131072")
            self.assertEqual(cfg["args"][cfg["args"].index("--kv") + 1], "q8_0")
            self.assertEqual(cfg["args"][cfg["args"].index("--draft-model") + 1], str(dfly.resolve()))
            self.assertEqual(cfg["args"][cfg["args"].index("--vision-shard") + 1], str(mmproj.resolve()))
            self.assertTrue((home / "pack" / "tokenizer" / "vocab.json").is_file())
            self.assertTrue((home / "sessions").is_dir())
            self.assertFalse((folder / "pack").exists())
            start = (home / "START.bat").read_text(encoding="utf-8")
            self.assertIn(r"engines\hy4-flash\strata-hy4.exe", start)
            self.assertNotIn("setup.py", start)
            with mock.patch.object(generate, "checkout_root", return_value=root), \
                    mock.patch.object(generate, "default_dist", return_value=dist), \
                    mock.patch.object(generate, "save_profile"):
                bat = generate.write_build_bat("hy4-flash", {"cuda_arch": "75"})
            text = bat.read_text(encoding="utf-8")
            self.assertEqual(bat.name, "BUILD-hy4-flash.bat")
            self.assertIn("STRATA_BUILD_HY4_FLASH=ON", text)
            self.assertIn("STRATA_BUILD_HY4=OFF", text)
            official = (REPO / "terminal" / "strata_control" / "hy4_flash.py").read_text(encoding="utf-8")
            self.assertIn('beside = model.parent / "pack"', official)

    def test_ensure_runtime_refreshes_copied_runtime(self):
        with tempfile.TemporaryDirectory() as raw:
            dist = Path(raw) / "out"
            (dist / "serve").mkdir(parents=True)
            (dist / "serve" / "server.py").write_text("stale", encoding="utf-8")
            (dist / "serve" / "web").mkdir()
            (dist / "serve" / "web" / "index.html").write_text("old official", encoding="utf-8")
            with mock.patch.object(generate, "ensure_uv_venv"):
                generate.ensure_runtime(dist)
            copied = (dist / "serve" / "server.py").read_text(encoding="utf-8")
            self.assertNotEqual(copied, "stale")
            self.assertIn("def ", copied)
            self.assertFalse((dist / "serve" / "web").exists())
            self.assertTrue((REPO / "terminal" / "serve" / "web" / "index.html").is_file())

    def test_copied_output_keeps_runtime_when_the_checkout_is_absent(self):
        with tempfile.TemporaryDirectory() as raw:
            dist = Path(raw) / "out"
            for name in ("serve", "tools", "strata_control", "release"):
                (dist / name).mkdir(parents=True)
            (dist / "serve" / "server.py").write_text("copied", encoding="utf-8")
            generate.copy_portable_chat(dist)
            _plant_core(dist, "flash-next")
            model = _write_gguf(Path(raw) / "demo.gguf")
            profile = {"model": str(model), "label": "demo", "core": "flash-next", "cuda_arch": "75"}
            req = dist / "requirements.txt"
            req.write_text("example==1\n", encoding="utf-8")
            py = generate.venv_python(dist)
            py.parent.mkdir(parents=True)
            py.touch()
            marker = dist / ".venv" / ".requirements-ok"
            runtime = portable_host.Runtime(dist)
            with mock.patch.object(generate, "HERE", dist / "portable"), \
                    mock.patch.object(generate, "find_uv", side_effect=AssertionError("uv lookup")), \
                    mock.patch.object(subprocess, "run", side_effect=AssertionError("unexpected command")), \
                    mock.patch.object(generate, "extract_tokenizer", return_value=dist / "models/demo/tokenizer"):
                for value in (None, "ok", "stale"):
                    if value:
                        marker.write_text(value, encoding="utf-8")
                    with self.assertRaisesRegex(RuntimeError, "CONFIG.bat"):
                        runtime.add_model(profile)
                    self.assertFalse((dist / "models/demo/config.json").exists())
                marker.write_text(generate.requirements_stamp(req), encoding="utf-8")
                req.write_text("# new release\nexample==1  # same pin\n", encoding="utf-8")
                generate.ensure_runtime(dist)
                self.assertEqual(runtime.add_model(profile)["label"], "demo")
                self.assertTrue((dist / "models/demo/config.json").is_file())
                self.assertFalse((dist / "app").exists())
                py.unlink()
                with self.assertRaisesRegex(RuntimeError, "CONFIG.bat"):
                    runtime.add_model({**profile, "label": "another"})
            self.assertEqual((dist / "serve" / "server.py").read_text(encoding="utf-8"), "copied")
            self.assertFalse((dist / "serve" / "web").exists())

    def test_stage_rechecks_legacy_or_changed_pins_only_and_never_marks_failure_ready(self):
        with tempfile.TemporaryDirectory() as raw:
            dist = Path(raw)
            py = generate.venv_python(dist)
            py.parent.mkdir(parents=True)
            py.touch()
            marker = dist / ".venv" / ".requirements-ok"
            marker.write_text("ok\n", encoding="utf-8")
            req = dist / "requirements.txt"
            req.write_text("example==1\n", encoding="utf-8")
            with mock.patch.object(generate, "find_uv", return_value="uv") as lookup, \
                    mock.patch.object(subprocess, "run") as run:
                run.return_value.returncode = 0
                self.assertEqual(generate.ensure_uv_venv(dist, req), py)
                self.assertEqual(run.call_args.args[0][:3], ["uv", "pip", "install"])
                self.assertEqual(run.call_args.kwargs["env"]["UV_CACHE_DIR"], str(dist / "cache/uv"))
                req.write_text("# comment only\nexample==1\n", encoding="utf-8")
                generate.ensure_uv_venv(dist, req)
                lookup.assert_called_once()
                run.assert_called_once()
                req.write_text("example==2\n", encoding="utf-8")
                run.return_value.returncode = 1
                with self.assertRaisesRegex(RuntimeError, "uv pip install"):
                    generate.ensure_uv_venv(dist, req)
                self.assertFalse(marker.exists())
                run.return_value.returncode = 0
                generate.ensure_uv_venv(dist, req)
                self.assertTrue(generate.venv_ready(dist, generate.requirements_stamp(req)))

    def test_copied_portable_folder_can_refresh_the_page_files(self):
        with tempfile.TemporaryDirectory() as raw:
            dist = Path(raw) / "out"
            portable = dist / "portable"
            web = dist / "web"
            portable.mkdir(parents=True)
            web.mkdir()
            (web / "index.html").write_text("page", encoding="utf-8")
            for name in (
                "portable_host.py",
                "portable_store.py",
                "portable_tools.py",
                "generate.py",
                "catalog.py",
                "check.py",
                "settings.py",
            ):
                (portable / name).write_text(name, encoding="utf-8")
            with mock.patch.object(generate, "HERE", portable):
                generate.copy_portable_chat(dist)
            self.assertEqual((web / "index.html").read_text(encoding="utf-8"), "page")
            self.assertEqual((portable / "generate.py").read_text(encoding="utf-8"), "generate.py")


if __name__ == "__main__":
    unittest.main()
