# Portable source branch

This page is the spec for the `portable` branch. The cover page is [README.md](../README.md).
The file-level change list is [PORTABLE_CHANGES.md](PORTABLE_CHANGES.md). Official install docs
stay on [INSTALL.md](INSTALL.md) and [SOURCE_INSTALL.md](SOURCE_INSTALL.md).

The branch keeps a source checkout, a locally built engine, and a copyable `dist` folder. It does
not ship the Tauri app or the NSIS installer, and it does not run `setup.py`.

## Goal

Start a local model the same way a command-line engine starts: the built exe, the model path, and
the engine flags. MAKE writes a complete `dist` folder that you can copy. Start scripts inside
`dist` keep the program, logs, cache, and temp files in that folder. Model and mmproj paths may
stay outside `dist`.

Keep every Strata-owned write from that start under one root when `STRATA_PORTABLE_ROOT` is set.
Leave the default paths of `main` unchanged when that variable is unset.

Default checkout data root on the planning PC: `F:\Strata-portable` (sibling of the checkout, not
in git). The copyable program folder is `<checkout>\dist`.

## Layout

```
<checkout>/build-portable-sm75/out/
  strata.exe
  strata-vision.exe
  cublas64_13.dll, cublasLt64_13.dll, cudart64_13.dll
<checkout>/dist/
  START.bat                      HTTP start, confined to dist
  START-ENGINE.bat               engine --serve only
  START-OFFLINE.bat
  ENV.bat                        STRATA_PORTABLE_ROOT = this dist folder
  engine/                        staged runtime files
  serve/, tools/, strata_control/, data/
  tokenizer/                     extracted from a local GGUF; chat_template.jinja when present
  config/run.json                relative engine paths; absolute model and mmproj paths
  site-packages/                 Python packages for HTTP
  state/, cache/, tmp/
```

Compile folders still hold objects. MAKE copies only the runtime files. Model files stay wherever
you pass them. They are not copied into `dist`.

## Start flow

1. `PORTABLE-BUILD.bat` writes `build-portable-sm75\out\strata.exe` and `strata-vision.exe`.
2. `PORTABLE-MAKE-RUN.bat <model-path>` writes `<checkout>\dist`.
3. `PORTABLE-START.bat` runs `dist\START.bat`.
4. `PORTABLE-START.bat --engine` runs `dist\START-ENGINE.bat`.

After a copy, run `START.bat` from inside the copied folder. That start does not need the checkout.

`PORTABLE-MAKE-RUN.bat` does not download a model. If the path is missing, it stops.

Default engine args:

```
--native <model-path> --max-context 32768 --prefill auto
```

`--serve` is added by the engine-only script, and by `serve/server.py` for HTTP. Do not put
`--serve` in the JSON `args`.

`--mmproj` sets the vision section. If one `*mmproj*.gguf` sits next to the model, MAKE uses it.
`--chat-template` copies a Jinja file into `dist\tokenizer\chat_template.jinja`. A GGUF extract
already writes that file when the model carries a template.

A GGUF can yield a tokenizer with `terminal/tools/strata_tokenizer.py`. HTTP needs
`tokenizer/vocab.json`. A non-GGUF file needs that tokenizer already present.

The first MAKE-RUN may create `terminal\.venv` and install `terminal/requirements.txt` into the
venv and into `dist\site-packages`. That is not `setup.py`. HTTP on the copied folder needs
64-bit Python 3.10 or newer of the same version MAKE used.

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
| `STRATA_PORTABLE_ENGINE` | unset; MAKE-RUN then uses `build-portable-sm75\out\strata.exe` | unset |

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
- `START-HERE.bat` is not changed.
- `setup.py` is not the portable start path.

## Difference from `main`

On `main`, source setup writes a run config after it fetches an engine and a model.

On this branch, the engine is the staged `build-portable-sm75\out\strata.exe`, the model path is
the one you pass, and MAKE-RUN writes the copyable `dist` folder. `setup.py` is not called.

## Network

There is no telemetry. See [SAFETY.md](SAFETY.md).

| Host | When it is used on this branch | Existing switch |
| --- | --- | --- |
| PyPI | First MAKE-RUN, if `terminal\.venv` still needs `requirements.txt` | Use an already made venv |
| huggingface.co / modelscope.cn | Not used by the portable start scripts. You supply the model file. | Do not run `setup.py` or `strata launch` |
| GitHub Releases | Not used by MAKE-RUN or START | Do not run the official updater |

This stage does **not** block the network by default. A first venv install can still reach PyPI.

Optional offline HTTP start (`PORTABLE-START-OFFLINE.bat`) sets:

- `STRATA_NO_ACQUIRE=1`
- `STRATA_NO_AUTO_UPDATE=1`
- `STRATA_UPDATE_CHECK=0`
- `STRATA_FEED_MODELS=0`

## Planning PC check

Recorded during planning, then the engine was built on that PC.

- GPU: NVIDIA TITAN RTX 24 GB, driver 621.47, `sm_75`. CUDA 13 supports this card.
- RAM: about 128 GB.
- Python 3.13.9 at `C:\Python313`.
- Visual Studio 2022 Build Tools / Community; `vcvars64.bat` present.
- CMake 4.3.1, Ninja 1.13.
- `nvcc` is CUDA 13.5. `CUDA_PATH` still points at v12.6. A build must pin `CUDA_PATH` and
  `STRATA_NVCC` to v13.5.
- Disk: C: about 49 GB free, F: about 484 GB free. Models and large caches must not go on C:.
- Built engine: `build-portable-sm75\strata.exe`. MAKE copies the staged runtime files from
  `build-portable-sm75\out` into `dist\engine`.

## Rebase onto `main`

Replay these branch patches after a rebase:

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
4. Re-add `PORTABLE-ENV.bat`, `PORTABLE-MAKE-RUN.bat`, `terminal/tools/portable_make_run.py`,
   and the other `PORTABLE-*.bat` files. Do not restore `PORTABLE-SETUP.bat`. Do not edit
   `START-HERE.bat`.
5. Point tests that read the official cover at `README.official.md`.
6. Confirm that with `STRATA_PORTABLE_ROOT` unset, settings, data, components, state, profiles,
   and cache still use the `main` defaults.
