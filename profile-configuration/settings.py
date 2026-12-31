"""Saved portable profile defaults, including the HTTP start port."""

from __future__ import annotations

import json
import socket
from pathlib import Path

HERE = Path(__file__).resolve().parent
SETTINGS_PATH = HERE / "settings.json"
FALLBACK_PORT = 8080


def checkout_root() -> Path:
    return HERE.parent


def parse_port(text) -> int:
    raw = str(text).strip()
    try:
        port = int(raw)
    except ValueError as exc:
        raise ValueError(f"{text!r} is not a port number.") from exc
    if port < 1 or port > 65535:
        raise ValueError(f"port {port} is outside 1-65535.")
    return port


def load_settings() -> dict:
    if not SETTINGS_PATH.is_file():
        return {}
    try:
        data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def save_settings(data: dict) -> Path:
    SETTINGS_PATH.write_text(json.dumps(data, indent=1), encoding="utf-8")
    return SETTINGS_PATH


def default_port() -> int:
    raw = load_settings().get("port", FALLBACK_PORT)
    try:
        return parse_port(raw)
    except ValueError:
        return FALLBACK_PORT


def save_default_port(text) -> int:
    port = parse_port(text)
    data = load_settings()
    data["port"] = port
    save_settings(data)
    return port


def validate_output_dir(text) -> Path:
    raw = str(text or "").strip()
    if not raw:
        raise ValueError("Set the output directory. It must be outside the repo.")
    path = Path(raw).expanduser().resolve()
    if HERE.name == "portable":
        return path
    root = checkout_root().resolve()
    if path == root or root in path.parents:
        raise ValueError(f"{path} is inside the repo. Choose an output directory outside {root}.")
    return path


def output_dir() -> Path | None:
    raw = str(load_settings().get("output_dir") or "").strip()
    if not raw:
        return None
    try:
        return validate_output_dir(raw)
    except ValueError:
        return None


def save_output_dir(text) -> Path:
    path = validate_output_dir(text)
    path.mkdir(parents=True, exist_ok=True)
    data = load_settings()
    data["output_dir"] = str(path)
    save_settings(data)
    return path


def port_is_free(port: int, host: str = "127.0.0.1") -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        exclusive = getattr(socket, "SO_EXCLUSIVEADDRUSE", None)
        if exclusive is not None:
            sock.setsockopt(socket.SOL_SOCKET, exclusive, 1)
        try:
            sock.bind((host, port))
        except OSError:
            return False
    return True


def next_free_port(start: int | None = None) -> int:
    port = parse_port(FALLBACK_PORT if start is None else start)
    while port <= 65535:
        if port_is_free(port):
            return port
        port += 1
    raise RuntimeError(f"no free port from {start} to 65535")
