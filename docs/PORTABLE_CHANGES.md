# Portable branch changes versus `main`

This list is for the `portable` branch. Default behaviour stays the same while
`STRATA_PORTABLE_ROOT` is unset.

The spec is [PORTABLE.md](PORTABLE.md). The cover is [README.md](../README.md).
See [official alignment](../README.md#official-alignment) for the pinned version and commit.
Use the [sync skill](../.cursor/skills/portable-build/SKILL.md) and
[module checks](../.cursor/skills/portable-build/modules.md) for updates.

The portable start path is a copyable output folder outside the repo. It does not call `setup.py`.

## Files

| Path | Change | Why | Default behaviour |
| --- | --- | --- | --- |
| `README.md` | Replaced with the portable cover | Opening the branch should show portable instructions first | Cover only. Code defaults unchanged. |
| `README.official.md` | Exact copy of the pinned official `README.md` | Compare the two covers without mixing them | None |
| `docs/PORTABLE.md` | Rewritten for CONFIG, generated BUILD bats, and an output directory outside the repo | Spec for the current start flow | None |
| `docs/PORTABLE_CHANGES.md` | This list | File-level record | None |
| `terminal/strata_control/paths.py` | `STRATA_PORTABLE_ROOT` helper; `state_base()` uses `<root>/state` when the root is set | One place for the portable root; runtime, tuning, and time-skip follow `state_base()` | Unchanged when the root is unset |
| `terminal/setup.py` | `settings_path()`, `data_folder()`, `data_folder_in_place()` honour the root | Left in place so a manual `setup.py` run still stays off AppData | Unchanged when the root is unset. Portable scripts do not call `setup.py`. |
| `terminal/strata_control/discovery.py` | `own_settings_file()` and `data_dir()` honour the root | Same path rule if a Terminal command is run with the portable env | Unchanged when the root is unset. `STRATA_SETTINGS_FILE` still wins. |
| `terminal/strata_control/private_files.py` | Treat `STRATA_PORTABLE_ROOT` as a user-owned root | Portable files must be repairable like other Strata folders | Unchanged when the root is unset |
| `terminal/strata_control/engine_component.py` | `components_dir()` honours the root | Engines otherwise go to `%LOCALAPPDATA%\Strata\components` | Unchanged when the root is unset. `STRATA_COMPONENTS_DIR` still wins. |
| `terminal/strata_control/profiles.py` | `profile_dir()` follows `<root>/config` | Profiles otherwise follow `%APPDATA%\Strata` | Unchanged when the root is unset. `STRATA_PROFILE_DIR` still wins. |
| `terminal/strata_cli/connections.py` | `connection_dir()` follows `<root>/config/connections` | Connections otherwise use `%APPDATA%\Strata\connections` | Unchanged when the root is unset. `STRATA_CONNECTION_DIR` still wins. |
| `terminal/serve/server.py` | rocBLAS cache under `<root>/cache`; vision scratch and combined images under `<root>/tmp` | Avoid user cache and system drive fallback on paths with spaces | Unchanged when the root is unset |
| `terminal/strata_cli/handover.py` | `components_dir()` copy honours the root | Same folder as `engine_component.components_dir()` | Unchanged when the root is unset |
| `terminal/tools/strata_mcp.py` | `settings_path()` and `data_dir()` honour the root | MCP tools otherwise read AppData and sibling `Strata-data` | Unchanged when the root is unset |
| `profile-configuration/{app,catalog,check,settings}.py` | CONFIG window, model detection, flags and output settings | Select a local core and model without an installer | Portable only |
| `profile-configuration/generate.py` | Build and stage engines, prepare dependencies and per-model launchers | Shared offline `ENV.bat`, external output, local GGUF preparation, no installer or model download | Portable only |
| `profile-configuration/portable_host.py` | WebUI, Models, Chat and `/inference/v1` | Start the offline Python service on loopback without proxies or redirects; Add model only reuses a prepared runtime | Portable only |
| `profile-configuration/{portable_store,portable_tools}.py` | Local history, preferences, skills and workspace tools | Keep existing MCP settings inactive and off the page | Portable only |
| `profile-configuration/web/` | Added | Portable page sources, including vendored KaTeX. Start copies this folder to `<output>\web`. Official `terminal/serve/web` stays on `main` and is not edited, so the two pages do not share files. | None |
| `CONFIG.bat` | Added | Opens the profile app. Each run replaces `profile-configuration\config.log`. | None |
| `REBUILD.bat`, `profile-configuration/rebuild.py` | Reuse CONFIG Python discovery and build commands; stage, verify and roll back program files | Update the installed cores and WebUI without regenerating model profiles | Explicit checkout action only |
| `CLEAN.bat` | Added | Deletes leftover repo build products. Does not reset git, delete models, or delete the saved output directory. | None |
| `BUILD-<core>.bat` | Generated, gitignored | Compiles one core into the output directory and stages `<output>\engines\<core>` | None |
| `PORTABLE-*.bat` | Removed | Replaced by CONFIG, CLEAN, and generated BUILD/start bats | None |
| `terminal/tools/portable_make_run.py` | Removed | Start generation lives in `profile-configuration/generate.py` | None |
| `START-HERE.bat` | Removed on this branch | Official source installer would confuse the portable start path | Official installer stays on `main` |
| `UPDATE.bat` | Removed on this branch | Official update stub is not the portable start path | Official updater stays on `main` |
| `terminal/tests/terminal/test_portable_paths.py` | Path overrides kept; bat checks now cover CONFIG, CLEAN, and generated bats | Defaults stay put when the root is unset; bats do not call `setup.py` | Tests only |
| `terminal/tests/terminal/test_portable_make_run.py` | Replaced with catalog, generator, and core-check tests | Old MAKE-RUN helper is gone | Tests only |
| `terminal/tests/terminal/test_portable_rebuild.py` | Temporary output checks for discovery, cache, dependencies, failures and rollback | Protect existing workspaces | Tests only |
| `terminal/tests/terminal/test_portable_chat.py` | WebUI, storage, API, local tools, MCP and loopback tests | Exercise the copied host without a GPU | Tests only |
| `terminal/tests/terminal/test_state_paths.py` | Portable `state_base` case; default tests ignore a leaked root | Keep the original default assertions | Tests only |
| Official README tests | Read `README.official.md` for official text; compare portable alignment with app, CLI, engine and translated docs | Detect stale versions and changed model credits | Tests only |
| `.cursor/skills/portable-build/` | Added | Merge published work and rebase only unpublished linear work | Portable only |
| `.gitignore` | Ignore generated BUILD bats, output leftovers, and local Cursor files, and keep the portable skill trackable | Compile scripts and profile settings stay local | Official ignore rules stay |

`docs/lang/README.*.md` are not changed. They remain the official translations and are linked
from `README.official.md`.

## Sync verification

The pinned source was checked on Windows with Python 3.13. Portable path, generation,
WebUI/API, version and cover tests ran alongside selected tokenizer, split GGUF, vision
and model service tests. Platform-only tests, absent installer scripts and unavailable
tokenizer fixtures account for skips.

A separate [workspace rebuild](PORTABLE.md#upgrade-an-existing-output) on Windows with
CUDA 13.5 and Ninja compiled `glimmer`, `q4-lite` and `vision` for `sm_75`. The candidate
and deployed programs passed version or identity checks, service startup help and
isolated loopback WebUI checks. This did not test real-model inference, the desktop app
or the full cross-platform suite.
