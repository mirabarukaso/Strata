# Portable source branch

This page is the spec for the `portable` branch. The cover page is [README.md](../README.md).
The file-level change list is [PORTABLE_CHANGES.md](PORTABLE_CHANGES.md). Official install docs
stay on [INSTALL.md](INSTALL.md) and [SOURCE_INSTALL.md](SOURCE_INSTALL.md).

See [official alignment](../README.md#official-alignment) for the verified upstream revision.
The engine sources follow that commit. The launchers below describe what CONFIG exposes.

The branch keeps a source checkout, locally built engine cores, and a copyable output folder
outside the repo. It does not ship the Tauri app or the NSIS installer, and it does not run `setup.py`.

## Goal

Start a local model the same way a command-line engine starts: the built exe, the model path, and
the engine flags. The profile app writes compile bats in the checkout and start bats in the
output directory. Copying that output directory copies those start scripts with it. Start scripts
keep the program, logs, cache, and temp files in the output directory. Model and mmproj paths may
stay outside it.

Keep every Strata-owned write from that start under one root when `STRATA_PORTABLE_ROOT` is set.
Leave the default paths of `main` unchanged when that variable is unset.

The copyable program folder is the output directory chosen on the Start page. It must sit
outside the repo.

## Layout

```
<checkout>/BUILD-<core>.bat          generated compile script
<output>/
  ENV.bat                            shared environment for every start bat
  START.bat                          portable page
  web/                               Models, API, Skills, Chat, Settings; copied from profile-configuration/web
  portable/                          page host and the generator copies used by Models Add
  chats/                             shared chat history, including skills added for that conversation
  ui.json                            Chat font size, width, last model, port, access
  tools.json                         local tools, workspace, write folders; old MCP settings stay inactive
  tool-out/                          default Chat write folder when Tool workspace is the output folder
  skills.json                        on/off flags for the skills in skills/
  skills/<name>/SKILL.md             one folder per skill, plus any extra files
  build-<core>/                      compile objects
  .rebuild/<job>/                    build scripts, logs, deployment journal and rollback files
  engines/<core>/                    staged exe, CUDA DLLs, BUILD.json
  serve/, tools/, strata_control/, data/
  .venv/                             uv virtual environment for tokenizer extract and Qwen4 prepare
  state/, cache/, tmp/, config/      shared runtime state
  models/<label>/                    one folder per model
    START.bat                        engine --serve start; pictures on when mmproj was set
    START-ENGINE.bat
    START-OFFLINE.bat
    START-TEXT.bat                   same settings, no mmproj; only when mmproj was set
    START-TEXT-ENGINE.bat
    START-TEXT-OFFLINE.bat
    config.json                      relative engine paths; absolute model and mmproj paths
    chat-defaults.json               that model's system prompt and sampling defaults
    config-text.json                 same config without mmproj
    tokenizer/                       extracted from a local GGUF; chat_template.jinja when present
    prepare/                         Qwen4 GGUF trunk, pack, profile, optional MTP runtime
```

Compile folders still hold objects. Staging copies only the runtime files. Model files stay
wherever you pass them. They are not copied into the output directory. The output directory is
saved in `profile-configuration\settings.json`.

## Cores

The Compile page lists the CUDA cores this tree can build. After you pick a core, the window
shows what that core is for, the program it builds, and the meaning of each compile field.

The engine kernels are compiled for one model shape. A `strata.exe` built for one geometry
refuses a model of another geometry.

| Core | Geometry | What it is |
| --- | --- | --- |
| `flash-next` | `flash_next` | Published Qwen3.8-Flash-Next. Hidden 2560, 48 layers, 24:2 heads, 512 experts top-10. Default `strata` shape. |
| `q4-lite` | `q4_lite` | Published Qwen4-35B-A3B. Hidden 2048, 40 trunk layers, 16:2 heads, 256 experts top-8. The GGUF also holds one MTP layer. |
| `q4-mid` | `q4_mid` | Synthetic 122B-A10B class shape. Hidden 3072, 48 layers, 32:2 heads, 256 experts top-8. No published model in this tree. |
| `q4-deep` | `q4_deep` | Synthetic Flash-Next shape with 64 layers. Other Flash-Next widths stay the same. No published model in this tree. |
| `q4-big` | `q4_big` | Synthetic 397B-A17B class shape. Hidden 4096, 60 layers, 32:2 heads, 512 experts top-10. No published model in this tree. |

The other cores are separate programs:

- `vision` (`strata-vision`)
- `inkling` (`strata-inkling`)
- `hy4` (`strata-hy4`, Hy4-Flash 1.0 `.strata`)
- `hy4-flash` (`strata-hy4`, Hy4.1-Flash GGUF; staged in `engines/hy4-flash`)
- `ling32` (`strata-ling32`)
- `nemochonk` (`strata-nemochonk`)
- `glimmer` (`strata-glimmer`)
- `dsv41` (`strata-dsv41`)

A Qwen4 GGUF needs `q4-lite`. The shape comments live in
`engine/include/strata/core/geometries/*.hpp`.

Flash-Next and Qwen4 pictures go through `strata-vision`. Those cores can also compile the
`vision` core. The Compile page shows **Also compile vision** for them. `OFF` is the default
and compiles only the model core. `ON` also writes `BUILD-vision.bat`, and running the model
BUILD bat compiles the picture reader if `<output>\engines\vision\strata-vision.exe` is missing.
You can still pick `vision` on the Compile page and run `BUILD-vision.bat` by itself.

If a Flash-Next or Qwen4 start profile sets an mmproj path and the picture reader is missing,
the Start check names `BUILD-vision.bat`, writes that bat when needed, and asks you to run it.
Text-only start does not need the picture reader.

Muse-Glimmer, NemoChonk, and DeepSeek-V4.1 read pictures in their own engine with `--mmproj`.
Inkling, Hy4-Flash 1.0, and Ling-3.2-Air take the picture file as `--vision FILE`. Hy4.1-Flash
takes `--vision-shard`. Those starts do not need `strata-vision`.

## Compile options

| Field | Meaning |
| --- | --- |
| CUDA architecture | Compute capability of the card that will run the core. `75` is RTX 20 and TITAN RTX. `86` is RTX 30. `89` is RTX 40. `120` is RTX 50. Default on the planning PC is `75`. |
| CUDA toolkit | Pinned to 13.5. `CUDA_PATH` on the planning PC still points at 12.6, so the BUILD bat sets 13.5 itself. |
| Visual Studio | 2022. The BUILD bat calls `vcvars64.bat` from Build Tools or Community. |
| Build type | Release, the optimized engine. |
| Build tests | `OFF` builds only the engine program. `ON` also builds the engine test suite. |
| Also compile vision | Shown for Flash-Next and Qwen4. `OFF` compiles only that core. `ON` also compiles the picture reader. |

The CMake flags for the chosen core are added by the generator. You do not type them.

## Start flow

1. `CONFIG.bat` opens the profile app. Each run replaces `profile-configuration\config.log`.
2. Set an output directory outside the repo and save it. The Compile page and the Start page
   both show this field.
3. The Compile page writes `BUILD-<core>.bat` in the repo root.
4. Running that bat compiles into `<output>\build-<core>` and stages `<output>\engines\<core>`.
5. The Start page reads the staged engines in the output directory and, when a model path is set,
   the GGUF header. It fills the engine core and CUDA arch from that. The check still compares
   `BUILD.json` only. Start then copies the runtime into the output
   directory, creates `<output>\.venv`, then writes `<output>\START.bat` for Chat and
   `<output>\models\<label>\START.bat` for that model's engine. The copied `serve` folder does not
   include the official chat page. Start generation runs off the window thread, so the
   profile window stays usable while tokenizer extract and Qwen4 prepare run. When it finishes,
   a dialog names the Chat start bat.
6. Run `<output>\START.bat`. The host checks each staged engine in `<output>\engines` with
   `--version`, writes the type and version to `<output>\state\backends.json`, prints them in
   the START.bat window, and opens the page on `127.0.0.1`. A failed check is shown and does
   not stop the page. The page does not load a model. Models
   lists generated models with Load, Stop, Add model, and Delete. Add model uses a backend
   already staged in that folder and reuses the CONFIG Start generator. Delete removes
   `<output>\models\<label>` only. The source GGUF and mmproj stay. Chat shows the loaded model and cannot switch it.
   Replies stream in, files can be dropped on Chat, pending attachments can be removed, and
   sent pictures and files stay visible in history. Click a picture or file to preview it in
   the Chat page. A Chat turn sends that model's system prompt, then that turn's files, then
   that turn's text. Edit a user message in its bubble. Thinking stays collapsed until opened.
   Chat renders markdown tables and KaTeX formulas. Chat font size is on the Chat page.
   Click the loaded model name to change Chat and Sampling values; leaving the panel by clicking
   outside it saves them. Clicking empty space inside the panel keeps it open.
   Temperature, Top P, and Top K default to 1, 0.95, and 20. Other Chat, Sampling, and Load
   fields use the model default when left empty. Chat thinking can stay on Default, which
   leaves the model default, or pick a level from the current chat template. A template that
   names token lengths shows those lengths; otherwise the menu shows the level names only.
   The attach button can choose files on this PC. History opens a second list beside that
   menu with the last 10 chosen paths. Choose skill opens a list of existing skills for this
   conversation. A picked skill stays at the top of the Chat bar like a pending file and can
   be removed before send. A missing file is reported as no longer available.
   Deleting a chat, a pending attachment, a skill, or a generated model shows a red confirm
   icon, then deletes on the second click. Chat history stays in `<output>\chats`
   and is shared across models. While a reply streams, the live chat stays in memory and
   is written to disk about once a second, then again when the reply ends. Chat shows a context ring and live tok/s. A model that has Chat decode
   stats shows its average tok/s left of Loading or Loaded. Each model's Setting page changes
   load options, mmproj, context, an optional chat template path, Chat, and Sampling. An empty
   chat template path restores the default template. The Load page shows that path only when
   the launcher reads a chat template. Skills is its own page, listed before Chat. The list is shared by every
   model. Each skill lives in `<output>\skills\<name>\SKILL.md`. `skills.json` only stores
   whether that skill is on. An enabled skill is added to every Chat system prompt. Each row can
   turn that skill on or off, and opening the row edits the name, description, and instructions.
   Add skill writes a new folder. Add from folder copies a folder that contains `SKILL.md`,
   including extra files beside it. A parent folder of several skill folders imports each one.
   A skill chosen in Chat is saved on that conversation and stays on for later turns in that
   conversation, even when the Skills page has it off. Later turns can add more skills.
   Chat shows the names of the skills that are on for this conversation. Clicking those names opens the Skills page. Settings uses
   Environment, Display, Tools, and About. About shows page version 1.1.0, the backends
   confirmed at start, and links to the GitHub
   repo and the portable docs. Environment can change the default port and LAN access; those take
   effect on the next `START.bat`. Tools reads and searches stay in the Tool workspace.
   Empty Tool workspace uses the output folder. Each tool group uses an On/Off slider.
   Write and edit stay in the listed write folders.
   Those folders must stay inside the tool workspace. Relative write folders start from that
   workspace. An empty write-folder list uses `tool-out` in the tool workspace. Program files such
   as `portable\`, `web\`, `tools.json`, and the start bats stay blocked even if a write folder
   covers them. Paths are checked after they are made absolute, so `..` and folder aliases cannot
   leave the allowed folder. The API page shows `http://127.0.0.1:<port>/inference/v1`. That page can
   turn on an API key; the host then generates a random key, and New key replaces it. Compatible
   API calls need `Authorization: Bearer` or `x-api-key` while the key is on. The Chat page does
   not use the key. `GET /health` stays open. Chat uses that model's Setting, including the
   system prompt, sampling, and reasoning values, then adds the enabled Skills and any
   skills saved on that conversation. When
   `write_file` or `edit_file` is allowed to run, Chat also appends the tool workspace
   and the write folders to that system prompt. A custom system prompt keeps its text,
   and those folders are added at the end. External API calls use only the
   fields in the request; omitted fields keep the model default. `/props` reports the loaded
   model as `model` and `model_alias`. API requests and replies use UTF-8. Load and
   serve output stays in the `START.bat` window. A model's `START.bat` still loads the engine
   `--serve` line protocol.

The page sources live in `profile-configuration/web`. Start generation copies that folder to
`<output>\web`. Official `app/` and `terminal/serve/web/` stay in the checkout for comparison
and tests. Portable does not build, copy or start them. A refresh removes stale `serve/web/`.

If an older compile staged engines in `<checkout>\dist`, start generation copies those engine
folders into the output directory when they are missing there.

The profile app does not download a model. If the path is missing, start generation stops.

Context `32k` is 32768 tokens. Context `256k` is 262144 tokens. Context `1M` is 1048576 tokens
(1K = 1024). The Start page and each model's Setting page take those sizes, or a token count.

Each startable core writes the flags its own launcher takes. The Start page and each model's
Setting page name that launcher.

| Core | Launcher | Model flag | Context | Pictures |
| --- | --- | --- | --- | --- |
| `flash-next` | `strata.exe` | `--native` | `--max-context` | bare `--vision`, plus `strata-vision` |
| `q4-lite` | `strata.exe` | Qwen4 pack flags | `--max-context` | bare `--vision`, plus `strata-vision` |
| `inkling` | `strata-inkling.exe` | `--native` | `--max-context` | `--vision FILE` |
| `hy4` | `strata-hy4.exe` | `--native` | `--max-context` | `--vision FILE` |
| `hy4-flash` | `strata-hy4.exe` in `engines/hy4-flash` | `--native` | `--context` | `--vision-shard` |
| `ling32` | `strata-ling32.exe` | `--model` | `--ctx` | `--vision FILE` |
| `nemochonk` | `strata-nemochonk.exe` | `--model` | `--ctx` | `--mmproj` |
| `glimmer` | `strata-glimmer.exe` | `--model` | `--ctx` | `--mmproj` and `--vision-mode` |
| `dsv41` | `strata-dsv41.exe` | `--model` | `--max-context` | `--mmproj` and `--vision-mode` |

Flash-Next still starts with:

```
--native <model-path> --max-context <tokens> --prefill auto
```

`--serve` is added by a model's start bats. Do not put `--serve` in the JSON `args`. The Chat
host starts `serve/server.py` with that model's `config.json` when the page selects the model.
The Models list and the Setting page show the launcher for that model. Load fields follow the
launcher: KV choices, Prefill, and the picture flags are the ones that program takes. MTP stays
on that Load page for Qwen4 and NemoChonk, and a choice of off, auto, or on is stored for the
next load. Context on the Setting page accepts `256K`, `1M`, or a token count and writes that
launcher's context flag (`--ctx`, `--max-context`, or `--context`).

A Hy4-Flash 1.0 `.strata` start uses core `hy4` and reads `Hy4-Flash-Engram-Q8.strata` beside
the model. A Hy4.1-Flash GGUF uses core `hy4-flash`. That start writes `--native`, `--pack`,
`--context`, and `--kv` when KV is set. `--engram`, DFly, and mmproj are added only when those
files already sit beside the model. Pack, tokenizer, and session cache stay under
`<output>\models\<label>\`. Nothing is written beside the model, and nothing is downloaded.
Start picks `engines/<core>/` from the core name. It does not guess the core from `strata-hy4.exe`.

For a Qwen4 GGUF, start generation runs the local split, pack, expert-profile, and optional MTP
runtime tools. Those outputs stay under `<output>\models\<label>\prepare`. A split GGUF may be given
as the folder, shard 1, or any other shard. Start generation finds every `-0000N-of-0000M.gguf`
sibling, uses shard 1 for split, pack, MTP, and the tokenizer, and writes `--ple-gguf` to the
shard that holds `per_layer_token_embd.weight`. A missing sibling stops generation. A single-file
GGUF stays the PLE file when that file holds the table. Nothing is downloaded.

Shared files stay at the output root: engines, the uv environment, runtime copies, cache, and
`ENV.bat`. The copied `serve` folder keeps the Python server files and leaves out `serve/web`.
Chat files live in `<output>\web` and `<output>\portable`. Start copies the page host and the
generator files `generate.py`, `catalog.py`, `check.py`, and `settings.py` into
`<output>\portable`. Tokenizer extract and Qwen4 prepare use `<output>\tools` and
`<output>\strata_control` when those folders exist, so a copied output folder can add a model
without the source checkout. The repo keeps the page sources in
`profile-configuration/web`. Shared history lives in `<output>\chats`.
Each model keeps its own folder under `<output>\models\<label>`, with that model's
start bats, configs, `chat-defaults.json`, tokenizer, and Qwen4 prepare cache.

mmproj is optional for a model that can read pictures. Leave the mmproj path empty for a
text-only start. Set the mmproj path to write the vision section, and start generation also
writes `START-TEXT.bat` plus its engine and offline copies. Those text bats keep the same
context and other start fields, and they do not load mmproj, so they use less VRAM.
A chat template next to the model is copied into that model's tokenizer folder. A GGUF extract
already writes that file when the model carries a template. The model's Setting Load page can
replace that file with another template path, or clear the path to restore the default.

A GGUF can yield a tokenizer with `terminal/tools/strata_tokenizer.py`. Chat needs
`tokenizer/vocab.json`. A non-GGUF file needs that tokenizer already present. Start generation
uses the official tokenizer rules. A GGUF whose `tokenizer.ggml.pre` name is not one of those
rules stops generation.

Staging or generating Start files from CONFIG prepares `<output>\.venv` with uv using
`terminal/requirements.txt`. A stamp records the dependency lines. Comments and blank lines
do not trigger an install. Old `ok` stamps are checked once by uv at the next preparation.
The copied folder needs a compatible Python installation. Add model and Load check the
prepared environment without invoking uv. If the interpreter, runtime files or current
stamp are missing, return to CONFIG on the build PC.

## Upgrade an existing output

Updating git does not change a built output. Use CONFIG for a first build, a new core,
a different GPU architecture or a moved model. To update programs in an existing output:

1. Close Chat, the server and the engines. Keep your own backup of personal data.
2. In the updated checkout run `REBUILD.bat --plan`. This only reads the saved output.
   Add `--output "D:\My Strata"` to any command to select another folder for one run.
3. Double-click `REBUILD.bat`, check the folder, cores and Python action, and answer `y`
   once. If no folder was saved, pick one. `REBUILD.bat --yes` skips the question.
4. When the checks pass, run `<output>\START.bat`. No model starts during the upgrade.

REBUILD reads `engines/<core>/BUILD.json`, not old scripts or last-known versions.
It checks model references, rebuilds each installed core once (including `vision`),
and reuses compatible Release/Ninja caches. A mismatched cache moves into the job folder.
If a stamp is missing or inconsistent, fix that core with CONFIG before retrying.
Do not start another build or open Chat during the update.

All candidates must pass `--version`, Python service and local WebUI checks before
switching. Matching Python pins reuse the environment; an old `ok` marker is upgraded
after checking local package versions. A dependency change uses a separate uv environment,
first offline, then PyPI if needed. No model or engine is downloaded.

Only program files change: the engines, shared Python files, shipped data, portable WebUI,
shared launchers, dependency files and `state/backends.json`. Settings, profiles, chats,
skills, custom data, per-model bats, templates, tokenizers and prepared packs stay put.
There is no user settings migration in this release.

Logs and backups are in `<output>\.rebuild\<job>`. Keep this folder for recovery.
Build failures leave the old programs active. A failed switch restores them in reverse
order. After an interruption, run REBUILD again to finish recovery before retrying.
To undo a completed update, close the programs and run `REBUILD.bat --rollback`.
This restores program files only, not settings or chats created since the update.

## Core check

The Start page fills the engine from the output directory and the model header, then compares
compile settings only:

- `<output>\engines\<core>\BUILD.json` exists
- geometry, program, CUDA arch, and vision reader match the start profile
- the required exe files are present
- the picture reader is required only for Flash-Next or Qwen4 when vision is on and an mmproj path is set
- if that reader is missing, the check writes `BUILD-vision.bat` and asks you to run it

It does not open the model. A mismatch blocks start-script generation and names the compile
profile to rebuild.

## Path rule

1. A dedicated `STRATA_*` variable wins for its own path.
2. Else, if `STRATA_PORTABLE_ROOT` is set, the path is under that root.
3. Else the `main` default is used (`%APPDATA%`, `%LOCALAPPDATA%`, XDG, or `Strata-data` beside
   the checkout).

Setting only `STRATA_HOME` or `STRATA_DATA_DIR` is not enough. State, components, profiles,
presets, pip cache, and the source model folder would still land in the user profile.

## Environment variables

| Variable | Portable default when the root is set | Unchanged `main` default |
| --- | --- | --- |
| `STRATA_PORTABLE_ROOT` | the root itself | unset |
| `STRATA_SETTINGS_FILE` | `<root>\config\settings.json` | `%APPDATA%\Strata\settings.json` or `$XDG_CONFIG_HOME/strata/settings.json` |
| `STRATA_DATA_DIR` / `--data-dir` | `<root>\data` | `Strata-data` beside the checkout |
| `STRATA_COMPONENTS_DIR` | `<root>\components` | `%LOCALAPPDATA%\Strata\components` or `$XDG_DATA_HOME/strata/components` |
| `STRATA_INSTALL_DIR` | `<root>\install` (launcher) | app/Terminal install folder |
| `STRATA_RUNTIME_DIR` | `<root>\state\runtime` | `<state_base>/runtime` |
| `STRATA_PROFILE_DIR` | `<root>\config\profiles` | beside settings |
| `STRATA_PRESET_DIR` | `<root>\config\presets` | beside profiles |
| `STRATA_LAUNCH_PRESET_DIR` | `<root>\config\launch-presets` | beside profiles |
| `STRATA_CONNECTION_DIR` | `<root>\config\connections` | beside settings |
| `STRATA_TUNE_DIR` | `<root>\state\tuning` | `<state_base>/tuning` |
| `STRATA_TIMESKIP_DIR` | `<root>\state\time-skip` | `<state_base>/time-skip` |
| `STRATA_HOME` | the root | unset |
| `STRATA_CACHE_DIR` / `XDG_CACHE_HOME` | `<root>\cache` | engine or user cache |
| `CUDA_CACHE_PATH` | `<root>\cache\cuda` | driver default |
| `PIP_CACHE_DIR` | `<root>\cache\pip` | pip's own cache |
| `PYTHONNOUSERSITE` | `1` | unset |
| `TEMP` / `TMP` / `TMPDIR` | `<root>\tmp` for this process | the system temp folder |

`state_base()` is `<root>\state` when the portable root is set. Runtime, tuning, and time-skip
then follow that folder unless their own `STRATA_*` variable is set.
The backend probe cache follows `STRATA_COMPONENTS_DIR`. The vision reader uses
`<root>\tmp` even if the output path contains spaces. The engine reads the combined
image file by a relative path from the output folder.

## What stays on the machine

These are expected. They are not treated as defects to rewrite:

- GPU driver
- Installed Python, Visual Studio, and CUDA
- Windows folders other than this process's `TEMP`/`TMP`
- Read-only registry queries (`winreg` for hardware)

The branch does not install Python and does not change the user PATH. Python `winreg` use in
this tree is a hardware read. The installer and the desktop shell write the registry; this
branch's start path does not run them.

## What this branch does not do

- Portable mode is not the default of `main`.
- Portable scripts do not download a model from Hugging Face or ModelScope.
- No Tauri WebView2 user folder, and no zero-dependency standalone exe.
- Python, CUDA, and Visual Studio stay where they are installed.
- Official `README.md` is renamed to `README.official.md`, not deleted.
- `docs/lang/` translations are not rewritten.
- `START-HERE.bat` and `UPDATE.bat` are not on this branch.
- `setup.py` is not the portable start path.

## Difference from `main`

On `main`, source setup writes a run config after it fetches an engine and a model.

On this branch, the engine cores are the staged `<output>\engines\<core>` programs, the model path
is the one you pass, and the Start page writes the copyable output folder. `setup.py` is not called.

## Network

Only explicit staging, REBUILD or CONFIG preparation may use PyPI. Models, projectors and page
assets are local. Normal starts and Add model do not install packages or check feeds.
The host talks directly to `serve/server.py --offline` on `127.0.0.1`, bypassing system
proxies and refusing redirects. Remote image fetches and MCP are disabled. Old MCP
settings stay on disk; local tools are still available.

LAN is opt-in for the page and its API, not for the internal Python service. Links in
About and Chat open on click. These are application defaults, not an OS firewall for
the browser, user commands or other software.

All starts use `ENV.bat`. The older `START-OFFLINE.bat` and `START-TEXT-OFFLINE.bat`
still work. The shared settings are:

- `STRATA_NO_ACQUIRE=1`
- `STRATA_NO_AUTO_UPDATE=1`
- `STRATA_UPDATE_CHECK=0`
- `STRATA_FEED_MODELS=0`

## Planning PC check

Recorded during planning, then used for this branch.

- GPU: NVIDIA TITAN RTX 24 GB, driver 621.47, `sm_75`. CUDA 13 supports this card.
- RAM: about 128 GB.
- Python 3.13.9 at `C:\Python313`.
- Visual Studio 2022 Community; `vcvars64.bat` present.
- CMake and Ninja are installed.
- `nvcc` is CUDA 13.5. `CUDA_PATH` still points at v12.6. A build must pin `CUDA_PATH` and
  `STRATA_NVCC` to v13.5.
- Disk: C: about 49 GB free, F: about 484 GB free. Models and large caches must not go on C:.

## Sync with official main

Use the [portable-build workflow](../.cursor/skills/portable-build/SKILL.md) and its
[module checks](../.cursor/skills/portable-build/modules.md). Merge a pinned upstream commit
on a temporary branch for published work. Reserve rebase for unpublished linear commits.
Compare the result against the pinned SHA, not the fork's `main`. Verify both path modes,
model launchers and offline behavior before fast-forwarding `portable`. Only push that
branch to the fork when requested. Never force-push or update either `main`.
