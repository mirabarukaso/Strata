# Portable branch changes versus `main`

This list is for the `portable` branch. Default behaviour stays the same while
`STRATA_PORTABLE_ROOT` is unset.

The spec is [PORTABLE.md](PORTABLE.md). The cover is [README.md](../README.md).

## Files

| Path | Change | Why | Default behaviour |
| --- | --- | --- | --- |
| `README.md` | Replaced with the portable cover | Opening the branch should show portable instructions first | Cover only. Code defaults unchanged. |
| `README.official.md` | Official `README.md` renamed here, text unchanged | Keep the `main` cover for comparison and rebase | None |
| `docs/PORTABLE.md` | Added | Spec, layout, env map, network, rebase notes | None |
| `docs/PORTABLE_CHANGES.md` | Added | This list | None |
| `terminal/strata_control/paths.py` | `STRATA_PORTABLE_ROOT` helper; `state_base()` uses `<root>/state` when the root is set | One place for the portable root; runtime, tuning, and time-skip follow `state_base()` | Unchanged when the root is unset |
| `terminal/setup.py` | `settings_path()`, `data_folder()`, `data_folder_in_place()` honour the root | Source setup otherwise writes AppData and `Strata-data` | Unchanged when the root is unset. `STRATA_SETTINGS_FILE` still wins. |
| `terminal/strata_control/discovery.py` | `own_settings_file()` and `data_dir()` honour the root; portable mode does not sync the desktop app's data folder | Launch and model list must read the same settings and data folder as setup | Unchanged when the root is unset. `STRATA_SETTINGS_FILE` still wins. |
| `terminal/strata_control/private_files.py` | Treat `STRATA_PORTABLE_ROOT` as a user-owned root | Portable files must be repairable like other Strata folders | Unchanged when the root is unset |
| `terminal/strata_control/engine_component.py` | `components_dir()` honours the root | Engines otherwise go to `%LOCALAPPDATA%\Strata\components` | Unchanged when the root is unset. `STRATA_COMPONENTS_DIR` still wins. |
| `terminal/strata_control/profiles.py` | `profile_dir()` follows `<root>/config` | Profiles otherwise follow `%APPDATA%\Strata`. Presets and launch presets already sit beside profiles. | Unchanged when the root is unset. `STRATA_PROFILE_DIR` still wins. |
| `terminal/strata_cli/connections.py` | `connection_dir()` follows `<root>/config/connections` | Connections otherwise use `%APPDATA%\Strata\connections` | Unchanged when the root is unset. `STRATA_CONNECTION_DIR` still wins. |
| `terminal/serve/server.py` | rocBLAS generic cache uses `<root>/cache` when the root is set | That cache otherwise uses the user cache folder | Unchanged when the root is unset |
| `terminal/strata_cli/handover.py` | `components_dir()` copy honours the root | Same folder as `engine_component.components_dir()` | Unchanged when the root is unset |
| `terminal/tools/strata_mcp.py` | `settings_path()` and `data_dir()` honour the root | MCP tools otherwise read AppData and sibling `Strata-data` | Unchanged when the root is unset |
| `PORTABLE-ENV.bat` | Added | Shared portable environment for the launchers | None. Not used unless a portable bat is run. |
| `PORTABLE-CHECK.bat` | Added | Read-only check of Python, disk, optional tools, CUDA 13.5 | None |
| `PORTABLE-SETUP.bat` | Added | Creates `terminal\.venv` and runs `setup.py --data-dir` under the root | None. Does not call `START-HERE.bat` or `install.ps1`. |
| `PORTABLE-START.bat` | Added | Starts an already prepared model | None. Errors if venv or model is missing. |
| `PORTABLE-START-OFFLINE.bat` | Added | Start with acquire/update/feed switches off | None. Daily start stays online-capable. |
| `PORTABLE-BUILD.bat` | Added | Optional CUDA 13.5 + VS 2022 + `sm_75` build | None |
| `terminal/tests/terminal/test_portable_paths.py` | Added | Defaults stay put when the root is unset; with the root set, paths land under it | Tests only |
| `terminal/tests/terminal/test_state_paths.py` | Portable `state_base` case; default tests ignore a leaked root | Keep the original default assertions | Tests only |
| Official README tests | Read `README.official.md` instead of the portable cover | Cover no longer has the official install text | Tests only |

`docs/lang/README.*.md` are not changed. They remain the official translations and are linked
from `README.official.md`.

## Not in this change set yet

- Running `PORTABLE-CHECK.bat` and the targeted path tests on the planning PC

## Rebase

If `main` updates the official cover, put that new text in `README.official.md` and keep the
portable `README.md`. Re-apply the path patches listed in [PORTABLE.md](PORTABLE.md#rebase-onto-main).
