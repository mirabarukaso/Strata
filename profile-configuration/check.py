"""Compare a start profile with a compiled engine stamp. Settings only; the model is not opened."""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from catalog import engine, startable_ids, uses_picture_reader  # noqa: E402

ARCH_CORES = {
    "hy_v4_flash": "hy4-flash",
    "inkling2": "inkling",
    "inkling2_loop": "inkling",
    "inkling2_loop_text": "inkling",
    "bailing_moe_v3": "ling32",
    "bailing_moe_v3_vl": "ling32",
    "bailing_moe_v3_vision": "ling32",
    "ling_3_2_air": "ling32",
    "muse-glimmer": "glimmer",
    "muse_glimmer": "glimmer",
    "nemochonk": "nemochonk",
    "deepseek41": "dsv41",
    "deepseek4": "dsv41",
}
QWEN4EXP_SHAPES = {
    (2048, 256, 40): "q4-lite",
    (2048, 256, 41): "q4-lite",
    (2560, 512, 48): "flash-next",
    (3072, 256, 48): "q4-mid",
    (2560, 512, 64): "q4-deep",
    (2560, 512, 65): "q4-deep",
    (4096, 512, 60): "q4-big",
    (4096, 512, 61): "q4-big",
}


def _hy4_strata_path(path: Path) -> bool:
    if path.is_dir():
        return any(path.glob("Hy4-Flash-SQ-*.strata"))
    name = path.name.lower()
    return path.suffix.lower() == ".strata" and "hy4" in name and "engram" not in name and "vision" not in name


def list_staged_cores(dist: Path) -> list[str]:
    folder = Path(dist) / "engines"
    if not folder.is_dir():
        return []
    return sorted(path.name for path in folder.iterdir() if (path / "BUILD.json").is_file())


def staged_start_cores(dist: Path | None) -> list[str]:
    if dist is None:
        return []
    startable = set(startable_ids())
    return [core for core in list_staged_cores(dist) if core in startable]


def _meta_int(meta: dict, *keys):
    for key in keys:
        if key in meta and meta[key] is not None:
            try:
                return int(meta[key])
            except (TypeError, ValueError):
                return None
    return None


def detect_model_core(model_path: str | Path) -> dict:
    """Read a GGUF header and name the portable core that matches it. Weights are not loaded."""
    raw = str(model_path or "").strip()
    if not raw:
        return {"core": None, "architecture": "", "note": ""}
    named = Path(raw)
    if _hy4_strata_path(named):
        return {"core": "hy4", "architecture": "hy4flash", "note": "This model is a Hy4-Flash .strata pack. Use hy4."}
    try:
        from generate import gguf_metadata, resolve_model

        model = resolve_model(Path(raw))
    except Exception as exc:  # noqa: BLE001
        return {"core": None, "architecture": "", "note": str(exc)}
    if _hy4_strata_path(model):
        return {"core": "hy4", "architecture": "hy4flash", "note": "This model is a Hy4-Flash .strata pack. Use hy4."}
    if model.suffix.lower() != ".gguf":
        return {"core": None, "architecture": "", "note": ""}
    try:
        meta = gguf_metadata(model)
    except Exception as exc:  # noqa: BLE001
        return {"core": None, "architecture": "", "note": f"cannot read the model header: {exc}"}
    arch = str(meta.get("general.architecture") or "")
    if arch in ARCH_CORES:
        core = ARCH_CORES[arch]
        return {"core": core, "architecture": arch, "note": f"This model is {arch}. Use {core}."}
    if arch == "qwen4exp":
        hidden = _meta_int(meta, "qwen4exp.embedding_length")
        experts = _meta_int(meta, "qwen4exp.expert_count")
        blocks = _meta_int(meta, "qwen4exp.block_count")
        core = QWEN4EXP_SHAPES.get((hidden, experts, blocks))
        if core:
            return {
                "core": core,
                "architecture": arch,
                "note": f"This model is qwen4exp, hidden {hidden}, {experts} experts, {blocks} blocks. Use {core}.",
            }
        return {
            "core": None,
            "architecture": arch,
            "note": f"This qwen4exp file has hidden {hidden}, {experts} experts, {blocks} blocks. Pick the matching core.",
        }
    if arch:
        return {"core": None, "architecture": arch, "note": f"No portable core is mapped for architecture {arch}."}
    return {"core": None, "architecture": "", "note": "The model header has no architecture."}


def choose_start_core(dist: Path | None, model_path: str = "", current: str = "") -> dict:
    """Pick the Start-page core from the output directory and, when given, the model header."""
    staged = staged_start_cores(dist)
    detected = detect_model_core(model_path)
    cores = staged or startable_ids()
    chosen = current if current in cores else ""
    note = ""
    want = detected.get("core")
    if want and want in cores:
        chosen = want
        note = detected.get("note") or ""
    elif want and staged and want not in staged:
        chosen = chosen or staged[0]
        note = f"This model needs {want}. That core is not staged in the output directory. Run BUILD-{want}.bat."
    elif staged:
        chosen = chosen or staged[0]
        if len(staged) == 1:
            note = f"The output directory has staged core {staged[0]}."
        else:
            note = "Staged cores in the output directory: " + ", ".join(staged) + "."
    else:
        chosen = chosen or (want if want in cores else "") or (cores[0] if cores else "q4-lite")
        note = detected.get("note") or "No staged engine is in the output directory yet."
    stamp = {}
    if dist is not None and chosen:
        try:
            stamp = load_stamp(dist, chosen)
        except (FileNotFoundError, RuntimeError, ValueError, OSError):
            stamp = {}
    return {
        "cores": cores,
        "core": chosen,
        "cuda_arch": str(stamp.get("cuda_arch") or ""),
        "note": note,
        "detected": want,
        "staged": staged,
    }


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
    if vision in ("gpu", "cpu") and uses_picture_reader(core) and mmproj:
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
