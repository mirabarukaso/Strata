---
name: portable-build
description: Guides portable-branch builds, path patches, and rebases onto official Strata main. Use when changing CONFIG, CLEAN, profile-configuration, STRATA_PORTABLE_ROOT, the portable README, or when syncing and rebasing the portable branch.
---

# Portable build

Use this skill for the `portable` branch. The official product stays on `main`. Portable keeps a source checkout, locally built CUDA cores, and a copyable output folder outside the repo.

Current official baseline: `Niko1221/Strata` `main` 0.2.47 / engine 0.1.99 (`03bfd7fa6`).
Last alignment check: 2026-12-31. Official `main` was that commit. Engine sources matched it.

Read [modules.md](modules.md) before editing a listed file or resolving a rebase conflict.

## Portable goals

- `CONFIG.bat` opens the profile window. Compile and Start are two pages.
- Compile objects, staged engines, the uv venv, and start bats go in a user-chosen output directory outside the repo.
- `STRATA_PORTABLE_ROOT` unset keeps every official `main` default.
- `STRATA_PORTABLE_ROOT` set puts Strata-owned writes under that root. A dedicated `STRATA_*` variable still wins for its own path.
- Portable start does not call `setup.py`, does not download a model, and does not restore `START-HERE.bat`, `UPDATE.bat`, or `PORTABLE-*.bat`.
- Models stay outside the output folder. mmproj is optional. Empty mmproj starts text-only.
- Flash-Next and Qwen4 pictures use `strata-vision`. Those cores may compile vision with **Also compile vision**. If that reader is missing at start, write `BUILD-vision.bat` and ask the user to run it. Other engines take their own picture flags.
- The output `START.bat` checks each staged engine with `--version`, writes the confirmed type and version to About, opens the portable page, and does not load a model. A failed check is shown and does not stop the page. Models has Load, Stop, Add model, and Delete. Add model uses a backend already staged in that output folder and reuses CONFIG `write_start_files`. Delete removes `<output>/models/<label>` only and leaves the source GGUF and mmproj. A measured model shows its average decode tok/s left of Loading or Loaded. Chat shows the loaded model and cannot switch it. Click the model name to edit Chat and Sampling values; clicking outside the panel saves them, and clicking empty space inside the panel keeps it open. Temperature, Top P, and Top K default to 1, 0.95, and 20. Other Setting fields use the model default when empty. Chat thinking Default leaves the model default; other levels come from the current chat template, with token lengths only when that template names them. Chat streams replies, accepts dropped files, can choose files on this PC, opens History as a second list of the last 10 chosen paths, can remove a pending attachment, shows sent pictures and files in history, and previews a clicked picture or file in the Chat page. Delete shows a red confirm icon, then a second click. A Chat turn sends that model's system prompt, then that turn's files, then that turn's text. Chat renders markdown tables and KaTeX formulas. Editing a user message happens in the bubble. Thinking stays collapsed until opened. Chat font size is on the Chat page. Chat and `/inference/v1` use the loaded model. Chat shows a context ring and live tok/s while a reply runs. Each model's Setting page holds load options, mmproj, context, a chat template path when the launcher reads one, Chat, and Sampling. Skills is its own page, listed before Chat. That list is shared by every model. Each skill is `<output>/skills/<name>/SKILL.md`. `skills.json` stores the on/off flags. Add from folder copies a skill folder that contains `SKILL.md`. An enabled skill is added to every Chat system prompt. Chat can also pick an existing skill for the current conversation. A picked skill stays at the top of the Chat bar until send, and can be removed before then. After send, that skill stays on for the rest of that conversation, even if the Skills page has it off. Later turns in the same conversation can add more skills. When write tools are allowed, Chat also appends the tool workspace and write folders to that prompt, after any custom system prompt. Chat shows the names of the skills that are on for this conversation. Settings lists Environment, Display, Tools, and About. Tools can read the workspace and write only the listed folders inside that workspace. An empty write list uses `tool-out` in the tool workspace. Program files stay blocked. Paths are checked after they are made absolute. About shows page version 1.1.0, the backends confirmed at start, and links to the GitHub repo and the portable docs. The API page shows `/inference/v1` and can turn on a random API key. Compatible API calls need that key while the switch is on. The Chat page does not use the key. Chat uses that model's Setting. External API calls use the request fields only. `/props` reports `model`. API requests and replies use UTF-8. The page sources live in `profile-configuration/web` and are copied to `<output>/web`. Start also copies `generate.py`, `catalog.py`, `check.py`, and `settings.py` into `<output>/portable`. Tokenizer extract and Qwen4 prepare use `<output>/tools` and `<output>/strata_control` when those folders exist. Official `terminal/serve/web` is not edited. Each model's `START.bat` still launches the engine `--serve` line protocol.
- Chat history, UI prefs, and each model's `chat-defaults.json` stay in the output folder. The page does not use `localStorage` or IndexedDB. A live Chat reply stays in memory and is written to disk about once a second, then again when the reply ends.
- Loading or switching a model prints serve and engine output in the `START.bat` CMD window. The page does not show a CLI pane by default.
- The copied output `serve` folder leaves out `serve/web`. An older copy of that page is removed when start files are generated.
- Start generation runs off the Tk thread and ends with a dialog that names the output Chat `START.bat`.
- Shared engines, runtime, venv, and `ENV.bat` stay at the output root. Each model keeps `<output>/models/<label>` with its own start bats, configs, tokenizer, and Qwen4 prepare cache.
- When a start sets mmproj, generation also writes `START-TEXT.bat` with the same settings and no mmproj load.
- A split GGUF is resolved to every sibling shard. Qwen4 start writes `--ple-gguf` to the shard that holds `per_layer_token_embd.weight`.
- The Start page lists staged engines from the output directory. A model header can pick the matching core and fill CUDA arch from `BUILD.json`.
- Each `CONFIG.bat` run replaces `profile-configuration/config.log`.

