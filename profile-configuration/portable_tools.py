"""Built-in Chat tools for the portable page. Reads stay in the tool workspace.

Writes must also land in a write folder, and program files stay blocked.
"""

from __future__ import annotations

import fnmatch
import json
import os
import re
import subprocess
import time
from datetime import datetime
from pathlib import Path

CREATE_NO_WINDOW = 0x08000000
SKIP_DIRS = {".git", "node_modules", "build", "dist", "__pycache__", ".venv"}
DEFAULT_WRITE_DIR = "tool-out"
WRITE_DENY_DIRS = {
    "portable",
    "web",
    "engines",
    "serve",
    "tools",
    "strata_control",
    "data",
    ".venv",
    "state",
    "cache",
    "tmp",
    "config",
    "models",
}
WRITE_DENY_FILES = {
    "start.bat",
    "env.bat",
    "tools.json",
    "skills.json",
    "mcp-config.json",
    "ui.json",
}

BUILTIN_TOOLS = [
    {
        "name": "get_datetime",
        "group": "browser",
        "label": "Get date and time",
        "description": "Return the current local date and time.",
        "shown": "timezone",
        "parameters": {
            "type": "object",
            "properties": {"timezone": {"type": "string", "description": "Optional IANA timezone name. Local time is used when empty."}},
        },
    },
    {
        "name": "read_media",
        "group": "browser",
        "label": "Read media",
        "description": "Read a picture or text file from the workspace and describe what it contains.",
        "shown": "path",
        "parameters": {
            "type": "object",
            "properties": {"path": {"type": "string", "description": "Path to the file"}},
            "required": ["path"],
        },
    },
    {
        "name": "run_javascript",
        "group": "browser",
        "label": "Run JavaScript",
        "description": "Run a short JavaScript snippet with Node and return stdout.",
        "shown": "code",
        "parameters": {
            "type": "object",
            "properties": {"code": {"type": "string", "description": "JavaScript source to run"}},
            "required": ["code"],
        },
    },
    {
        "name": "search_chats",
        "group": "browser",
        "label": "Search chats",
        "description": "Search saved chats in this workspace by title or message text.",
        "shown": "query",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Text to find"},
                "limit": {"type": "integer", "description": "Maximum chats to return (default 8)"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "read_file",
        "group": "server",
        "label": "Read file",
        "description": "Read the contents of a file. Optionally specify a 1-based line range.",
        "shown": "path",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path to the file"},
                "start_line": {"type": "integer", "description": "First line to read, 1-based"},
                "end_line": {"type": "integer", "description": "Last line to read, 1-based inclusive"},
                "append_loc": {"type": "boolean", "description": "Prefix each line with its line number"},
            },
            "required": ["path"],
        },
    },
    {
        "name": "write_file",
        "group": "server",
        "label": "Write file",
        "description": "Write text to a file in an allowed write folder, creating folders when needed. Program files stay blocked.",
        "shown": "path",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path to the file"},
                "content": {"type": "string", "description": "Text to write"},
            },
            "required": ["path", "content"],
        },
    },
    {
        "name": "edit_file",
        "group": "server",
        "label": "Edit file",
        "description": "Replace one exact string in a file inside an allowed write folder. Program files stay blocked.",
        "shown": "path",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path to the file"},
                "old_string": {"type": "string", "description": "Exact text to replace"},
                "new_string": {"type": "string", "description": "Replacement text"},
            },
            "required": ["path", "old_string", "new_string"],
        },
    },
    {
        "name": "grep_search",
        "group": "server",
        "label": "Grep search",
        "description": "Search workspace files for a regular expression.",
        "shown": "pattern",
        "parameters": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "Regular expression"},
                "path": {"type": "string", "description": "File or folder to search"},
                "include": {"type": "string", "description": "Glob for files to include"},
            },
            "required": ["pattern"],
        },
    },
    {
        "name": "file_glob_search",
        "group": "server",
        "label": "File search",
        "description": "Find files matching a glob pattern under a directory.",
        "shown": "include",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Base directory to search in"},
                "include": {"type": "string", "description": "Glob pattern, default **"},
                "exclude": {"type": "string", "description": "Glob pattern to exclude"},
                "type": {"type": "string", "description": "file, dir, or all"},
                "limit": {"type": "integer", "description": "Maximum results, default 100"},
            },
            "required": ["path"],
        },
    },
    {
        "name": "exec_shell_command",
        "group": "server",
        "label": "Run shell command",
        "description": "Run a shell command in the workspace and return its output.",
        "shown": "command",
        "parameters": {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "Command to run"},
                "timeout": {"type": "integer", "description": "Seconds to wait, default 30"},
            },
            "required": ["command"],
        },
    },
    {
        "name": "get_info",
        "group": "server",
        "label": "Get info",
        "description": "Return the loaded model, context length, and workspace paths.",
        "shown": "",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "background_task",
        "group": "server",
        "label": "Background task",
        "description": "List or stop a background shell task. Portable Chat runs shell commands in the foreground.",
        "shown": "action",
        "parameters": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "description": "list or stop"},
                "id": {"type": "string", "description": "Task id when stopping"},
            },
        },
    },
]

