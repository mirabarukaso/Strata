"""Workspace chat history, UI prefs, and per-model chat defaults. Paths stay inside the output folder."""

from __future__ import annotations

import copy
import json
import re
import secrets
import shutil
import threading
import time
import uuid
from pathlib import Path

DEFAULT_SYSTEM_PROMPT = ""
DEFAULT_SAMPLING = {
    "temperature": 1.0,
    "top_p": 0.95,
    "top_k": 20,
    "min_p": None,
    "repetition_penalty": None,
    "penalty_last_n": None,
    "presence_penalty": None,
    "frequency_penalty": None,
    "seed": None,
    "stop": [],
}
DEFAULT_CHAT = {
    "system_prompt": DEFAULT_SYSTEM_PROMPT,
    "reasoning_budget_tokens": None,
    "reasoning_effort": "default",
    "max_output_tokens": None,
    "sampling": dict(DEFAULT_SAMPLING),
}
THINKING_FALLBACK = ("low", "medium", "high", "xhigh")
THINKING_KNOWN = {"off", "no_think", "minimal", "low", "medium", "high", "xhigh"}
THINKING_LABELS = {
    "default": "Default",
    "off": "Off",
    "none": "Off",
    "no_think": "Off",
    "low": "Low",
    "medium": "Med",
    "med": "Med",
    "high": "High",
    "xhigh": "XHigh",
    "max": "XHigh",
}
UPLOAD_HISTORY_LIMIT = 10
SKILL_COPY_LIMITS = {"files": 500, "bytes": 64 * 1024 * 1024, "depth": 6, "file": 16 * 1024 * 1024}
SKILL_SLUG = re.compile(r"[^a-z0-9]+")
UI_DEFAULTS = {
    "font_size": "m",
    "max_width": 760,
    "last_model": "",
    "last_chat": "",
    "port": 8080,
    "access": "local",
    "api_key_on": False,
    "api_key": "",
}
TOOL_DEFAULTS = {
    "enabled": True,
    "permission_mode": "auto",
    "workspace": "",
    "write_roots": [],
    "always_allow": [
        "get_datetime",
        "get_info",
        "search_chats",
        "read_file",
        "grep_search",
        "file_glob_search",
        "read_media",
    ],
    "disabled": ["run_javascript", "exec_shell_command", "background_task"],
    "disabled_groups": [],
    "shown_args": {},
    "mcp_enabled": False,
    "mcp_servers": {},
}
FONT_SIZES = {
    "s": ("14px", "22px", "12px"),
    "m": ("16px", "26px", "13px"),
    "l": ("18px", "28px", "14px"),
    "xl": ("20px", "32px", "16px"),
    "xxl": ("22px", "34px", "17px"),
}


def skill_slug(name: str) -> str:
    slug = SKILL_SLUG.sub("-", str(name or "").strip().lower()).strip("-")[:60]
    return slug or "skill"


def parse_skill_md(text: str) -> dict:
    raw = str(text or "").lstrip("\ufeff").replace("\r\n", "\n")
    match = re.match(r"^---\n(.*?)\n---\n?", raw, re.S)
    if not match:
        return {"name": "", "title": "", "description": "", "body": raw.strip()}
    fields = {}
    for line in match.group(1).split("\n"):
        if ":" not in line or line[:1].isspace():
            continue
        key, value = line.split(":", 1)
        fields[key.strip().lower()] = value.strip().strip("\"'")
    return {
        "name": fields.get("name") or "",
        "title": fields.get("title") or "",
        "description": fields.get("description") or "",
        "body": raw[match.end() :].strip(),
    }


def skill_md_text(name: str, description: str, body: str, folder: str) -> str:
    title = str(name or folder).strip() or folder
    desc = str(description or title).replace("\n", " ").strip()
    return f"---\nname: {folder}\ntitle: {json.dumps(title, ensure_ascii=False)}\ndescription: {json.dumps(desc, ensure_ascii=False)}\n---\n\n{str(body or '').strip()}\n"


def find_skill_md(folder: Path) -> Path | None:
    if not folder.is_dir():
        return None
    for path in folder.iterdir():
        if path.is_file() and path.name.lower() == "skill.md":
            return path
    return None


def inside(root: Path, path: Path) -> Path:
    root = Path(root).resolve()
    resolved = Path(path).resolve()
    if resolved != root and root not in resolved.parents:
        raise ValueError(f"{resolved} is outside {root}")
    return resolved


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    last_error = None
    for attempt in range(8):
        try:
            tmp.replace(path)
            return
        except OSError as exc:
            last_error = exc
            time.sleep(0.02 * (attempt + 1))
    try:
        tmp.unlink()
    except OSError:
        pass
    if last_error is not None:
        raise last_error
    raise OSError(f"could not write {path}")


def read_json(path: Path, fallback):
    if not path.is_file():
        return fallback
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return fallback
    return data


def new_api_key() -> str:
    return "sk-strata-" + secrets.token_urlsafe(24)


def default_chat_settings() -> dict:
    return {
        "system_prompt": DEFAULT_CHAT["system_prompt"],
        "reasoning_budget_tokens": DEFAULT_CHAT["reasoning_budget_tokens"],
        "reasoning_effort": DEFAULT_CHAT["reasoning_effort"],
        "max_output_tokens": DEFAULT_CHAT["max_output_tokens"],
        "sampling": dict(DEFAULT_SAMPLING),
    }


def _effort_id(word: str) -> str:
    key = str(word or "").strip().lower().replace("-", "").replace("_", "").replace(" ", "")
    if key == "med":
        return "medium"
    if key == "none":
        return "off"
    if key == "nothink":
        return "no_think"
    if key == "max":
        return "xhigh"
    return key


def _level_label(level_id: str, tokens, unlimited: bool) -> str:
    name = THINKING_LABELS.get(level_id, level_id)
    if unlimited:
        return f"{name} · unlimited"
    if tokens is not None:
        return f"{name} · {tokens}"
    return name


def fallback_thinking_modes() -> dict:
    levels = [{"id": "default", "label": "Default", "tokens": None, "unlimited": False}]
    for level_id in THINKING_FALLBACK:
        levels.append({"id": level_id, "label": THINKING_LABELS[level_id], "tokens": None, "unlimited": False})
    return {"default": "", "levels": levels}


