# Portable branch changes versus `main`

This list is for the `portable` branch. Default behaviour stays the same while
`STRATA_PORTABLE_ROOT` is unset.

The spec is [PORTABLE.md](PORTABLE.md). The cover is [README.md](../README.md).
The rebase skill is [`.cursor/skills/portable-build/SKILL.md`](../.cursor/skills/portable-build/SKILL.md).
Checked on 2026-12-31. This tree is rebased onto official `main` 0.2.47 / engine 0.1.99
(`03bfd7fa6`). Engine sources match that official commit.

The portable start path is a copyable output folder outside the repo. It does not call `setup.py`.

## Files

| Path | Change | Why | Default behaviour |
| --- | --- | --- | --- |
| `README.md` | Replaced with the portable cover | Opening the branch should show portable instructions first | Cover only. Code defaults unchanged. |
| `README.official.md` | Official `README.md` renamed here, text unchanged | Keep the `main` cover for comparison and rebase | None |
| `docs/PORTABLE.md` | Rewritten for CONFIG, generated BUILD bats, and an output directory outside the repo | Spec for the current start flow | None |
| `docs/PORTABLE_CHANGES.md` | This list | File-level record | None |
| `terminal/strata_control/paths.py` | `STRATA_PORTABLE_ROOT` helper; `state_base()` uses `<root>/state` when the root is set | One place for the portable root; runtime, tuning, and time-skip follow `state_base()` | Unchanged when the root is unset |
| `terminal/setup.py` | `settings_path()`, `data_folder()`, `data_folder_in_place()` honour the root | Left in place so a manual `setup.py` run still stays off AppData | Unchanged when the root is unset. Portable scripts do not call `setup.py`. |
| `terminal/strata_control/discovery.py` | `own_settings_file()` and `data_dir()` honour the root | Same path rule if a Terminal command is run with the portable env | Unchanged when the root is unset. `STRATA_SETTINGS_FILE` still wins. |
| `terminal/strata_control/private_files.py` | Treat `STRATA_PORTABLE_ROOT` as a user-owned root | Portable files must be repairable like other Strata folders | Unchanged when the root is unset |
| `terminal/strata_control/engine_component.py` | `components_dir()` honours the root | Engines otherwise go to `%LOCALAPPDATA%\Strata\components` | Unchanged when the root is unset. `STRATA_COMPONENTS_DIR` still wins. |
| `terminal/strata_control/profiles.py` | `profile_dir()` follows `<root>/config` | Profiles otherwise follow `%APPDATA%\Strata` | Unchanged when the root is unset. `STRATA_PROFILE_DIR` still wins. |
| `terminal/strata_cli/connections.py` | `connection_dir()` follows `<root>/config/connections` | Connections otherwise use `%APPDATA%\Strata\connections` | Unchanged when the root is unset. `STRATA_CONNECTION_DIR` still wins. |
| `terminal/serve/server.py` | rocBLAS generic cache uses `<root>/cache` when the root is set | HTTP start uses serve; that cache otherwise uses the user cache folder | Unchanged when the root is unset |
| `terminal/strata_cli/handover.py` | `components_dir()` copy honours the root | Same folder as `engine_component.components_dir()` | Unchanged when the root is unset |
| `terminal/tools/strata_mcp.py` | `settings_path()` and `data_dir()` honour the root | MCP tools otherwise read AppData and sibling `Strata-data` | Unchanged when the root is unset |
| `profile-configuration/` | Added | Tkinter catalog, compile/start generator, core-setting check, on-screen help, optional vision compile, output directory outside the repo, a uv venv in that folder, per-model folders under `<output>\models\<label>`, text-only start bats when mmproj is set, split-GGUF start that writes the PLE shard, Start-page engine choice from the output directory and the model header, per-core start flags and launcher names, portable Models/Chat/Skills/API/Settings page with shared workspace history, per-model Setting and load options, Setting MTP for Qwen4 and NemoChonk, Setting context sizes such as 256K and 1M, empty Setting fields that keep the model default, a Chat panel on the model name that closes when you click outside it, markdown tables and KaTeX, average decode tok/s on Models, a Chat context ring with live tok/s, a Skills page with on/off rows shared by every model, skill folders with SKILL.md, Chat chips for the skills that are on, Chat attach that can add an existing skill for the current conversation, Environment/Tools/About Settings, Chat tool writes limited to listed folders with program files blocked, streamed Chat replies, a live reply kept in memory and written to disk about once a second, dropped-file attach, a 10-path upload history as a side list, two-click delete with a red confirm icon, Chat thinking Default plus template levels, Setting Load chat template path, Chat turns that send the system prompt then that turn's files then that turn's text, `/inference/v1` with a models catalog, llama.cpp-style tokenize/metrics/slots, an optional API key, API calls that keep the request fields, `/props` with `model`, UTF-8 API requests and replies, a startup check of staged backends shown on About, Models-page add and delete for a staged backend, generator copies in `<output>\portable`, and an engine `--serve` start that does not copy or open the official chat page | None |
| `profile-configuration/web/` | Added | Portable page sources, including vendored KaTeX. Start copies this folder to `<output>\web`. Official `terminal/serve/web` stays on `main` and is not edited, so the two pages do not share files. | None |
| `CONFIG.bat` | Added | Opens the profile app. Each run replaces `profile-configuration\config.log`. | None |
| `CLEAN.bat` | Added | Deletes leftover repo build products. Does not reset git, delete models, or delete the saved output directory. | None |
| `BUILD-<core>.bat` | Generated, gitignored | Compiles one core into the output directory and stages `<output>\engines\<core>` | None |
| `PORTABLE-*.bat` | Removed | Replaced by CONFIG, CLEAN, and generated BUILD/start bats | None |
| `terminal/tools/portable_make_run.py` | Removed | Start generation lives in `profile-configuration/generate.py` | None |
| `START-HERE.bat` | Removed on this branch | Official source installer would confuse the portable start path | Official installer stays on `main` |
| `UPDATE.bat` | Removed on this branch | Official update stub is not the portable start path | Official updater stays on `main` |
| `terminal/tests/terminal/test_portable_paths.py` | Path overrides kept; bat checks now cover CONFIG, CLEAN, and generated bats | Defaults stay put when the root is unset; bats do not call `setup.py` | Tests only |
| `terminal/tests/terminal/test_portable_make_run.py` | Replaced with catalog, generator, and core-check tests | Old MAKE-RUN helper is gone | Tests only |
| `terminal/tests/terminal/test_state_paths.py` | Portable `state_base` case; default tests ignore a leaked root | Keep the original default assertions | Tests only |
| Official README tests | Read `README.official.md` instead of the portable cover | Cover no longer has the official install text | Tests only |
| `.cursor/skills/portable-build/` | Added | Module-level对照 for portable edits and rebases | None. Official `main` still ignores `.cursor/` except this skill folder on `portable`. |
| `.gitignore` | Ignore generated BUILD bats, output leftovers, and local Cursor files, and keep the portable skill trackable | Compile scripts and profile settings stay local | Official ignore rules stay |

`docs/lang/README.*.md` are not changed. They remain the official translations and are linked
from `README.official.md`.

## Rebase

Follow [`.cursor/skills/portable-build/SKILL.md`](../.cursor/skills/portable-build/SKILL.md).
If `main` updates the official cover, put that new text in `README.official.md` and keep the
portable `README.md`. Re-apply the path patches listed in [PORTABLE.md](PORTABLE.md#rebase-onto-main).
The current official baseline is 0.2.47 / engine 0.1.99 (`03bfd7fa6`).
Keep the portable page, allow a new official engine after a constraint check, and keep writes
inside gitignored repo files or the outside output directory. Hy4.1 GGUF uses `hy4-flash`.
Hy4-Flash 1.0 `.strata` stays on `hy4`.
