"""Workspace chat history, UI prefs, and per-model chat defaults. Paths stay inside the output folder."""

from __future__ import annotations

import copy
import json
import secrets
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
    "reasoning_effort": "low",
    "max_output_tokens": None,
    "sampling": dict(DEFAULT_SAMPLING),
}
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


def merge_defaults(raw) -> dict:
    base = default_chat_settings()
    if not isinstance(raw, dict):
        return base
    if "system_prompt" in raw:
        base["system_prompt"] = str(raw.get("system_prompt") or "")
    if "reasoning_budget_tokens" in raw:
        value = raw.get("reasoning_budget_tokens")
        base["reasoning_budget_tokens"] = None if value in (None, "") else int(value)
    if raw.get("reasoning_effort"):
        base["reasoning_effort"] = str(raw["reasoning_effort"])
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
        self.chats_dir.mkdir(parents=True, exist_ok=True)
        self.attach_dir.mkdir(parents=True, exist_ok=True)
        self._chat_lock = threading.Lock()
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
            found.append(
                {
                    "label": folder.name,
                    "name": str(cfg.get("model_name") or folder.name),
                    "file": Path(model_path).name if model_path else folder.name,
                    "vision": bool(cfg.get("vision")),
                    "context": _context_from_args(cfg.get("args") or []),
                    "decode_tok_s": self.decode_speed(folder.name),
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
        mmproj = str(vision.get("mmproj") or profile.get("mmproj") or "")
        spec = _arg_value(args, "--spec")
        return {
            "context": _context_from_args(args) or _int_or_none(profile.get("context")),
            "kv": str(_arg_value(args, "--kv") or profile.get("kv") or ""),
            "prefill": str(_arg_value(args, "--prefill") or ""),
            "spec": _int_or_none(spec) if spec not in (None, "") else _int_or_none(cfg.get("qwen4_mtp_spec")),
            "mtp": str(cfg.get("qwen4_mtp_mode") or profile.get("mtp") or ""),
            "has_mtp": bool(cfg.get("qwen4_mtp")),
            "mmproj": mmproj,
            "load_mmproj": bool(vision and mmproj),
            "vision": "gpu" if vision.get("gpu") else ("cpu" if vision else str(profile.get("vision") or "off")),
            "vision_exe": str(vision.get("exe") or "engines/vision/strata-vision.exe"),
            "model": str(vision.get("model") or profile.get("model") or ""),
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
        if "context" in raw:
            if raw.get("context") in (None, ""):
                args = _drop_arg(args, "--max-context")
                profile["context"] = ""
            else:
                context = int(raw["context"])
                if context < 256:
                    raise ValueError("context must be at least 256")
                args = _set_arg(args, "--max-context", str(context))
                profile["context"] = str(context)
        if "kv" in raw:
            kv = str(raw.get("kv") or "").strip()
            args = _set_arg(args, "--kv", kv) if kv else _drop_arg(args, "--kv")
            profile["kv"] = kv
        if "prefill" in raw:
            prefill = str(raw.get("prefill") or "").strip()
            args = _set_arg(args, "--prefill", prefill) if prefill else _drop_arg(args, "--prefill")
        if "spec" in raw:
            if raw.get("spec") in (None, ""):
                args = _drop_arg(args, "--spec")
            else:
                spec = max(1, int(raw["spec"]))
                args = _set_arg(args, "--spec", str(spec))
                cfg["qwen4_mtp_spec"] = spec
        if "mtp" in raw and cfg.get("qwen4_mtp"):
            mtp = str(raw.get("mtp") or "auto")
            if mtp not in ("off", "auto", "on"):
                raise ValueError("mtp must be off, auto, or on")
            cfg["qwen4_mtp_mode"] = mtp
            profile["mtp"] = mtp
        load_mmproj = bool(raw.get("load_mmproj"))
        mmproj = str(raw.get("mmproj") or "").strip()
        vision_mode = str(raw.get("vision") or "gpu")
        if vision_mode not in ("off", "gpu", "cpu"):
            vision_mode = "gpu"
        if load_mmproj:
            if not mmproj:
                raise ValueError("mmproj path is empty")
            if not Path(mmproj).is_file():
                raise ValueError(f"mmproj is missing: {mmproj}")
            vision = cfg.get("vision") if isinstance(cfg.get("vision"), dict) else {}
            model_path = str(vision.get("model") or profile.get("model") or "")
            cfg["vision"] = {
                "exe": str(vision.get("exe") or "engines/vision/strata-vision.exe"),
                "mmproj": mmproj,
                "model": model_path,
                "gpu": vision_mode != "cpu",
            }
            if "--vision" not in args:
                args.append("--vision")
            profile["mmproj"] = mmproj
            profile["vision"] = "cpu" if vision_mode == "cpu" else "gpu"
        else:
            cfg.pop("vision", None)
            args = [item for item in args if item != "--vision"]
            profile["vision"] = "off"
        cfg["args"] = args
        write_json(config_path, cfg)
        if profile:
            write_json(inside(self.root, profile_path), profile)
        return self.load_model_settings(label)

    def tools_path(self) -> Path:
        return inside(self.root, self.root / "tools.json")

    def tools(self) -> dict:
        data = read_json(self.tools_path(), {})
        merged = {
            "enabled": TOOL_DEFAULTS["enabled"],
            "permission_mode": TOOL_DEFAULTS["permission_mode"],
            "workspace": TOOL_DEFAULTS["workspace"],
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

    def skills(self) -> dict:
        data = read_json(self.skills_path(), {"skills": []})
        rows = data.get("skills") if isinstance(data, dict) else []
        skills = []
        if isinstance(rows, list):
            for item in rows:
                if not isinstance(item, dict):
                    continue
                skill_id = str(item.get("id") or uuid.uuid4().hex)
                skills.append(
                    {
                        "id": skill_id,
                        "name": str(item.get("name") or "Skill")[:80],
                        "description": str(item.get("description") or "")[:240],
                        "instructions": str(item.get("instructions") or ""),
                        "enabled": bool(item.get("enabled", True)),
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
                cleaned.append(
                    {
                        "id": str(item.get("id") or uuid.uuid4().hex),
                        "name": name[:80],
                        "description": str(item.get("description") or "")[:240],
                        "instructions": str(item.get("instructions") or ""),
                        "enabled": bool(item.get("enabled", True)),
                    }
                )
        data = {"skills": cleaned}
        write_json(self.skills_path(), data)
        return data

    def skills_prompt(self) -> str:
        parts = []
        for item in self.skills()["skills"]:
            if not item.get("enabled"):
                continue
            text = str(item.get("instructions") or "").strip()
            if not text:
                continue
            title = item.get("name") or "Skill"
            parts.append(f"Skill: {title}\n{text}")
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

    def public_attachment(self, item: dict) -> dict:
        file_id = str((item or {}).get("id") or "")
        return {
            "id": file_id,
            "name": str((item or {}).get("name") or "file"),
            "kind": str((item or {}).get("kind") or "file"),
            "url": f"/api/attachments/{file_id}" if file_id else "",
        }


def _context_from_args(args) -> int | None:
    if not isinstance(args, list):
        return None
    for index, item in enumerate(args):
        if item == "--max-context" and index + 1 < len(args):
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


def _int_or_none(value):
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        text = str(value).strip().lower()
        if text.endswith("k") and text[:-1].replace(".", "", 1).isdigit():
            return int(float(text[:-1]) * 1024)
        return None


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
