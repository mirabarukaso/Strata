"""Rebuild the installed CUDA cores, then publish only verified program files."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
import hashlib
from importlib import metadata
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile

import catalog
import check
import generate
import portable_host
import settings


@dataclass(frozen=True)
class Core:
    name: str
    arch: str
    tests: str
    cache: str


def require(condition, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def local(root: Path, relative: str | Path) -> Path:
    """Never follow a junction/symlink when writing, moving or restoring workspace files."""
    rel = Path(relative)
    require(rel.parts and not rel.anchor and ".." not in rel.parts and ":" not in str(rel),
            f"Invalid workspace path: {relative}")
    path = root
    for part in rel.parts:
        path /= part
        try:
            info = path.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise RuntimeError(f"Linked workspace path: {path}")
    return path


def read_object(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise RuntimeError(f"Cannot read {path}: {exc}") from exc
    require(isinstance(data, dict), f"Expected a JSON object: {path}")
    return data


def engine_version() -> str:
    cmake = generate.checkout_root() / "engine" / "CMakeLists.txt"
    match = re.search(r"^project\(strata VERSION ([0-9.]+) ", cmake.read_text(encoding="utf-8"), re.M)
    require(match, f"Cannot determine engine version in {cmake}")
    return match[1]


def build_settings(root: Path, name: str, arch: str) -> Core:
    build = local(root, "build-" + name)
    cache = local(build, "CMakeCache.txt")
    if not cache.is_file():
        return Core(name, arch, "OFF", "separate" if build.exists() else "new")
    fields = dict(re.findall(r"^(\w+):\w+=(.*)$", cache.read_text(encoding="utf-8"), re.M))
    spec = catalog.engine(name)
    source = generate.checkout_root() / spec["source"]
    compiler = generate.cuda_bin() / "nvcc.exe"
    compatible = (
        fields.get("CMAKE_GENERATOR") == "Ninja"
        and fields.get("CMAKE_BUILD_TYPE") == "Release"
        and fields.get("CMAKE_CUDA_ARCHITECTURES") == arch
        and Path(fields.get("CMAKE_CACHEFILE_DIR", "")) == build
        and Path(fields.get("CMAKE_HOME_DIRECTORY", "")) == source
        and Path(fields.get("CMAKE_CUDA_COMPILER", "")) == compiler
        and all(Path(fields.get(key, "")).is_file() for key in ("CMAKE_CXX_COMPILER", "CMAKE_MAKE_PROGRAM"))
        and (not spec["geometry"] or fields.get("STRATA_GEOMETRY") == spec["geometry"])
        and not fields.get("STRATA_GEOMETRY_FILE")
    )
    if compatible:
        # CMake/Ninja write below the cache root, including existing object folders.
        for parent, dirs, files in os.walk(build):
            for entry in dirs + files:
                local(Path(parent), entry)
    tests = "ON" if fields.get("STRATA_BUILD_TESTS") == "ON" else "OFF"
    return Core(name, arch, tests, "incremental" if compatible else "separate")


def validate_models(root: Path, cores: list[Core]) -> int:
    arches = {core.name: core.arch for core in cores}
    count = 0
    for folder in local(root, "models").glob("*"):
        if not folder.is_dir():
            continue
        local(root, folder.relative_to(root))
        cfg = folder / "config.json"
        profile = folder / "profile.json"
        text_cfg = folder / "config-text.json"
        if not cfg.is_file():
            require(not profile.exists() and not text_cfg.exists(), f"Missing {cfg}")
            continue
        count += 1
        saved = read_object(local(root, profile.relative_to(root))) if profile.exists() else {}
        expected = saved.get("core")
        for path in (cfg, text_cfg):
            if not path.exists():
                continue
            data = read_object(local(root, path.relative_to(root)))
            name = data.get("portable_core")
            require(isinstance(name, str) and name in arches and name != "vision", f"Unknown or missing core: {path}")
            require(expected in (None, name) and str(saved.get("cuda_arch") or arches[name]) == arches[name],
                    f"Conflicting core or CUDA architecture: {path}")
            expected = name
            spec = catalog.engine(name)
            require(Path(str(data.get("exe", ""))) == Path("engines", name, spec["exe"])
                    and data.get("cwd", ".") == "."
                    and data.get("portable_program", spec["program"]) == spec["program"],
                    f"Check engine reference in {path}")
            vision = data.get("vision")
            if vision is not None:
                require(isinstance(vision, dict) and "vision" in arches and catalog.uses_picture_reader(name)
                        and Path(str(vision.get("exe", ""))) == Path("engines/vision/strata-vision.exe"),
                        f"Check vision reference in {path}")
    return count


def discover(root: Path) -> tuple[list[Core], int]:
    engines = local(root, "engines")
    require(engines.is_dir(), f"Not a staged workspace: {root}")
    names = check.list_staged_cores(root)
    for folder in engines.iterdir():
        local(engines, folder.name)
        if folder.is_dir():
            require(folder.name in names, f"Missing {folder / 'BUILD.json'}")
    require(names, "No staged engines found. Use CONFIG.bat for a first build.")
    cores = []
    for name in names:
        require(name in catalog.engine_ids(), f"Unsupported engine: {name}")
        spec = catalog.engine(name)
        path = local(engines, Path(name) / "BUILD.json")
        try:
            stamp = check.load_stamp(root, name)
        except ValueError as exc:
            raise RuntimeError(f"Invalid {path}: {exc}") from exc
        require(isinstance(stamp, dict), f"Invalid {path}")
        for key, expected in {"core": name, "backend": "cuda", "program": spec["program"],
                              "exe": spec["exe"], "geometry": spec["geometry"]}.items():
            require(stamp.get(key) == expected, f"Inconsistent {key} in {path}; expected {expected!r}")
        arch = str(stamp.get("cuda_arch", ""))
        require(re.fullmatch(r"[0-9]{2,3}a?", arch), f"Invalid CUDA architecture in {path}")
        require(name != "vision" or stamp.get("vision_cuda") == "ON", f"Expected CUDA vision in {path}")
        exe = local(engines, Path(name) / spec["exe"])
        require(exe.is_file(), f"Missing {exe}")
        cores.append(build_settings(root, name, arch))
    return cores, validate_models(root, cores)


def check_idle(root: Path) -> None:
    # CIM sees the command line even when a venv delegates to the system python.exe.
    script = r"""
