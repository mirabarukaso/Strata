# Strata portable branch

This is the **`portable`** branch of Strata. It builds CUDA engine cores from this checkout and
starts a local model from a copyable output folder outside the repo. It is not the desktop app,
and it is not the official installer.

## Official alignment

Checked on 2026-12-31. This branch is rebased onto official [`Niko1221/Strata`](https://github.com/Niko1221/Strata)
`main` **0.2.47** / engine **0.1.99** (`03bfd7fa6`, 2026-12-30). Engine sources under `engine/`,
`include/`, `metal/`, and `sycl/` match official `main`. Portable changes are the path root,
`CONFIG`, and the output-folder start.

Model support follows official `main`. NemoChonk uses the Ultra / Compact `.strata` packs and the
ISTA-DASLab GSQ-RCO GGUFs. Hy4-Flash 1.0 still uses the `.strata` core `hy4`. Hy4.1-Flash GGUF
uses the core `hy4-flash`. Start generation uses the official tokenizer rules. Chat, Models,
API, and Settings stay on the portable page. Later rebases keep that page, may add a new official
engine, and re-check the write rules in [docs/PORTABLE.md](docs/PORTABLE.md#rebase-onto-main).

The official cover of `main` is kept as [README.official.md](README.official.md). Translations of that
cover stay in [docs/lang/](docs/lang/).

## What this branch does

The engine is a command-line program. `CONFIG.bat` opens a local profile window. That window writes
compile scripts in this folder. Compile objects, staged engines, the uv environment, and start
scripts go in the output directory you choose. That folder must be outside the repo.

Copy the output directory to another folder or another PC. Run `<output>\START.bat` to open Chat.
Each model's engine start scripts stay in `<output>\models\<label>`. The program keeps its writes
inside the output directory. Model files may stay in another folder; those paths are the only
outside paths the start scripts use.

This branch does **not** run `setup.py`, `install.ps1`, the NSIS installer, or the Tauri app. It
does not write uninstall entries, start-with-Windows entries, or the user PATH. It does not
install Python for you, and it does not download a model.

## Start here

| File | What it does |
| --- | --- |
| `CONFIG.bat` | Opens the profile window. Compile and Start are two pages. Each run replaces `profile-configuration\config.log`. |
| `CLEAN.bat` | Deletes leftover repo `build-*` and `dist`, generated `BUILD-*.bat`, and `profile-configuration\out`. The saved output directory, git history, and model files stay. |
| `BUILD-<core>.bat` | Generated compile script for one engine core. Compiles into the output directory, then stages `<output>\engines\<core>`. |

```bat
CONFIG.bat
BUILD-q4-lite.bat
```

On the Compile page, pick an engine and generate its `BUILD-<core>.bat`. The window explains the
core and each compile field. Qwen4-35B-A3B uses `q4-lite`. `q4-mid`, `q4-deep`, and `q4-big` are
other compiled shapes; details are in [docs/PORTABLE.md](docs/PORTABLE.md#cores). Flash-Next and
Qwen4 have **Also compile vision**. Leave it `OFF` to compile only the model core. Set it
`ON` to also write and compile `BUILD-vision.bat`. If you start Flash-Next or Qwen4 later with an
mmproj path and the picture reader is missing, the Start check writes `BUILD-vision.bat` and asks
you to run it. Other engines read pictures with their own flags.
Several cores can sit in the output directory at once. Shared files stay at the root. Each model
keeps its own folder:

```
<output>\
  ENV.bat
  build-q4-lite\
  engines\
    q4-lite\
    vision\
    flash-next\
  serve\
  tools\
  strata_control\
  web\
  portable\
  chats\
  ui.json
  START.bat
  .venv\
  state\
  cache\
  tmp\
  models\
    MyModel\
      START.bat
      START-ENGINE.bat
      START-OFFLINE.bat
      START-TEXT.bat          (only when this start set mmproj)
      config.json
      chat-defaults.json
      tokenizer\
      prepare\
```

On the Start page, set the output directory and the model path. The window lists the engines
staged in that output directory. A model folder or GGUF header picks the matching core and fills
CUDA arch from that core's `BUILD.json`. Then generate the start bats. Start generation copies the
runtime into that folder and creates the uv environment there. The copied `serve` folder does not
include the official chat page. The window stays usable while that runs. When it finishes, a
dialog names `<output>\START.bat`. That bat checks each staged engine, prints the type and version, opens the portable page, and does not load a model. Models has Load, Stop, Add model, and Delete.
Add model uses a backend already compiled into that output folder and writes the same start files as CONFIG. Delete removes `<output>\models\<label>` only. The GGUF and mmproj stay where they are.
Chat shows the loaded model, streams replies, and shows a context ring with live tok/s. Models shows a measured
model's average decode tok/s. Each model's Setting page holds load, mmproj, context, Chat, and Sampling.
Qwen4 and NemoChonk also keep MTP on that Load page.
Skills is its own page and is shared by every model. Each skill is a folder under `<output>\skills` with a `SKILL.md` file. Add from folder copies that kind of folder. An enabled skill is added to every Chat system prompt. Chat can also pick an existing skill for the current conversation; after send, that skill stays on for later turns in that conversation. When write tools are allowed, Chat also appends the tool workspace and write folders to that prompt. Chat shows the names of the skills that are on for this conversation. Settings lists Environment, Display, Tools, and About. Tools can read the workspace and write only the listed folders inside that workspace. An empty write list uses `tool-out` in the tool workspace. Program files stay blocked. About shows page version 1.1.0 and the backends confirmed at start.
The API page shows `/inference/v1` and can turn on a random API key. Load and switch output stays in
the `START.bat` window. The page sources stay in `profile-configuration/web`. Official
`terminal/serve/web` is not used. Each model's `START.bat` still loads that model with the engine `--serve`
line protocol. If this start set an mmproj path, generation also writes `START-TEXT.bat`. That
bat keeps the same settings and does not load mmproj.

The Start page checks compile settings only. It does not open the model. If the staged core does
not match, start-script generation stops and names the `BUILD-<core>.bat` to run again.

If the engine or the output directory is missing, start stops and says so. It does not fall back to `setup.py`.

`START-HERE.bat` is not on this branch. Official source install stays on `main`.

## Call examples

Qwen4-35B-A3B needs the `q4-lite` core. A `flash_next` engine cannot load that geometry.

```bat
CONFIG.bat
BUILD-q4-lite.bat
```

To read pictures on Flash-Next or Qwen4, set **Also compile vision** to `ON` before generating the
model bat, or run `BUILD-vision.bat` after the Start check asks for it. Glimmer and NemoChonk
take the mmproj file on their own launcher.

Then on the Start page, set an output directory outside the repo, set the model folder, GGUF, or
any shard of a split GGUF, context `128k`, `256k`, or `1M`, and generate the start files. Each
model's Setting page can change that context later with the same sizes.
A split set must have every shard beside the chosen file. For Qwen4, the start config points
`--ple-gguf` at the shard that holds the PLE table.

```bat
E:\Strata-out\START.bat
```

mmproj is optional. Leave the mmproj path empty for a text-only start. Set the mmproj path to
enable pictures. Generation then also writes `START-TEXT.bat`, which keeps the same settings and
does not load mmproj. A chat template next to the model, or inside the GGUF, is copied into
`<output>\models\<label>\tokenizer`.

Copy the output directory and start it there:

```bat
xcopy /e /i /y E:\Strata-out F:\Strata-out
F:\Strata-out\START.bat
```

If you later move the GGUF or mmproj, edit the paths in `<output>\models\<label>\config.json` and
`<output>\models\<label>\START-ENGINE.bat`. The program files stay inside the output directory.

## Chat start

`<output>\START.bat` starts the portable host on `127.0.0.1`, checks each staged engine with
`--version`, writes the result to About, and opens the page. It does not load
a model. Models lists the generated models in that output folder. Load starts that model's
`config.json` and `chat-defaults.json`. Stop unloads it. Add model can pick a staged backend
and a local model file; generation writes `<output>\models\<label>` the same way CONFIG Start does.
Delete on a row needs a second click. If that model is loaded, Delete stops it first. Delete
removes only `<output>\models\<label>`. The source GGUF and mmproj stay. Chat shows the loaded model and cannot
switch it. Replies stream in. Drop files on Chat to attach them. A turn sends the system prompt, then that turn's files, then that turn's text. Remove a pending attachment,
and click a picture or file to preview it. Edit a user message in its bubble. Thinking stays collapsed until opened. Sent pictures and files stay
visible in history. Chat renders markdown tables and formulas. Click the model name to change
Chat and Sampling values; leaving that panel saves them. Temperature, Top P, and Top K default
to 1, 0.95, and 20. Other Setting fields use the model default when empty. Chat font size is on the Chat page. Chat history stays in `<output>\chats`
and is shared by every model. A live reply stays in memory and is written to disk about once a second, then again when the reply ends. Chat shows a context ring and live tok/s. Each model's Setting page holds load,
Chat, and Sampling. Skills is its own page and is shared by every model. Each skill is a folder with `SKILL.md`. Chat can add an existing skill for the current conversation. Chat shows the names of the skills that are on for this conversation. Settings lists Environment, Display, Tools, and About. Tools can read the workspace and write only the listed folders inside that workspace. An empty write list uses `tool-out` in the tool workspace. About shows
page version 1.1.0, the backends confirmed at start, and links to this repo. External clients use `http://127.0.0.1:<port>/inference/v1`. Those calls use the request fields only. API requests and replies use UTF-8. `/props` names the loaded model in `model`. The API page can require a key for those clients. The official
chat page is not used. Load output stays in the `START.bat` window.

## Engine start

The engine `--serve` flag talks a stdin/stdout line protocol. A model's `START.bat` starts that
protocol. It does not start `serve\server.py` and it does not open the official chat page.

The JSON config is `<output>\models\<label>\config.json`. Its `args` do not include `--serve`;
the start bat adds that flag. A vision section is written when vision is on and an mmproj
file is set. `config-text.json` is the same start without that vision section.

Tokenizer extract and Qwen4 prepare use the uv virtual environment in `<output>\.venv`. Staging a
core or generating start files creates that environment with uv and installs `requirements.txt`
into it. The first stage needs uv on the PC. The target PC should use the same Python version
the venv was made with.

## Environment

`<output>\ENV.bat` sets `STRATA_PORTABLE_ROOT` to the output folder itself. Logs, cache, temp
files, and config stay there. A model path or mmproj path outside the output directory is allowed.

Details: [docs/PORTABLE.md](docs/PORTABLE.md).
File-level changes versus `main`: [docs/PORTABLE_CHANGES.md](docs/PORTABLE_CHANGES.md).

## Network

This branch does **not** block the network by default. There is no telemetry. Model files must
already be on disk; the profile app does not download them.

The first engine stage may use the network so uv can install Python packages into `<output>\.venv`.
After that, a normal engine start stays local unless you point a client at an outside service.

Optional offline start sets `STRATA_NO_ACQUIRE=1`, `STRATA_NO_AUTO_UPDATE=1`,
`STRATA_UPDATE_CHECK=0`, and `STRATA_FEED_MODELS=0`. The evaluation is in
[docs/PORTABLE.md](docs/PORTABLE.md#network).

## Official Strata

For the app, the Terminal installer, models, and hardware, read [README.official.md](README.official.md)
and [docs/INSTALL.md](docs/INSTALL.md).
