# Portable source branch

This page is the spec for the `portable` branch. The cover page is [README.md](../README.md).
The file-level change list is [PORTABLE_CHANGES.md](PORTABLE_CHANGES.md). Official install docs
stay on [INSTALL.md](INSTALL.md) and [SOURCE_INSTALL.md](SOURCE_INSTALL.md).

The branch keeps a source checkout plus the Terminal and `serve`. It does not ship the Tauri app
or the NSIS installer.

## Goal

Keep every Strata-owned write under one root when `STRATA_PORTABLE_ROOT` is set. Leave the
default paths of `main` unchanged when that variable is unset.

Default root on the planning PC: `F:\Strata-portable` (sibling of the checkout, not in git).

## Layout

```
<STRATA_PORTABLE_ROOT>/
  data/           models, packs, MTP
  config/         settings.json, profiles, presets, launch-presets, connections
  components/     engines and Control packages
  state/          runtime, tuning, time-skip, logs
  cache/          pip and rocBLAS
  tmp/            TEMP/TMP for this process only
```

The checkout keeps `terminal/.venv`. Model files do not go on a small system drive.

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

- Portable mode is not the default.
- Hugging Face / ModelScope download policy is unchanged.
- No Tauri WebView2 user folder, and no zero-dependency standalone exe.
- Python, CUDA, and Visual Studio stay where they are installed.
- Official `README.md` is renamed to `README.official.md`, not deleted.
- `docs/lang/` translations are not rewritten.
- `START-HERE.bat` is not changed.

## Difference from `main`

On `main`, source setup still writes `%APPDATA%\Strata\settings.json`. `setup.py`
`settings_path()` reads `STRATA_SETTINGS_FILE` and does not read `STRATA_DATA_DIR`.

On this branch, those defaults stay until `STRATA_PORTABLE_ROOT` is set. Then settings, data,
components, state, profiles, and cache resolve under the root.

## Network

There is no telemetry. See [SAFETY.md](SAFETY.md).

| Host | When it is used | Existing switch |
| --- | --- | --- |
| huggingface.co (or `HF_ENDPOINT`) | You install a model, picture reader, or MTP layer | Do not start the install. `STRATA_NO_ACQUIRE=1` refuses downloads. |
| modelscope.cn / modelscope.ai | Same install, when the download-source setting or `--source modelscope` chooses it | Same as Hugging Face |
| GitHub Releases of Niko1221/Strata | You install or update an engine; `strata launch` may auto-update a model-shape engine; the launch monitor may read the signed feed once a day | `STRATA_NO_AUTO_UPDATE=1`, `STRATA_UPDATE_CHECK=0` |
| GitHub (source build extras) | A source setup that fetches llama.cpp or similar helpers | Do not run that setup step |
| PyPI | First `setup.py` / venv package install | Use an already made `terminal/.venv` |

This stage does **not** block the network by default. A normal start should still let you
download a model you asked for. Blocking by default would also hide the daily feed check and
shape-engine updates that `main` already documents.

Optional offline start (`PORTABLE-START-OFFLINE.bat`) sets:

- `STRATA_NO_ACQUIRE=1`
- `STRATA_NO_AUTO_UPDATE=1`
- `STRATA_UPDATE_CHECK=0`
- `STRATA_FEED_MODELS=0`

## Planning PC check

Recorded during planning, read-only. This is not a compile result.

- GPU: NVIDIA TITAN RTX 24 GB, driver 621.47, `sm_75`. CUDA 13 supports this card.
- RAM: about 128 GB.
- Python 3.13.9 at `C:\Python313`. The checkout had no `terminal\.venv`.
- Visual Studio 2022 Build Tools / Community; `vcvars64.bat` present.
- CMake 4.3.1, Ninja 1.13. Node 24.14.1 and Rust 1.99.1 are unused in this scope.
- `nvcc` is CUDA 13.5. `CUDA_PATH` still points at v12.6. A build must pin `CUDA_PATH` and
  `STRATA_NVCC` to v13.5.
- Disk: C: about 49 GB free, F: about 484 GB free. Models and large caches must not go on C:.
- No `%LOCALAPPDATA%\Strata`, `%APPDATA%\Strata`, `~\.strata`, or `F:\Strata-data` yet.

A later build on that PC must configure and compile with CUDA 13.5 and `sm_75`. Toolkit version
detection alone is not a successful build.

The Linux cloud checkout used to write this branch did not re-run that Windows hardware check.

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
4. Re-add `PORTABLE-ENV.bat` and `PORTABLE-*.bat`. Do not edit `START-HERE.bat`.
5. Point tests that read the official cover at `README.official.md`.
6. Confirm that with `STRATA_PORTABLE_ROOT` unset, settings, data, components, state, profiles,
   and cache still use the `main` defaults.