def parse_thinking_modes(text: str) -> dict:
    source = str(text or "")
    found: list[str] = []

    def add(word: str) -> None:
        level_id = _effort_id(word)
        if level_id in THINKING_KNOWN and level_id not in found:
            found.append(level_id)

    for match in re.finditer(
        r"reasoning_effort[^.\n]{0,80}not in\s*[\(\[]([^\)\]]+)[\)\]]",
        source,
        re.I,
    ):
        for word in re.findall(r"['\"]([A-Za-z0-9_\-]+)['\"]", match.group(1)):
            add(word)
    for match in re.finditer(
        r"Supported (?:efforts|types) are ([^.'\"]+)",
        source,
        re.I,
    ):
        for word in re.findall(r"[A-Za-z][A-Za-z0-9_\-]*", match.group(1)):
            if word.lower() not in ("and", "or", "default"):
                add(word)
    for match in re.finditer(r"effort_map\s*=\s*\{([^}]+)\}", source):
        for word in re.findall(r"['\"]([A-Za-z0-9_\-]+)['\"]\s*:", match.group(1)):
            add(word)
    budgets: dict[str, int] = {}
    for match in re.finditer(
        r"['\"](low|medium|med|high|xhigh|max|minimal)['\"]\s*:\s*(\d+)(?!\.\d)",
        source,
        re.I,
    ):
        tokens = int(match.group(2))
        if tokens >= 128:
            budgets[_effort_id(match.group(1))] = tokens
    unlimited_words = set()
    if re.search(r"xhigh.{0,40}(unlimited|no limit|不限)", source, re.I | re.S):
        unlimited_words.add("xhigh")
    default_word = ""
    for pattern in (
        r"reasoning_effort\s*\|\s*default\(\s*['\"]([^'\"]+)['\"]",
        r"reasoning_effort[^\n]{0,40}default\(\s*['\"]([^'\"]+)['\"]",
        r"_default_reasoning_effort\s*=\s*['\"]([^'\"]+)['\"]",
        r"reasoning_effort is not none else ['\"]([^'\"]+)['\"]",
    ):
        hit = re.search(pattern, source, re.I)
        if hit:
            default_word = _effort_id(hit.group(1))
            break
    if not found:
        return fallback_thinking_modes()
    order = ("off", "no_think", "low", "medium", "high", "xhigh")
    found.sort(key=lambda item: order.index(item) if item in order else 50)
    has_budget = bool(budgets)
    levels = [{"id": "default", "label": "Default", "tokens": None, "unlimited": False}]
    for level_id in found:
        tokens = budgets.get(level_id)
        unlimited = level_id in unlimited_words or (level_id == "xhigh" and has_budget and tokens is None)
        levels.append(
            {
                "id": level_id,
                "label": _level_label(level_id, tokens, unlimited),
                "tokens": tokens,
                "unlimited": unlimited,
            }
        )
    return {"default": default_word, "levels": levels}


def find_model_chat_template(model: Path) -> Path | None:
    if not model:
        return None
    path = Path(model)
    for candidate in (
        path.parent / "chat_template.jinja",
        path.parent / "tokenizer" / "chat_template.jinja",
        path.with_suffix(".jinja"),
    ):
        if candidate.is_file():
            return candidate.resolve()
    return None


def merge_defaults(raw) -> dict:
    base = default_chat_settings()
    if not isinstance(raw, dict):
        return base
    if "system_prompt" in raw:
        base["system_prompt"] = str(raw.get("system_prompt") or "")
    if "reasoning_budget_tokens" in raw:
        value = raw.get("reasoning_budget_tokens")
        base["reasoning_budget_tokens"] = None if value in (None, "") else int(value)
    if "reasoning_effort" in raw:
        word = str(raw.get("reasoning_effort") or "").strip().lower()
        base["reasoning_effort"] = "default" if word in ("", "default") else word
    if "max_output_tokens" in raw:
        value = raw.get("max_output_tokens")
        base["max_output_tokens"] = None if value in (None, "") else int(value)
    sampling = raw.get("sampling") if isinstance(raw.get("sampling"), dict) else raw
    for key in DEFAULT_SAMPLING:
        if key not in sampling:
            continue
        value = sampling[key]
        if key == "stop":
            if isinstance(value, str):
                base["sampling"][key] = [line for line in value.splitlines() if line]
            elif isinstance(value, list):
                base["sampling"][key] = [str(item) for item in value]
            continue
        if value in (None, ""):
            base["sampling"][key] = DEFAULT_SAMPLING[key]
            continue
        if key in ("top_k", "penalty_last_n", "seed"):
            base["sampling"][key] = int(value)
        else:
            base["sampling"][key] = float(value)
    if base["sampling"].get("top_k") is not None:
        base["sampling"]["top_k"] = min(64, max(0, int(base["sampling"]["top_k"])))
    return base


