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
        "picture_reader": False,
        "compile_fields": COMMON_COMPILE,
        "start_fields": ("model", "label", "context", "port", "mmproj", "chat_template", "vision"),
        "summary": "",
        "default_context": "32k",
        "arch": "",
        "model_flag": "--native",
        "context_flag": "--max-context",
        "kv_choices": (),
        "default_kv": "",
        "prefill": False,
        "vision_style": "none",
        "extra_args": (),
    }
    item.update(kwargs)
    if item["picture_reader"]:
        item["needs_vision"] = True
        item["compile_fields"] = tuple(item["compile_fields"]) + (VISION_COMPILE,)
    return item


ENGINES = {
    "flash-next": _engine(
        title="Qwen3.8-Flash-Next",
        geometry="flash_next",
        picture_reader=True,
        summary="Published Qwen3.8-Flash-Next shape. Hidden 2560, 48 layers, 24:2 heads, 512 experts top-10. This is the default strata geometry. Launcher: strata.exe.",
        start_fields=("model", "label", "context", "port", "kv", "mmproj", "chat_template", "vision", "mtp"),
        arch="qwen4exp",
        model_flag="--native",
        context_flag="--max-context",
        kv_choices=("", "int8", "q4_0", "k8v4", "fp16"),
        default_kv="int8",
        prefill=True,
        vision_style="reader",
        extra_args=("--prefill", "auto"),
    ),
    "q4-lite": _engine(
        title="Qwen4-35B-A3B",
        geometry="q4_lite",
        picture_reader=True,
        qwen4=True,
        summary="Published Qwen4-35B-A3B shape. Hidden 2048, 40 trunk layers, 16:2 heads, 256 experts top-8, plus one MTP layer in the GGUF. A flash_next engine cannot load this model. Launcher: strata.exe.",
        start_fields=("model", "label", "context", "port", "kv", "effort", "mmproj", "chat_template", "vision", "mtp"),
        arch="qwen4exp_q4_lite",
        model_flag="--native",
        context_flag="--max-context",
        kv_choices=("", "int8", "fp16", "fp8", "k8v4", "q4_0"),
        default_kv="int8",
        prefill=True,
        vision_style="reader",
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
        summary="Inkling-2-Mini engine. The program is strata-inkling.exe, with its own CMake flags. Launcher: strata-inkling.exe.",
        start_fields=("model", "label", "context", "port", "kv", "mmproj", "chat_template", "vision"),
        default_context="128k",
        arch="inkling2_loop",
        model_flag="--native",
        context_flag="--max-context",
        kv_choices=("", "auto", "fp16", "fp8", "k8v8", "k8v4"),
        default_kv="",
        vision_style="file",
    ),
    "hy4": _engine(
        title="Hy4-Flash 1.0",
        program="strata-hy4",
        exe="strata-hy4.exe",
        target="strata-hy4",
        cmake_flags=["-DSTRATA_BUILD_HY4=ON", "-DSTRATA_BUILD_HY4_FLASH=OFF", "-DSTRATA_BUILD_INKLING=OFF"],
        summary="Tencent Hy4-Flash 1.0 .strata engine. The program is strata-hy4.exe. Start also reads Hy4-Flash-Engram-Q8.strata beside the model. Launcher: strata-hy4.exe.",
        start_fields=("model", "label", "context", "port", "kv", "mmproj", "chat_template", "vision"),
        default_context="128k",
        arch="hy4flash",
        model_flag="--native",
        context_flag="--max-context",
        kv_choices=("", "auto", "fp16", "q8", "int8"),
        default_kv="",
        vision_style="file",
        extra_args=("--session-reuse", "1"),
    ),
    "hy4-flash": _engine(
        title="Hy4.1-Flash",
        program="strata-hy4",
        exe="strata-hy4.exe",
        target="strata-hy4",
        cmake_flags=["-DSTRATA_BUILD_HY4_FLASH=ON", "-DSTRATA_BUILD_HY4=OFF", "-DSTRATA_BUILD_INKLING=OFF"],
        summary="Tencent Hy4.1-Flash GGUF engine. The staged program is engines/hy4-flash/strata-hy4.exe. Start writes --native, --pack, and --context. Pack, tokenizer, and session cache stay in the model output folder. Launcher: strata-hy4.exe.",
        start_fields=("model", "label", "context", "port", "kv", "mmproj", "chat_template", "vision"),
        default_context="128k",
        arch="hy4-flash",
        model_flag="--native",
        context_flag="--context",
        kv_choices=("", "int8", "fp16"),
        default_kv="",
        vision_style="shard",
    ),
    "ling32": _engine(
        title="Ling-3.2-Air",
        program="strata-ling32",
        exe="strata-ling32.exe",
        target="strata-ling32",
        cmake_flags=["-DSTRATA_BUILD_LING32=ON", "-DSTRATA_BUILD_HY4=OFF", "-DSTRATA_BUILD_INKLING=OFF", "-DLING32_CUDA=ON"],
        summary="Ling-3.2-Air engine. The program is strata-ling32.exe, with CUDA enabled for Ling. Launcher: strata-ling32.exe.",
        default_context="128k",
        arch="ling32",
        model_flag="--model",
        context_flag="--ctx",
        vision_style="file",
        extra_args=("--tc", "16", "--tc-moe", "128", "--graph", "--mla-kernel", "simt"),
    ),
    "nemochonk": _engine(
        title="NemoChonk-Nano-95B-A7B",
        program="strata-nemochonk",
        exe="strata-nemochonk.exe",
        target="strata-nemochonk",
        cmake_flags=["-DSTRATA_BUILD_NEMOCHONK=ON", "-DSTRATA_BUILD_INKLING=OFF"],
        summary="NemoChonk-Nano-95B-A7B engine. The program is strata-nemochonk.exe. Launcher: strata-nemochonk.exe. Pictures use --mmproj on that program.",
        start_fields=("model", "label", "context", "port", "kv", "mmproj", "chat_template", "vision", "mtp"),
        default_context="128k",
        arch="nemochonk",
        model_flag="--model",
        context_flag="--ctx",
        kv_choices=("", "bf16", "q8_0", "q4_0"),
        default_kv="",
        vision_style="mmproj",
        extra_args=("--gpus", "1", "--gpu-ids", "0", "--promote", "3"),
    ),
    "glimmer": _engine(
        title="Muse-Glimmer 1.5",
        program="strata-glimmer",
        exe="strata-glimmer.exe",
        target="strata-glimmer",
        cmake_flags=["-DSTRATA_BUILD_GLIMMER=ON", "-DSTRATA_BUILD_INKLING=OFF"],
        summary="Muse-Glimmer 1.5 engine. The program is strata-glimmer.exe. Launcher: strata-glimmer.exe. Pictures use --mmproj on that program.",
        start_fields=("model", "label", "context", "port", "kv", "mmproj", "chat_template", "vision"),
        default_context="128k",
        arch="muse-glimmer",
        model_flag="--model",
        context_flag="--ctx",
        kv_choices=("", "auto", "fp16", "q8_0", "q5_0", "q4_0", "q4_1", "nvfp4"),
        default_kv="auto",
        vision_style="mmproj",
        extra_args=("--parallel", "1"),
    ),
    "dsv41": _engine(
        title="DeepSeek-V4.1-Flash-1214",
        program="strata-dsv41",
        exe="strata-dsv41.exe",
        target="strata-dsv41",
        cmake_flags=["-DSTRATA_BUILD_DSV41=ON", "-DSTRATA_BUILD_INKLING=OFF"],
        summary="DeepSeek-V4.1-Flash-1214 engine. The program is strata-dsv41.exe. Launcher: strata-dsv41.exe.",
        default_context="128k",
        arch="deepseek41",
        model_flag="--model",
        context_flag="--max-context",
        vision_style="mmproj",
        extra_args=("--eos", "1"),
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


def uses_picture_reader(core: str) -> bool:
    try:
        return bool(engine(core).get("picture_reader"))
    except KeyError:
        return False


def start_choices(core: str) -> dict:
    spec = engine(core)
    choices = dict(START_CHOICES)
    if spec.get("kv_choices"):
        choices["kv"] = tuple(spec["kv_choices"])
    return choices


def launch_of(core: str) -> dict:
    spec = engine(core)
    return {
        "core": core,
        "program": spec["program"],
        "exe": spec["exe"],
        "arch": spec.get("arch") or "",
        "model_flag": spec.get("model_flag") or "--native",
        "context_flag": spec.get("context_flag") or "--max-context",
        "kv_choices": tuple(spec.get("kv_choices") or ()),
        "default_kv": spec.get("default_kv") or "",
        "prefill": bool(spec.get("prefill")),
        "vision_style": spec.get("vision_style") or "none",
        "picture_reader": bool(spec.get("picture_reader")),
        "extra_args": tuple(spec.get("extra_args") or ()),
        "title": spec.get("title") or core,
    }


def wants_vision_compile(core: str, values: dict | None = None) -> bool:
    if not uses_picture_reader(core):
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
        "context": str(spec.get("default_context") or "32k"),
        "port": str(default_port()),
        "kv": str(spec.get("default_kv") or "") if "kv" in spec["start_fields"] else "",
        "effort": "low" if "effort" in spec["start_fields"] else "",
        "mmproj": "",
        "chat_template": "",
        "vision": "gpu" if can_use_mmproj(core) else "off",
        "mtp": "auto" if "mtp" in spec["start_fields"] else "off",
        "cuda_arch": "75",
    }
    return values
