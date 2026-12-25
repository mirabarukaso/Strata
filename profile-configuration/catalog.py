"""CUDA engines the portable profile app can compile, and the fields each one accepts."""

from __future__ import annotations

from copy import deepcopy

from settings import default_port


COMMON_COMPILE = (
    {
        "key": "cuda_arch",
        "label": "CUDA architecture",
        "kind": "entry",
        "default": "75",
        "help": "The GPU compute capability the kernels are compiled for. 75 is RTX 20 and TITAN RTX. 86 is RTX 30. 89 is RTX 40. 120 is RTX 50. Use the number of the card that will run this core.",
    },
    {
        "key": "cuda_toolkit",
        "label": "CUDA toolkit",
        "kind": "choice",
        "choices": ("13.5",),
        "default": "13.5",
        "help": "The compile pins CUDA 13.5. CUDA_PATH on this PC may still point at 12.6, so the BUILD bat sets CUDA 13.5 itself.",
    },
    {
        "key": "vs",
        "label": "Visual Studio",
        "kind": "choice",
        "choices": ("2022",),
        "default": "2022",
        "help": "Visual Studio 2022 supplies the Windows C++ compiler. The BUILD bat calls vcvars64.bat from Build Tools or Community.",
    },
    {
        "key": "build_type",
        "label": "Build type",
        "kind": "choice",
        "choices": ("Release",),
        "default": "Release",
        "help": "Release is the optimized engine. This portable compile uses Release only.",
    },
    {
        "key": "tests",
        "label": "Build tests",
        "kind": "choice",
        "choices": ("OFF", "ON"),
        "default": "OFF",
        "help": "OFF builds only the engine program. ON also builds the engine test suite, which takes longer and is not needed to start a model.",
    },
)

VISION_COMPILE = {
    "key": "with_vision",
    "label": "Also compile vision",
    "kind": "choice",
    "choices": ("OFF", "ON"),
    "default": "OFF",
    "help": "This core can use mmproj. ON also writes BUILD-vision.bat and compiles the picture reader with this core. OFF compiles only this core. A later start that sets mmproj writes BUILD-vision.bat if the picture reader is missing.",
}


def _engine(**kwargs):
    item = {
        "program": "strata",
        "exe": "strata.exe",
        "geometry": "",
        "source": "engine",
        "target": "strata",
        "cmake_flags": [],
        "needs_vision": False,
        "qwen4": False,
        "compile_fields": COMMON_COMPILE,
        "start_fields": ("model", "label", "context", "port", "mmproj", "chat_template", "vision"),
        "summary": "",
    }
    item.update(kwargs)
    if item["program"] != "strata-vision" and "mmproj" in item["start_fields"]:
        item["compile_fields"] = tuple(item["compile_fields"]) + (VISION_COMPILE,)
    return item


