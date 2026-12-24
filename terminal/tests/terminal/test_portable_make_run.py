"""MAKE assembles a copyable dist whose start scripts stay inside that folder."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import sys

TOOLS = Path(__file__).resolve().parents[2] / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import portable_make_run as make  # noqa: E402


class PortableMakeRun(unittest.TestCase):
    def test_find_mmproj_and_chat_template_beside_the_model(self):
        with tempfile.TemporaryDirectory() as raw:
            folder = Path(raw)
            model = folder / "model.gguf"
            mmproj = folder / "mmproj-model.gguf"
            template = folder / "chat_template.jinja"
            model.write_bytes(b"gguf")
            mmproj.write_bytes(b"mmproj")
            template.write_text("{{ messages }}", encoding="utf-8")
            self.assertEqual(make.find_mmproj(model, None), mmproj.resolve())
            self.assertEqual(make.find_chat_template(model, None), template.resolve())

    def test_make_writes_a_confined_dist(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            model = root / "models" / "demo.gguf"
            mmproj = root / "models" / "mmproj-demo.gguf"
            template = root / "models" / "mine.jinja"
            stage = root / "stage"
            dist = root / "dist"
            model.parent.mkdir()
            stage.mkdir()
            model.write_bytes(b"gguf")
            mmproj.write_bytes(b"mmproj")
            template.write_text("mine", encoding="utf-8")
            (stage / "strata.exe").write_bytes(b"exe")
            (stage / "strata-vision.exe").write_bytes(b"vision")

            def fake_extract(model_path, dist_path):
                tok = Path(dist_path) / "tokenizer"
                tok.mkdir(parents=True, exist_ok=True)
                (tok / "vocab.json").write_text("{}", encoding="utf-8")
                (tok / "chat_template.jinja").write_text("from-gguf", encoding="utf-8")
                return tok

            def fake_site(dist_path):
                site = Path(dist_path) / "site-packages"
                site.mkdir(parents=True, exist_ok=True)

            with mock.patch.object(make, "engine_stage", return_value=stage), \
                    mock.patch.object(make, "extract_tokenizer", side_effect=fake_extract), \
                    mock.patch.object(make, "install_site_packages", side_effect=fake_site):
                rc = make.main([
                    str(model),
                    "--mmproj", str(mmproj),
                    "--chat-template", str(template),
                    "--dist", str(dist),
                    "--port", "8090",
                ])
            self.assertEqual(rc, 0)
            cfg = json.loads((dist / "config" / "run.json").read_text(encoding="utf-8"))
            self.assertEqual(cfg["exe"], "engine/strata.exe")
            self.assertEqual(cfg["cwd"], ".")
            self.assertEqual(cfg["tokenizer"], "tokenizer")
            self.assertEqual(cfg["vision"]["mmproj"], str(mmproj.resolve()))
            self.assertEqual(cfg["vision"]["exe"], "engine/strata-vision.exe")
            self.assertNotIn("--serve", cfg["args"])
            self.assertEqual((dist / "tokenizer" / "chat_template.jinja").read_text(encoding="utf-8"), "mine")
            start = (dist / "START.bat").read_text(encoding="utf-8")
            env = (dist / "ENV.bat").read_text(encoding="utf-8")
            engine = (dist / "START-ENGINE.bat").read_text(encoding="utf-8")
            self.assertIn("STRATA_PORTABLE_ROOT=%STRATA_DIST%", env)
            self.assertIn("%STRATA_DIST%\\engine\\strata.exe", engine)
            self.assertIn(str(model.resolve()), engine)
            self.assertNotIn("PORTABLE-ENV.bat", start)
            self.assertNotIn("terminal\\.venv", start)
            self.assertTrue((dist / "engine" / "strata.exe").is_file())
            self.assertTrue((dist / "serve" / "server.py").is_file())
            self.assertTrue((dist / "START-OFFLINE.bat").is_file())


if __name__ == "__main__":
    unittest.main()
