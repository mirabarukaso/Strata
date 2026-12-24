"""Assemble a copyable dist from the built engine and a local model path. Does not download."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path


SKIP_DIR_NAMES = {
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    "fixtures",
    "vision",
    "trellis",
}
RUNTIME_ENGINE_FILES = (
    "strata.exe",
    "strata-vision.exe",
    "cublas64_13.dll",
    "cublasLt64_13.dll",
    "cudart64_13.dll",
)


def checkout_root() -> Path:
    return Path(__file__).resolve().parents[2]


def portable_root() -> Path:
    raw = (os.environ.get("STRATA_PORTABLE_ROOT") or "").strip()
    if raw:
        return Path(raw).expanduser().resolve()
    return checkout_root().parent / "Strata-portable"


def default_dist() -> Path:
    override = (os.environ.get("STRATA_PORTABLE_DIST") or "").strip()
    if override:
        return Path(override).expanduser().resolve()
    return checkout_root() / "dist"


def engine_stage() -> Path:
    override = (os.environ.get("STRATA_PORTABLE_ENGINE") or "").strip()
    if override:
        path = Path(override).expanduser().resolve()
        return path.parent if path.is_file() else path
    staged = checkout_root() / "build-portable-sm75" / "out"
    if (staged / "strata.exe").is_file():
        return staged
    return checkout_root() / "build-portable-sm75"


def slug(name: str) -> str:
    text = re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip("-._")
    return text or "model"


def resolve_model(path: Path) -> Path:
    path = path.expanduser().resolve()
    if path.is_file():
        return path
    if path.is_dir():
        shards = sorted(path.glob("*.gguf"))
        first = [p for p in shards if "00001-of-" in p.name.lower()]
        pick = first or [p for p in shards if "mmproj" not in p.name.lower()] or shards or sorted(path.glob("*.strata"))
        if pick:
            return pick[0].resolve()
    raise FileNotFoundError(f"model path not found: {path}")


def find_mmproj(model: Path, explicit: str | None) -> Path | None:
    if explicit:
        path = Path(explicit).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"mmproj not found: {path}")
        return path
    folder = model.parent
    hits = []
    for path in sorted(folder.glob("*.gguf")):
        if path.resolve() == model.resolve():
            continue
        if "mmproj" in path.name.lower():
            hits.append(path.resolve())
    if len(hits) > 1:
        names = ", ".join(p.name for p in hits)
        raise FileNotFoundError(f"more than one mmproj next to the model ({names}). Pass --mmproj.")
    return hits[0] if hits else None


def find_chat_template(model: Path, explicit: str | None) -> Path | None:
    if explicit:
        path = Path(explicit).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"chat template not found: {path}")
        return path
    for candidate in (
        model.parent / "chat_template.jinja",
        model.parent / "tokenizer" / "chat_template.jinja",
        model.with_suffix(".jinja"),
    ):
        if candidate.is_file():
            return candidate.resolve()
    return None


def extract_tokenizer(model: Path, dist: Path) -> Path:
    tok = dist / "tokenizer"
    if model.suffix.lower() != ".gguf":
        if (tok / "vocab.json").is_file():
            return tok
        raise FileNotFoundError(
            f"HTTP start needs a tokenizer, and {model.name} is not a GGUF. "
            "Pass a .gguf file, or copy tokenizer\\vocab.json into dist\\tokenizer."
        )
    tools = Path(__file__).resolve().parent
    if str(tools) not in sys.path:
        sys.path.insert(0, str(tools))
    import strata_tokenizer  # noqa: WPS433 - local extract, no download

    dist.mkdir(parents=True, exist_ok=True)
    if tok.exists():
        shutil.rmtree(tok)
    strata_tokenizer.extract(str(model), str(dist))
    if not (tok / "vocab.json").is_file():
        raise RuntimeError(f"tokenizer extract did not write {tok / 'vocab.json'}")
    return tok


def _skip_copy(directory: str, names: list[str]) -> set[str]:
    skipped = set()
    for name in names:
        if name in SKIP_DIR_NAMES or name.startswith("test_") or name.endswith(".pyc"):
            skipped.add(name)
        elif name.startswith("test") and name.endswith((".py", ".js")):
            skipped.add(name)
    return skipped


def copy_runtime_tree(src: Path, dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst, ignore=_skip_copy)


def copy_engine(stage: Path, dist: Path) -> Path:
    exe = stage / "strata.exe"
    if not exe.is_file():
        exe = stage if stage.is_file() else exe
    if not Path(exe).is_file():
        raise FileNotFoundError(f"engine is missing: {stage / 'strata.exe'}")
    engine = dist / "engine"
    if engine.exists():
        shutil.rmtree(engine)
    engine.mkdir(parents=True)
    src_dir = Path(exe).parent
    for name in RUNTIME_ENGINE_FILES:
        src = src_dir / name
        if src.is_file():
            shutil.copy2(src, engine / name)
    vision_fallback = checkout_root() / "build-portable-vision" / "bin" / "strata-vision.exe"
    if not (engine / "strata-vision.exe").is_file() and vision_fallback.is_file():
        shutil.copy2(vision_fallback, engine / "strata-vision.exe")
    if not (engine / "strata.exe").is_file():
        raise FileNotFoundError(f"could not copy {src_dir / 'strata.exe'} into dist")
    return engine / "strata.exe"


def copy_runtime_code(dist: Path) -> None:
    terminal = checkout_root() / "terminal"
    copy_runtime_tree(terminal / "serve", dist / "serve")
    copy_runtime_tree(terminal / "strata_control", dist / "strata_control")
    copy_runtime_tree(terminal / "tools", dist / "tools")
    copy_runtime_tree(terminal / "data", dist / "data")
    shutil.copy2(terminal / "requirements.txt", dist / "requirements.txt")


def install_site_packages(dist: Path) -> None:
    site = dist / "site-packages"
    marker = site / ".requirements-ok"
    req = dist / "requirements.txt"
    if marker.is_file() and site.is_dir():
        return
    if site.exists():
        shutil.rmtree(site)
    site.mkdir(parents=True)
    cmd = [sys.executable, "-m", "pip", "install", "-r", str(req), "-t", str(site)]
    done = subprocess.run(cmd, check=False)
    if done.returncode != 0:
        raise RuntimeError("pip install into dist\\site-packages failed")
    marker.write_text("ok\n", encoding="utf-8")


def write_bat(path: Path, lines: list[str]) -> None:
    path.write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")


def engine_arg_line(args: list[str]) -> str:
    return " ".join(f'"{a}"' if (" " in a or "\t" in a) else a for a in args)


def dist_env_lines() -> list[str]:
    return [
        "@echo off",
        "rem Dist-local environment. Writes stay inside this folder.",
        'set "STRATA_DIST=%~dp0"',
        'if "%STRATA_DIST:~-1%"=="\\" set "STRATA_DIST=%STRATA_DIST:~0,-1%"',
        'set "STRATA_PORTABLE_ROOT=%STRATA_DIST%"',
        'set "STRATA_HOME=%STRATA_DIST%"',
        'set "PYTHONUTF8=1"',
        'set "PYTHONNOUSERSITE=1"',
        'set "PYTHONPATH=%STRATA_DIST%\\site-packages;%STRATA_DIST%;%STRATA_DIST%\\tools"',
        'set "STRATA_SETTINGS_FILE=%STRATA_DIST%\\config\\settings.json"',
        'set "STRATA_DATA_DIR=%STRATA_DIST%\\data"',
        'set "STRATA_COMPONENTS_DIR=%STRATA_DIST%\\components"',
        'set "STRATA_INSTALL_DIR=%STRATA_DIST%\\install"',
        'set "STRATA_RUNTIME_DIR=%STRATA_DIST%\\state\\runtime"',
        'set "STRATA_PROFILE_DIR=%STRATA_DIST%\\config\\profiles"',
        'set "STRATA_PRESET_DIR=%STRATA_DIST%\\config\\presets"',
        'set "STRATA_LAUNCH_PRESET_DIR=%STRATA_DIST%\\config\\launch-presets"',
        'set "STRATA_CONNECTION_DIR=%STRATA_DIST%\\config\\connections"',
        'set "STRATA_TUNE_DIR=%STRATA_DIST%\\state\\tuning"',
        'set "STRATA_TIMESKIP_DIR=%STRATA_DIST%\\state\\time-skip"',
        'set "PIP_CACHE_DIR=%STRATA_DIST%\\cache\\pip"',
        'mkdir "%STRATA_DIST%\\config" 2>nul',
        'mkdir "%STRATA_DIST%\\data" 2>nul',
        'mkdir "%STRATA_DIST%\\state" 2>nul',
        'mkdir "%STRATA_DIST%\\cache\\pip" 2>nul',
        'mkdir "%STRATA_DIST%\\tmp" 2>nul',
        'set "TEMP=%STRATA_DIST%\\tmp"',
        'set "TMP=%STRATA_DIST%\\tmp"',
        'set "PATH=%STRATA_DIST%\\engine;%PATH%"',
        "goto :eof",
    ]


def find_python_lines() -> list[str]:
    return [
        'set "PY="',
        'if exist "%STRATA_DIST%\\python\\python.exe" set "PY=%STRATA_DIST%\\python\\python.exe"',
        "if not defined PY (",
        '  py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) and sys.maxsize > 2**32 else 1)" >nul 2>nul',
        '  if not errorlevel 1 set "PY=py -3"',
        ")",
        "if not defined PY (",
        '  python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) and sys.maxsize > 2**32 else 1)" >nul 2>nul',
        '  if not errorlevel 1 set "PY=python"',
        ")",
        "if not defined PY (",
        "  echo Python 3.10 or newer was not found.",
        "  echo Install 64-bit Python on this PC. This folder does not install Python.",
        "  exit /b 1",
        ")",
        'if /i "%PY%"=="py -3" (',
        '  py -3 -c "import regex,jinja2,numpy" >nul 2>nul',
        ") else if /i \"%PY%\"==\"python\" (",
        '  python -c "import regex,jinja2,numpy" >nul 2>nul',
        ") else (",
        '  "%PY%" -c "import regex,jinja2,numpy" >nul 2>nul',
        ")",
        "if errorlevel 1 (",
        "  echo This Python cannot import the packages in site-packages.",
        "  echo Use the same 64-bit Python version that MAKE-RUN used, or run:",
        "  echo   python -m pip install -r requirements.txt -t site-packages",
        "  exit /b 1",
        ")",
    ]


def confine_engine_lines() -> list[str]:
    return [
        'if not exist "%STRATA_DIST%\\engine\\strata.exe" (',
        "  echo engine is missing: %STRATA_DIST%\\engine\\strata.exe",
        "  exit /b 1",
        ")",
        'echo %STRATA_DIST%\\engine\\strata.exe | find /i "%STRATA_DIST%" >nul',
        "if errorlevel 1 (",
        "  echo The engine must stay inside this dist folder.",
        "  exit /b 1",
        ")",
    ]


def write_dist_scripts(dist: Path, args: list[str], port: int) -> None:
    write_bat(dist / "ENV.bat", dist_env_lines())
    write_bat(
        dist / "START.bat",
        [
            "@echo off",
            "rem HTTP start. The program stays in this folder. Model files may live outside it.",
            "setlocal",
            'cd /d "%~dp0"',
            'call "%~dp0ENV.bat"',
            *confine_engine_lines(),
            *find_python_lines(),
            'if not exist "%STRATA_DIST%\\config\\run.json" (',
            "  echo config\\run.json is missing. Run PORTABLE-MAKE-RUN.bat again.",
            "  exit /b 1",
            ")",
            f"echo Starting HTTP server on port {port}",
            'if /i "%PY%"=="py -3" (',
            f'  py -3 "%STRATA_DIST%\\serve\\server.py" --engine strata --config "%STRATA_DIST%\\config\\run.json" --port {port} %*',
            ") else (",
            f'  "%PY%" "%STRATA_DIST%\\serve\\server.py" --engine strata --config "%STRATA_DIST%\\config\\run.json" --port {port} %*',
            ")",
            "exit /b %errorlevel%",
        ],
    )
    write_bat(
        dist / "START-ENGINE.bat",
        [
            "@echo off",
            "rem Engine line protocol only. This is not the HTTP API.",
            "setlocal",
            'cd /d "%~dp0"',
            'call "%~dp0ENV.bat"',
            *confine_engine_lines(),
            "echo Starting the engine line protocol. This is not the HTTP API.",
            f'"%STRATA_DIST%\\engine\\strata.exe" --serve {engine_arg_line(args)} %*',
            "exit /b %errorlevel%",
        ],
    )
    write_bat(
        dist / "START-OFFLINE.bat",
        [
            "@echo off",
            "rem Same HTTP start, with acquire and update switches off.",
            "setlocal",
            'set "STRATA_NO_ACQUIRE=1"',
            'set "STRATA_NO_AUTO_UPDATE=1"',
            'set "STRATA_UPDATE_CHECK=0"',
            'set "STRATA_FEED_MODELS=0"',
            'call "%~dp0START.bat" %*',
            "exit /b %errorlevel%",
        ],
    )
    readme = dist / "README.txt"
    readme.write_text(
        "\r\n".join(
            [
                "This folder is a Strata portable dist.",
                "Copy the whole folder. Then run START.bat from inside it.",
                "START.bat, START-ENGINE.bat, logs, cache, and temp files stay in this folder.",
                "The model and mmproj files may live in another folder. Their paths are in config\\run.json.",
                "HTTP needs 64-bit Python 3.10 or newer on the PC.",
                "If you move the model, edit config\\run.json and START-ENGINE.bat.",
                "",
            ]
        ),
        encoding="utf-8",
    )


def apply_chat_template(tokenizer: Path, template: Path | None) -> None:
    if template is None:
        return
    shutil.copy2(template, tokenizer / "chat_template.jinja")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Assemble a copyable dist for a local model. Does not download.")
    parser.add_argument("model", help="local model file, or a folder that holds one")
    parser.add_argument("--context", type=int, default=32768)
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--name", default="")
    parser.add_argument("--mmproj", default="")
    parser.add_argument("--chat-template", default="")
    parser.add_argument("--dist", default="")
    ns = parser.parse_args(argv)

    try:
        model = resolve_model(Path(ns.model))
        mmproj = find_mmproj(model, ns.mmproj or None)
        chat_template = find_chat_template(model, ns.chat_template or None)
    except FileNotFoundError as exc:
        print(exc, file=sys.stderr)
        return 2

    stage = engine_stage()
    if not (stage / "strata.exe").is_file() and not stage.is_file():
        print(f"engine is missing: {stage / 'strata.exe'}", file=sys.stderr)
        print("Build it with PORTABLE-BUILD.bat first.", file=sys.stderr)
        return 2

    dist = Path(ns.dist).expanduser().resolve() if ns.dist else default_dist()
    name = slug(ns.name or model.stem)
    for folder in (dist, dist / "config", dist / "state", dist / "cache" / "pip", dist / "tmp", dist / "data"):
        folder.mkdir(parents=True, exist_ok=True)

    try:
        exe = copy_engine(stage, dist)
        copy_runtime_code(dist)
        install_site_packages(dist)
        tokenizer = extract_tokenizer(model, dist)
        apply_chat_template(tokenizer, chat_template)
    except Exception as exc:  # noqa: BLE001 - the launcher should print the reason and stop
        print(exc, file=sys.stderr)
        return 2

    if mmproj and not (dist / "engine" / "strata-vision.exe").is_file():
        print("strata-vision.exe is missing. Rebuild with PORTABLE-BUILD.bat so mmproj can load.", file=sys.stderr)
        return 2

    args = ["--native", str(model), "--max-context", str(ns.context), "--prefill", "auto"]
    cfg = {
        "exe": "engine/strata.exe",
        "args": args,
        "cwd": ".",
        "tokenizer": "tokenizer",
        "model_name": name,
        "log": "state/strata.log",
        "port": ns.port,
    }
    if mmproj:
        cfg["vision"] = {
            "exe": "engine/strata-vision.exe",
            "mmproj": str(mmproj),
            "model": str(model),
            "gpu": True,
        }
    cfg_path = dist / "config" / "run.json"
    cfg_path.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    write_dist_scripts(dist, args, ns.port)

    print(f"model:     {model}")
    if mmproj:
        print(f"mmproj:    {mmproj}")
    if (tokenizer / "chat_template.jinja").is_file():
        print(f"template:  {tokenizer / 'chat_template.jinja'}")
    print(f"engine:    {exe}")
    print(f"dist:      {dist}")
    print(f"config:    {cfg_path}")
    print(f"http:      {dist / 'START.bat'}")
    print(f"engine:    {dist / 'START-ENGINE.bat'}")
    print("Copy the dist folder, or start it with PORTABLE-START.bat")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
