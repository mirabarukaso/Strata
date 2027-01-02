"""Portable path overrides: STRATA_PORTABLE_ROOT moves Strata-owned folders; unset keeps the main defaults."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from strata_cli import connections
from strata_cli.handover import components_dir as handover_components_dir
from strata_cli.launch import store as launch_store
from strata_control import discovery, engine_component, paths, presets, profiles, runtime

REPO = Path(__file__).resolve().parents[3]
BATS = (
    "CONFIG.bat",
    "REBUILD.bat",
    "CLEAN.bat",
)
FORBIDDEN = ("install.ps1", "winget install", "python.org/ftp")
GONE = (
    "PORTABLE-CHECK.bat",
    "PORTABLE-MAKE-RUN.bat",
    "PORTABLE-START.bat",
    "PORTABLE-BUILD.bat",
    "PORTABLE-START-OFFLINE.bat",
    "PORTABLE-ENV.bat",
    "START-HERE.bat",
    "UPDATE.bat",
)


def _clear_portable(env=None):
    target = os.environ if env is None else env
    for key in (
        "STRATA_PORTABLE_ROOT",
        "STRATA_SETTINGS_FILE",
        "STRATA_DATA_DIR",
        "STRATA_COMPONENTS_DIR",
        "STRATA_RUNTIME_DIR",
        "STRATA_PROFILE_DIR",
        "STRATA_PRESET_DIR",
        "STRATA_LAUNCH_PRESET_DIR",
        "STRATA_CONNECTION_DIR",
        "STRATA_TUNE_DIR",
        "STRATA_TIMESKIP_DIR",
    ):
        target.pop(key, None)


class PortablePaths(unittest.TestCase):
    def test_unset_root_keeps_windows_and_posix_defaults(self):
        env = {"LOCALAPPDATA": r"C:\Users\me\AppData\Local", "APPDATA": r"C:\Users\me\AppData\Roaming",
               "XDG_STATE_HOME": "/x/state", "XDG_CONFIG_HOME": "/x/config", "XDG_DATA_HOME": "/x/data"}
        self.assertIsNone(paths.portable_root(env))
        self.assertEqual(paths.state_base(env, windows=True, home=Path(r"C:\Users\other")),
                         Path(r"C:\Users\me\AppData\Local") / "Strata")
        self.assertEqual(paths.state_base(env, windows=False, home=Path("/home/me")), Path("/x/state") / "strata")
        self.assertEqual(discovery.own_settings_file(env, windows=True, home=Path(r"C:\Users\me")),
                         Path(r"C:\Users\me\AppData\Roaming") / "Strata" / "settings.json")
        self.assertEqual(engine_component.components_dir(env, windows=True, home=Path(r"C:\Users\me")),
                         Path(r"C:\Users\me\AppData\Local") / "Strata" / "components")

    def test_unset_root_keeps_setup_defaults(self):
        import setup
        with mock.patch.dict(os.environ, {}, clear=False):
            _clear_portable()
            settings = setup.settings_path()
            data = setup.default_data_folder()
            self.assertEqual(settings, discovery.own_settings_file())
        self.assertEqual(settings.name, "settings.json")
        self.assertEqual(data.name, "Strata-data")
        self.assertNotEqual(data.parent.name, "portable-root")

    def test_root_puts_settings_components_runtime_and_data_under_the_root(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "portable-root"
            env = {"STRATA_PORTABLE_ROOT": str(root), "LOCALAPPDATA": str(Path(d) / "local"),
                   "APPDATA": str(Path(d) / "roaming"), "XDG_STATE_HOME": str(Path(d) / "state"),
                   "XDG_CONFIG_HOME": str(Path(d) / "config"), "XDG_DATA_HOME": str(Path(d) / "share")}
            with mock.patch.dict(os.environ, env, clear=False):
                _clear_portable()
                os.environ["STRATA_PORTABLE_ROOT"] = str(root)
                self.assertEqual(paths.state_base(), root / "state")
                self.assertEqual(discovery.own_settings_file(), root / "config" / "settings.json")
                self.assertEqual(engine_component.components_dir(), root / "components")
                self.assertEqual(handover_components_dir(), root / "components")
                self.assertEqual(profiles.profile_dir(), root / "config" / "profiles")
                self.assertEqual(presets.preset_dir(), root / "config" / "presets")
                self.assertEqual(launch_store.preset_dir(), root / "config" / "launch-presets")
                self.assertEqual(connections.connection_dir(), root / "config" / "connections")
                folder, source = discovery.data_dir(Path(d) / "should-not-use")
                self.assertEqual((folder, source), (root / "data", "portable"))
                self.assertEqual(runtime.runtime_dir(), root / "state" / "runtime")
                import setup
                self.assertEqual(setup.settings_path(), root / "config" / "settings.json")
                self.assertEqual(setup.default_data_folder(), root / "data")
                from strata_control.paths import portable_path
                self.assertEqual(portable_path("cache", "rocblas-generic"), root / "cache" / "rocblas-generic")

    def test_vision_work_and_geni_path_stay_under_a_root_with_spaces(self):
        from serve.server import Vision, combined_embeddings_path

        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve() / "portable output"
            with mock.patch.dict(os.environ, {"STRATA_PORTABLE_ROOT": str(root)}):
                folder = Vision.work_dir()
                self.assertEqual(folder.parent, root / "tmp")
                with mock.patch.object(Path, "cwd", return_value=root):
                    combined = combined_embeddings_path(folder, 1)
                self.assertFalse(combined.is_absolute())
                self.assertNotIn(" ", str(combined))
                self.assertEqual((root / combined).parent, folder)

    def test_backend_probe_cache_follows_portable_components_and_explicit_override(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "out"
            local = Path(d) / "appdata"
            env = {"STRATA_PORTABLE_ROOT": str(root), "LOCALAPPDATA": str(local)}
            chosen = Path(d) / "chosen"
            for folder, overrides in ((root / "components", {}), (chosen, {"STRATA_COMPONENTS_DIR": str(chosen)})):
                engine_component._backend_disk_write(("card",), ("cuda", "probe"), {**env, **overrides})
                self.assertTrue((folder / ".backend-cache.json").is_file())
                self.assertFalse(local.exists())

    def test_explicit_strata_variables_still_win(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "portable-root"
            env = {
                "STRATA_PORTABLE_ROOT": str(root),
                "STRATA_SETTINGS_FILE": str(Path(d) / "mine.json"),
                "STRATA_COMPONENTS_DIR": str(Path(d) / "comps"),
                "STRATA_PROFILE_DIR": str(Path(d) / "profiles"),
                "STRATA_CONNECTION_DIR": str(Path(d) / "connections"),
                "STRATA_RUNTIME_DIR": str(Path(d) / "runtime"),
                "STRATA_DATA_DIR": str(Path(d) / "models"),
            }
            with mock.patch.dict(os.environ, env, clear=False):
                self.assertEqual(discovery.own_settings_file(), Path(d) / "mine.json")
                self.assertEqual(engine_component.components_dir(), Path(d) / "comps")
                self.assertEqual(profiles.profile_dir(), Path(d) / "profiles")
                self.assertEqual(connections.connection_dir(), Path(d) / "connections")
                self.assertEqual(runtime.runtime_dir(), Path(d) / "runtime")
                import setup
                self.assertEqual(setup.settings_path(), Path(d) / "mine.json")
                self.assertEqual(setup.default_data_folder(), Path(d) / "models")
                folder, source = discovery.data_dir(Path(d) / "should-not-use")
                self.assertEqual(folder, Path(d) / "models")
                self.assertEqual(source, "portable")

    def test_portable_bats_exist_and_do_not_call_the_official_installer(self):
        for name in BATS:
            path = REPO / name
            self.assertTrue(path.is_file(), name)
            text = path.read_text(encoding="utf-8", errors="replace")
            for word in FORBIDDEN:
                self.assertNotIn(word, text, f"{name} contains {word}")
            self.assertNotRegex(text, r'(?i)\bcall\b[^\n]*START-HERE\.bat')
            self.assertNotRegex(text, r'(?i)python\.exe[^\n]*setup\.py')
            self.assertNotIn("setup.py", text)
        for name in GONE:
            self.assertFalse((REPO / name).exists(), name)
        config = (REPO / "CONFIG.bat").read_text(encoding="utf-8", errors="replace")
        self.assertIn("profile-configuration\\app.py", config.replace("/", "\\"))
        self.assertIn("PYTHONUTF8", config)
        clean = (REPO / "CLEAN.bat").read_text(encoding="utf-8", errors="replace")
        self.assertIn("build-*", clean)
        self.assertIn("dist", clean)
        self.assertIn("BUILD-*.bat", clean)
        self.assertNotIn("git reset", clean)
        self.assertIn("Model files stay", clean)


if __name__ == "__main__":
    unittest.main()
