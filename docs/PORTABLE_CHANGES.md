# Portable branch changes versus `main`

This list is for the `portable` branch. Default behaviour stays the same while
`STRATA_PORTABLE_ROOT` is unset.

The spec is [PORTABLE.md](PORTABLE.md). The cover is [README.md](../README.md).

The portable start path is a copyable `dist` folder. It does not call `setup.py`.

## Files

| Path | Change | Why | Default behaviour |
| --- | --- | --- | --- |
| `README.md` | Replaced with the portable cover | Opening the branch should show portable instructions first | Cover only. Code defaults unchanged. |
| `README.official.md` | Official `README.md` renamed here, text unchanged | Keep the `main` cover for comparison and rebase | None |
| `docs/PORTABLE.md` | Rewritten for the copyable `dist` folder | Spec for the current start flow | None |
| `docs/PORTABLE_CHANGES.md` | This list | File-level record | None |
| `terminal/strata_control/paths.py` | `STRATA_PORTABLE_ROOT` helper; `state_base()` uses `<root>/state` when the root is set | One place for the portable root; runtime, tuning, and time-skip follow `state_base()` | Unchanged when the root is unset |
| `terminal/setup.py` | `settings_path()`, `data_folder()`, `data_folder_in_place()` honour the root | Left in place so a manual `setup.py` run still stays off AppData | Unchanged when the root is unset. Portable bats do not call `setup.py`. |
| `terminal/strata_control/discovery.py` | `own_settings_file()` and `data_dir()` honour the root | Same path rule if a Terminal command is run with the portable env | Unchanged when the root is unset. `STRATA_SETTINGS_FILE` still wins. |
| `terminal/strata_control/private_files.py` | Treat `STRATA_PORTABLE_ROOT` as a user-owned root | Portable files must be repairable like other Strata folders | Unchanged when the root is unset |
| `terminal/strata_control/engine_component.py` | `components_dir()` honours the root | Engines otherwise go to `%LOCALAPPDATA%\Strata\components` | Unchanged when the root is unset. `STRATA_COMPONENTS_DIR` still wins. |
| `terminal/strata_control/profiles.py` | `profile_dir()` follows `<root>/config` | Profiles otherwise follow `%APPDATA%\Strata` | Unchanged when the root is unset. `STRATA_PROFILE_DIR` still wins. |
| `terminal/strata_cli/connections.py` | `connection_dir()` follows `<root>/config/connections` | Connections otherwise use `%APPDATA%\Strata\connections` | Unchanged when the root is unset. `STRATA_CONNECTION_DIR` still wins. |
| `terminal/serve/server.py` | rocBLAS generic cache uses `<root>/cache` when the root is set | HTTP start uses serve; that cache otherwise uses the user cache folder | Unchanged when the root is unset |
| `terminal/strata_cli/handover.py` | `components_dir()` copy honours the root | Same folder as `engine_component.components_dir()` | Unchanged when the root is unset |
| `terminal/tools/strata_mcp.py` | `settings_path()` and `data_dir()` honour the root | MCP tools otherwise read AppData and sibling `Strata-data` | Unchanged when the root is unset |
| `terminal/tools/portable_make_run.py` | Added, then changed to assemble `dist` | Copies runtime files, extracts the tokenizer, writes dist-local start scripts, and records mmproj and chat template paths | None |
| `PORTABLE-ENV.bat` | Added | Shared portable environment for the launchers | None. Not used unless a portable bat is run. |
| `PORTABLE-CHECK.bat` | Added | Read-only check of Python, disk, optional tools, CUDA 13.5, and `strata.exe` | None |
| `PORTABLE-MAKE-RUN.bat` | Added | Creates a local venv if needed and writes the copyable `dist` folder. Does not download a model. | None. Does not call `setup.py`. |
| `PORTABLE-SETUP.bat` | Removed | Portable start no longer runs `setup.py` | None |
| `PORTABLE-START.bat` | Rewritten | Starts `dist\START.bat`. `--engine` starts `dist\START-ENGINE.bat`. | None. Errors if MAKE-RUN has not been run. |
| `PORTABLE-START-OFFLINE.bat` | Kept | HTTP start with acquire/update/feed switches off | None. Daily start stays online-capable. |
| `PORTABLE-BUILD.bat` | Added | CUDA 13.5 + VS 2022 + `sm_75` build of `strata.exe` and `strata-vision.exe`, then stages the runtime files into `build-portable-sm75\out` | None |
| `terminal/tests/terminal/test_portable_paths.py` | Added, then pointed at MAKE-RUN instead of SETUP | Defaults stay put when the root is unset; bats do not call the official installer | Tests only |
| `terminal/tests/terminal/test_state_paths.py` | Portable `state_base` case; default tests ignore a leaked root | Keep the original default assertions | Tests only |
| Official README tests | Read `README.official.md` instead of the portable cover | Cover no longer has the official install text | Tests only |

`docs/lang/README.*.md` are not changed. They remain the official translations and are linked
from `README.official.md`.

## Rebase

If `main` updates the official cover, put that new text in `README.official.md` and keep the
portable `README.md`. Re-apply the path patches listed in [PORTABLE.md](PORTABLE.md#rebase-onto-main).
