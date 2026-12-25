# Portable source branch

This page is the spec for the `portable` branch. The cover page is [README.md](../README.md).
The file-level change list is [PORTABLE_CHANGES.md](PORTABLE_CHANGES.md). Official install docs
stay on [INSTALL.md](INSTALL.md) and [SOURCE_INSTALL.md](SOURCE_INSTALL.md).

Checked on 2026-12-25. The tree is rebased onto official `main` 0.2.42 / engine 0.1.94
(`64056e7d`). Engine sources match that official commit. Model support follows official `main`.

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
  build-<core>/                      compile objects
  engines/<core>/                    staged exe, CUDA DLLs, BUILD.json
  serve/, tools/, strata_control/, data/
  .venv/                             uv virtual environment for HTTP
  state/, cache/, tmp/, config/      shared runtime state
  models/<label>/                    one folder per model
    START.bat                        HTTP start; pictures on when mmproj was set
    START-ENGINE.bat
    START-OFFLINE.bat
    START-TEXT.bat                   same settings, no mmproj; only when mmproj was set
    START-TEXT-ENGINE.bat
    START-TEXT-OFFLINE.bat
    config.json                      relative engine paths; absolute model and mmproj paths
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
- `hy4` (`strata-hy4`)
- `ling32` (`strata-ling32`)
- `nemochonk` (`strata-nemochonk`)
- `glimmer` (`strata-glimmer`)
- `dsv41` (`strata-dsv41`)

A Qwen4 GGUF needs `q4-lite`. The shape comments live in
`engine/include/strata/core/geometries/*.hpp`.

A core whose start fields include mmproj can also compile the `vision` core. The Compile page
shows **Also compile vision** for those cores. `OFF` is the default and compiles only the model
core. `ON` also writes `BUILD-vision.bat`, and running the model BUILD bat compiles the picture
reader if `<output>\engines\vision\strata-vision.exe` is missing. You can still pick `vision` on the
Compile page and run `BUILD-vision.bat` by itself.

If a start profile sets an mmproj path and the picture reader is missing, the Start check names
`BUILD-vision.bat`, writes that bat when needed, and asks you to run it. Text-only start does
not need the picture reader.

## Compile options

| Field | Meaning |
| --- | --- |
| CUDA architecture | Compute capability of the card that will run the core. `75` is RTX 20 and TITAN RTX. `86` is RTX 30. `89` is RTX 40. `120` is RTX 50. Default on the planning PC is `75`. |
| CUDA toolkit | Pinned to 13.5. `CUDA_PATH` on the planning PC still points at 12.6, so the BUILD bat sets 13.5 itself. |
| Visual Studio | 2022. The BUILD bat calls `vcvars64.bat` from Build Tools or Community. |
| Build type | Release, the optimized engine. |
| Build tests | `OFF` builds only the engine program. `ON` also builds the engine test suite. |
| Also compile vision | Shown for a core that can use mmproj. `OFF` compiles only that core. `ON` also compiles the picture reader. |

The CMake flags for the chosen core are added by the generator. You do not type them.

## Start flow

1. `CONFIG.bat` opens the profile app. Each run replaces `profile-configuration\config.log`.
2. Set an output directory outside the repo and save it. The Compile page and the Start page
   both show this field.
3. The Compile page writes `BUILD-<core>.bat` in the repo root.
4. Running that bat compiles into `<output>\build-<core>` and stages `<output>\engines\<core>`.
5. The Start page reads the staged engines in the output directory and, when a model path is set,
   the GGUF header. It fills the engine core and CUDA arch from that. The check still compares
   `BUILD.json` only. Start then copies the serve runtime into the output
   directory, creates `<output>\.venv`, then writes `<output>\models\<label>\START.bat`
   and the engine-only and offline copies. Start generation runs off the window thread, so the
   profile window stays usable while tokenizer extract and Qwen4 prepare run. When it finishes,
   a dialog names the start bat and the HTTP port.
6. Run the start bat from `<output>\models\<label>`. That start does not need the checkout.

If an older compile staged engines in `<checkout>\dist`, start generation copies those engine
folders into the output directory when they are missing there.

The profile app does not download a model. If the path is missing, start generation stops.

The HTTP default port is saved in `profile-configuration\settings.json`. The first value is
`8080`. Change it on the Start page when that port is already in use. If the saved default is
busy, the Port field for this start moves to the next free port. **Find free port** does the
same from the current Port value.

Context `32k` is 32768 tokens. Context `128k` is 131072 tokens (1K = 1024).

Default engine args for a non-Qwen4 file:

```
--native <model-path> --max-context <tokens> --prefill auto
```

`--serve` is added by the engine-only script, and by `serve/server.py` for HTTP. Do not put
`--serve` in the JSON `args`.

