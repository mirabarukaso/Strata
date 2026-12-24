# Strata portable branch

This is the **`portable`** branch of Strata. It builds `strata.exe` from this checkout and starts a
local model from a copyable `dist` folder. It is not the desktop app, and it is not the official installer.

The official cover of `main` is kept as [README.official.md](README.official.md). Translations of that
cover stay in [docs/lang/](docs/lang/).

## What this branch does

The engine is a command-line program, like llama.cpp. After the build, MAKE writes a complete `dist`
folder: the engine, the HTTP server files, the tokenizer, and start scripts.

Copy `dist` to another folder or another PC. Run `START.bat` from inside that folder. The program
keeps its writes inside `dist`. Model files may stay in another folder; those paths are the only
outside paths the start scripts use.

This branch does **not** run `setup.py`, `install.ps1`, the NSIS installer, or the Tauri app. It
does not write uninstall entries, start-with-Windows entries, or the user PATH. It does not
install Python for you, and it does not download a model.

## Start here

Use the `PORTABLE-*.bat` files in the source folder.

| File | What it does |
| --- | --- |
| `PORTABLE-CHECK.bat` | Checks Python, disk, optional build tools, CUDA 13.5, the staged engine, and `dist`. Changes nothing. |
| `PORTABLE-BUILD.bat` | Builds `strata.exe` and `strata-vision.exe`, then copies the runtime files to `build-portable-sm75\out`. |
| `PORTABLE-MAKE-RUN.bat` | Takes a local model path and writes the copyable `dist` folder. Does not download. |
| `PORTABLE-START.bat` | Starts `dist\START.bat`. `--engine` starts `dist\START-ENGINE.bat`. |
| `PORTABLE-START-OFFLINE.bat` | Same HTTP start, with the offline switches below. |

```bat
PORTABLE-CHECK.bat
PORTABLE-BUILD.bat
PORTABLE-MAKE-RUN.bat D:\models\MyModel.gguf
PORTABLE-START.bat
```

After MAKE, `dist` is the folder to copy:

```
dist\
  START.bat
  START-ENGINE.bat
  START-OFFLINE.bat
  ENV.bat
  README.txt
  engine\strata.exe
  engine\strata-vision.exe
  serve\
  tools\
  strata_control\
  tokenizer\
  config\run.json
  site-packages\
  state\
  cache\
  tmp\
```

`START.bat` talks HTTP on `http://127.0.0.1:8080`. `START-ENGINE.bat` loads the model with
`strata.exe --serve`. That is not the HTTP API.

If the engine or `dist` is missing, start stops and says so. It does not fall back to `setup.py`
or `START-HERE.bat`.

`START-HERE.bat` is unchanged. It is still the mainline source installer.

## Call examples

Text model:

```bat
PORTABLE-MAKE-RUN.bat D:\models\MyModel.gguf
dist\START.bat
```

Model with a picture file:

```bat
PORTABLE-MAKE-RUN.bat D:\models\MyModel.gguf --mmproj D:\models\mmproj-MyModel.gguf
dist\START.bat
```

If `mmproj*.gguf` sits next to the model, MAKE finds that one file. If there is more than one,
pass `--mmproj`.

Model with its own chat template:

```bat
PORTABLE-MAKE-RUN.bat D:\models\MyModel.gguf --chat-template D:\models\chat_template.jinja
dist\START.bat
```

A GGUF often already carries a chat template. MAKE extracts it into `dist\tokenizer\chat_template.jinja`.
`--chat-template` replaces that file. A `chat_template.jinja` next to the model is used when you
do not pass `--chat-template`.

Longer context, another port, and the engine line protocol:

```bat
PORTABLE-MAKE-RUN.bat D:\models\MyModel.gguf --mmproj D:\models\mmproj-MyModel.gguf --chat-template D:\models\chat_template.jinja --context 65536 --port 8090
dist\START-ENGINE.bat
```

Copy `dist` and start it there:

```bat
xcopy /e /i /y dist E:\Strata-dist
E:\Strata-dist\START.bat
```

If you later move the GGUF or mmproj, edit the paths in `dist\config\run.json` and
`dist\START-ENGINE.bat`. The program files stay inside `dist`.

## HTTP and the engine

`strata.exe --serve` talks a stdin/stdout line protocol. Chat clients and
`http://127.0.0.1:8080` need `serve\server.py`, which starts the engine and speaks
OpenAI- and Anthropic-compatible HTTP.

The JSON config is `dist\config\run.json`. Its `args` do not include `--serve`;
`serve\server.py` adds that flag. A vision section is written when an mmproj file is set.

HTTP needs 64-bit Python 3.10 or newer on the PC. MAKE copies the Python packages into
`dist\site-packages`. The target PC should use the same Python version that MAKE used.

## Environment

`dist\ENV.bat` sets `STRATA_PORTABLE_ROOT` to the `dist` folder itself. Logs, cache, temp files,
and config stay there. A model path or mmproj path outside `dist` is allowed.

The checkout launchers still use `F:\Strata-portable` for MAKE's own temp and pip cache.

Details: [docs/PORTABLE.md](docs/PORTABLE.md).
File-level changes versus `main`: [docs/PORTABLE_CHANGES.md](docs/PORTABLE_CHANGES.md).

## Network

This branch does **not** block the network by default. There is no telemetry. Model files must
already be on disk; the portable scripts do not download them.

The first `PORTABLE-MAKE-RUN.bat` may use the network to install Python packages into
`terminal\.venv` and `dist\site-packages`. After that, a normal HTTP start stays local unless you
point a client at an outside service.

Optional offline HTTP start sets `STRATA_NO_ACQUIRE=1`, `STRATA_NO_AUTO_UPDATE=1`,
`STRATA_UPDATE_CHECK=0`, and `STRATA_FEED_MODELS=0`. The evaluation is in
[docs/PORTABLE.md](docs/PORTABLE.md#network).

## Official Strata

For the app, the Terminal installer, models, and hardware, read [README.official.md](README.official.md)
and [docs/INSTALL.md](docs/INSTALL.md).