Official cover text lives in `README.official.md`. Portable `README.md` is the portable cover. Do not rewrite `docs/lang/`.

## Standing rebase direction

Keep these checks on every later rebase:

- Stay decoupled from the official desktop app and official `terminal/serve/web`. Chat, Models, API, and Settings use `profile-configuration/web` and `portable_host.py`.
- A new official engine or model path may be added. After it is added, re-check the portable constraints.
- Unset `STRATA_PORTABLE_ROOT` keeps every official default.
- Writes stay in gitignored generated files in the repo, or in a user-chosen output directory outside the repo.
- Model files stay read-only. Do not write `pack/` beside a model. Do not write `%APPDATA%`, `%LOCALAPPDATA%`, or the user cache. Do not call `setup.py`. Do not restore `START-HERE.bat` or `UPDATE.bat`.
- The output `START.bat` opens the portable page. Each model's `START.bat` uses the engine `--serve` line protocol. The output directory keeps no official `serve/web` copy.
- Hy4-Flash 1.0 `.strata` stays on core `hy4`. Hy4.1-Flash GGUF uses core `hy4-flash`. Start chooses the program from the core, not from the exe file name. Hy4.1 pack, tokenizer, and session cache stay under `<output>/models/<label>/`.
- Stop and ask if a constraint is broken, official code rewrites a path function, or a new feature must change portable start semantics.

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
python -m pytest tests/terminal/test_portable_paths.py tests/terminal/test_portable_make_run.py tests/terminal/test_portable_chat.py tests/terminal/test_state_paths.py
```

Also run the README / `START-HERE.bat` / `UPDATE.bat` tests that portable already skips or redirects.

Do not run long tool-completeness checks unless the user asks for them. That includes the full `python tools/check`, and its long steps such as `py-serve`, `py-tools`, `py-tests`, `cmake-cpu`, `cuda-compile`, `hip-compile`, host tests, snapshot, and app-gate. Those runs take a long time and do not prove the portable path or start goals. If a completeness check is already running and is not required, stop it.

Confirm:

- unset root keeps official defaults
- set root moves settings, data, components, state, profiles, and cache under the root
- output directory inside the repo is rejected
- empty mmproj does not require vision
- missing vision with mmproj writes `BUILD-vision.bat` for Flash-Next and Qwen4
- glimmer start writes `--model` and `--mmproj`, nemochonk start writes `--model` and `--ctx`, flash-next start writes `--native`
- a Hy4.1 GGUF selects `hy4-flash`, a Hy4 `.strata` pack selects `hy4`, and Hy4.1 start writes `--pack` under `models/<label>/pack` without creating `pack/` beside the model
- Models and Setting show the launcher program for each model
- Setting Load shows MTP only for Qwen4 and NemoChonk, and a chosen MTP value stays stored
- Setting context accepts 256K, 1M, or a token count and writes --ctx or --max-context
- a start with mmproj also writes `models/<label>/START-TEXT.bat` and `config-text.json`
- two labels can sit in one output directory, each under its own `models/<label>` folder
- a split Qwen4 GGUF writes `--ple-gguf` to the shard that holds the PLE table
- Start core selection follows the staged engines in the output directory and the model header
- the output `START.bat` opens the portable page through `portable_host.py`
- each model's `START.bat` launches the engine `--serve` line protocol and does not call `serve/server.py`
- the output folder does not keep a copied official `serve/web`
- Chat history is shared in `<output>/chats`, and each model keeps `chat-defaults.json`
- Models Load/Stop loads one model, a measured model shows average decode tok/s, Chat does not switch models, Chat shows a context ring with live tok/s, `/inference/v1` is the OpenAI-compatible API, and the API page can require a random API key
- Chat thinking Default does not send `reasoning_effort`; Load shows a chat template path only when the launcher reads one; upload history keeps 10 paths in a side list; delete needs a second click on a red confirm icon
- START.bat probes staged engines and About lists the confirmed type and version; Models can add a model for a staged backend and delete only `<output>/models/<label>`; page version is 1.1.0
- load output stays in the `START.bat` window and is not redirected to a page CLI pane

## Additional resources

- Module对照: [modules.md](modules.md)
- Branch spec: [docs/PORTABLE.md](../../../docs/PORTABLE.md)
- File list versus `main`: [docs/PORTABLE_CHANGES.md](../../../docs/PORTABLE_CHANGES.md)