class Store:
    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self.chats_dir = inside(self.root, self.root / "chats")
        self.ui_path = inside(self.root, self.root / "ui.json")
        self.models_dir = inside(self.root, self.root / "models")
        self.attach_dir = inside(self.root, self.chats_dir / "attachments")
        self.upload_history_path = inside(self.root, self.chats_dir / "upload-history.json")
        self.skills_dir = inside(self.root, self.root / "skills")
        self.chats_dir.mkdir(parents=True, exist_ok=True)
        self.attach_dir.mkdir(parents=True, exist_ok=True)
        self.skills_dir.mkdir(parents=True, exist_ok=True)
        self._chat_lock = threading.Lock()
        self._skill_lock = threading.RLock()
        self._chats: dict[str, dict] = {}
        self._dirty_chats: set[str] = set()
        self._chat_flushed_at: dict[str, float] = {}
        self.chat_flush_s = 1.0

    def ui(self) -> dict:
        data = read_json(self.ui_path, {})
        merged = dict(UI_DEFAULTS)
        if isinstance(data, dict):
            merged.update({key: data[key] for key in UI_DEFAULTS if key in data})
        if merged.get("font_size") not in FONT_SIZES:
            merged["font_size"] = "m"
        try:
            merged["max_width"] = int(merged.get("max_width") or 760)
        except (TypeError, ValueError):
            merged["max_width"] = 760
        try:
            merged["port"] = int(merged.get("port") or 8080)
        except (TypeError, ValueError):
            merged["port"] = 8080
        if merged.get("access") not in ("local", "lan"):
            merged["access"] = "local"
        merged["api_key_on"] = bool(merged.get("api_key_on"))
        merged["api_key"] = str(merged.get("api_key") or "")
        return merged

    def save_ui(self, patch: dict) -> dict:
        data = self.ui()
        for key in UI_DEFAULTS:
            if key in patch:
                data[key] = patch[key]
        if data.get("access") not in ("local", "lan"):
            data["access"] = "local"
        try:
            data["port"] = int(data.get("port") or 8080)
        except (TypeError, ValueError):
            data["port"] = 8080
        data["port"] = min(65535, max(1, data["port"]))
        data["api_key_on"] = bool(data.get("api_key_on"))
        data["api_key"] = str(data.get("api_key") or "")
        if patch.get("api_key_rotate"):
            data["api_key"] = new_api_key()
        if data["api_key_on"] and not data["api_key"]:
            data["api_key"] = new_api_key()
        write_json(self.ui_path, data)
        return self.ui()

    def model_home(self, label: str) -> Path:
        if not label or any(part in label for part in ("/", "\\", "..")):
            raise ValueError("bad model label")
        return inside(self.root, self.models_dir / label)

    def defaults_path(self, label: str) -> Path:
        return inside(self.root, self.model_home(label) / "chat-defaults.json")

    def load_defaults(self, label: str) -> dict:
        path = self.defaults_path(label)
        if not path.is_file():
            write_json(path, default_chat_settings())
        return merge_defaults(read_json(path, default_chat_settings()))

    def save_defaults(self, label: str, raw: dict) -> dict:
        data = merge_defaults(raw)
        write_json(self.defaults_path(label), data)
        return data

    def list_models(self) -> list[dict]:
        found = []
        if not self.models_dir.is_dir():
            return found
        for folder in sorted(self.models_dir.iterdir(), key=lambda p: p.name.lower()):
            if not folder.is_dir():
                continue
            config = folder / "config.json"
            if not config.is_file():
                continue
            cfg = read_json(config, {})
            profile = read_json(folder / "profile.json", {})
            model_path = str(profile.get("model") or "")
            args = cfg.get("args") if isinstance(cfg.get("args"), list) else []
            launch = _launch_info(cfg, profile, folder)
            found.append(
                {
                    "label": folder.name,
                    "name": str(cfg.get("model_name") or folder.name),
                    "file": Path(model_path).name if model_path else folder.name,
                    "vision": _has_pictures(cfg, args),
                    "context": _context_from_args(args),
                    "decode_tok_s": self.decode_speed(folder.name),
                    "core": launch["core"],
                    "program": launch["program"],
                    "launcher": launch["launcher"],
                }
            )
        return found

    def speed_path(self, label: str) -> Path:
        return inside(self.root, self.model_home(label) / "speed.json")

    def decode_speed(self, label: str) -> float | None:
        data = read_json(self.speed_path(label), {})
        if isinstance(data, dict):
            try:
                speed = float(data.get("decode_tok_s") or 0)
            except (TypeError, ValueError):
                speed = 0
            if speed > 0:
                return round(speed, 1)
        tokens = 0.0
        millis = 0.0
        for chat in self._known_chats():
            for node in (chat.get("nodes") or {}).values():
                if node.get("role") != "assistant" or node.get("model") != label:
                    continue
                timings = node.get("timings") if isinstance(node.get("timings"), dict) else {}
                n = float(timings.get("predicted_n") or 0)
                ms = float(timings.get("predicted_ms") or 0)
                if n > 0 and ms > 0:
                    tokens += n
                    millis += ms
        if tokens > 0 and millis > 0:
            return round(tokens / (millis / 1000.0), 1)
        return None

    def record_speed(self, label: str, timings: dict | None = None) -> float | None:
        if not label:
            return None
        tokens = 0.0
        millis = 0.0
        for chat in self._known_chats():
            if not isinstance(chat, dict):
                continue
            for node in (chat.get("nodes") or {}).values():
                if node.get("role") != "assistant" or node.get("model") != label:
                    continue
                item = node.get("timings") if isinstance(node.get("timings"), dict) else {}
                n = float(item.get("predicted_n") or 0)
                ms = float(item.get("predicted_ms") or 0)
                if n > 0 and ms > 0:
                    tokens += n
                    millis += ms
        if tokens <= 0 or millis <= 0:
            return None
        speed = round(tokens / (millis / 1000.0), 1)
        write_json(self.speed_path(label), {"tokens": tokens, "ms": millis, "decode_tok_s": speed, "updated": time.time()})
        return speed

    def load_model_settings(self, label: str) -> dict:
        home = self.model_home(label)
        cfg = read_json(home / "config.json", {})
        if not isinstance(cfg, dict):
            cfg = {}
        profile = read_json(home / "profile.json", {})
        if not isinstance(profile, dict):
            profile = {}
        args = cfg.get("args") if isinstance(cfg.get("args"), list) else []
        vision = cfg.get("vision") if isinstance(cfg.get("vision"), dict) else {}
        launch = _launch_info(cfg, profile, home)
        mmproj = str(
            vision.get("mmproj")
            or _arg_value(args, "--mmproj")
            or _arg_value(args, "--vision-shard")
            or _vision_file_arg(args)
            or profile.get("mmproj")
            or ""
        )
        spec = _arg_value(args, "--spec")
        vision_mode = str(profile.get("vision") or "off")
        if vision:
            vision_mode = "gpu" if vision.get("gpu") else "cpu"
        elif _arg_value(args, "--vision-mode"):
            vision_mode = str(_arg_value(args, "--vision-mode"))
        elif _arg_value(args, "--vision-device") or _arg_value(args, "--vision-reader"):
            vision_mode = str(_arg_value(args, "--vision-device") or _arg_value(args, "--vision-reader"))
        elif mmproj and _has_pictures(cfg, args):
            vision_mode = "gpu"
        return {
            "context": _context_from_args(args) or _parse_context_or_none(profile.get("context")),
            "kv": _display_kv(launch["core"], str(_arg_value(args, "--kv") or profile.get("kv") or "")),
            "prefill": str(_arg_value(args, "--prefill") or ""),
            "spec": _int_or_none(spec) if spec not in (None, "") else _int_or_none(cfg.get("qwen4_mtp_spec")),
            "mtp": _mtp_setting(cfg, profile, args, launch["core"]),
            "has_mtp": bool(launch["has_mtp"]),
            "mmproj": mmproj,
            "load_mmproj": bool(mmproj) and _has_pictures(cfg, args),
            "vision": vision_mode if mmproj else "off",
            "vision_exe": str(vision.get("exe") or "engines/vision/strata-vision.exe"),
            "model": str(vision.get("model") or profile.get("model") or ""),
            "core": launch["core"],
            "program": launch["program"],
            "launcher": launch["launcher"],
            "fields": launch["fields"],
            "kv_choices": launch["kv_choices"],
            "vision_style": launch["vision_style"],
            "chat_template": str(profile.get("chat_template") or ""),
        }

    def save_model_settings(self, label: str, raw: dict) -> dict:
        home = self.model_home(label)
        config_path = inside(self.root, home / "config.json")
        cfg = read_json(config_path, {})
        if not isinstance(cfg, dict):
            raise ValueError("model config is missing")
        profile_path = home / "profile.json"
        profile = read_json(profile_path, {})
        if not isinstance(profile, dict):
            profile = {}
        args = [str(item) for item in (cfg.get("args") or [])]
        launch = _launch_info(cfg, profile, home)
        context_flag = launch["context_flag"]
        if "context" in raw:
            args = _drop_arg(args, "--max-context")
            args = _drop_arg(args, "--ctx")
            args = _drop_arg(args, "--context")
            if raw.get("context") in (None, ""):
                profile["context"] = ""
            else:
                context = parse_context(raw["context"])
                args = _set_arg(args, context_flag, str(context))
                profile["context"] = str(context)
        if "kv" in raw:
            kv = str(raw.get("kv") or "").strip()
            if kv and launch["kv_choices"] and kv not in launch["kv_choices"]:
                raise ValueError(f"{launch['program']} does not take --kv {kv}")
            mapped = "q8_0" if launch["core"] == "hy4-flash" and kv == "int8" else kv
            args = _set_arg(args, "--kv", mapped) if mapped else _drop_arg(args, "--kv")
            profile["kv"] = kv
        if "prefill" in raw and launch["prefill"]:
            prefill = str(raw.get("prefill") or "").strip()
            args = _set_arg(args, "--prefill", prefill) if prefill else _drop_arg(args, "--prefill")
        elif not launch["prefill"]:
            args = _drop_arg(args, "--prefill")
        if "spec" in raw:
            if raw.get("spec") in (None, ""):
                args = _drop_arg(args, "--spec")
            else:
                spec = max(1, int(raw["spec"]))
                args = _set_arg(args, "--spec", str(spec))
                cfg["qwen4_mtp_spec"] = spec
        if "mtp" in raw and launch["has_mtp"]:
            mtp = _mtp_mode_word(raw.get("mtp"))
            profile["mtp"] = mtp
            if launch["core"] == "nemochonk":
                args = _apply_nemochonk_mtp(args, profile, mtp)
            else:
                sidecar = _qwen4_mtp_path(self.root, home, cfg)
                if not sidecar:
                    raise ValueError("MTP runtime is missing")
                cfg["qwen4_mtp"] = sidecar
                cfg["qwen4_mtp_mode"] = mtp
        load_mmproj = bool(raw.get("load_mmproj"))
        mmproj = str(raw.get("mmproj") or "").strip()
        vision_mode = str(raw.get("vision") or "gpu")
        if vision_mode not in ("off", "gpu", "cpu"):
            vision_mode = "gpu"
        args = _drop_arg(args, "--vision")
        args = _drop_arg(args, "--mmproj")
        args = _drop_arg(args, "--vision-shard")
        args = _drop_arg(args, "--vision-mode")
        args = _drop_arg(args, "--vision-device")
        args = _drop_arg(args, "--vision-reader")
        cfg.pop("vision", None)
        for key in (
            "glimmer_mmproj",
            "glimmer_vision_device",
            "dsv41_mmproj",
            "dsv41_vision_device",
        ):
            cfg.pop(key, None)
        if load_mmproj:
            if not mmproj:
                raise ValueError("mmproj path is empty")
            if not Path(mmproj).is_file():
                raise ValueError(f"mmproj is missing: {mmproj}")
            style = launch["vision_style"]
            if style == "reader":
                model_path = str(profile.get("model") or "")
                cfg["vision"] = {
                    "exe": "engines/vision/strata-vision.exe",
                    "mmproj": mmproj,
                    "model": model_path,
                    "gpu": vision_mode != "cpu",
                }
                args.append("--vision")
            elif style == "mmproj":
                args += ["--mmproj", mmproj]
                if launch["core"] in ("glimmer", "dsv41"):
                    args += ["--vision-mode", "cpu" if vision_mode == "cpu" else "gpu"]
                    key = "glimmer_mmproj" if launch["core"] == "glimmer" else "dsv41_mmproj"
                    device_key = "glimmer_vision_device" if launch["core"] == "glimmer" else "dsv41_vision_device"
                    cfg[key] = mmproj
                    cfg[device_key] = "cpu" if vision_mode == "cpu" else "gpu"
            elif style == "file":
                args += ["--vision", mmproj]
                if launch["core"] == "inkling":
                    args += ["--vision-reader", "cpu" if vision_mode == "cpu" else "gpu"]
                elif launch["core"] == "ling32":
                    args += ["--vision-device", "cpu" if vision_mode == "cpu" else "gpu"]
            elif style == "shard":
                args += ["--vision-shard", mmproj, "--vision-mode", "cpu" if vision_mode == "cpu" else "gpu"]
            profile["mmproj"] = mmproj
            profile["vision"] = "cpu" if vision_mode == "cpu" else "gpu"
        else:
            profile["vision"] = "off"
            if launch["core"] == "dsv41":
                args += ["--vision", "off"]
        cfg["args"] = args
        write_json(config_path, cfg)
        if "chat_template" in raw and "chat_template" in launch["fields"]:
            self.apply_chat_template(label, raw.get("chat_template"), profile)
        elif profile:
            write_json(inside(self.root, profile_path), profile)
        return self.load_model_settings(label)

    def apply_chat_template(self, label: str, path_text, profile: dict | None = None) -> None:
        home = self.model_home(label)
        tok = home / "tokenizer"
        tok.mkdir(parents=True, exist_ok=True)
        current = tok / "chat_template.jinja"
        backup = tok / "chat_template.default.jinja"
        profile_path = home / "profile.json"
        data = dict(profile) if isinstance(profile, dict) else read_json(profile_path, {})
        if not isinstance(data, dict):
            data = {}
        explicit = str(path_text or "").strip()
        if explicit:
            source = Path(explicit).expanduser()
            if not source.is_file():
                raise ValueError(f"chat template not found: {explicit}")
            if current.is_file() and not backup.is_file():
                shutil.copy2(current, backup)
            shutil.copy2(source, current)
            data["chat_template"] = str(source.resolve())
        else:
            data["chat_template"] = ""
            restored = False
            if backup.is_file():
                shutil.copy2(backup, current)
                restored = True
            else:
                found = find_model_chat_template(Path(str(data.get("model") or "")))
                if found is not None:
                    shutil.copy2(found, current)
                    restored = True
            if not restored and current.is_file() and not backup.is_file():
                current.unlink()
        write_json(inside(self.root, profile_path), data)

    def template_file(self, label: str, serve_fallback: Path | None = None) -> Path | None:
        home = self.model_home(label)
        for candidate in (home / "tokenizer" / "chat_template.jinja", home / "chat_template.jinja"):
            if candidate.is_file():
                return candidate
        if serve_fallback is not None and Path(serve_fallback).is_file():
            return Path(serve_fallback)
        return None

    def thinking_modes(self, label: str, serve_fallback: Path | None = None) -> dict:
        path = self.template_file(label, serve_fallback)
        if path is None:
            return fallback_thinking_modes()
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            return fallback_thinking_modes()
        return parse_thinking_modes(text)

    def tools_path(self) -> Path:
        return inside(self.root, self.root / "tools.json")

    def tools(self) -> dict:
        data = read_json(self.tools_path(), {})
        merged = {
            "enabled": TOOL_DEFAULTS["enabled"],
            "permission_mode": TOOL_DEFAULTS["permission_mode"],
            "workspace": TOOL_DEFAULTS["workspace"],
            "write_roots": list(TOOL_DEFAULTS["write_roots"]),
            "always_allow": list(TOOL_DEFAULTS["always_allow"]),
            "disabled": list(TOOL_DEFAULTS["disabled"]),
            "disabled_groups": list(TOOL_DEFAULTS["disabled_groups"]),
            "shown_args": dict(TOOL_DEFAULTS["shown_args"]),
            "mcp_enabled": TOOL_DEFAULTS["mcp_enabled"],
            "mcp_servers": dict(TOOL_DEFAULTS["mcp_servers"]),
        }
        if isinstance(data, dict):
            if "enabled" in data:
                merged["enabled"] = bool(data["enabled"])
            if data.get("permission_mode") in ("ask", "auto", "bypass"):
                merged["permission_mode"] = data["permission_mode"]
            if "workspace" in data:
                merged["workspace"] = str(data.get("workspace") or "")
            if "write_roots" in data:
                merged["write_roots"] = _clean_write_roots(data.get("write_roots"))
            for key in ("always_allow", "disabled", "disabled_groups"):
                if isinstance(data.get(key), list):
                    merged[key] = [str(item) for item in data[key]]
            if isinstance(data.get("shown_args"), dict):
                merged["shown_args"] = {str(k): str(v) for k, v in data["shown_args"].items()}
            if "mcp_enabled" in data:
                merged["mcp_enabled"] = bool(data["mcp_enabled"])
            if isinstance(data.get("mcp_servers"), dict):
                merged["mcp_servers"] = data["mcp_servers"]
        return merged

    def save_tools(self, raw: dict) -> dict:
        data = self.tools()
        if not isinstance(raw, dict):
            return data
        if "enabled" in raw:
            data["enabled"] = bool(raw["enabled"])
        if raw.get("permission_mode") in ("ask", "auto", "bypass"):
            data["permission_mode"] = raw["permission_mode"]
        if "workspace" in raw:
            data["workspace"] = str(raw.get("workspace") or "")
        if "write_roots" in raw:
            data["write_roots"] = _clean_write_roots(raw.get("write_roots"))
        for key in ("always_allow", "disabled", "disabled_groups"):
            if isinstance(raw.get(key), list):
                data[key] = [str(item) for item in raw[key]]
        if isinstance(raw.get("shown_args"), dict):
            data["shown_args"] = {str(k): str(v) for k, v in raw["shown_args"].items()}
        if "mcp_enabled" in raw:
            data["mcp_enabled"] = bool(raw["mcp_enabled"])
        if isinstance(raw.get("mcp_servers"), dict):
            data["mcp_servers"] = _clean_mcp_servers(raw["mcp_servers"])
        write_json(self.tools_path(), data)
        self.write_mcp_config(data)
        return self.tools()

    def mcp_config_path(self) -> Path:
        return inside(self.root, self.root / "mcp-config.json")

    def write_mcp_config(self, data: dict | None = None) -> Path:
        data = data or self.tools()
        servers = data.get("mcp_servers") if data.get("mcp_enabled") else {}
        write_json(self.mcp_config_path(), {"mcpServers": servers or {}})
        return self.mcp_config_path()

    def skills_path(self) -> Path:
        return inside(self.root, self.root / "skills.json")

    def skill_folder(self, skill_id: str) -> Path:
        if not skill_id or any(part in skill_id for part in ("/", "\\", "..")):
            raise ValueError("bad skill id")
        return inside(self.root, self.skills_dir / skill_id)

    def _skill_index(self) -> dict:
        data = read_json(self.skills_path(), {"skills": []})
        rows = data.get("skills") if isinstance(data, dict) else []
        index = {}
        if isinstance(rows, list):
            for item in rows:
                if not isinstance(item, dict):
                    continue
                skill_id = str(item.get("id") or item.get("folder") or "").strip()
                if not skill_id:
                    continue
                index[skill_id] = item
        return index

    def _unique_skill_id(self, base: str, keep: str = "") -> str:
        slug = skill_slug(base)
        name = slug
        n = 2
        while True:
            folder = self.skills_dir / name
            if name == keep or not folder.exists():
                return name
            name = f"{slug}-{n}"
            n += 1

    def _write_skill_md(self, skill_id: str, name: str, description: str, instructions: str) -> Path:
        folder = self.skill_folder(skill_id)
        folder.mkdir(parents=True, exist_ok=True)
        path = find_skill_md(folder) or (folder / "SKILL.md")
        path.write_text(skill_md_text(name, description, instructions, skill_id), encoding="utf-8")
        return path

    def _migrate_json_skills(self) -> None:
        index = self._skill_index()
        changed = False
        kept = []
        for skill_id, item in index.items():
            folder_id = str(item.get("folder") or skill_id)
            folder = self.skills_dir / folder_id
            md = find_skill_md(folder) if folder.is_dir() else None
            if md is None and (item.get("instructions") or item.get("name")):
                folder_id = self._unique_skill_id(str(item.get("name") or skill_id))
                self._write_skill_md(
                    folder_id,
                    str(item.get("name") or folder_id)[:80],
                    str(item.get("description") or "")[:240],
                    str(item.get("instructions") or ""),
                )
                changed = True
            kept.append({"id": folder_id, "folder": folder_id, "enabled": bool(item.get("enabled", True))})
            if folder_id != skill_id:
                changed = True
        if changed:
            write_json(self.skills_path(), {"skills": kept})

    def _skill_files(self, folder: Path) -> int:
        count = 0
        for path in folder.rglob("*"):
            if path.is_file() and path.name.lower() != "skill.md":
                count += 1
        return count

    def skills(self) -> dict:
        with self._skill_lock:
            self.skills_dir.mkdir(parents=True, exist_ok=True)
            self._migrate_json_skills()
            index = self._skill_index()
            skills = []
            for folder in sorted(self.skills_dir.iterdir(), key=lambda path: path.name.lower()):
                if not folder.is_dir():
                    continue
                md = find_skill_md(folder)
                if md is None:
                    continue
                parsed = parse_skill_md(md.read_text(encoding="utf-8"))
                skill_id = folder.name
                saved = index.get(skill_id) or {}
                name = (parsed["title"] or parsed["name"] or skill_id.replace("-", " "))[:80]
                skills.append(
                    {
                        "id": skill_id,
                        "folder": skill_id,
                        "name": name or "Skill",
                        "description": (parsed["description"] or "")[:240],
                        "instructions": parsed["body"],
                        "enabled": bool(saved.get("enabled", True)),
                        "files": self._skill_files(folder),
                    }
                )
            return {"skills": skills}

    def save_skills(self, raw: dict) -> dict:
        rows = raw.get("skills") if isinstance(raw, dict) else raw
        cleaned = []
        if isinstance(rows, list):
            for item in rows:
                if not isinstance(item, dict):
                    continue
                name = str(item.get("name") or "").strip()
                if not name:
                    continue
                cleaned.append(item)
        with self._skill_lock:
            self.skills_dir.mkdir(parents=True, exist_ok=True)
            self._migrate_json_skills()
            previous = set(self._skill_index())
            keep = set()
            index = []
            for item in cleaned:
                wanted = str(item.get("id") or item.get("folder") or "").strip()
                if wanted and re.fullmatch(r"[A-Za-z0-9._-]+", wanted) and (self.skills_dir / wanted).is_dir():
                    skill_id = wanted
                else:
                    skill_id = self._unique_skill_id(str(item.get("name") or wanted or "skill"))
                keep.add(skill_id)
                self._write_skill_md(
                    skill_id,
                    str(item.get("name") or skill_id)[:80],
                    str(item.get("description") or "")[:240],
                    str(item.get("instructions") or ""),
                )
                index.append({"id": skill_id, "folder": skill_id, "enabled": bool(item.get("enabled", True))})
            for folder in list(self.skills_dir.iterdir()):
                if folder.is_dir() and folder.name not in keep and folder.name in previous:
                    shutil.rmtree(folder)
            write_json(self.skills_path(), {"skills": index})
        return self.skills()

    def _copy_skill_tree(self, src: Path, dst: Path) -> None:
        files = 0
        total = 0
        limits = SKILL_COPY_LIMITS

        def walk(current: Path, rel: Path, depth: int) -> None:
            nonlocal files, total
            if depth > limits["depth"]:
                raise ValueError("Skill folders can be up to 6 levels deep.")
            for entry in sorted(current.iterdir(), key=lambda path: path.name.lower()):
                if entry.is_symlink():
                    continue
                target = dst / rel / entry.name
                if entry.is_dir():
                    if entry.name.startswith(".") or entry.name == "node_modules":
                        continue
                    target.mkdir(parents=True, exist_ok=True)
                    walk(entry, rel / entry.name, depth + 1)
                    continue
                if not entry.is_file() or entry.name.startswith("."):
                    continue
                size = entry.stat().st_size
                if size > limits["file"] or total + size > limits["bytes"]:
                    raise ValueError("Skills can be up to 64 MiB total and 16 MiB per file.")
                files += 1
                if files > limits["files"]:
                    raise ValueError("A skill can have up to 500 files.")
                total += size
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(entry, target)

        dst.mkdir(parents=True, exist_ok=True)
        walk(src, Path(), 0)

    def import_skill_folder(self, raw_path: str) -> dict:
        src = Path(raw_path).expanduser().resolve()
        if not src.is_dir():
            raise ValueError("Choose a skill folder.")
        sources = [src] if find_skill_md(src) else [
            path for path in sorted(src.iterdir(), key=lambda item: item.name.lower()) if path.is_dir() and find_skill_md(path)
        ]
        if not sources:
            raise ValueError("That folder has no SKILL.md. Choose the folder that holds the instructions.")
        with self._skill_lock:
            self.skills_dir.mkdir(parents=True, exist_ok=True)
            self._migrate_json_skills()
            index = [{"id": key, "folder": key, "enabled": bool(item.get("enabled", True))} for key, item in self._skill_index().items()]
            known = {item["id"] for item in index}
            for folder in sources:
                if folder.resolve() == self.skills_dir or self.skills_dir in folder.resolve().parents:
                    skill_id = folder.name
                    if skill_id not in known and find_skill_md(self.skill_folder(skill_id)):
                        index.append({"id": skill_id, "folder": skill_id, "enabled": True})
                        known.add(skill_id)
                    continue
                parsed = parse_skill_md(find_skill_md(folder).read_text(encoding="utf-8"))
                skill_id = self._unique_skill_id(parsed["name"] or folder.name)
                dest = self.skill_folder(skill_id)
                try:
                    self._copy_skill_tree(folder, dest)
                except Exception:
                    if dest.exists():
                        shutil.rmtree(dest)
                    raise
                if find_skill_md(dest) is None:
                    shutil.rmtree(dest)
                    raise ValueError("That folder has no SKILL.md. Choose the folder that holds the instructions.")
                index.append({"id": skill_id, "folder": skill_id, "enabled": True})
                known.add(skill_id)
            write_json(self.skills_path(), {"skills": index})
        return self.skills()

    def skills_prompt(self, extra_ids=None) -> str:
        extra = {str(item).strip() for item in (extra_ids or []) if str(item).strip()}
        parts = []
        for item in self.skills()["skills"]:
            if not item.get("enabled") and item.get("id") not in extra:
                continue
            text = str(item.get("instructions") or "").strip()
            if not text:
                continue
            title = item.get("name") or "Skill"
            block = f"Skill: {title}\n{text}"
            if int(item.get("files") or 0) > 0:
                block += f"\nSkill files: {self.skill_folder(item['id'])}"
            parts.append(block)
        return "\n\n".join(parts)

    def chat_path(self, chat_id: str) -> Path:
        if not chat_id or any(part in chat_id for part in ("/", "\\", "..")):
            raise ValueError("bad chat id")
        return inside(self.root, self.chats_dir / f"{chat_id}.json")

    def _known_chats(self) -> list[dict]:
        with self._chat_lock:
            found = dict(self._chats)
        for path in self.chats_dir.glob("*.json"):
            chat_id = path.stem
            if chat_id in found:
                continue
            chat = read_json(path, None)
            if isinstance(chat, dict) and chat.get("id"):
                found[str(chat["id"])] = chat
        return list(found.values())

    def list_chats(self) -> list[dict]:
        rows = []
        for chat in self._known_chats():
            if not chat.get("id"):
                continue
            rows.append(
                {
                    "id": chat["id"],
                    "title": chat.get("title") or "New chat",
                    "updated": chat.get("updated") or 0,
                    "model": chat.get("model") or "",
                    "running": bool(chat.get("running")),
                }
            )
        rows.sort(key=lambda row: row["updated"], reverse=True)
        return rows

    def load_chat(self, chat_id: str) -> dict:
        with self._chat_lock:
            cached = self._chats.get(chat_id)
            if isinstance(cached, dict):
                return cached
        chat = read_json(self.chat_path(chat_id), None)
        if not isinstance(chat, dict):
            raise FileNotFoundError(chat_id)
        with self._chat_lock:
            self._chats.setdefault(chat_id, chat)
            return self._chats[chat_id]

    def save_chat(self, chat: dict, flush: bool = True) -> dict:
        chat["updated"] = time.time()
        chat_id = str(chat["id"])
        with self._chat_lock:
            self._chats[chat_id] = chat
            self._dirty_chats.add(chat_id)
        if flush:
            self.flush_chat(chat_id)
        else:
            self._flush_chat_if_due(chat_id)
        return chat

    def _flush_chat_if_due(self, chat_id: str) -> None:
        last = 0.0
        with self._chat_lock:
            last = self._chat_flushed_at.get(chat_id, 0.0)
        if time.time() - last >= self.chat_flush_s:
            try:
                self.flush_chat(chat_id)
            except OSError:
                return

    def flush_chat(self, chat_id: str) -> None:
        with self._chat_lock:
            chat = self._chats.get(chat_id)
            if not isinstance(chat, dict) or chat_id not in self._dirty_chats:
                return
            payload = copy.deepcopy(chat)
            updated = chat.get("updated")
        write_json(self.chat_path(chat_id), payload)
        with self._chat_lock:
            current = self._chats.get(chat_id)
            if isinstance(current, dict) and current.get("updated") == updated:
                self._dirty_chats.discard(chat_id)
            self._chat_flushed_at[chat_id] = time.time()

    def flush_chats(self) -> None:
        with self._chat_lock:
            dirty = list(self._dirty_chats)
        for chat_id in dirty:
            self.flush_chat(chat_id)

    def new_chat(self, model: str = "") -> dict:
        chat = {
            "id": uuid.uuid4().hex,
            "title": "New chat",
            "created": time.time(),
            "updated": time.time(),
            "model": model,
            "nodes": {},
            "current": None,
            "running": False,
            "skills": [],
        }
        return self.save_chat(chat)

    def rename_chat(self, chat_id: str, title: str) -> dict:
        chat = self.load_chat(chat_id)
        chat["title"] = (title or "").strip()[:120] or chat.get("title") or "New chat"
        return self.save_chat(chat)

    def remove_chat(self, chat_id: str) -> None:
        with self._chat_lock:
            self._chats.pop(chat_id, None)
            self._dirty_chats.discard(chat_id)
            self._chat_flushed_at.pop(chat_id, None)
        path = self.chat_path(chat_id)
        if path.is_file():
            path.unlink()
        for leftover in self.chats_dir.glob(f"{chat_id}.json*.tmp"):
            leftover.unlink(missing_ok=True)

    def merge_chat_skills(self, chat: dict, skill_ids=None) -> list[str]:
        known = {item["id"]: item for item in self.skills()["skills"]}
        kept = []
        seen = set()
        for item in list(chat.get("skills") or []) + list(skill_ids or []):
            skill_id = str(item).strip()
            if skill_id not in known or skill_id in seen:
                continue
            seen.add(skill_id)
            kept.append(skill_id)
        chat["skills"] = kept
        return kept

    def skill_names(self, skill_ids=None) -> list[str]:
        known = {item["id"]: item.get("name") or item["id"] for item in self.skills()["skills"]}
        names = []
        for item in skill_ids or []:
            skill_id = str(item).strip()
            if skill_id in known:
                names.append(str(known[skill_id]))
        return names

    def add_node(self, chat: dict, *, role: str, content, parent: str | None, model: str = "", extra: dict | None = None) -> dict:
        node_id = uuid.uuid4().hex
        node = {
            "id": node_id,
            "role": role,
            "parent": parent,
            "content": content,
            "model": model,
            "created": time.time(),
            "attachments": [],
        }
        if extra:
            node.update(extra)
        chat["nodes"][node_id] = node
        chat["current"] = node_id
        return node

    def path_nodes(self, chat: dict) -> list[dict]:
        nodes = chat.get("nodes") or {}
        current = chat.get("current")
        chain = []
        seen = set()
        while current and current in nodes and current not in seen:
            seen.add(current)
            chain.append(nodes[current])
            current = nodes[current].get("parent")
        chain.reverse()
        return chain

    def siblings(self, chat: dict, node: dict) -> list[str]:
        parent = node.get("parent")
        role = node.get("role")
        ids = [
            item["id"]
            for item in (chat.get("nodes") or {}).values()
            if item.get("parent") == parent and item.get("role") == role
        ]
        ids.sort(key=lambda item: (chat["nodes"][item].get("created") or 0, item))
        return ids

    def public_chat(self, chat: dict) -> dict:
        messages = []
        for node in self.path_nodes(chat):
            sibs = self.siblings(chat, node)
            item = {
                "id": node["id"],
                "role": node["role"],
                "content": node.get("content") or "",
                "model": node.get("model") or "",
                "created": node.get("created") or 0,
                "attachments": [self.public_attachment(item) for item in (node.get("attachments") or [])],
                "thinking": node.get("thinking") or "",
                "timings": node.get("timings") if isinstance(node.get("timings"), dict) else {},
            }
            if len(sibs) > 1:
                item["branch"] = {"index": sibs.index(node["id"]), "siblings": sibs}
            messages.append(item)
        return {
            "id": chat["id"],
            "title": chat.get("title") or "New chat",
            "model": chat.get("model") or "",
            "running": bool(chat.get("running")),
            "messages": messages,
            "skills": [str(item) for item in (chat.get("skills") or []) if str(item).strip()],
        }

    def save_attachment(self, name: str, data: bytes) -> dict:
        original = Path(name).name or "file"
        safe = "".join(ch if ch.isalnum() or ch in ".-_" else "_" for ch in original) or "file"
        file_id = uuid.uuid4().hex
        path = inside(self.root, self.attach_dir / f"{file_id}-{safe}")
        path.write_bytes(data)
        kind = "image" if path.suffix.lower() in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"} else "file"
        return self.public_attachment({"id": file_id, "name": original, "path": str(path), "kind": kind}) | {"path": str(path)}

    def attachment_file(self, file_id: str) -> Path | None:
        if not file_id or any(part in file_id for part in ("/", "\\", "..")):
            return None
        match = next(self.attach_dir.glob(f"{file_id}-*"), None)
        if match is None:
            match = next(self.attach_dir.glob(file_id), None)
        return match if match is not None and match.is_file() else None

    def attachment_in_use(self, file_id: str) -> bool:
        for chat in self._known_chats():
            for node in (chat.get("nodes") or {}).values():
                for item in node.get("attachments") or []:
                    if str((item or {}).get("id") or "") == file_id:
                        return True
        return False

    def remove_attachment(self, file_id: str) -> None:
        if self.attachment_in_use(file_id):
            return
        path = self.attachment_file(file_id)
        if path is not None:
            path.unlink()

    def upload_history(self) -> list[dict]:
        data = read_json(self.upload_history_path, [])
        if not isinstance(data, list):
            return []
        rows = []
        for item in data:
            if not isinstance(item, dict):
                continue
            path = str(item.get("path") or "").strip()
            if not path:
                continue
            rows.append({"path": path, "name": str(item.get("name") or Path(path).name)})
        return rows[:UPLOAD_HISTORY_LIMIT]

    def remember_upload_path(self, path: Path) -> list[dict]:
        resolved = str(Path(path).resolve())
        name = Path(resolved).name
        rows = [item for item in self.upload_history() if item["path"] != resolved]
        rows.insert(0, {"path": resolved, "name": name})
        write_json(self.upload_history_path, rows[:UPLOAD_HISTORY_LIMIT])
        return self.upload_history()

    def history_has_path(self, path: str) -> bool:
        wanted = str(Path(path).resolve()) if path else ""
        return any(item["path"] == wanted for item in self.upload_history())

    def attach_from_history(self, path_text: str) -> dict:
        raw = str(path_text or "").strip()
        if not raw or not self.history_has_path(raw):
            raise ValueError("that file is not in the upload history")
        path = Path(raw).expanduser()
        if not path.is_file():
            raise FileNotFoundError("file is no longer available")
        saved = self.save_attachment(path.name, path.read_bytes())
        self.remember_upload_path(path)
        return saved

    def public_attachment(self, item: dict) -> dict:
        file_id = str((item or {}).get("id") or "")
        return {
            "id": file_id,
            "name": str((item or {}).get("name") or "file"),
            "kind": str((item or {}).get("kind") or "file"),
            "url": f"/api/attachments/{file_id}" if file_id else "",
        }


