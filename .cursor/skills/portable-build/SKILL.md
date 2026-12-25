---
name: portable-build
description: Guides portable-branch builds, path patches, and rebases onto official Strata main. Use when changing CONFIG, CLEAN, profile-configuration, STRATA_PORTABLE_ROOT, the portable README, or when syncing and rebasing the portable branch.
---

# Portable build

Use this skill for the `portable` branch. The official product stays on `main`. Portable keeps a source checkout, locally built CUDA cores, and a copyable output folder outside the repo.

Current official baseline: `Niko1221/Strata` `main` 0.2.42 / engine 0.1.94 (`64056e7d`).
Last alignment check: 2026-12-25. Official `main` was still that commit. Engine sources matched it.

Read [modules.md](modules.md) before editing a listed file or resolving a rebase conflict.

## Portable goals

- `CONFIG.bat` opens the profile window. Compile and Start are two pages.
- Compile objects, staged engines, the uv venv, and start bats go in a user-chosen output directory outside the repo.
- `STRATA_PORTABLE_ROOT` unset keeps every official `main` default.
- `STRATA_PORTABLE_ROOT` set puts Strata-owned writes under that root. A dedicated `STRATA_*` variable still wins for its own path.
- Portable start does not call `setup.py`, does not download a model, and does not restore `START-HERE.bat`, `UPDATE.bat`, or `PORTABLE-*.bat`.
- Models stay outside the output folder. mmproj is optional. Empty mmproj starts text-only.
- A core that can use mmproj may compile vision with **Also compile vision**. If vision is missing at start, write `BUILD-vision.bat` and ask the user to run it.
- HTTP default port is saved and can move off a busy `8080`.
- Start generation runs off the Tk thread and ends with a dialog that names the start bat.
- Shared engines, runtime, venv, and `ENV.bat` stay at the output root. Each model keeps `<output>/models/<label>` with its own start bats, configs, tokenizer, and Qwen4 prepare cache.
- When a start sets mmproj, generation also writes `START-TEXT.bat` with the same settings and no mmproj load.
- A split GGUF is resolved to every sibling shard. Qwen4 start writes `--ple-gguf` to the shard that holds `per_layer_token_embd.weight`.
- The Start page lists staged engines from the output directory. A model header can pick the matching core and fill CUDA arch from `BUILD.json`.
- Each `CONFIG.bat` run replaces `profile-configuration/config.log`.

Official cover text lives in `README.official.md`. Portable `README.md` is the portable cover. Do not rewrite `docs/lang/`.

## When editing portable code

1. Identify the module in [modules.md](modules.md).
2. Change only the files that module allows.
3. Keep official defaults when `STRATA_PORTABLE_ROOT` is unset.
4. Do not put compile objects, `dist`, or the uv venv back into the repo.
5. Update `docs/PORTABLE.md` and `docs/PORTABLE_CHANGES.md` if the user-facing flow changed.
6. Run the portable tests listed below.

## Rebase onto official main

Official source is `https://github.com/Niko1221/Strata.git` `main`. `origin` may be a fork.

1. Write or refresh this skill first if the portable flow changed.
2. Fetch official `main`. Fast-forward local `main` only when it is a descendant of the current local `main`.
3. List overlapping files between `main...portable` and the new official commits.
4. Classify each overlap with the conflict grades below.
5. Stop for a human if any overlap is **human judgment**.
6. After those decisions, rebase `portable` onto the updated `main`.
7. Re-apply any portable patch the rebase dropped. Do not change official defaults.
8. Verify the portable goals with the short tests below. Do not start a long tool-completeness check. Update docs and this skill to the post-rebase tree.

Do not force-push `portable` and do not push local `main` unless the user asks.

## Conflict grades

- **Mechanical.** Official only changed a version string, and portable replaced the cover. Keep portable `README.md`. Copy the new official `README.md` to `README.official.md`. Keep version tests on the official numbers, still reading `README.official.md`.
- **Replay.** Official edited the same file, but portable only inserts `portable_path()` beside an existing path function, and unset root keeps the official default. Replay the insert on the new official function.
- **Human judgment.** Official rewrote `settings_path()`, `data_folder()`, `components_dir()`, the rocBLAS cache path, or the serve start path; or a new engine or default would change portable start semantics; or official tests read `README.md` as the official cover again.

Keep official feature code. Portable may add the path layer and the portable entry points only.

## After rebase, re-check these patches

- `README.official.md`, portable `README.md`, `docs/PORTABLE.md`, `docs/PORTABLE_CHANGES.md`
- `STRATA_PORTABLE_ROOT` in `paths.py`, `setup.py`, `discovery.py`, `private_files.py`, `engine_component.py`, `profiles.py`, `connections.py`, `handover.py`, `serve/server.py`, `strata_mcp.py`
- `CLEAN.bat`, `CONFIG.bat`, `profile-configuration/`
- Tests that read `README.official.md`, and skips when `START-HERE.bat` or `UPDATE.bat` is absent
- `.gitignore` entries for `/BUILD-*.bat`, `/dist/`, and `profile-configuration/settings.json`

## Verification

Run from `terminal/`:

```
python -m pytest tests/terminal/test_portable_paths.py tests/terminal/test_portable_make_run.py tests/terminal/test_state_paths.py
```

Also run the README / `START-HERE.bat` / `UPDATE.bat` tests that portable already skips or redirects.

Do not run long tool-completeness checks unless the user asks for them. That includes the full `python tools/check`, and its long steps such as `py-serve`, `py-tools`, `py-tests`, `cmake-cpu`, `cuda-compile`, `hip-compile`, host tests, snapshot, and app-gate. Those runs take a long time and do not prove the portable path or start goals. If a completeness check is already running and is not required, stop it.

Confirm:

- unset root keeps official defaults
- set root moves settings, data, components, state, profiles, and cache under the root
- output directory inside the repo is rejected
- empty mmproj does not require vision
- missing vision with mmproj writes `BUILD-vision.bat`
- a start with mmproj also writes `models/<label>/START-TEXT.bat` and `config-text.json`
- two labels can sit in one output directory, each under its own `models/<label>` folder
- a split Qwen4 GGUF writes `--ple-gguf` to the shard that holds the PLE table
- Start core selection follows the staged engines in the output directory and the model header

## Additional resources

- Module对照: [modules.md](modules.md)
- Branch spec: [docs/PORTABLE.md](../../../docs/PORTABLE.md)
- File list versus `main`: [docs/PORTABLE_CHANGES.md](../../../docs/PORTABLE_CHANGES.md)
