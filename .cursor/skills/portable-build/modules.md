# Portable patch inventory

Use the same checks for merge and rebase. Allowed files refer to portable edits, not the upstream changes being imported. Replay a path hook when precedence is clear. Stop for a decision if the new path semantics cannot satisfy both modes.

## Upstream models and interfaces

Keep `engine/`, `app/` and `terminal/serve/web/` at the pinned target. The last two are source references only. Do not copy desktop updates, downloads or UI assets into portable. Keep the upstream Python inference service.

Compare `engine/CMakeLists.txt`, family targets and argument parsers with `profile-configuration/catalog.py`, `check.py` and `generate.py`. Check `terminal/tools/strata_tokenizer.py`, GGUF loaders, Qwen4 prepare, `terminal/serve/*_kind.py` and `server.py` against generated JSON and host requests. Check added session, spill and disk-cache defaults even when no portable file conflicts.

Sync check: `test_portable_make_run.py` and the affected tokenizer/serve tests. Check Flash-Next `--native`, Qwen4 split PLE shard, MTP and optional vision, Glimmer and NemoChonk `--model`, Inkling `--native`, and separate Hy4 `.strata` vs Hy4.1 GGUF targets. Use the core rather than the exe name. Hy4.1 pack, tokenizer and session cache belong in `models/<label>`.

## Offline runtime and WebUI

`profile-configuration/generate.py` owns dependency preparation, the shared environment and staging. Only explicit CONFIG/build may run uv. The copied host must reuse the prepared venv without uv or a checkout. Check dependency changes, not just the presence of a marker. Keep generated `ENV.bat` rooted at its own location.

`portable_host.py` serves `web/`, loads one model through `serve/server.py --offline` on loopback and exposes `/inference/v1`. `portable_store.py` owns history, settings and skills. `portable_tools.py` enforces local tool access. Existing MCP settings must not activate MCP in offline mode. Keep manual links, opt-in LAN and local static assets; never add remote page dependencies.

Sync check: `test_portable_make_run.py` and `test_portable_chat.py`. Test new and refreshed output, missing dependencies, offline model addition, old MCP settings, API key handling, local tools, read-only source models and no official UI. The [spec](../../../docs/PORTABLE.md) covers Chat and Settings behavior.

## Path root

Official default: `%LOCALAPPDATA%\Strata`, `%APPDATA%\Strata`, XDG folders, or `Strata-data` beside the checkout.

Portable change: `terminal/strata_control/paths.py` adds `portable_root()` and `portable_path()`. `state_base()` returns `<root>/state` when `STRATA_PORTABLE_ROOT` is set.

Allowed files: `terminal/strata_control/paths.py`.

Must stay: unset or empty `STRATA_PORTABLE_ROOT` returns `None` and leaves `state_base()` on the official default. A dedicated `STRATA_*` variable still wins.

Sync check: `test_portable_paths.py` and `test_state_paths.py`.

## setup.py paths

Official default: `settings_path()` uses AppData or XDG. `data_folder()` and `data_folder_in_place()` use `Strata-data` beside the install when settings name no folder.

Portable change: `settings_path()` returns `<root>/config/settings.json` when the root is set. `default_data_folder()` returns `<root>/data` unless `STRATA_DATA_DIR` is set. `data_folder()` and `data_folder_in_place()` call that helper.

Allowed files: `terminal/setup.py`.

Must stay: portable start scripts do not call `setup.py`. Unset root keeps the official folders. `STRATA_SETTINGS_FILE` still wins.

Sync check: inspect `settings_path()` and both data folder functions for new defaults. Test unset, root and explicit paths.

## discovery.py paths

Official default: `own_settings_file()` and `data_dir()` use the official settings and data folders.

Portable change: `own_settings_file()` calls `portable_path()` after `STRATA_SETTINGS_FILE` and before the official defaults. `sync_data_dir()` returns `None` when the portable root is set, so portable mode does not adopt the desktop app's data folder. `data_dir()` skips app and Documents choices when the root is set and reports source `"portable"` when the root supplied the folder.

Allowed files: `terminal/strata_control/discovery.py`.

Must stay: `STRATA_SETTINGS_FILE` still wins for settings. A settings `data_dir` still wins. `STRATA_DATA_DIR` wins over `<root>/data` when settings name no folder. Unset root keeps official defaults and still syncs with the desktop app.

Sync check: replay the insert if the official functions still have the same shape.

## private_files.py

Official default: user-owned Strata folders include AppData, `STRATA_HOME`, and the other `STRATA_*` roots.

Portable change: treat `STRATA_PORTABLE_ROOT` as a user-owned root so portable files stay repairable.