_CORE_BY_EXE = {
    "strata.exe": "flash-next",
    "strata": "flash-next",
    "strata-inkling.exe": "inkling",
    "strata-inkling": "inkling",
    "strata-hy4.exe": "hy4",
    "strata-hy4": "hy4",
    "strata-ling32.exe": "ling32",
    "strata-ling32": "ling32",
    "strata-nemochonk.exe": "nemochonk",
    "strata-nemochonk": "nemochonk",
    "strata-glimmer.exe": "glimmer",
    "strata-glimmer": "glimmer",
    "strata-dsv41.exe": "dsv41",
    "strata-dsv41": "dsv41",
}

_LAUNCH = {
    "flash-next": {"program": "strata", "context_flag": "--max-context", "prefill": True, "vision_style": "reader", "kv_choices": ("", "int8", "q4_0", "k8v4", "fp16"), "fields": ("context", "kv", "prefill", "mmproj", "vision", "mtp", "spec", "chat_template")},
    "q4-lite": {"program": "strata", "context_flag": "--max-context", "prefill": True, "vision_style": "reader", "kv_choices": ("", "int8", "fp16", "fp8", "k8v4", "q4_0"), "fields": ("context", "kv", "prefill", "mmproj", "vision", "mtp", "spec", "chat_template")},
    "inkling": {"program": "strata-inkling", "context_flag": "--max-context", "prefill": False, "vision_style": "file", "kv_choices": ("", "auto", "fp16", "fp8", "k8v8", "k8v4"), "fields": ("context", "kv", "mmproj", "vision", "chat_template")},
    "hy4": {"program": "strata-hy4", "context_flag": "--max-context", "prefill": False, "vision_style": "file", "kv_choices": ("", "auto", "fp16", "q8", "int8"), "fields": ("context", "kv", "mmproj", "vision", "chat_template")},
    "hy4-flash": {"program": "strata-hy4", "context_flag": "--context", "prefill": False, "vision_style": "shard", "kv_choices": ("", "int8", "fp16"), "fields": ("context", "kv", "mmproj", "vision", "chat_template")},
    "ling32": {"program": "strata-ling32", "context_flag": "--ctx", "prefill": False, "vision_style": "file", "kv_choices": (), "fields": ("context", "mmproj", "vision", "chat_template")},
    "nemochonk": {"program": "strata-nemochonk", "context_flag": "--ctx", "prefill": False, "vision_style": "mmproj", "kv_choices": ("", "bf16", "q8_0", "q4_0"), "fields": ("context", "kv", "mmproj", "vision", "mtp", "chat_template")},
    "glimmer": {"program": "strata-glimmer", "context_flag": "--ctx", "prefill": False, "vision_style": "mmproj", "kv_choices": ("", "auto", "fp16", "q8_0", "q5_0", "q4_0", "q4_1", "nvfp4"), "fields": ("context", "kv", "mmproj", "vision", "chat_template")},
    "dsv41": {"program": "strata-dsv41", "context_flag": "--max-context", "prefill": False, "vision_style": "mmproj", "kv_choices": (), "fields": ("context", "mmproj", "vision", "chat_template")},
}