GROUP_LABELS = {
    "browser": "Browser",
    "custom": "Custom",
    "mcp": "MCP",
    "server": "Server",
}


def catalog() -> list[dict]:
    return [dict(item) for item in BUILTIN_TOOLS]


def tool_by_name(name: str) -> dict | None:
    return next((item for item in BUILTIN_TOOLS if item["name"] == name), None)


def write_tools_allowed(settings: dict) -> bool:
    return allowed_to_run(settings, "write_file") or allowed_to_run(settings, "edit_file")


def write_prompt(root: Path, settings: dict) -> str:
    if not write_tools_allowed(settings):
        return ""
    workspace = workspace_root(root, settings)
    try:
        folders = write_roots(workspace, settings)
    except ValueError:
        folders = []
    lines = [
        f"Tool workspace: {workspace}",
        "Write folders:",
    ]
    if folders:
        lines.extend(f"- {folder}" for folder in folders)
    else:
        lines.append("- none")
    lines.append("Reads stay in the tool workspace. write_file and edit_file only write inside the write folders. Program files stay blocked.")
    return "\n".join(lines)


def openai_tools(settings: dict) -> list[dict]:
    if not settings.get("enabled"):
        return []
    disabled = set(settings.get("disabled") or [])
    groups = set(settings.get("disabled_groups") or [])
    out = []
    for item in BUILTIN_TOOLS:
        if item["name"] in disabled or item["group"] in groups:
            continue
        out.append(
            {
                "type": "function",
                "function": {
                    "name": item["name"],
                    "description": item["description"],
                    "parameters": item["parameters"],
                },
            }
        )
    return out


def public_tools(settings: dict, mcp_status: dict | None = None) -> dict:
    disabled = set(settings.get("disabled") or [])
    groups_off = set(settings.get("disabled_groups") or [])
    always = set(settings.get("always_allow") or [])
    shown = settings.get("shown_args") or {}
    groups = []
    for key in ("browser", "custom", "mcp", "server"):
        members = []
        if key == "mcp":
            servers = settings.get("mcp_servers") or {}
            status_servers = (mcp_status or {}).get("servers") if isinstance(mcp_status, dict) else None
            if isinstance(status_servers, list) and status_servers:
                for server in status_servers:
                    if not isinstance(server, dict):
                        continue
                    for tool in server.get("tools") or []:
                        name = tool.get("name") if isinstance(tool, dict) else str(tool)
                        members.append(_public_member(name, "mcp", name, name in disabled, name in always, shown.get(name) or ""))
            else:
                for name in servers:
                    members.append(_public_member(str(name), "mcp", str(name), str(name) in disabled, str(name) in always, ""))
        elif key != "custom":
            for item in BUILTIN_TOOLS:
                if item["group"] != key:
                    continue
                members.append(
                    _public_member(
                        item["name"],
                        key,
                        item["label"],
                        item["name"] in disabled,
                        item["name"] in always,
                        shown.get(item["name"]) or item.get("shown") or "",
                        item["description"],
                        [name for name in (item.get("parameters") or {}).get("properties") or {}],
                    )
                )
        groups.append(
            {
                "key": key,
                "label": GROUP_LABELS[key],
                "enabled": key not in groups_off and (key != "mcp" or bool(settings.get("mcp_enabled"))),
                "tools": members,
            }
        )
    return {
        "enabled": bool(settings.get("enabled")),
        "permission_mode": settings.get("permission_mode") or "auto",
        "workspace": settings.get("workspace") or "",
        "write_roots": list(settings.get("write_roots") or []),
        "mcp_enabled": bool(settings.get("mcp_enabled")),
        "mcp_servers": settings.get("mcp_servers") or {},
        "groups": groups,
        "mcp_status": mcp_status or {"servers": [], "tools": 0},
    }


