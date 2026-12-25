"""Compare a start profile with a compiled engine stamp. Settings only; the model is not opened."""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from catalog import can_use_mmproj, engine  # noqa: E402


def list_staged_cores(dist: Path) -> list[str]:
    folder = Path(dist) / "engines"
    if not folder.is_dir():
        return []
    return sorted(path.name for path in folder.iterdir() if (path / "BUILD.json").is_file())


def load_stamp(dist: Path, core: str) -> dict:
    path = Path(dist) / "engines" / core / "BUILD.json"
    if not path.is_file():
        raise FileNotFoundError(f"BUILD.json is missing for {core}: compile BUILD-{core}.bat first")
    return json.loads(path.read_text(encoding="utf-8"))


def check_core(dist: Path, profile: dict) -> list[str]:
    """Return mismatch lines. An empty list means the compiled core matches the start profile."""
    dist = Path(dist)
    core = str(profile.get("core") or "")
    problems: list[str] = []
    if not core:
        return ["start profile has no engine"]
    try:
        spec = engine(core)
    except KeyError as exc:
        return [str(exc)]
    if not spec["start_fields"]:
        return [f"{core} is a support core, not a model engine. Pick a model core on the Start page."]
    folder = dist / "engines" / core
    exe = folder / spec["exe"]
    if not exe.is_file():
        problems.append(f"{exe} is missing. Run BUILD-{core}.bat.")
    try:
        stamp = load_stamp(dist, core)
    except FileNotFoundError as exc:
        problems.append(str(exc))
        return problems
    if stamp.get("core") != core:
        problems.append(f"BUILD.json core is {stamp.get('core')!r}, start profile wants {core!r}")
    if spec["geometry"] and stamp.get("geometry") != spec["geometry"]:
        problems.append(
            f"{core} was compiled for geometry {stamp.get('geometry')!r}, this start needs {spec['geometry']!r}. "
            f"Rebuild with BUILD-{core}.bat."
        )
    if stamp.get("program") != spec["program"]:
        problems.append(f"{core} program is {stamp.get('program')!r}, this start needs {spec['program']!r}")
    want_arch = str(profile.get("cuda_arch") or stamp.get("cuda_arch") or "")
    if want_arch and str(stamp.get("cuda_arch") or "") != want_arch:
        problems.append(
            f"{core} CUDA arch is {stamp.get('cuda_arch')!r}, start profile wants {want_arch!r}. "
            f"Rebuild with BUILD-{core}.bat."
        )
    vision = str(profile.get("vision") or "off")
    mmproj = str(profile.get("mmproj") or "").strip()
    if vision in ("gpu", "cpu") and can_use_mmproj(core) and mmproj:
        reader = dist / "engines" / "vision" / "strata-vision.exe"
        if not reader.is_file():
            problems.append("picture reader is missing. Run BUILD-vision.bat.")
        else:
            try:
                vision_stamp = load_stamp(dist, "vision")
            except FileNotFoundError as exc:
                problems.append(str(exc))
            else:
                if vision == "gpu" and str(vision_stamp.get("vision_cuda") or "").upper() not in ("ON", "TRUE", "1"):
                    problems.append("vision core was not compiled with CUDA. Rebuild with BUILD-vision.bat.")
    return problems
