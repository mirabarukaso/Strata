"""Stage engines and write launchers. Only checkout preparation may install dependencies."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from catalog import compile_defaults, engine, launch_of, start_defaults, uses_picture_reader, wants_vision_compile  # noqa: E402
from check import check_core  # noqa: E402
from settings import default_port, output_dir, parse_port, validate_output_dir  # noqa: E402


SKIP_DIR_NAMES = {"__pycache__", ".pytest_cache", ".mypy_cache", "fixtures", "vision", "trellis"}
CUDA_DLLS = ("cublas64_13.dll", "cublasLt64_13.dll", "cudart64_13.dll")
SHARD_NAME = re.compile(r"^(?P<stem>.+)-(?P<no>\d{5})-of-(?P<count>\d{5})\.gguf$", re.I)
PLE_TENSOR = "per_layer_token_embd.weight"
OFFLINE_ENV = (
    'set "STRATA_NO_ACQUIRE=1"',
    'set "STRATA_NO_AUTO_UPDATE=1"',
    'set "STRATA_UPDATE_CHECK=0"',
    'set "STRATA_FEED_MODELS=0"',
)


def checkout_root() -> Path:
    return HERE.parent


def tools_dir() -> Path:
    """Tokenizer and GGUF helpers: the copied output tree first, else the source checkout."""
    if HERE.name == "portable":
        copied = HERE.parent / "tools"
        if copied.is_dir():
            return copied
    return checkout_root() / "terminal" / "tools"


def terminal_tree(dist: Path | None = None) -> Path:
    """Folder that holds tools/ and strata_control/: the output copy first, else the source tree."""
    if dist is not None:
        root = Path(dist)
        if (root / "tools").is_dir() and (root / "strata_control").is_dir():
            return root
    if HERE.name == "portable":
        copied = HERE.parent
        if (copied / "tools").is_dir() and (copied / "strata_control").is_dir():
            return copied
    return checkout_root() / "terminal"


def _add_runtime_path(tree: Path) -> None:
    for path in (tree, tree / "tools", tree / "strata_control"):
        text = str(path)
        if path.is_dir() and text not in sys.path:
            sys.path.insert(0, text)


def default_dist() -> Path:
    override = (os.environ.get("STRATA_PORTABLE_DIST") or os.environ.get("STRATA_PORTABLE_ROOT") or "").strip()
    if override:
        return validate_output_dir(override)
    if HERE.name == "portable":
        return HERE.parent
    saved = output_dir()
    if saved is None:
        raise RuntimeError("Set the output directory on the Start page. It must be outside the repo.")
    return saved


def build_dir_for(core: str) -> Path:
    return default_dist() / f"build-{core}"


def ready_dist() -> Path:
    dist = default_dist()
    dist.mkdir(parents=True, exist_ok=True)
    adopt_legacy_engines(dist)
    return dist


def adopt_legacy_engines(dist: Path) -> None:
    """Copy engines staged in the old repo dist folder into the output directory."""
    legacy = checkout_root() / "dist" / "engines"
    target = Path(dist) / "engines"
    if not legacy.is_dir():
        return
    if legacy.resolve() == target.resolve():
        return
    target.mkdir(parents=True, exist_ok=True)
    for folder in legacy.iterdir():
        if not folder.is_dir() or not (folder / "BUILD.json").is_file():
            continue
        dest = target / folder.name
        if dest.exists():
            continue
        shutil.copytree(folder, dest)


def slug(name: str) -> str:
    text = re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip("-._")
    return text or "model"


def parse_context(text) -> int:
    raw = str(text).strip().lower().replace(" ", "").replace("_", "").replace(",", "")
    match = re.fullmatch(r"(\d+(?:\.\d+)?)(k|m)?", raw)
    if not match:
        raise ValueError(f"{text!r} is not a context size. Use 32k, 256k, 1M or a token count.")
    value = float(match.group(1)) * {"k": 1024, "m": 1024 * 1024, None: 1}[match.group(2)]
    tokens = int(round(value))
    if tokens < 1024:
        raise ValueError(f"context {tokens} is too small")
    return tokens


def write_bat(path: Path, lines: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\r\n")


def save_profile(kind: str, name: str, data: dict) -> Path:
    folder = HERE / "profiles"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{kind}-{slug(name)}.json"
    path.write_text(json.dumps(data, indent=1), encoding="utf-8")
    return path


def cmake_defs(core: str, values: dict) -> list[str]:
    spec = engine(core)
    arch = str(values.get("cuda_arch") or "75")
    defs = [f"-DCMAKE_BUILD_TYPE={values.get('build_type') or 'Release'}"]
    if spec["program"] == "strata-vision":
        defs += [
            "-DSTRATA_VISION_CUDA=ON",
            "-DSTRATA_PORTABLE=ON",
            f"-DCMAKE_CUDA_ARCHITECTURES={arch}",
            '-DCMAKE_CUDA_COMPILER="%STRATA_NVCC%"',
            '-DCUDAToolkit_ROOT="%CUDA_PATH%"',
        ]
        return defs
    defs += [
        f"-DSTRATA_BUILD_TESTS={values.get('tests') or 'OFF'}",
        "-DSTRATA_ENABLE_CUDA=ON",
        f"-DCMAKE_CUDA_ARCHITECTURES={arch}",
        '-DCMAKE_CUDA_COMPILER="%STRATA_NVCC%"',
        '-DCUDAToolkit_ROOT="%CUDA_PATH%"',
    ]
    if spec["geometry"]:
        defs.append(f"-DSTRATA_GEOMETRY={spec['geometry']}")
    defs.extend(spec["cmake_flags"])
    if spec["program"] == "strata":
        defs.append("-DSTRATA_Q6K_EXPERTS=ON")
    return defs


def compile_lines(core: str, values: dict, dist: Path, *, checkout: str = "%~dp0") -> list[str]:
    spec = engine(core)
    build_dir = str(dist / f"build-{core}").replace("%", "%%")
    source = spec["source"].replace("/", "\\")
    defs = " ".join(cmake_defs(core, values))
    dist_text = str(dist).replace("%", "%%")
    return [
        "@echo off",
        "setlocal DisableDelayedExpansion",
        "chcp 65001 >nul",
        f'cd /d "{checkout}" || exit /b 1',
        f'set "STRATA_PORTABLE_DIST={dist_text}"',
        'set "CUDA135=%ProgramFiles%\\NVIDIA GPU Computing Toolkit\\CUDA\\v13.5"',
        'if not exist "%CUDA135%\\bin\\nvcc.exe" (',
        "  echo CUDA 13.5 was not found.",
        "  exit /b 1",
        ")",
        'set "CUDA_PATH=%CUDA135%"',
        'set "CUDA_HOME=%CUDA135%"',
        'set "STRATA_NVCC=%CUDA135%\\bin\\nvcc.exe"',
        'set "PATH=%CUDA135%\\bin;%CUDA135%\\bin\\x64;%ProgramFiles%\\CMake\\bin;%PATH%"',
        'if exist "%APPDATA%\\Python\\Python313\\Scripts\\ninja.exe" set "PATH=%APPDATA%\\Python\\Python313\\Scripts;%PATH%"',
        'if exist "%ProgramFiles%\\Microsoft Visual Studio\\2022\\Community\\Common7\\IDE\\CommonExtensions\\Microsoft\\CMake\\Ninja" set "PATH=%ProgramFiles%\\Microsoft Visual Studio\\2022\\Community\\Common7\\IDE\\CommonExtensions\\Microsoft\\CMake\\Ninja;%PATH%"',
        'if exist "%ProgramFiles(x86)%\\Microsoft Visual Studio\\2022\\BuildTools\\Common7\\IDE\\CommonExtensions\\Microsoft\\CMake\\Ninja" set "PATH=%ProgramFiles(x86)%\\Microsoft Visual Studio\\2022\\BuildTools\\Common7\\IDE\\CommonExtensions\\Microsoft\\CMake\\Ninja;%PATH%"',
        'set "VCVARS="',
        'if defined STRATA_VCVARS if exist "%STRATA_VCVARS%" set "VCVARS=%STRATA_VCVARS%"',
        'if not defined VCVARS if exist "%ProgramFiles%\\Microsoft Visual Studio\\2022\\BuildTools\\VC\\Auxiliary\\Build\\vcvars64.bat" set "VCVARS=%ProgramFiles%\\Microsoft Visual Studio\\2022\\BuildTools\\VC\\Auxiliary\\Build\\vcvars64.bat"',
        'if not defined VCVARS if exist "%ProgramFiles%\\Microsoft Visual Studio\\2022\\Community\\VC\\Auxiliary\\Build\\vcvars64.bat" set "VCVARS=%ProgramFiles%\\Microsoft Visual Studio\\2022\\Community\\VC\\Auxiliary\\Build\\vcvars64.bat"',
        "if not defined VCVARS (",
        "  echo Visual Studio 2022 vcvars64.bat was not found.",
        "  exit /b 1",
        ")",
        "where cmake >nul 2>nul",
        "if errorlevel 1 (",
        "  echo cmake is not on PATH.",
        "  exit /b 1",
        ")",
        "where ninja >nul 2>nul",
        "if errorlevel 1 (",
        "  echo ninja is not on PATH.",
        "  exit /b 1",
        ")",
        'call "%VCVARS%"',
        "if errorlevel 1 exit /b 1",
        f'cmake -S "{source}" -B "{build_dir}" -G Ninja {defs}',
        "if errorlevel 1 exit /b 1",
        f'cmake --build "{build_dir}" --target {spec["target"]}',
        "if errorlevel 1 exit /b 1",
    ]


def write_build_bat(core: str, values: dict | None = None) -> Path:
    values = {**compile_defaults(core), **(values or {})}
    bat = checkout_root() / f"BUILD-{core}.bat"
    lines = compile_lines(core, values, default_dist()) + [
        f'"{sys.executable}" "%~dp0profile-configuration\\generate.py" stage --core {core} --arch {values.get("cuda_arch") or "75"}',
        "if errorlevel 1 exit /b 1",
        f"echo Staged %STRATA_PORTABLE_DIST%\\engines\\{core}",
    ]
    chain_vision = wants_vision_compile(core, values)
    if chain_vision:
        lines += [
            'if not exist "%STRATA_PORTABLE_DIST%\\engines\\vision\\strata-vision.exe" (',
            "  echo Picture reader is missing. Building vision.",
            '  if not exist "%~dp0BUILD-vision.bat" (',
            "    echo BUILD-vision.bat is missing. Generate it from CONFIG.bat.",
            "    exit /b 1",
            "  )",
            '  call "%~dp0BUILD-vision.bat"',
            "  if errorlevel 1 exit /b 1",
            ")",
        ]
    lines += [
        "exit /b 0",
    ]
    write_bat(bat, lines)
    save_profile("compile", core, values)
    if chain_vision:
        write_build_bat("vision", {"cuda_arch": values.get("cuda_arch") or "75"})
    return bat


def find_built_exe(core: str, *, build: Path | None = None) -> Path:
    spec = engine(core)
    strict = build is not None
    build = build if strict else build_dir_for(core)
    if not strict and not build.is_dir():
        legacy = checkout_root() / f"build-{core}"
        if legacy.is_dir():
            build = legacy
    names = [spec["exe"], spec["exe"].replace(".exe", "")]
    candidates = []
    if spec["program"] == "strata-vision":
        candidates.extend([build / "bin" / spec["exe"], build / spec["exe"]])
    else:
        candidates.extend([build / spec["exe"], build / "Release" / spec["exe"]])
    for path in candidates:
        if path.is_file():
            return path
    if not strict and build.is_dir():
        for name in names:
            hits = list(build.rglob(name if name.endswith(".exe") else name + ".exe"))
            if hits:
                return hits[0]
    raise FileNotFoundError(f"built program for {core} was not found under {build}")


def cuda_bin() -> Path:
    return Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "NVIDIA GPU Computing Toolkit/CUDA/v13.5/bin"


def copy_cuda_dlls(dst: Path) -> None:
    for name in CUDA_DLLS:
        src = cuda_bin() / "x64" / name
        if src.is_file():
            shutil.copy2(src, dst / name)


def stage_core(core: str, arch: str = "75") -> Path:
    exe = find_built_exe(core)
    dist = default_dist()
    folder = dist / "engines" / core
    if folder.exists():
        shutil.rmtree(folder)
    pack_core(core, arch, exe, folder)
    ensure_runtime(dist)
    return folder


def pack_core(core: str, arch: str, exe: Path, folder: Path) -> None:
    spec = engine(core)
    folder.mkdir(parents=True)
    shutil.copy2(exe, folder / spec["exe"])
    copy_cuda_dlls(folder)
    stamp = {
        "core": core,
        "program": spec["program"],
        "exe": spec["exe"],
        "geometry": spec["geometry"],
        "cuda_arch": str(arch),
        "backend": "cuda",
        "vision_cuda": "ON" if core == "vision" else "",
        "build_dir": str(exe.parent),
    }
    (folder / "BUILD.json").write_text(json.dumps(stamp, indent=1), encoding="utf-8")


def _skip_copy(directory: str, names: list[str]) -> set[str]:
    skipped = set()
    for name in names:
        if name in SKIP_DIR_NAMES or name.startswith("test_") or name.endswith(".pyc"):
            skipped.add(name)
        elif name.startswith("test") and name.endswith((".py", ".js")):
            skipped.add(name)
    # Portable start is the engine line protocol. Do not copy the official chat page.
    if Path(directory).name == "serve" and "web" in names:
        skipped.add("web")
    return skipped


def copy_runtime_tree(src: Path, dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst, ignore=_skip_copy)


def drop_copied_web(dist: Path) -> None:
    """Remove a previously copied official chat page from the output folder."""
    web = Path(dist) / "serve" / "web"
    if web.is_dir():
        shutil.rmtree(web)
    elif web.is_file():
        web.unlink()


def ensure_runtime(dist: Path) -> None:
    """Refresh from CONFIG/build. An output copy is never an installer."""
    dist = Path(dist)
    terminal = checkout_root() / "terminal"
    if HERE.name == "portable" or not terminal.is_dir():
        prepared_python(dist)
        drop_copied_web(dist)
        return
    dist.mkdir(parents=True, exist_ok=True)
    for folder in ("config", "release", "models", "state", "cache/pip", "cache/uv", "tmp"):
        (dist / folder).mkdir(parents=True, exist_ok=True)
    ensure_uv_venv(dist, terminal / "requirements.txt")
    copy_runtime_files(dist)
    drop_copied_web(dist)
    site = dist / "site-packages"
    if site.exists():
        shutil.rmtree(site)


def copy_runtime_files(dist: Path) -> None:
    terminal = checkout_root() / "terminal"
    shutil.copy2(terminal / "requirements.txt", dist / "requirements.txt")
    for name in ("serve", "strata_control", "tools", "data"):
        copy_runtime_tree(terminal / name, dist / name)


def find_uv() -> str:
    found = shutil.which("uv")
    if found:
        return found
    home = Path.home()
    candidates = [
        home / "AppData" / "Roaming" / "Python" / "Python313" / "Scripts" / "uv.exe",
        home / "AppData" / "Roaming" / "Python" / "Python312" / "Scripts" / "uv.exe",
        home / "AppData" / "Local" / "Programs" / "uv" / "uv.exe",
        Path(sys.executable).resolve().parent / "Scripts" / "uv.exe",
        Path(sys.executable).resolve().parent / "uv.exe",
    ]
    for path in candidates:
        if path.is_file():
            return str(path)
    raise FileNotFoundError("uv was not found. Install uv, then stage a core or generate start files again.")


def venv_python(dist: Path) -> Path:
    if os.name == "nt":
        return Path(dist) / ".venv" / "Scripts" / "python.exe"
    return Path(dist) / ".venv" / "bin" / "python"


def requirements_stamp(req: Path) -> str:
    # Ignore comments, including inline ones, but keep URL fragments and version markers.
    lines = (re.sub(r"(^|\s+)#.*", "", line).strip() for line in req.read_text(encoding="utf-8").splitlines())
    pins = "\n".join(line for line in lines if line)
    return hashlib.sha256(pins.encode("utf-8")).hexdigest()


def venv_ready(dist: Path, stamp: str) -> bool:
    marker = dist / ".venv" / ".requirements-ok"
    return venv_python(dist).is_file() and marker.is_file() and marker.read_text(encoding="utf-8").strip() == stamp


def prepared_python(dist: Path) -> Path:
    """Validate the copied runtime without resolving uv, installing or refreshing files."""
    req = dist / "requirements.txt"
    if (not req.is_file() or not (dist / "serve" / "server.py").is_file()
            or not all((dist / name).is_dir() for name in ("tools", "strata_control"))
            or not venv_ready(dist, requirements_stamp(req))):
        raise RuntimeError("The portable runtime is missing or out of date. Run CONFIG.bat and generate Start files again.")
    return venv_python(dist)


def ensure_uv_venv(dist: Path, req: Path, *, cache: Path | None = None) -> Path:
    venv = dist / ".venv"
    py = venv_python(dist)
    marker = venv / ".requirements-ok"
    stamp = requirements_stamp(req)
    if venv_ready(dist, stamp):
        return py
    uv = find_uv()
    env = os.environ.copy()
    env["UV_CACHE_DIR"] = str(cache or dist / "cache" / "uv")
    env["TEMP"] = env["TMP"] = env["TMPDIR"] = str(dist / "tmp")
    env["UV_NO_PROGRESS"] = "1"
    if not py.is_file():
        if venv.exists():
            shutil.rmtree(venv)
        created = subprocess.run(
            [
                uv,
                "venv",
                str(venv),
                "--python",
                sys.executable,
                "--relocatable",
                "--no-python-downloads",
                "--link-mode",
                "copy",
            ],
            check=False,
            env=env,
        )
        if created.returncode != 0 or not py.is_file():
            raise RuntimeError("uv venv in the output directory failed")
    # A legacy 'ok' marker has no version information. Revalidate once during staging.
    marker.unlink(missing_ok=True)
    command = [uv, "pip", "install", "--python", str(py), "-r", str(req)]
    if cache is not None and subprocess.run([*command, "--offline"], env=env).returncode == 0:
        marker.write_text(stamp + "\n", encoding="utf-8")
        return py
    installed = subprocess.run(command, check=False, env=env)
    if installed.returncode != 0:
        raise RuntimeError("uv pip install into the output directory failed")
    marker.write_text(stamp + "\n", encoding="utf-8")
    return py


def shard_match(path: Path):
    return SHARD_NAME.match(path.name)


def first_shard(path: Path) -> Path:
    """Any shard of a split GGUF maps to shard 1. A single file stays itself."""
    match = shard_match(path)
    if not match:
        return path
    want = f"{match.group('stem')}-00001-of-{match.group('count')}.gguf"
    direct = path.with_name(want)
    if direct.is_file():
        return direct.resolve()
    for item in path.parent.glob("*.gguf"):
        if item.name.lower() == want.lower():
            return item.resolve()
    raise FileNotFoundError(f"shard 1 is missing: {want}")


def gguf_shards(model: Path) -> list[Path]:
    """Every shard of a split GGUF, in order. A missing sibling is an error."""
    model = Path(model)
    match = shard_match(model)
    if not match:
        return [model.resolve()]
    stem = match.group("stem")
    count = int(match.group("count"))
    shards = []
    missing = []
    for index in range(1, count + 1):
        want = f"{stem}-{index:05d}-of-{count:05d}.gguf"
        found = model.parent / want
        if not found.is_file():
            hits = [item for item in model.parent.glob("*.gguf") if item.name.lower() == want.lower()]
            found = hits[0] if hits else None
        if found is None or not found.is_file():
            missing.append(want)
            continue
        shards.append(found.resolve())
    if missing:
        raise FileNotFoundError("missing GGUF shards: " + ", ".join(missing))
    return shards


def gguf_file(path: Path):
    tools = tools_dir()
    if str(tools) not in sys.path:
        sys.path.insert(0, str(tools))
    from gguf_reader import GGUFFile  # noqa: WPS433

    return GGUFFile(str(path))


def gguf_tensor_names(path: Path) -> list[str]:
    return [tensor.name for tensor in gguf_file(path).tensors]


def gguf_metadata(path: Path) -> dict:
    return dict(gguf_file(path).metadata)


def find_ple_shard(shards: list[Path]) -> Path:
    """The shard that holds the Qwen4 PLE table. Official start does the same scan."""
    hits = []
    for shard in shards:
        try:
            names = gguf_tensor_names(shard)
        except Exception as exc:  # noqa: BLE001
            if len(shards) == 1:
                return shards[0]
            raise FileNotFoundError(f"cannot read GGUF shard {shard.name}: {exc}") from exc
        if any(name == PLE_TENSOR or name.startswith("per_layer_token_embd") for name in names):
            hits.append(shard)
    if len(hits) == 1:
        return hits[0]
    if not hits:
        if len(shards) == 1:
            return shards[0]
        raise FileNotFoundError("no shard holds per_layer_token_embd.weight")
    raise FileNotFoundError("more than one shard holds per_layer_token_embd.weight")


def resolve_model(path: Path) -> Path:
    path = path.expanduser().resolve()
    if path.is_file():
        return first_shard(path)
    if path.is_dir():
        shards = sorted(path.glob("*.gguf"))
        first = [p for p in shards if "00001-of-" in p.name.lower()]
        pick = first or [p for p in shards if "mmproj" not in p.name.lower()] or shards or sorted(path.glob("*.strata"))
        if pick:
            return first_shard(pick[0].resolve())
    raise FileNotFoundError(f"model path not found: {path}")


def find_beside(model: Path, names: tuple[str, ...] | list[str]) -> Path | None:
    folder = Path(model).parent
    for name in names:
        path = folder / name
        if path.is_file():
            return path.resolve()
    return None


def find_mmproj(model: Path, explicit: str | None) -> Path | None:
    if explicit:
        path = Path(explicit).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"mmproj not found: {path}")
        return path
    hits = []
    for path in sorted(model.parent.glob("*.gguf")):
        if path.resolve() == model.resolve():
            continue
        if "mmproj" in path.name.lower():
            hits.append(path.resolve())
    if len(hits) > 1:
        raise FileNotFoundError("more than one mmproj next to the model. Set the mmproj path.")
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


def extract_tokenizer(model: Path, dest: Path) -> Path:
    tok = dest / "tokenizer"
    dest.mkdir(parents=True, exist_ok=True)
    if model.suffix.lower() != ".gguf":
        if (tok / "vocab.json").is_file():
            return tok
        raise FileNotFoundError(f"Start needs tokenizer\\vocab.json for {model.name}")
    tools = tools_dir()
    if str(tools) not in sys.path:
        sys.path.insert(0, str(tools))
    import strata_tokenizer  # noqa: WPS433

    if tok.exists():
        shutil.rmtree(tok)
    strata_tokenizer.extract(str(model), str(dest))
    if not (tok / "vocab.json").is_file():
        raise RuntimeError(f"tokenizer extract did not write {tok / 'vocab.json'}")
    return tok


def _run(cmd: list[str]) -> None:
    done = subprocess.run(cmd, check=False)
    if done.returncode != 0:
        raise RuntimeError("command failed: " + " ".join(cmd))


def adopt_legacy_model_files(dist: Path, label: str) -> Path:
    """Move an older per-label tokenizer and Qwen4 prepare folder into models/<label>."""
    home = model_home(dist, label)
    home.mkdir(parents=True, exist_ok=True)
    moves = (
        (Path(dist) / "tokenizer" / label / "tokenizer", home / "tokenizer"),
        (Path(dist) / "prepare" / label, home / "prepare"),
    )
    for src, dest in moves:
        if src.is_dir() and not dest.exists():
            shutil.move(str(src), str(dest))
    for leftover in (
        Path(dist) / "config" / f"{label}.json",
        Path(dist) / "release" / f"START-{label}.bat",
        Path(dist) / "release" / f"START-{label}-ENGINE.bat",
        Path(dist) / "release" / f"START-{label}-OFFLINE.bat",
    ):
        if leftover.is_file():
            leftover.unlink()
    return home


def prepare_qwen4(model: Path, dist: Path, label: str, mtp: str, ple: Path | None = None) -> dict:
    terminal = terminal_tree(dist)
    _add_runtime_path(terminal)
    from strata_control import qwen4_family

    prep = model_home(dist, label) / "prepare"
    prep.mkdir(parents=True, exist_ok=True)
    trunk = prep / "trunk40.gguf"
    pack = prep / "pack"
    profile = prep / qwen4_family.GGUF_PROFILE_FILE
    split = terminal / "tools" / "qwen4_split_gguf.py"
    packer = terminal / "tools" / "iq_pack.py"
    if not trunk.is_file() or trunk.stat().st_mtime < model.stat().st_mtime:
        _run([sys.executable, str(split), "--gguf", str(model), "--out", str(trunk)])
    if not (pack / "native_experts.txt").is_file():
        _run([sys.executable, str(packer), "--gguf", str(trunk), "--out", str(pack), "--compat-bf16"])
    qwen4_family.ensure_gguf_profile(profile, backend="cuda")
    mtp_rt = None
    runtime = prep / "mtp-rt"
    if mtp != "off":
        mtp_rt = runtime
        if not (mtp_rt / "dense.bin").is_file():
            tool = terminal / "tools" / "qwen4_mtp_rt.py"
            _run([sys.executable, str(tool), "--gguf", str(model), "--out", str(mtp_rt), "--experts", "native"])
    elif (runtime / "dense.bin").is_file():
        mtp_rt = runtime
    return {"trunk": trunk, "ple": Path(ple) if ple is not None else model, "pack": pack, "profile": profile, "mtp_rt": mtp_rt}


def rel_if_inside(path: Path, dist: Path) -> str:
    try:
        return path.resolve().relative_to(dist.resolve()).as_posix()
    except ValueError:
        return str(path.resolve())


def engine_arg_line(args: list[str]) -> str:
    return " ".join(f'"{a}"' if (" " in a or "\t" in a) else a for a in args)


def engine_start_lines(exe_rel: str, engine_args: list[str]) -> list[str]:
    return [
        "@echo off",
        "setlocal",
        'cd /d "%~dp0"',
        'call "%~dp0..\\..\\ENV.bat"',
        'cd /d "%STRATA_DIST%"',
        f'if not exist "%STRATA_DIST%\\{exe_rel.replace("/", "\\")}" (',
        f"  echo engine is missing: {exe_rel}",
        "  exit /b 1",
        ")",
        f'"%STRATA_DIST%\\{exe_rel.replace("/", "\\")}" --serve {engine_arg_line(engine_args)} %*',
        "exit /b %errorlevel%",
    ]


def model_home(dist: Path, label: str) -> Path:
    return Path(dist) / "models" / label


def dist_env_lines() -> list[str]:
    return [
        "@echo off",
        'set "STRATA_DIST=%~dp0"',
        'for %%I in ("%STRATA_DIST%") do set "STRATA_DIST=%%~fI"',
        'set "STRATA_PORTABLE_ROOT=%STRATA_DIST%"',
        'set "STRATA_HOME=%STRATA_DIST%"',
        *OFFLINE_ENV,
        'set "PYTHONUTF8=1"',
        'set "PYTHONNOUSERSITE=1"',
        'set "VIRTUAL_ENV=%STRATA_DIST%\\.venv"',
        'set "PYTHONPATH=%STRATA_DIST%;%STRATA_DIST%\\tools"',
        'set "PATH=%STRATA_DIST%\\.venv\\Scripts;%PATH%"',
        'if not defined STRATA_SETTINGS_FILE set "STRATA_SETTINGS_FILE=%STRATA_DIST%\\config\\settings.json"',
        'if not defined STRATA_DATA_DIR set "STRATA_DATA_DIR=%STRATA_DIST%\\data"',
        'if not defined STRATA_COMPONENTS_DIR set "STRATA_COMPONENTS_DIR=%STRATA_DIST%\\components"',
        'if not defined STRATA_INSTALL_DIR set "STRATA_INSTALL_DIR=%STRATA_DIST%\\install"',
        'if not defined STRATA_RUNTIME_DIR set "STRATA_RUNTIME_DIR=%STRATA_DIST%\\state\\runtime"',
        'if not defined STRATA_PROFILE_DIR set "STRATA_PROFILE_DIR=%STRATA_DIST%\\config\\profiles"',
        'if not defined STRATA_PRESET_DIR set "STRATA_PRESET_DIR=%STRATA_DIST%\\config\\presets"',
        'if not defined STRATA_LAUNCH_PRESET_DIR set "STRATA_LAUNCH_PRESET_DIR=%STRATA_DIST%\\config\\launch-presets"',
        'if not defined STRATA_CONNECTION_DIR set "STRATA_CONNECTION_DIR=%STRATA_DIST%\\config\\connections"',
        'if not defined STRATA_TUNE_DIR set "STRATA_TUNE_DIR=%STRATA_DIST%\\state\\tuning"',
        'if not defined STRATA_TIMESKIP_DIR set "STRATA_TIMESKIP_DIR=%STRATA_DIST%\\state\\time-skip"',
        'if not defined STRATA_CACHE_DIR set "STRATA_CACHE_DIR=%STRATA_DIST%\\cache"',
        'set "XDG_CACHE_HOME=%STRATA_DIST%\\cache"',
        'set "CUDA_CACHE_PATH=%STRATA_DIST%\\cache\\cuda"',
        'set "PIP_CACHE_DIR=%STRATA_DIST%\\cache\\pip"',
        'mkdir "%STRATA_DIST%\\config" 2>nul',
        'mkdir "%STRATA_DIST%\\state" 2>nul',
        'mkdir "%STRATA_DIST%\\cache\\pip" 2>nul',
        'mkdir "%STRATA_DIST%\\cache\\cuda" 2>nul',
        'mkdir "%STRATA_DIST%\\tmp" 2>nul',
        'set "TEMP=%STRATA_DIST%\\tmp"',
        'set "TMP=%STRATA_DIST%\\tmp"',
        'set "TMPDIR=%STRATA_DIST%\\tmp"',
        'set "PATH=%STRATA_DIST%\\engines\\vision;%PATH%"',
        "goto :eof",
    ]


def start_wants_pictures(profile: dict) -> bool:
    core = str(profile.get("core") or "")
    try:
        usable = uses_picture_reader(core)
    except KeyError:
        return False
    mmproj = str(profile.get("mmproj") or "").strip()
    vision = str(profile.get("vision") or "off")
    return usable and bool(mmproj) and vision in ("gpu", "cpu")


def ensure_start_vision_bat(dist: Path, profile: dict) -> Path | None:
    """Write BUILD-vision.bat when a start profile needs the picture reader and it is missing."""
    if not start_wants_pictures(profile):
        return None
    problems = check_core(dist, profile)
    if not any("BUILD-vision.bat" in line for line in problems):
        return None
    return write_build_bat("vision", {"cuda_arch": profile.get("cuda_arch") or "75"})


def write_model_bats(
    home: Path,
    exe_rel: str,
    config_rel: str,
    engine_args: list[str],
    port: int,
    *,
    stem: str = "START",
) -> dict[str, Path]:
    start = home / f"{stem}.bat"
    engine_bat = home / f"{stem}-ENGINE.bat"
    offline = home / f"{stem}-OFFLINE.bat"
    engine_lines = engine_start_lines(exe_rel, engine_args)
    write_bat(start, engine_lines)
    write_bat(engine_bat, engine_lines)
    write_bat(
        offline,
        [
            "@echo off",
            "setlocal",
            *OFFLINE_ENV,
            f'call "%~dp0{stem}.bat" %*',
            "exit /b %errorlevel%",
        ],
    )
    return {"start": start, "engine": engine_bat, "offline": offline}


def hy4_flash_home_dirs(dist: Path, label: str) -> tuple[Path, Path]:
    home = model_home(dist, label)
    pack = home / "pack"
    sessions = home / "sessions"
    pack.mkdir(parents=True, exist_ok=True)
    sessions.mkdir(parents=True, exist_ok=True)
    return pack, sessions


def hy4_flash_engram(model: Path) -> Path | None:
    shards = gguf_shards(model) if model.suffix.lower() == ".gguf" else [model]
    if len(shards) >= 2:
        return None
    found = find_beside(model, ("ngram.gguf", "Hy4.1-flash-Engram.gguf", "engram.gguf"))
    if found is not None:
        return found
    hits = [
        path.resolve()
        for path in sorted(model.parent.glob("*.gguf"))
        if path.resolve() != model.resolve() and "engram" in path.name.lower() and "mmproj" not in path.name.lower()
    ]
    return hits[0] if len(hits) == 1 else None


def hy4_flash_dfly(model: Path) -> Path | None:
    return find_beside(
        model,
        (
            "Hy4.1-flash-DFly2.1-Q8_0.gguf",
            "dfly-Hy4.1-flash-Q8_0.gguf",
            "dfly-Q8_0.gguf",
        ),
    )


def core_engine_args(
    *,
    core: str,
    profile: dict,
    model: Path,
    context: int,
    vision: str,
    mmproj: Path | None,
    dist: Path | None = None,
    label: str = "",
) -> list[str]:
    launch = launch_of(core)
    args = [launch["model_flag"], str(model), launch["context_flag"], str(context)]
    args += [str(item) for item in launch["extra_args"]]
    kv = str(profile.get("kv") or launch["default_kv"] or "").strip()
    pictures = vision != "off" and mmproj is not None
    style = launch["vision_style"]
    if core == "hy4":
        engram = find_beside(model, ("Hy4-Flash-Engram-Q8.strata",))
        if engram is None:
            raise FileNotFoundError(
                f"Hy4-Flash needs Hy4-Flash-Engram-Q8.strata beside {model.name}."
            )
        args[2:2] = ["--engram", str(engram)]
    if core == "hy4-flash":
        if dist is None or not label:
            raise RuntimeError("Hy4.1 start needs the output directory and the model label.")
        pack, sessions = hy4_flash_home_dirs(dist, label)
        engram = hy4_flash_engram(model)
        insert = []
        if engram is not None:
            insert += ["--engram", str(engram)]
        insert += ["--pack", rel_if_inside(pack, dist), "--session-cache-dir", rel_if_inside(sessions, dist)]
        args[2:2] = insert
        if kv == "int8":
            args += ["--kv", "q8_0"]
        elif kv:
            args += ["--kv", kv]
        dfly = hy4_flash_dfly(model)
        if dfly is not None:
            args += ["--draft", "dfly", "--draft-model", str(dfly)]
        else:
            args += ["--draft", "off"]
        if pictures:
            args += ["--vision-shard", str(mmproj), "--vision-mode", "cpu" if vision == "cpu" else "gpu"]
        return args
    if kv and launch["kv_choices"]:
        args += ["--kv", kv]
    if core == "dsv41":
        engram = find_beside(
            model,
            (
                "DeepSeek-V4.1-Flash-1214-Engram-IQ4_NL.gguf",
                "DeepSeek-V4.1-Flash-1214-Engram-Q8_0.gguf",
            ),
        )
        if engram is not None:
            args += ["--engram", str(engram)]
        dspark = find_beside(
            model,
            (
                "dspark-DeepSeek-V4.1-Flash-1214-MXFP4.gguf",
                "dspark.gguf",
                "dspark-DeepSeek-V4.1-Flash-1214.gguf",
                "dspark-DeepSeek-V4.1-Flash-1214-Q8_0.gguf",
            ),
        )
        if dspark is not None:
            args += ["--dspark-gguf", str(dspark)]
    if core == "glimmer":
        draft = find_beside(
            model,
            (
                "dflash-Muse-Glimmer-1.5-30B-Q4_K.gguf",
                "dflash-Muse-Glimmer-1.5-30B-Q8_0.gguf",
            ),
        )
        if draft is not None:
            args += ["--draft", str(draft)]
    if core == "nemochonk":
        mtp = str(profile.get("mtp") or "off")
        mtp_file = next((path for path in sorted(model.parent.glob("mtp*.gguf")) if path.is_file()), None)
        use_mtp = mtp == "on" or (mtp == "auto" and mtp_file is not None)
        args += ["--mtp", "1" if use_mtp else "0"]
        if use_mtp and mtp_file is not None:
            args += ["--mtp-gguf", str(mtp_file.resolve())]
    if pictures:
        if style == "reader":
            args.append("--vision")
        elif style == "mmproj":
            args += ["--mmproj", str(mmproj)]
            if core in ("glimmer", "dsv41"):
                args += ["--vision-mode", "cpu" if vision == "cpu" else "gpu"]
        elif style == "file":
            args += ["--vision", str(mmproj)]
            if vision in ("gpu", "cpu") and core in ("inkling", "ling32"):
                args += ["--vision-reader" if core == "inkling" else "--vision-device", vision]
    elif core == "dsv41":
        args += ["--vision", "off"]
    return args


def build_start_config(
    *,
    spec: dict,
    profile: dict,
    dist: Path,
    label: str,
    model: Path,
    context: int,
    port: int,
    vision: str,
    mmproj: Path | None,
    prepared: dict | None,
) -> tuple[dict, list[str]]:
    core = str(profile.get("core") or "")
    launch = launch_of(core) if core else {}
    exe_rel = f"engines/{profile['core']}/{spec['exe']}"
    tok_rel = f"models/{label}/tokenizer"
    log_name = "state-text.log" if vision == "off" or mmproj is None else "state.log"
    if spec["qwen4"] and model.suffix.lower() == ".gguf":
        _add_runtime_path(terminal_tree(dist))
        from strata_control import qwen4_family

        def qwen4_args(mtp_rt):
            raw = qwen4_family.gguf_engine_args(
                prepared["trunk"],
                prepared["ple"],
                pack=prepared["pack"],
                profile=prepared["profile"],
                mtp_rt=mtp_rt,
                vision=mmproj if vision != "off" else None,
                ctx=context,
                kv=profile.get("kv") or "int8",
                backend="cuda",
            )
            return [rel_if_inside(Path(a), dist) if Path(a).is_absolute() else a for a in raw]

        args = qwen4_args(None)
        engine_args = qwen4_args(prepared["mtp_rt"])
        cfg = {
            "exe": exe_rel,
            "args": args,
            "cwd": ".",
            "tokenizer": tok_rel,
            "model_name": label,
            "arch": "qwen4exp_q4_lite",
            "log": f"models/{label}/{log_name}",
            "port": port,
            **qwen4_family.effort_keys(profile.get("effort") or "low"),
        }
        if prepared["mtp_rt"] is not None:
            mtp_mode = str(profile.get("mtp") or "auto")
            if mtp_mode not in ("off", "auto", "on"):
                mtp_mode = "auto"
            cfg["qwen4_mtp"] = rel_if_inside(prepared["mtp_rt"], dist)
            cfg["qwen4_mtp_mode"] = mtp_mode
            cfg["qwen4_mtp_spec"] = qwen4_family.GGUF_SPEC_DEFAULT_K
    elif core == "flash-next" or not core:
        args = ["--native", str(model), "--max-context", str(context), "--prefill", "auto"]
        if profile.get("kv"):
            args += ["--kv", str(profile["kv"])]
        if vision != "off":
            args.append("--vision")
        engine_args = list(args)
        cfg = {
            "exe": exe_rel,
            "args": args,
            "cwd": ".",
            "tokenizer": tok_rel,
            "model_name": label,
            "log": f"models/{label}/{log_name}",
            "port": port,
        }
    else:
        args = core_engine_args(
            core=core,
            profile=profile,
            model=model,
            context=context,
            vision=vision,
            mmproj=mmproj,
            dist=dist,
            label=label,
        )
        engine_args = list(args)
        cfg = {
            "exe": exe_rel,
            "args": args,
            "cwd": ".",
            "tokenizer": tok_rel,
            "model_name": label,
            "log": f"models/{label}/{log_name}",
            "port": port,
        }
        if launch.get("arch"):
            cfg["arch"] = launch["arch"]
    cfg["portable_core"] = core
    cfg["portable_program"] = spec["program"]
    if vision != "off" and mmproj is not None and uses_picture_reader(core or "flash-next"):
        cfg["vision"] = {
            "exe": "engines/vision/strata-vision.exe",
            "mmproj": str(mmproj),
            "model": str(model),
            "gpu": vision == "gpu",
        }
    elif vision != "off" and mmproj is not None and launch.get("vision_style") == "mmproj":
        key = {
            "glimmer": "glimmer_mmproj",
            "dsv41": "dsv41_mmproj",
        }.get(core)
        if key:
            cfg[key] = str(mmproj)
        device_key = {
            "glimmer": "glimmer_vision_device",
            "dsv41": "dsv41_vision_device",
        }.get(core)
        if device_key:
            cfg[device_key] = "cpu" if vision == "cpu" else "gpu"
    return cfg, engine_args


def copy_portable_chat(dist: Path, *, program_only: bool = False) -> None:
    """Copy the portable Chat host and page into the output folder."""
    dist = Path(dist)
    web_src = HERE / "web"
    if not web_src.is_dir():
        web_src = HERE.parent / "web"
    web_dst = dist / "web"
    if not web_src.is_dir():
        raise FileNotFoundError(f"portable page files are missing: {web_src}")
    if web_src.resolve() != web_dst.resolve():
        if web_dst.exists():
            shutil.rmtree(web_dst)
        shutil.copytree(web_src, web_dst)
    portable = dist / "portable"
    portable.mkdir(parents=True, exist_ok=True)
    for name in (
        "portable_host.py",
        "portable_store.py",
        "portable_tools.py",
        "generate.py",
        "catalog.py",
        "check.py",
        "settings.py",
    ):
        src = HERE / name
        dst = portable / name
        if src.resolve() != dst.resolve():
            shutil.copy2(src, dst)
    if program_only:
        return
    (dist / "chats").mkdir(parents=True, exist_ok=True)
    (dist / "chats" / "attachments").mkdir(parents=True, exist_ok=True)
    (dist / "tool-out").mkdir(parents=True, exist_ok=True)
    ui = dist / "ui.json"
    if not ui.is_file():
        ui.write_text("{}\n", encoding="utf-8")


def workspace_start_lines() -> list[str]:
    return [
        "@echo off",
        "setlocal",
        'cd /d "%~dp0"',
        'call "%~dp0ENV.bat"',
        'if not exist "%STRATA_DIST%\\.venv\\Scripts\\python.exe" (',
        "  echo The output .venv is missing. Run CONFIG.bat and generate Start files again.",
        "  exit /b 1",
        ")",
        'if not exist "%STRATA_DIST%\\portable\\portable_host.py" (',
        "  echo portable Chat files are missing. Generate the start files again.",
        "  exit /b 1",
        ")",
        '"%STRATA_DIST%\\.venv\\Scripts\\python.exe" "%STRATA_DIST%\\portable\\portable_host.py" %*',
        "exit /b %errorlevel%",
    ]


def write_workspace_launchers(dist: Path) -> None:
    write_bat(dist / "ENV.bat", dist_env_lines())
    write_bat(dist / "release" / "ENV.bat", ["@echo off", 'call "%~dp0..\\ENV.bat"', "goto :eof"])
    write_bat(dist / "START.bat", workspace_start_lines())


def write_chat_defaults(home: Path) -> Path:
    path = Path(home) / "chat-defaults.json"
    if path.is_file():
        return path
    from portable_store import default_chat_settings

    path.write_text(json.dumps(default_chat_settings(), indent=1), encoding="utf-8")
    return path


def write_start_files(dist: Path, profile: dict, *, reuse_runtime: bool = False) -> dict:
    spec = engine(profile["core"])
    if not spec["start_fields"]:
        raise RuntimeError(f"{profile['core']} is a support core, not a model engine")
    dist = Path(dist)
    if reuse_runtime:
        prepared_python(dist)
    else:
        dist.mkdir(parents=True, exist_ok=True)
        adopt_legacy_engines(dist)
    label = slug(profile.get("label") or Path(profile["model"]).stem)
    model = resolve_model(Path(profile["model"]))
    shards = gguf_shards(model) if model.suffix.lower() == ".gguf" else [model]
    ple = find_ple_shard(shards) if spec["qwen4"] and model.suffix.lower() == ".gguf" else model
    detected = None
    try:
        from check import detect_model_core

        detected = detect_model_core(model)
    except Exception:  # noqa: BLE001
        detected = None
    if detected and detected.get("core") and detected["core"] != profile["core"]:
        raise RuntimeError(
            f"this model needs {detected['core']}, start profile wants {profile['core']}. "
            f"{detected.get('note') or ''}".strip()
        )
    mmproj_text = str(profile.get("mmproj") or "").strip()
    mmproj = find_mmproj(model, mmproj_text) if mmproj_text else None
    template = find_chat_template(model, profile.get("chat_template") or None)
    context = parse_context(profile.get("context") or spec.get("default_context") or "32k")
    port = parse_port(profile.get("port") or default_port())
    vision = str(profile.get("vision") or "off")
    if mmproj is None:
        vision = "off"
    start_profile = {**profile, "label": label, "vision": vision, "mmproj": str(mmproj) if mmproj else ""}
    if not reuse_runtime:
        ensure_start_vision_bat(dist, start_profile)
    problems = check_core(dist, start_profile)
    if problems:
        raise RuntimeError("\n".join(problems))

    if not reuse_runtime:
        ensure_runtime(dist)
    drop_copied_web(dist)
    home = adopt_legacy_model_files(dist, label)
    tokenizer = extract_tokenizer(model, home)
    if template:
        shutil.copy2(template, tokenizer / "chat_template.jinja")
    if str(profile.get("core") or "") == "hy4-flash":
        pack, _sessions = hy4_flash_home_dirs(dist, label)
        pack_tok = pack / "tokenizer"
        if pack_tok.exists():
            shutil.rmtree(pack_tok)
        shutil.copytree(tokenizer, pack_tok)

    prepared = None
    if spec["qwen4"] and model.suffix.lower() == ".gguf":
        prepared = prepare_qwen4(model, dist, label, str(profile.get("mtp") or "auto"), ple=ple)

    cfg, engine_args = build_start_config(
        spec=spec,
        profile=profile,
        dist=dist,
        label=label,
        model=model,
        context=context,
        port=port,
        vision=vision,
        mmproj=mmproj,
        prepared=prepared,
    )
    config_name = "config.json"
    cfg_path = home / config_name
    cfg_path.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    copy_portable_chat(dist)
    write_workspace_launchers(dist)
    write_chat_defaults(home)
    exe_rel = f"engines/{profile['core']}/{spec['exe']}"
    written = write_model_bats(home, exe_rel, f"models/{label}/{config_name}", engine_args, port)
    text_written = None
    if mmproj is not None and vision != "off":
        text_cfg, text_engine_args = build_start_config(
            spec=spec,
            profile=profile,
            dist=dist,
            label=label,
            model=model,
            context=context,
            port=port,
            vision="off",
            mmproj=None,
            prepared=prepared,
        )
        text_cfg_path = home / "config-text.json"
        text_cfg_path.write_text(json.dumps(text_cfg, indent=1), encoding="utf-8")
        text_written = write_model_bats(
            home,
            exe_rel,
            f"models/{label}/config-text.json",
            text_engine_args,
            port,
            stem="START-TEXT",
        )
    saved = {
        **profile,
        "label": label,
        "model": str(model),
        "shards": [str(path) for path in shards],
        "ple": str(ple),
    }
    if not reuse_runtime:
        save_profile("start", label, saved)
    (home / "profile.json").write_text(json.dumps(saved, indent=1), encoding="utf-8")
    result = {
        "config": cfg_path,
        "start": written["start"],
        "engine": written["engine"],
        "offline": written["offline"],
        "label": label,
        "home": home,
        "workspace_start": dist / "START.bat",
    }
    if text_written is not None:
        result["text_config"] = home / "config-text.json"
        result["text_start"] = text_written["start"]
        result["text_engine"] = text_written["engine"]
        result["text_offline"] = text_written["offline"]
    else:
        for leftover in (
            home / "config-text.json",
            home / "START-TEXT.bat",
            home / "START-TEXT-ENGINE.bat",
            home / "START-TEXT-OFFLINE.bat",
        ):
            if leftover.is_file():
                leftover.unlink()
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate portable compile and start files.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    build = sub.add_parser("build-bat")
    build.add_argument("--core", required=True)
    build.add_argument("--arch", default="75")
    build.add_argument("--with-vision", action="store_true")
    stage = sub.add_parser("stage")
    stage.add_argument("--core", required=True)
    stage.add_argument("--arch", default="75")
    start = sub.add_parser("start")
    start.add_argument("--profile", required=True)
    ns = parser.parse_args(argv)
    try:
        if ns.cmd == "build-bat":
            values = {"cuda_arch": ns.arch}
            if ns.with_vision:
                values["with_vision"] = "ON"
            path = write_build_bat(ns.core, values)
            print(path)
            return 0
        if ns.cmd == "stage":
            print(stage_core(ns.core, ns.arch))
            return 0
        profile = json.loads(Path(ns.profile).read_text(encoding="utf-8"))
        written = write_start_files(ready_dist(), profile)
        for key, value in written.items():
            print(f"{key}: {value}")
        return 0
    except Exception as exc:  # noqa: BLE001
        print(exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    raise SystemExit(main())