Allowed files: `terminal/strata_control/private_files.py`.

Must stay: do not make unrelated folders user-owned.

Sync check: both the Windows and POSIX root lists still include `STRATA_PORTABLE_ROOT`.

## engine_component.py and handover.py

Official default: `components_dir()` uses `STRATA_COMPONENTS_DIR`, else `%LOCALAPPDATA%\Strata\components` or XDG data.

Portable change: after the explicit env var, return `<root>/components` when the portable root is set. `terminal/strata_cli/handover.py` keeps the same copy of `components_dir()`.

Allowed files: `terminal/strata_control/engine_component.py`, `terminal/strata_cli/handover.py`.

Must stay: `STRATA_COMPONENTS_DIR` still wins. Official package pin and resolve logic stays official.

Sync check: keep the two copies of `components_dir()` in sync without reverting changes to package resolution. The backend probe's `.backend-cache.json` follows the chosen components directory.

## profiles.py and connections.py

Official default: profiles live beside settings. Connections live under the official config folder.

Portable change: `profile_dir()` uses `<root>/config/profiles`. `connection_dir()` uses `<root>/config/connections`.

Allowed files: `terminal/strata_control/profiles.py`, `terminal/strata_cli/connections.py`.

Must stay: `STRATA_PROFILE_DIR` and `STRATA_CONNECTION_DIR` still win.

Sync check: replay the insert after the dedicated env var.

## serve/server.py cache and vision scratch

Official default: rocBLAS generic cache is `$XDG_CACHE_HOME/strata/rocblas-generic` or `~/.cache/strata/rocblas-generic`.

Portable change: when the portable root is set, that cache is `<root>/cache/rocblas-generic`. `Vision.work_dir()` stays in `<root>/tmp`, even with spaces. `combined_embeddings_path()` avoids shared memory outside the root and passes a relative file name to GENI when the two processes share the root as their working directory.

Allowed files: `terminal/serve/server.py` around those three path helpers.

Must stay: official HTTP start still uses `serve/server.py` when the portable start path is not used. Portable does not rewrite official serve defaults, seeds, or engine launch policy.

Sync check: trace the cache helper and replay the portable branch. Check new service paths and `--offline` behavior separately.

## strata_mcp.py paths

Official default: MCP `settings_path()` and `data_dir()` use AppData / XDG and `Strata-data` beside the tree.

Portable change: the same two methods honor `portable_path()`.

Allowed files: `terminal/tools/strata_mcp.py`.

Must stay: `STRATA_SETTINGS_FILE` still wins. Official MCP catalog behavior stays official.

Sync check: replay the insert if official kept the same method shape.

## Cover and install entry points

Official default: `README.md` is the official cover. Source install uses `START-HERE.bat` or `setup.sh`. `UPDATE.bat` is the official update stub.

Portable change: official cover moves to `README.official.md`. Portable `README.md` documents CONFIG, the output folder, and the verified upstream commit. This branch omits `START-HERE.bat`, `UPDATE.bat`, and `PORTABLE-*.bat`.

Allowed files: `README.md`, `README.official.md`, `START-HERE.bat`, `UPDATE.bat`, tests that read the official cover.

Must stay: `docs/lang/` stays the official translation. Tests that need the missing bats skip when those files are absent.

Sync check: copy the new official `README.md` to `README.official.md`. Keep portable `README.md`. Update the official alignment block at the top of portable `README.md`. Do not restore the deleted bats.

## Profile window

Official default: none. Official install does not use this window.

Portable change: `CONFIG.bat` starts `profile-configuration/app.py`. `catalog.py` lists CUDA cores and compile fields. `settings.py` stores the output directory. `check.py` compares a start profile with `BUILD.json` and picks the Start core from the output directory and the model header. `generate.py` writes BUILD bats, stages engines, copies the runtime without the official chat page, writes engine start bats with that core's own flags, and copies the portable host, generator modules, and page. `portable_host.py` serves that page, checks staged engines at start, loads one model at a time, adds or deletes a generated model for a staged backend, exposes `/inference/v1`, and keeps Chat data, tool settings, and skills in the output folder. `portable_tools.py` runs the built-in Chat tools. Page sources live in `profile-configuration/web`. Load output stays in the `START.bat` window. `app.py` is the Tk window.

Allowed files: `CONFIG.bat`, `profile-configuration/`.

Must stay: output directory outside the repo. Compile uses CUDA 13.5 and Visual Studio 2022. Generated `BUILD-*.bat` stays gitignored. `profile-configuration/settings.json` and `profile-configuration/config.log` stay gitignored.