def _public_member(name, group, label, disabled, always, shown, description="", args=None) -> dict:
    return {
        "name": name,
        "group": group,
        "label": label,
        "description": description,
        "enabled": not disabled,
        "always_allow": always,
        "shown_arg": shown,
        "args": args or [],
    }


def allowed_to_run(settings: dict, name: str) -> bool:
    if not settings.get("enabled"):
        return False
    if name in set(settings.get("disabled") or []):
        return False
    item = tool_by_name(name)
    if item and item["group"] in set(settings.get("disabled_groups") or []):
        return False
    mode = settings.get("permission_mode") or "auto"
    if mode == "bypass":
        return True
    return name in set(settings.get("always_allow") or [])


def canonical_path(raw, base: Path | None = None) -> Path:
    text = str(raw if raw is not None else "").strip() or "."
    path = Path(text).expanduser()
    if base is not None and not path.is_absolute():
        path = Path(base) / path
    absolute = Path(os.path.abspath(str(path)))
    return Path(os.path.realpath(str(absolute)))


def path_key(path: Path) -> str:
    return os.path.normcase(str(canonical_path(path)))


def is_inside(parent: Path, child: Path, *, allow_equal: bool = False) -> bool:
    parent_key = path_key(parent).rstrip("\\/")
    child_key = path_key(child)
    if child_key == parent_key:
        return allow_equal
    sep = "\\" if os.name == "nt" else "/"
    return child_key.startswith(parent_key + sep)


def workspace_root(root: Path, settings: dict) -> Path:
    raw = str(settings.get("workspace") or "").strip()
    return canonical_path(raw or root)


def resolve_in_workspace(workspace: Path, raw: str) -> Path:
    workspace = canonical_path(workspace)
    resolved = canonical_path(raw, base=workspace)
    if not is_inside(workspace, resolved, allow_equal=True):
        raise ValueError(f"{resolved} is outside the tool workspace")
    return resolved


def write_roots(workspace: Path, settings: dict) -> list[Path]:
    workspace = canonical_path(workspace)
    raw = settings.get("write_roots") or []
    items = [str(item).strip() for item in raw if str(item).strip()] if isinstance(raw, list) else []
    if not items:
        items = [DEFAULT_WRITE_DIR]
    roots = []
    for item in items:
        folder = canonical_path(item, base=workspace)
        if not is_inside(workspace, folder, allow_equal=True):
            raise ValueError(f"{folder} is outside the tool workspace")
        roots.append(folder)
    return roots


def write_denied(root: Path, path: Path) -> bool:
    root = canonical_path(root)
    path = canonical_path(path)
    if not is_inside(root, path, allow_equal=True):
        return False
    root_key = path_key(root).rstrip("\\/")
    rel_text = path_key(path)[len(root_key) :].lstrip("\\/")
    parts = Path(rel_text).parts if rel_text else ()
    if not parts:
        return True
    head = parts[0].casefold()
    if head in {name.casefold() for name in WRITE_DENY_DIRS} or head.startswith("build-"):
        return True
    if len(parts) == 1:
        name = parts[0].casefold()
        if name in {item.casefold() for item in WRITE_DENY_FILES} or name.endswith(".bat"):
            return True
    return False