ENGINES = {
    "flash-next": _engine(
        title="Qwen3.8-Flash-Next",
        geometry="flash_next",
        needs_vision=True,
        summary="Published Qwen3.8-Flash-Next shape. Hidden 2560, 48 layers, 24:2 heads, 512 experts top-10. This is the default strata geometry.",
        start_fields=("model", "label", "context", "port", "kv", "mmproj", "chat_template", "vision", "mtp"),
    ),
    "q4-lite": _engine(
        title="Qwen4-35B-A3B",
        geometry="q4_lite",
        needs_vision=True,
        qwen4=True,
        summary="Published Qwen4-35B-A3B shape. Hidden 2048, 40 trunk layers, 16:2 heads, 256 experts top-8, plus one MTP layer in the GGUF. A flash_next engine cannot load this model.",
        start_fields=("model", "label", "context", "port", "kv", "effort", "mmproj", "chat_template", "vision", "mtp"),
    ),
    "q4-mid": _engine(
        title="Q4 mid geometry",
        geometry="q4_mid",
        summary="Synthetic 122B-A10B class shape for kernel work. Hidden 3072, 48 layers, 32:2 heads, 256 experts top-8. This tree has no published model for it.",
    ),
    "q4-deep": _engine(
        title="Q4 deep geometry",
        geometry="q4_deep",
        summary="Synthetic Flash-Next shape with 64 layers. Hidden size, heads, and experts stay at the Flash-Next values. This tree has no published model for it.",
    ),
    "q4-big": _engine(
        title="Q4 big geometry",
        geometry="q4_big",
        summary="Synthetic 397B-A17B class shape for kernel work. Hidden 4096, 60 layers, 32:2 heads, 512 experts top-10. This tree has no published model for it.",
    ),
    "vision": _engine(
        title="Picture reader",
        program="strata-vision",
        exe="strata-vision.exe",
        source="terminal/tools/vision",
        target="strata-vision",
        cmake_flags=["-DSTRATA_VISION_CUDA=ON", "-DSTRATA_PORTABLE=ON"],
        summary="The picture reader used when vision is on. Compile this core if a start profile sets vision to gpu or cpu.",
        start_fields=(),
    ),
    "inkling": _engine(
        title="Inkling-2-Mini",
        program="strata-inkling",
        exe="strata-inkling.exe",
        target="strata-inkling",
        cmake_flags=["-DSTRATA_BUILD_INKLING=ON", "-DSTRATA_BUILD_HY4=OFF"],
        summary="Inkling-2-Mini engine. The program is strata-inkling.exe, with its own CMake flags.",
        start_fields=("model", "label", "context", "port", "kv", "mmproj", "chat_template", "vision"),
    ),
    "hy4": _engine(
        title="Hy4-Flash",
        program="strata-hy4",
        exe="strata-hy4.exe",
        target="strata-hy4",
        cmake_flags=["-DSTRATA_BUILD_HY4=ON", "-DSTRATA_BUILD_INKLING=OFF"],
        summary="Tencent Hy4-Flash engine. The program is strata-hy4.exe.",
    ),
    "ling32": _engine(
        title="Ling-3.2-Air",
        program="strata-ling32",
        exe="strata-ling32.exe",
        target="strata-ling32",
        cmake_flags=["-DSTRATA_BUILD_LING32=ON", "-DSTRATA_BUILD_HY4=OFF", "-DSTRATA_BUILD_INKLING=OFF", "-DLING32_CUDA=ON"],
        summary="Ling-3.2-Air engine. The program is strata-ling32.exe, with CUDA enabled for Ling.",
    ),
    "nemochonk": _engine(
        title="NemoChonk-Nano-95B-A7B",
        program="strata-nemochonk",
        exe="strata-nemochonk.exe",
        target="strata-nemochonk",
        cmake_flags=["-DSTRATA_BUILD_NEMOCHONK=ON", "-DSTRATA_BUILD_INKLING=OFF"],
        needs_vision=True,
        summary="NemoChonk-Nano-95B-A7B engine. The program is strata-nemochonk.exe.",
    ),
    "glimmer": _engine(
        title="Muse-Glimmer 1.5",
        program="strata-glimmer",
        exe="strata-glimmer.exe",
        target="strata-glimmer",
        cmake_flags=["-DSTRATA_BUILD_GLIMMER=ON", "-DSTRATA_BUILD_INKLING=OFF"],
        needs_vision=True,
        summary="Muse-Glimmer 1.5 engine. The program is strata-glimmer.exe.",
    ),
    "dsv41": _engine(
        title="DeepSeek-V4.1-Flash-1214",
        program="strata-dsv41",
        exe="strata-dsv41.exe",
        target="strata-dsv41",
        cmake_flags=["-DSTRATA_BUILD_DSV41=ON", "-DSTRATA_BUILD_INKLING=OFF"],
        summary="DeepSeek-V4.1-Flash-1214 engine. The program is strata-dsv41.exe.",
    ),
}

START_CHOICES = {
    "kv": ("", "int8", "q4_0", "k8v4", "fp16"),
    "effort": ("", "off", "low", "high", "xhigh"),
    "vision": ("off", "gpu", "cpu"),
    "mtp": ("auto", "on", "off"),
}


def engine_ids() -> list[str]:
    return list(ENGINES)


def startable_ids() -> list[str]:
    return [core for core, spec in ENGINES.items() if spec["start_fields"]]


def engine(core: str) -> dict:
    if core not in ENGINES:
        raise KeyError(f"unknown engine: {core}")
    return deepcopy(ENGINES[core])


def can_use_mmproj(core: str) -> bool:
    spec = engine(core)
    return core != "vision" and "mmproj" in spec["start_fields"]


def wants_vision_compile(core: str, values: dict | None = None) -> bool:
    if not can_use_mmproj(core):
        return False
    raw = str((values or {}).get("with_vision") or "OFF").strip().upper()
    return raw in ("ON", "TRUE", "1", "YES")


def compile_defaults(core: str) -> dict:
    spec = engine(core)
    values = {field["key"]: field["default"] for field in spec["compile_fields"]}
    values["core"] = core
    return values


def start_defaults(core: str) -> dict:
    spec = engine(core)
    values = {
        "core": core,
        "model": "",
        "label": "",
        "context": "32k",
        "port": str(default_port()),
        "kv": "int8" if "kv" in spec["start_fields"] else "",
        "effort": "low" if "effort" in spec["start_fields"] else "",
        "mmproj": "",
        "chat_template": "",
        "vision": "gpu" if can_use_mmproj(core) else "off",
        "mtp": "auto" if "mtp" in spec["start_fields"] else "off",
        "cuda_arch": "75",
    }
    return values