def _exe_name(cfg: dict) -> str:
    return str(cfg.get("exe") or "").replace("\\", "/").rsplit("/", 1)[-1].lower()


def _mtp_mode_word(value) -> str:
    word = str(value or "auto").strip().lower()
    if word not in ("off", "auto", "on"):
        raise ValueError("mtp must be off, auto, or on")
    return word


def _qwen4_mtp_path(root: Path, home: Path, cfg: dict) -> str:
    if cfg.get("qwen4_mtp"):
        return str(cfg.get("qwen4_mtp"))
    runtime = home / "prepare" / "mtp-rt"
    if not (runtime / "dense.bin").is_file():
        return ""
    try:
        return runtime.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return str(runtime)


def _has_mtp(cfg: dict, home: Path | None, core: str) -> bool:
    if core == "nemochonk":
        return True
    if cfg.get("qwen4_mtp"):
        return True
    return bool(home is not None and core == "q4-lite" and (home / "prepare" / "mtp-rt" / "dense.bin").is_file())


def _mtp_setting(cfg: dict, profile: dict, args, core: str) -> str:
    if core == "nemochonk":
        asked = str(profile.get("mtp") or "").strip().lower()
        if asked in ("off", "auto", "on"):
            return asked
        flag = str(_arg_value(args, "--mtp") or "")
        if flag in ("1", "on"):
            return "on"
        if flag in ("0", "off"):
            return "off"
        return "auto"
    return str(cfg.get("qwen4_mtp_mode") or profile.get("mtp") or "")