def resolve_write_path(root: Path, workspace: Path, settings: dict, raw: str) -> Path:
    path = resolve_in_workspace(workspace, raw)
    allowed = write_roots(workspace, settings)
    if not any(is_inside(folder, path) for folder in allowed):
        names = ", ".join(str(folder) for folder in allowed) or DEFAULT_WRITE_DIR
        raise ValueError(f"{path} is outside the write folders: {names}")
    if write_denied(root, path):
        raise ValueError(f"{path} is a protected program file")
    return path


def run_tool(name: str, arguments, *, root: Path, store, runtime, settings: dict) -> str:
    args = arguments if isinstance(arguments, dict) else {}
    if isinstance(arguments, str):
        try:
            parsed = json.loads(arguments) if arguments.strip() else {}
        except json.JSONDecodeError:
            parsed = {}
        args = parsed if isinstance(parsed, dict) else {}
    workspace = workspace_root(root, settings)
    try:
        if name == "get_datetime":
            return datetime.now().astimezone().isoformat(timespec="seconds")
        if name == "get_info":
            return json.dumps(
                {
                    "root": str(root),
                    "workspace": str(workspace),
                    "write_roots": [str(path) for path in write_roots(workspace, settings)],
                    "loaded": getattr(runtime, "loaded", ""),
                    "context": getattr(runtime, "context", None),
                    "vision": bool(getattr(runtime, "vision", False)),
                },
                ensure_ascii=False,
            )
        if name == "search_chats":
            return _search_chats(store, str(args.get("query") or ""), int(args.get("limit") or 8))
        if name == "read_file":
            return _read_file(workspace, args)
        if name == "read_media":
            return _read_media(workspace, args)
        if name == "write_file":
            path = resolve_write_path(root, workspace, settings, str(args.get("path") or ""))
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(str(args.get("content") or ""), encoding="utf-8")
            return f"wrote {path}"
        if name == "edit_file":
            return _edit_file(root, workspace, settings, args)
        if name == "grep_search":
            return _grep_search(workspace, args)
        if name == "file_glob_search":
            return _glob_search(workspace, args)
        if name == "run_javascript":
            return _run_javascript(str(args.get("code") or ""))
        if name == "exec_shell_command":
            return _run_shell(workspace, str(args.get("command") or ""), int(args.get("timeout") or 30))
        if name == "background_task":
            return "Portable Chat runs shell commands in the foreground. There is no background task."
        return f"error: there is no tool named {name}"
    except Exception as exc:  # noqa: BLE001
        return f"error: {exc}"


def _read_file(workspace: Path, args: dict) -> str:
    path = resolve_in_workspace(workspace, str(args.get("path") or ""))
    if not path.is_file():
        raise ValueError(f"file is missing: {path}")
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    start = max(1, int(args.get("start_line") or 1))
    end = int(args.get("end_line") or len(lines) or 1)
    chosen = lines[start - 1 : end]
    if args.get("append_loc"):
        chosen = [f"{start + index}→{line}" for index, line in enumerate(chosen)]
    out = "\n".join(chosen)
    if len(out) > 16 * 1024:
        return out[: 16 * 1024] + "\n[output truncated]"
    return out


def _read_media(workspace: Path, args: dict) -> str:
    path = resolve_in_workspace(workspace, str(args.get("path") or ""))
    if not path.is_file():
        raise ValueError(f"file is missing: {path}")
    suffix = path.suffix.lower()
    if suffix in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}:
        return json.dumps({"path": str(path), "kind": "image", "bytes": path.stat().st_size})
    return _read_file(workspace, {"path": str(path)})


def _edit_file(root: Path, workspace: Path, settings: dict, args: dict) -> str:
    path = resolve_write_path(root, workspace, settings, str(args.get("path") or ""))
    text = path.read_text(encoding="utf-8")
    old = str(args.get("old_string") or "")
    new = str(args.get("new_string") or "")
    if old not in text:
        raise ValueError("old_string was not found")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    return f"edited {path}"


