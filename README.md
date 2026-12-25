# Strata portable branch

This is the **`portable`** branch of Strata. It builds CUDA engine cores from this checkout and
starts a local model from a copyable output folder outside the repo. It is not the desktop app,
and it is not the official installer.

The official cover of `main` is kept as [README.official.md](README.official.md). Translations of that
cover stay in [docs/lang/](docs/lang/).

## What this branch does

The engine is a command-line program. `CONFIG.bat` opens a local profile window. That window writes
compile scripts in this folder. Compile objects, staged engines, the uv environment, and start
scripts go in the output directory you choose. That folder must be outside the repo.

Copy the output directory to another folder or another PC. Run the start scripts from
`<output>\release`. The program keeps its writes inside the output directory. Model files may stay
in another folder; those paths are the only outside paths the start scripts use.

This branch does **not** run `setup.py`, `install.ps1`, the NSIS installer, or the Tauri app. It
does not write uninstall entries, start-with-Windows entries, or the user PATH. It does not
install Python for you, and it does not download a model.

## Start here

| File | What it does |
| --- | --- |
| `CONFIG.bat` | Opens the profile window. Compile and Start are two pages. |
| `CLEAN.bat` | Deletes leftover repo `build-*` and `dist`, generated `BUILD-*.bat`, and `profile-configuration\out`. The saved output directory, git history, and model files stay. |
| `BUILD-<core>.bat` | Generated compile script for one engine core. Compiles into the output directory, then stages `<output>\engines\<core>`. |

```bat
CONFIG.bat
BUILD-q4-lite.bat
```

On the Compile page, pick an engine and generate its `BUILD-<core>.bat`. The window explains the
core and each compile field. Qwen4-35B-A3B uses `q4-lite`. `q4-mid`, `q4-deep`, and `q4-big` are
other compiled shapes; details are in [docs/PORTABLE.md](docs/PORTABLE.md#cores). A core that can
use mmproj has **Also compile vision**. Leave it `OFF` to compile only the model core. Set it
`ON` to also write and compile `BUILD-vision.bat`. If you start later with an mmproj path and the
picture reader is missing, the Start check writes `BUILD-vision.bat` and asks you to run it.
Several cores can sit in the output directory at once:

```
<output>\
  build-q4-lite\
  engines\
    q4-lite\
    vision\
    flash-next\
  release\
    START-<label>.bat
    START-<label>-ENGINE.bat
    START-<label>-OFFLINE.bat
    ENV.bat
  serve\
  tools\
  strata_control\
  tokenizer\
  config\
  .venv\
  state\
  cache\
  tmp\
```

On the Start page, set the output directory, pick a staged core, set the model path and the other
start fields, then generate the start bats. Start generation copies the serve runtime into that
folder and creates the uv environment there. The window stays usable while that runs. When it
finishes, a dialog names the start bat to run. `START-<label>.bat` talks HTTP on
`http://127.0.0.1:8080` unless you change the port. The Start page can save another default port,
because `8080` is often already in use. `START-<label>-ENGINE.bat` loads the model with the engine
`--serve` line protocol. That is not the HTTP API.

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

To read pictures, set **Also compile vision** to `ON` before generating the model bat, or run
`BUILD-vision.bat` after the Start check asks for it.

Then on the Start page, set an output directory outside the repo, set the model folder or GGUF,
context `128k` if you want 131072 tokens, and generate the start files.

```bat
E:\Strata-out\release\START-MyModel.bat
```

mmproj is optional. Leave the mmproj path empty for a text-only start. Set the mmproj path to
enable pictures. A chat template next to the model, or inside the GGUF, is copied into
`<output>\tokenizer`.

Copy the output directory and start it there:

```bat
xcopy /e /i /y E:\Strata-out F:\Strata-out
F:\Strata-out\release\START-MyModel.bat
```

If you later move the GGUF or mmproj, edit the paths in `<output>\config\<label>.json` and
`<output>\release\START-<label>-ENGINE.bat`. The program files stay inside the output directory.

## HTTP and the engine

The engine `--serve` flag talks a stdin/stdout line protocol. Chat clients and
`http://127.0.0.1:8080` need `serve\server.py`, which starts the engine and speaks
OpenAI- and Anthropic-compatible HTTP.

The JSON config is `<output>\config\<label>.json`. Its `args` do not include `--serve`;
`serve\server.py` adds that flag. A vision section is written when vision is on and an mmproj
file is set.

HTTP uses the uv virtual environment in `<output>\.venv`. Staging a core or generating start files
creates that environment with uv and installs `requirements.txt` into it. The first stage needs uv
on the PC. The target PC should use the same Python version the venv was made with.

## Environment

`<output>\release\ENV.bat` sets `STRATA_PORTABLE_ROOT` to the output folder itself. Logs, cache, temp
files, and config stay there. A model path or mmproj path outside the output directory is allowed.

Details: [docs/PORTABLE.md](docs/PORTABLE.md).
File-level changes versus `main`: [docs/PORTABLE_CHANGES.md](docs/PORTABLE_CHANGES.md).

## Network

This branch does **not** block the network by default. There is no telemetry. Model files must
already be on disk; the profile app does not download them.

The first engine stage may use the network so uv can install Python packages into `<output>\.venv`.
After that, a normal HTTP start stays local unless you point a client at an outside service.

Optional offline HTTP start sets `STRATA_NO_ACQUIRE=1`, `STRATA_NO_AUTO_UPDATE=1`,
`STRATA_UPDATE_CHECK=0`, and `STRATA_FEED_MODELS=0`. The evaluation is in
[docs/PORTABLE.md](docs/PORTABLE.md#network).

## Official Strata

For the app, the Terminal installer, models, and hardware, read [README.official.md](README.official.md)
and [docs/INSTALL.md](docs/INSTALL.md).