def _apply_nemochonk_mtp(args: list[str], profile: dict, mode: str) -> list[str]:
    model = Path(str(profile.get("model") or ""))
    folder = model.parent if model.suffix else model
    mtp_file = None
    if folder.is_dir():
        mtp_file = next((path for path in sorted(folder.glob("mtp*.gguf")) if path.is_file()), None)
    use = mode == "on" or (mode == "auto" and mtp_file is not None)
    args = _set_arg(list(args), "--mtp", "1" if use else "0")
    args = _drop_arg(args, "--mtp-gguf")
    if use and mtp_file is not None:
        args = _set_arg(args, "--mtp-gguf", str(mtp_file.resolve()))
    return args


def _launch_info(cfg: dict, profile: dict, home: Path | None = None) -> dict:
    core = str(profile.get("core") or cfg.get("portable_core") or "")
    exe = _exe_name(cfg)
    if not core:
        core = _CORE_BY_EXE.get(exe, "")
        if core == "flash-next" and str(cfg.get("arch") or "") == "qwen4exp_q4_lite":
            core = "q4-lite"
        if "--pack" in (cfg.get("args") or []) and "--ple-gguf" in (cfg.get("args") or []):
            core = "q4-lite"
    spec = dict(_LAUNCH.get(core) or _LAUNCH["flash-next"])
    program = str(cfg.get("portable_program") or spec["program"])
    launcher = f"engines/{core}/{exe or (program + ('.exe' if not program.endswith('.exe') else ''))}" if core else (exe or program)
    fields = list(spec["fields"])
    has_mtp = _has_mtp(cfg, home, core or "flash-next")
    if not has_mtp:
        fields = [item for item in fields if item not in ("mtp", "spec")]
    elif "spec" not in spec["fields"]:
        fields = [item for item in fields if item != "spec"]
    return {
        "core": core or "flash-next",
        "program": program,
        "launcher": launcher.replace("\\", "/"),
        "context_flag": spec["context_flag"],
        "prefill": spec["prefill"],
        "vision_style": spec["vision_style"],
        "kv_choices": list(spec["kv_choices"]),
        "fields": fields,
        "has_mtp": has_mtp,
    }