$ErrorActionPreference = 'Stop'
$prefix = $env:STRATA_REBUILD_ROOT + '\'
Get-CimInstance Win32_Process | Where-Object {
  ($_.ProcessId -ne [int]$env:STRATA_REBUILD_PID) -and
  ($_.Name -match '^(pythonw?|strata[^.]*|ncx|ninja|cmake)\.exe$') -and (
    ($_.ExecutablePath -and $_.ExecutablePath.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) -or
    ($_.CommandLine -and $_.CommandLine.Replace('/','\').IndexOf($prefix, [StringComparison]::OrdinalIgnoreCase) -ge 0)
  )
} | ForEach-Object { "$($_.Name) PID $($_.ProcessId)" }
"""
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                            env={**os.environ, "STRATA_REBUILD_ROOT": str(root), "STRATA_REBUILD_PID": str(os.getpid())},
                            capture_output=True,
                            text=True, errors="replace", timeout=30)
    require(result.returncode == 0, f"Cannot check workspace processes: {result.stderr.strip()}")
    require(not result.stdout.strip(), f"Close the workspace processes first:\n{result.stdout.strip()}")


@contextmanager
def workspace_lock(root: Path):
    import msvcrt

    path = local(root, ".rebuild/lock")
    path.parent.mkdir(exist_ok=True)
    with path.open("a+b") as handle:
        handle.seek(0)
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise RuntimeError(f"Another rebuild is running in {root}") from exc
        yield  # Closing the handle also releases the lock after an exception.


def workspace(value: str | None, interactive: bool) -> Path:
    chosen = settings.output_dir() if value is None else value
    if chosen is None and interactive:
        from tkinter import filedialog
        chosen = filedialog.askdirectory(title="Choose an existing Strata output folder", mustexist=True)
    require(chosen, "Select an existing output in CONFIG or pass --output PATH.")
    requested = Path(os.path.abspath(Path(chosen).expanduser()))
    if requested.parts[1:]:
        local(Path(requested.anchor), requested.relative_to(requested.anchor))
    root = settings.validate_output_dir(chosen)
    require(root.is_dir() and root.parent != root and not generate.checkout_root().is_relative_to(root),
            f"Invalid output directory: {root}")
    local(root, ".rebuild")
    return root


def cuda_files() -> list[Path]:
    dlls = [generate.cuda_bin() / "x64" / name for name in generate.CUDA_DLLS]
    for path in [generate.cuda_bin() / "nvcc.exe", *dlls]:
        require(path.is_file(), f"CUDA 13.5 file missing: {path}")
    return dlls


def compile_core(root: Path, job: Path, core: Core) -> None:
    values = {"cuda_arch": core.arch, "tests": core.tests}
    lines = generate.compile_lines(core.name, values, root, checkout="%STRATA_REBUILD_SOURCE%")
    bat = job / f"build-{core.name}.bat"
    generate.write_bat(bat, lines + ["exit /b 0"])
    build = local(root, "build-" + core.name)
    if core.cache == "separate":
        build.rename(job / ("old-" + build.name))
    log = bat.with_suffix(".log")
    print(f"Building {core.name}: {log}")
    env = {**os.environ, "STRATA_REBUILD_SOURCE": str(generate.checkout_root())}
    with log.open("wb") as stream:
        result = subprocess.run(["cmd.exe", "/d", "/c", bat.name], cwd=job, env=env,
                                stdout=stream, stderr=subprocess.STDOUT)
    require(result.returncode == 0, f"{core.name} build failed. See {log}")
    exe = generate.find_built_exe(core.name, build=build)
    local(root, exe.relative_to(root))
    generate.pack_core(core.name, core.arch, exe, job / "candidate" / "engines" / core.name)


def probe(root: Path, cores: list[Core], *, stage=False) -> None:
    for core in cores:
        folder = root / "engines" / core.name
        for name in generate.CUDA_DLLS:
            require((folder / name).is_file(), f"Missing {folder / name}")
    if stage:
        results = portable_host.check_backends(root)["backends"]
    else:
        results = [portable_host.probe_backend(root / "engines" / c.name) for c in cores]
    require([r["core"] for r in results] == [c.name for c in cores], "Backend list changed")
    for row in results:
        name = row["core"]
        version = row["version"].split()
        require(row["ok"] and version and version[0] == catalog.engine(name)["program"],
                f"{name} --version failed: {row['error'] or row['version']}")
        if name in {"glimmer", "q4-lite"}:
            require(version[1:2] == [engine_version()], f"Wrong engine version: {row['version']}")
        print(f"  {name}: {row['version']}")


# Run the copied modules with their own interpreter. Bind an ephemeral loopback port;
# the host's normal main() would save the selected port in the user's ui.json.
SMOKE = """
import json, sys, threading
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import portable_host as host
host.RUNTIME = host.Runtime(Path.cwd())
with host.ThreadingHTTPServer(('127.0.0.1', 0), host.Handler) as server:
    threading.Thread(target=server.serve_forever, daemon=True).start()
    def get(path):
        with host.LOCAL_HTTP.open(f'http://127.0.0.1:{server.server_port}{path}', timeout=5) as response:
            return response.read()
    health = json.loads(get('/health'))
    if health['status'] != 'ok' or health['loaded'] or b'Strata Portable' not in get('/'):
        raise RuntimeError('Unexpected health or index page')
    for asset in ('app.js', 'app.css', 'markdown.js', 'vendor/katex/dist/katex.min.js', 'vendor/katex/dist/katex.min.css'):
        if not get('/web/' + asset):
            raise RuntimeError(asset)
    server.shutdown()
"""


def smoke(root: Path, py: Path, job: Path) -> None:
    require(not (root / "serve/web").exists(), "Official serve/web must not be staged")
    with tempfile.TemporaryDirectory(dir=job) as tmp:
        shutil.copytree(root / "web", Path(tmp) / "web")
        env = {k: v for k, v in os.environ.items() if not k.startswith("STRATA_")}
        env.update(STRATA_PORTABLE_ROOT=tmp, STRATA_HOME=tmp, PYTHONNOUSERSITE="1", PYTHONUTF8="1",
                   PYTHONPATH=os.pathsep.join([str(root), str(root / "tools")]), TEMP=tmp, TMP=tmp)
        for line in generate.OFFLINE_ENV:
            key, value = line.split('"')[1].split("=")
            env[key] = value
        log = job / "runtime.log"
        with log.open("ab") as stream:
            for cmd in ([str(root / "serve/server.py"), "--help"], ["-c", SMOKE, str(root / "portable")]):
                result = subprocess.run([str(py), "-B", *cmd], env=env, cwd=tmp, stdout=stream,
                                        stderr=subprocess.STDOUT, timeout=60)
                require(result.returncode == 0, f"Runtime check failed. See {log}")
    print("  serve --help, WebUI assets and loopback /health OK (no model loaded)")


REUSE = "reuse verified .venv"
MARKER = "upgrade .requirements-ok only"
INSTALL = "prepare isolated .venv (uv cache first, then PyPI if needed)"


def pins_match(root: Path, req: Path) -> bool:
    """Read metadata only, without starting the output interpreter or asking uv to resolve."""
    cfg = local(root, ".venv/pyvenv.cfg")
    if not cfg.is_file() or not local(root, generate.venv_python(root).relative_to(root)).is_file():
        return False
    match = re.search(r"^version(?:_info)?\s*=\s*(\d+)\.(\d+)", cfg.read_text(encoding="utf-8"), re.M)
    if not match:
        return False
    version = tuple(map(int, match.groups()))
    site = local(root, ".venv/Lib/site-packages")
    installed = {d.name.lower().replace("_", "-"): d.version for d in metadata.distributions(path=[str(site)]) if d.name}
    for line in req.read_text(encoding="utf-8").splitlines():
        pin, _, marker = line.partition("#")[0].partition(";")
        if not pin.strip():
            continue
        # The checkout uses exact pins and these two marker types only. Leave
        # unfamiliar syntax to uv in a fresh candidate, never assume it matches.
        if marker.strip():
            if marker.strip() == 'sys_platform == "win32"':
                if sys.platform != "win32":
                    continue
            else:
                m = re.fullmatch(r'python_version (>=|==|<) "(\d+)\.(\d+)"', marker.strip())
                if not m:
                    return False
                target = (int(m[2]), int(m[3]))
                if not {">=": version >= target, "<": version < target, "==": version == target}[m[1]]:
                    continue
        name, sep, wanted = pin.strip().partition("==")
        if not sep or installed.get(name.lower().replace("_", "-")) != wanted:
            return False
    return True


def dependencies(root: Path) -> str:
    req = generate.checkout_root() / "terminal/requirements.txt"
    old = local(root, "requirements.txt")
    local(root, ".venv/.requirements-ok")
    stamp = generate.requirements_stamp(req)
    if not old.is_file() or generate.requirements_stamp(old) != stamp or not pins_match(root, req):
        return INSTALL
    return REUSE if generate.venv_ready(root, stamp) else MARKER


def prepare_runtime(root: Path, stage: Path, deps: str) -> Path:
    generate.copy_runtime_files(stage)
    generate.copy_portable_chat(stage, program_only=True)
    generate.write_workspace_launchers(stage)
    req = stage / "requirements.txt"
    if deps == INSTALL:
        (stage / "tmp").mkdir()
        return generate.ensure_uv_venv(stage, req, cache=local(root, "cache/uv"))
    if deps == MARKER:
        marker = stage / ".venv/.requirements-ok"
        marker.parent.mkdir()
        marker.write_text(generate.requirements_stamp(req) + "\n", encoding="utf-8")
    return generate.venv_python(root)


def protected(root: Path) -> dict[str, str]:
    result = {}
    for pattern in ("*.json", "config/**/*.json", "portable/profiles/**/*.json", "models/*/*.json",
                    "models/*/*.bat", "models/*/*.jinja", "models/*/tokenizer/*.jinja", "skills/**/*.json"):
        for path in root.glob(pattern):
            rel = path.relative_to(root)
            if local(root, rel).is_file():
                result[rel.as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def check_protected(root: Path, before: dict) -> None:
    require(protected(root) == before, "Protected settings changed during rebuild. Check the workspace.")
    print(f"  Protected files unchanged: {len(before)} (SHA-256)")


def managed(rel: str) -> bool:
    """The same allowlist gates both publication and recovery from a saved journal."""
    if rel in {"START.bat", "ENV.bat", "release/ENV.bat", "requirements.txt", "state/backends.json",
               ".venv", ".venv/.requirements-ok", "serve/web"}:
        return True
    path = Path(rel)
    if len(path.parts) < 2 or path.as_posix() != rel or ".." in path.parts or path.anchor:
        return False
    top = path.parts[0]
    if top == "engines" and len(path.parts) == 3 and path.parts[1] in catalog.engine_ids():
        return path.name in {"BUILD.json", catalog.engine(path.parts[1])["exe"], *generate.CUDA_DLLS}
    if top == "portable":
        return len(path.parts) == 2 and path.name in {
            "portable_host.py", "portable_store.py", "portable_tools.py", "generate.py",
            "catalog.py", "check.py", "settings.py",
        }
    if top == "web":
        return (generate.HERE / path).is_file()
    if top in {"serve", "tools", "strata_control", "data"} and not rel.startswith("serve/web/"):
        return (generate.checkout_root() / "terminal" / path).is_file()
    return False


def entries(root: Path, stage: Path) -> dict[str, bool]:
    paths = []
    for child in stage.iterdir():
        if child.name == "tmp":
            continue
        if child.name == ".venv" and generate.venv_python(stage).is_file():
            paths.append(".venv")
        elif child.is_file():
            paths.append(child.name)
        else:
            paths.extend(p.relative_to(stage).as_posix() for p in child.rglob("*") if p.is_file())
    if local(root, "serve/web").exists():
        paths.append("serve/web")  # Backup only: never ship the official page.
    result = {}
    for rel in sorted(paths):
        require(managed(rel), f"Not a managed file: {rel}")
        target = local(root, rel)
        local(stage, rel)
        require(not target.is_dir() or rel in {".venv", "serve/web"}, f"Directory in place of a file: {target}")
        result[rel] = target.exists()
    return result


def journal(job: Path, status: str, files: dict) -> None:
    temp = local(job, "journal.tmp")
    with temp.open("w", encoding="utf-8") as stream:
        json.dump({"status": status, "files": files}, stream, indent=1)
        stream.flush()
        os.fsync(stream.fileno())
    temp.replace(job / "journal.json")


def restore_job(root: Path, rollback: bool) -> Path | None:
    last = None
    for job in sorted(local(root, ".rebuild").glob("*"), reverse=True):
        if not re.fullmatch(r"\d{8}-\d{6}-\d{6}", job.name):
            continue
        path = local(root, job.relative_to(root) / "journal.json")
        if not path.is_file():
            continue  # A compile that did not reach deployment.
        status = read_object(path).get("status")
        if status in ("switching", "restoring"):
            return job
        require(status in ("complete", "restored"), f"Unknown deployment status in {path}")
        if status == "complete" and last is None:
            last = job
    if rollback:
        require(last, "No completed deployment to roll back.")
        return last
    return None


def move(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    require(not target.exists(), f"Unexpected file: {target}")
    source.rename(target)


def undo(root: Path, job: Path) -> None:
    record = read_object(local(job, "journal.json"))
    files = record.get("files")
    require(isinstance(files, dict) and files, f"Invalid restore manifest: {job}")
    actions = []
    for rel, existed in files.items():
        require(managed(rel) and isinstance(existed, bool), f"Invalid restore entry: {rel}")
        live = local(root, rel)
        old = local(job, "backup/" + rel)
        new = local(job, "candidate/" + rel)
        if record["status"] == "complete" and existed:
            require(old.exists(), f"Missing backup: {old}")
        actions.append((live, old, new, existed))
    journal(job, "restoring", files)
    # Atomic same-volume moves are their own progress markers: an old file
    # still in backup needs restoring, an unconsumed candidate was not installed.
    for live, old, new, existed in reversed(actions):
        if old.exists() or not existed:
            if live.exists() and not new.exists():
                move(live, new)
            if old.exists():
                move(old, live)
    journal(job, "restored", files)


def deploy(root: Path, job: Path, cores: list[Core], before: dict) -> None:
    stage = job / "candidate"
    files = entries(root, stage)
    check_idle(root)
    check_protected(root, before)
    journal(job, "switching", files)
    try:
        with (job / "deploy.log").open("w", encoding="utf-8", buffering=1) as log:
            for rel, existed in files.items():
                live = local(root, rel)
                if existed:
                    move(live, job / "backup" / rel)
                if rel != "serve/web":
                    move(stage / rel, live)
                print(rel, file=log)
        print("Checking deployed files...")
        discover(root)
        probe(root, cores)
        smoke(root, generate.prepared_python(root), job)
        check_protected(root, before)
        journal(job, "complete", files)
    except BaseException:
        print(f"Deployment failed. Restoring from {job}...")
        undo(root, job)
        raise


def rebuild(root: Path, cores: list[Core], deps: str) -> None:
    job = root / ".rebuild" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    job.mkdir()
    print(f"Logs: {job}")
    before = protected(root)
    for core in cores:
        compile_core(root, job, core)
    stage = job / "candidate"
    print("Checking candidate...")
    probe(stage, cores, stage=True)
    require(dependencies(root) == deps, "Python dependency plan changed. Review the plan again.")
    py = prepare_runtime(root, stage, deps)
    smoke(stage, py, job)
    require([(c.name, c.arch) for c in discover(root)[0]] == [(c.name, c.arch) for c in cores],
            "Engine list or architecture changed")
    deploy(root, job, cores, before)
    print(f"Backup: {job / 'backup'}\nStart: {root / 'START.bat'}")


def preview(root: Path):
    cores, models = discover(root)
    previous = {}
    try:
        rows = read_object(local(root, "state/backends.json")).get("backends")
        if isinstance(rows, list):
            previous = {str(r.get("core")): str(r.get("version")) for r in rows if isinstance(r, dict)}
    except RuntimeError:
        pass  # Only a hint, not an input to the build.
    print(f"Engine {engine_version()}, CUDA 13.5, Release, Ninja; {models} model(s)")
    for core in cores:
        print(f"  {core.name}: sm_{core.arch}, {core.cache}; last: {previous.get(core.name, 'unknown')!r}")
    deps = dependencies(root)
    print(f"Python: {deps}. Refresh engines, service, portable WebUI and launchers.")
    free = shutil.disk_usage(root).free
    print(f"Free: {free / 2**30:.1f} GiB")
    require(free >= 2**30 + len(cores) * sum(p.stat().st_size for p in cuda_files()),
            "Insufficient free space for candidate engines and runtime.")
    return cores, deps


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--output", help="Existing output folder (default: CONFIG selection)")
    parser.add_argument("--plan", action="store_true", help="Inspect only; never build, change or restore files")
    parser.add_argument("--yes", action="store_true", help="Skip the confirmation")
    parser.add_argument("--rollback", action="store_true", help="Restore the last deployment")
    args = parser.parse_args(argv)
    try:
        root = workspace(args.output, not (args.plan or args.yes))
        print(f"Output: {root}\nKeep models, profiles, settings, chats, skills and custom data.")
        restore = restore_job(root, args.rollback)
        if restore:
            print(f"Restore program files first: {restore}")
        else:
            cores, deps = preview(root)
        if args.plan:
            return 0
        if not args.yes and input("Continue? [y/N] ").strip().lower() not in {"y", "yes"}:
            print("Cancelled.")
            return 0
        check_idle(root)
        with workspace_lock(root):
            require(restore_job(root, args.rollback) == restore, "Workspace changed. Review the plan again.")
            if restore:
                undo(root, restore)
                print("Restored. Run REBUILD again for a new build.")
            else:
                require(discover(root)[0] == cores, "Engine inventory changed. Review the plan again.")
                rebuild(root, cores, deps)
        return 0
    except (EOFError, OSError, ValueError, RuntimeError, subprocess.SubprocessError, KeyboardInterrupt) as exc:
        print(f"REBUILD stopped: {exc or type(exc).__name__}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