def _search_chats(store, query: str, limit: int) -> str:
    needle = query.strip().lower()
    if not needle:
        raise ValueError("query is empty")
    hits = []
    for row in store.list_chats():
        chat = store.load_chat(row["id"])
        blob = (chat.get("title") or "") + "\n"
        for node in (chat.get("nodes") or {}).values():
            blob += str(node.get("content") or "") + "\n"
        if needle in blob.lower():
            hits.append({"id": chat["id"], "title": chat.get("title") or "New chat", "model": chat.get("model") or ""})
        if len(hits) >= max(1, min(limit, 20)):
            break
    return json.dumps(hits, ensure_ascii=False)


def _grep_search(workspace: Path, args: dict) -> str:
    pattern = re.compile(str(args.get("pattern") or ""))
    base = resolve_in_workspace(workspace, str(args.get("path") or "."))
    include = str(args.get("include") or "*")
    files = [base] if base.is_file() else _walk_files(base, include, "")
    hits = []
    for path in files:
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for index, line in enumerate(text.splitlines(), 1):
            if pattern.search(line):
                hits.append(f"{path.relative_to(workspace)}:{index}:{line}")
                if len(hits) >= 50:
                    return "\n".join(hits)
    return "\n".join(hits) or "no matches"


def _glob_search(workspace: Path, args: dict) -> str:
    base = resolve_in_workspace(workspace, str(args.get("path") or "."))
    include = str(args.get("include") or "**")
    exclude = str(args.get("exclude") or "")
    kind = str(args.get("type") or "file")
    limit = max(1, min(int(args.get("limit") or 100), 100))
    found = []
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [name for name in dirnames if name not in SKIP_DIRS]
        rel_dir = Path(dirpath).resolve().relative_to(base)
        if kind in ("dir", "all"):
            for name in dirnames:
                rel = str((rel_dir / name).as_posix()) + "/"
                if _glob_ok(include, exclude, rel, name):
                    found.append(rel)
                    if len(found) >= limit:
                        return "\n".join(found)
        if kind in ("file", "all"):
            for name in filenames:
                rel = str((rel_dir / name).as_posix())
                if _glob_ok(include, exclude, rel, name):
                    found.append(rel)
                    if len(found) >= limit:
                        return "\n".join(found)
    return "\n".join(found) or "no matches"


def _walk_files(base: Path, include: str, exclude: str) -> list[Path]:
    found = []
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [name for name in dirnames if name not in SKIP_DIRS]
        for name in filenames:
            path = Path(dirpath) / name
            rel = str(path.relative_to(base).as_posix())
            if _glob_ok(include, exclude, rel, name):
                found.append(path)
    return found


def _glob_ok(include: str, exclude: str, rel: str, name: str) -> bool:
    pattern = include or "*"
    matched = fnmatch.fnmatch(name, pattern) if "/" not in pattern else fnmatch.fnmatch(rel, pattern.lstrip("/"))
    if not matched and pattern in ("**", "*"):
        matched = True
    if exclude and (fnmatch.fnmatch(name, exclude) or fnmatch.fnmatch(rel, exclude)):
        return False
    return matched


def _run_javascript(code: str) -> str:
    if not code.strip():
        raise ValueError("code is empty")
    proc = subprocess.run(
        ["node", "-e", code],
        capture_output=True,
        text=True,
        timeout=5,
        creationflags=CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    out = (proc.stdout or "") + (proc.stderr or "")
    if proc.returncode:
        return f"error: {out.strip() or proc.returncode}"
    return out.strip()


def _run_shell(workspace: Path, command: str, timeout: int) -> str:
    if not command.strip():
        raise ValueError("command is empty")
    timeout = min(120, max(1, timeout))
    started = time.time()
    proc = subprocess.run(
        command,
        shell=True,
        cwd=str(workspace),
        capture_output=True,
        text=True,
        timeout=timeout,
        creationflags=CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    out = (proc.stdout or "") + (proc.stderr or "")
    elapsed = time.time() - started
    return f"exit {proc.returncode} in {elapsed:.1f}s\n{out}".strip()