def _display_kv(core: str, kv: str) -> str:
    if core == "hy4-flash" and kv in ("q8_0", "q8"):
        return "int8"
    return kv


def _vision_file_arg(args) -> str:
    value = _arg_value(args, "--vision")
    return str(value) if value else ""


def _has_pictures(cfg: dict, args) -> bool:
    if isinstance(cfg.get("vision"), dict) and cfg["vision"].get("mmproj"):
        return True
    if _arg_value(args, "--mmproj") or _arg_value(args, "--vision-shard"):
        return True
    vision = _arg_value(args, "--vision")
    if vision and str(vision).strip().lower() not in ("off", "none", "0", "false", "no"):
        return True
    return "--vision" in (args or []) and not vision


def _context_from_args(args) -> int | None:
    if not isinstance(args, list):
        return None
    for flag in ("--max-context", "--ctx", "--context"):
        for index, item in enumerate(args):
            if item == flag and index + 1 < len(args):
                try:
                    return int(args[index + 1])
                except (TypeError, ValueError):
                    return None
    return None


def _arg_value(args, flag: str):
    if not isinstance(args, list):
        return None
    for index, item in enumerate(args):
        if item == flag and index + 1 < len(args) and not str(args[index + 1]).startswith("--"):
            return args[index + 1]
    return None


