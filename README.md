# Strata portable branch

This is the **`portable`** branch of Strata. It is a source checkout of the Terminal and the serve
process. It is not the desktop app, and it is not the official installer.

The official cover of `main` is kept as [README.official.md](README.official.md). Translations of that
cover stay in [docs/lang/](docs/lang/).

## What this branch does

When `STRATA_PORTABLE_ROOT` is set, Strata writes its own files under that one folder: settings,
models, engines, runtime state, and cache. When the variable is unset, paths stay the same as on
`main`.

The default portable root on the planning PC is `F:\Strata-portable`, next to the checkout. That
folder is not in git.

This branch does **not** run `install.ps1`, the NSIS installer, or the Tauri app. It does not write
uninstall entries, start-with-Windows entries, or the user PATH. It does not install Python for you.

## Start here

Use the `PORTABLE-*.bat` files in the source folder. They never call the official installer.

| File | What it does |
| --- | --- |
| `PORTABLE-CHECK.bat` | Checks Python, disk, optional build tools, and CUDA 13.5. Prints the root. Changes nothing. |
| `PORTABLE-SETUP.bat` | Makes `terminal\.venv` and runs the checkout's `setup.py` with `--data-dir` under the portable root. |
| `PORTABLE-START.bat` | Sets the portable environment and starts a model that is already set up. |
| `PORTABLE-BUILD.bat` | Optional. Builds with CUDA 13.5, Visual Studio 2022, and `sm_75`. |
| `PORTABLE-START-OFFLINE.bat` | Same start, with the offline switches below. Daily start still allows a download you ask for. |

If the virtual environment or the model is missing, start stops and says so. It does not fall back
to `START-HERE.bat`.

`START-HERE.bat` is unchanged. It is still the mainline source installer.

## Environment

Set `STRATA_PORTABLE_ROOT` to the data root. A dedicated `STRATA_*` variable still wins for its own
path.

The launcher also sets the existing variables (`STRATA_SETTINGS_FILE`, `STRATA_COMPONENTS_DIR`,
`STRATA_INSTALL_DIR`, `STRATA_RUNTIME_DIR`, profile and preset folders, `STRATA_HOME`,
`PIP_CACHE_DIR`, `PYTHONNOUSERSITE=1`). `TEMP` and `TMP` change only for that process.

Details, the folder tree, and the full variable table: [docs/PORTABLE.md](docs/PORTABLE.md).
File-level changes versus `main`: [docs/PORTABLE_CHANGES.md](docs/PORTABLE_CHANGES.md).

## Network

This branch does **not** block the network by default. There is no telemetry. Hugging Face and
ModelScope are used when you install a model. A few quiet checks can still run: `strata launch`
may update a model-shape engine, and the launch monitor may read the update feed once a day.

Optional offline start sets `STRATA_NO_ACQUIRE=1`, `STRATA_NO_AUTO_UPDATE=1`,
`STRATA_UPDATE_CHECK=0`, and `STRATA_FEED_MODELS=0`. The evaluation is in
[docs/PORTABLE.md](docs/PORTABLE.md#network).

## Official Strata

For the app, the Terminal installer, models, and hardware, read [README.official.md](README.official.md)
and [docs/INSTALL.md](docs/INSTALL.md).