For a Qwen4 GGUF, start generation runs the local split, pack, expert-profile, and optional MTP
runtime tools. Those outputs stay under `<output>\models\<label>\prepare`. A split GGUF may be given
as the folder, shard 1, or any other shard. Start generation finds every `-0000N-of-0000M.gguf`
sibling, uses shard 1 for split, pack, MTP, and the tokenizer, and writes `--ple-gguf` to the
shard that holds `per_layer_token_embd.weight`. A missing sibling stops generation. A single-file
GGUF stays the PLE file when that file holds the table. Nothing is downloaded.

Shared files stay at the output root: engines, the uv environment, serve runtime, cache, and
`ENV.bat`. Each model keeps its own folder under `<output>\models\<label>`, with that model's
start bats, configs, tokenizer, and Qwen4 prepare cache.

mmproj is optional for a model that can read pictures. Leave the mmproj path empty for a
text-only start. Set the mmproj path to write the vision section, and start generation also
writes `START-TEXT.bat` plus its engine and offline copies. Those text bats keep the same
context, port, and other start fields, and they do not load mmproj, so they use less VRAM.
A chat template next to the model is copied into that model's tokenizer folder. A GGUF extract
already writes that file when the model carries a template.

A GGUF can yield a tokenizer with `terminal/tools/strata_tokenizer.py`. HTTP needs
`tokenizer/vocab.json`. A non-GGUF file needs that tokenizer already present. Start generation
uses the official tokenizer rules. A GGUF whose `tokenizer.ggml.pre` name is not one of those
rules stops generation.

The first stage or start creates `<output>\.venv` with uv and installs `terminal/requirements.txt`
into that environment. That is not `setup.py`. HTTP start uses `<output>\.venv\Scripts\python.exe`.
The copied folder needs the same Python version the venv was made with.

## Core check

The Start page fills the engine from the output directory and the model header, then compares
compile settings only:

- `<output>\engines\<core>\BUILD.json` exists
- geometry, program, CUDA arch, and vision reader match the start profile
- the required exe files are present
- the picture reader is required only when vision is on and an mmproj path is set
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
| `PIP_CACHE_DIR` | `<root>\cache\pip` | pip's own cache |
| `PYTHONNOUSERSITE` | `1` | unset |
| `TEMP` / `TMP` | `<root>\tmp` for this process | the system temp folder |

`state_base()` is `<root>\state` when the portable root is set. Runtime, tuning, and time-skip
then follow that folder unless their own `STRATA_*` variable is set.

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

There is no telemetry. See [SAFETY.md](SAFETY.md).

| Host | When it is used on this branch | Existing switch |
| --- | --- | --- |
| PyPI | First engine stage or start, if `<output>\.venv` still needs `requirements.txt` | Use an already filled `.venv` |
| huggingface.co / modelscope.cn | Not used by the portable start scripts. You supply the model file. | Do not run `setup.py` or `strata launch` |
| GitHub Releases | Not used by CONFIG, BUILD, or start | Do not run the official updater |

This stage does **not** block the network by default. A first uv install can still reach PyPI.

Optional offline HTTP start (`START-OFFLINE.bat` or `START-TEXT-OFFLINE.bat`) sets:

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

## Rebase onto `main`

This tree is rebased onto official `main` 0.2.42 / engine 0.1.94 (`64056e7d`).
Replay later rebases with [`.cursor/skills/portable-build/SKILL.md`](../.cursor/skills/portable-build/SKILL.md)
and the module list in [`.cursor/skills/portable-build/modules.md`](../.cursor/skills/portable-build/modules.md).

1. Keep `README.official.md` as the official cover. If `main` changed `README.md`, copy that
   new text into `README.official.md`. Keep this branch's portable `README.md`.
2. Keep `docs/PORTABLE.md` and `docs/PORTABLE_CHANGES.md`.
3. Re-apply `STRATA_PORTABLE_ROOT` handling in:
   - `terminal/strata_control/paths.py` (`state_base`)
   - `terminal/setup.py` (`settings_path`, `data_folder`, `data_folder_in_place`)
   - `terminal/strata_control/discovery.py` (`own_settings_file`, `data_dir`)
   - `terminal/strata_control/private_files.py` (portable root is a user-owned folder)
   - `terminal/strata_control/engine_component.py` (`components_dir`)
   - `terminal/strata_control/profiles.py` (`profile_dir`)
   - `terminal/strata_cli/connections.py` (`connection_dir`)
   - `terminal/serve/server.py` (rocBLAS cache)
   - matching copies: `terminal/strata_cli/handover.py`, `terminal/tools/strata_mcp.py`
4. Re-add `CLEAN.bat`, `CONFIG.bat`, and `profile-configuration/`. Keep generated `BUILD-*.bat`
   out of git. Do not restore `PORTABLE-*.bat`, `START-HERE.bat`, or `UPDATE.bat` on this branch.
5. Point tests that read the official cover at `README.official.md`. Skip tests that need
   `START-HERE.bat` or `UPDATE.bat` when those files are absent.
6. Confirm that with `STRATA_PORTABLE_ROOT` unset, settings, data, components, state, profiles,
   and cache still use the `main` defaults.
7. Run only the short portable tests named in the skill. Do not run the long
   `python tools/check` completeness suite unless asked.