def _set_arg(args: list[str], flag: str, value: str) -> list[str]:
    out = list(args)
    for index, item in enumerate(out):
        if item == flag:
            if index + 1 < len(out) and not str(out[index + 1]).startswith("--"):
                out[index + 1] = value
            else:
                out.insert(index + 1, value)
            return out
    out.extend([flag, value])
    return out


def _drop_arg(args: list[str], flag: str) -> list[str]:
    out = []
    skip = False
    for item in args:
        if skip:
            skip = False
            if not str(item).startswith("--"):
                continue
        if item == flag:
            skip = True
            continue
        out.append(item)
    return out


def parse_context(text) -> int:
    raw = str(text).strip().lower().replace(" ", "").replace("_", "").replace(",", "")
    if raw.endswith("k") or raw.endswith("m"):
        number, suffix = raw[:-1], raw[-1]
    else:
        number, suffix = raw, ""
    if not number or number.count(".") > 1 or not number.replace(".", "", 1).isdigit():
        raise ValueError("context must be a token count, or a size such as 256K or 1M")
    scale = {"": 1, "k": 1024, "m": 1024 * 1024}[suffix]
    tokens = int(round(float(number) * scale))
    if tokens < 256:
        raise ValueError("context must be at least 256")
    return tokens


def _parse_context_or_none(value):
    if value in (None, ""):
        return None
    try:
        return parse_context(value)
    except (TypeError, ValueError):
        return None


def _int_or_none(value):
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return _parse_context_or_none(value)


def _clean_write_roots(raw) -> list[str]:
    if isinstance(raw, str):
        items = raw.splitlines()
    elif isinstance(raw, list):
        items = raw
    else:
        return []
    out = []
    seen = set()
    for item in items:
        text = str(item or "").strip()
        if not text or text in seen:
            continue
        seen.add(text)
        out.append(text)
    return out


def _clean_mcp_servers(raw: dict) -> dict:
    servers = {}
    for name, item in raw.items():
        if not isinstance(item, dict):
            continue
        key = str(name).strip()
        if not key:
            continue
        command = str(item.get("command") or "").strip()
        url = str(item.get("url") or "").strip()
        if not command and not url:
            continue
        entry = {}
        if command:
            entry["command"] = command
            args = item.get("args")
            if isinstance(args, str):
                entry["args"] = [part for part in args.split() if part]
            elif isinstance(args, list):
                entry["args"] = [str(part) for part in args]
            if isinstance(item.get("env"), dict):
                entry["env"] = {str(k): str(v) for k, v in item["env"].items()}
        if url:
            entry["url"] = url
        servers[key] = entry
    return servers