Sync check: CONFIG still finds 64-bit Python 3.10+. Catalog cores still match engines this tree can build. `hy4` is the Hy4-Flash 1.0 `.strata` engine. `hy4-flash` is the Hy4.1 GGUF engine. If official adds another CUDA core that portable should expose, stop and ask before widening catalog scope.

## Compile and start artifacts

Official default: engines and models live in the official install and data folders.

Portable change: BUILD bats compile into `<output>/build-<core>` and stage `<output>/engines/<core>`. Start copies `serve`, `tools`, `strata_control`, and `data` into the output folder, leaves `serve/web` out, creates `<output>/.venv` with uv, writes shared `<output>/ENV.bat`, copies portable Chat into `<output>/web` and the host plus generator modules into `<output>/portable`, writes `<output>/START.bat` for Chat, and writes each model's bats and private files under `<output>/models/<label>`. A model's `START.bat` launches the engine `--serve` line protocol. An mmproj start also writes text-only bats that skip mmproj. `CLEAN.bat` removes leftover repo `build-*` and `dist` only. It does not delete the saved output directory. Tokenizer extract and Qwen4 prepare use the output `tools` and `strata_control` copies when they exist.

Allowed files: `CLEAN.bat`, `.gitignore`, `profile-configuration/generate.py`.

Must stay: models are not copied into the output folder. Start JSON `args` do not include `--serve`. Empty mmproj forces text-only. Missing vision with mmproj writes `BUILD-vision.bat` for Flash-Next and Qwen4. Each startable core writes the flags its own launcher takes. An mmproj start writes both the picture bats and the text-only bats. A split Qwen4 GGUF writes `--ple-gguf` to the shard that holds the PLE table. Official `terminal/serve/web` stays the official page and is not edited. Portable page sources stay in `profile-configuration/web`. The output folder does not keep a copied `serve/web`. A model's `START.bat` starts the engine line protocol. The output `START.bat` starts portable Chat. Deleting a generated model removes `<output>/models/<label>` only.

Sync check: all start bats call the shared `ENV.bat` to set `STRATA_PORTABLE_ROOT` and disable acquisition and updates. Models → Add uses the copied Python runtime, not CONFIG or uv. Per-model files stay under `models/<label>`. A model's `START.bat` does not call `serve/server.py`. Official `terminal/serve/web` is not edited.

## Explicit workspace rebuild

`REBUILD.bat` shares CONFIG's Python lookup. `profile-configuration/rebuild.py` reads
the installed stamps and model references. Compare them with `catalog.py`, the actual
CMake targets, `--version` output and `generate.py` when merging upstream changes.
Keep compile-only scripts separate from single-core staging. Validate every candidate
before publishing any of them. Never call `write_start_files()` on existing labels.

Review the deployment allowlist alongside the shared runtime, dependency pins, page
assets and launchers. Keep rollback limited to program files. Never replace all of
`portable/`, `data/` or `state/`. A future settings migration must recognize the old
schema, back it up, preserve unknown fields and be safe to repeat. Stop on unknown formats.

Sync check: `test_portable_rebuild.py` in temporary outputs. A source sync never
authorizes a live rebuild or rollback.

## Tests

Official default: tests read `README.md` as the official cover and may require `START-HERE.bat` or `UPDATE.bat`.

Portable change: official-cover tests read `README.official.md`. Missing-bat tests skip. Portable path and generator tests live in `test_portable_paths.py` and `test_portable_make_run.py`. `test_portable_chat.py` covers Chat storage, defaults, Models/API page, and `/inference/v1`. `test_state_paths.py` covers portable `state_base()`.

Allowed files: those test files, plus `test_cyrillic_paths.py`, `test_packaging_pins.py`, `test_update_bat_stub.py`, and other tests that only change because the cover or bats moved.

Must stay: unset-root assertions still match official defaults.

Sync check: `test_tui2_023_versions.py` compares the portable alignment with the app, engine, Terminal, AGENTS and official covers. Check the provider rows in `test_inkling_lineup.py` when upstream changes the official cover.

## Docs

Official default: official install docs stay on `docs/INSTALL.md` and `docs/SOURCE_INSTALL.md`.

Portable change: `docs/PORTABLE.md` is the portable spec. `docs/PORTABLE_CHANGES.md` is the file-level list versus `main`.

Allowed files: those two docs, portable `README.md`, and this skill.

Must stay: no unmeasured speed claims. `docs/lang/` is not rewritten.

Sync check: the sync section of `docs/PORTABLE.md` links to this skill. Keep alignment details only in `README.md`.
