"""Portable Chat host: local page, one loaded model, shared workspace history."""

from __future__ import annotations

import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from portable_store import FONT_SIZES, Store, inside  # noqa: E402
from portable_tools import allowed_to_run, openai_tools, public_tools, run_tool, write_prompt  # noqa: E402

CREATE_NO_WINDOW = 0x08000000


def output_root() -> Path:
    env = (os.environ.get("STRATA_PORTABLE_ROOT") or os.environ.get("STRATA_DIST") or "").strip()
    if env:
        return Path(env).resolve()
    if HERE.name == "portable":
        return HERE.parent.resolve()
    raise RuntimeError("Set STRATA_PORTABLE_ROOT to the output directory.")


def venv_python(root: Path) -> Path:
    win = root / ".venv" / "Scripts" / "python.exe"
    if win.is_file():
        return win
    nix = root / ".venv" / "bin" / "python"
    if nix.is_file():
        return nix
    raise FileNotFoundError(f"the output .venv is missing: {root}")


def port_free(port: int, host: str = "127.0.0.1") -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        exclusive = getattr(socket, "SO_EXCLUSIVEADDRUSE", None)
        if exclusive is not None:
            sock.setsockopt(socket.SOL_SOCKET, exclusive, 1)
        try:
            sock.bind((host, port))
        except OSError:
            return False
    return True


def next_port(start: int, host: str = "127.0.0.1") -> int:
    port = int(start)
    while port <= 65535:
        if port_free(port, host):
            return port
        port += 1
    raise RuntimeError("no free port")


def mime_for(path: Path) -> str:
    return {
        ".html": "text/html; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".js": "text/javascript; charset=utf-8",
        ".json": "application/json; charset=utf-8",
        ".svg": "image/svg+xml",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".gif": "image/gif",
        ".webp": "image/webp",
        ".woff2": "font/woff2",
        ".txt": "text/plain; charset=utf-8",
        ".md": "text/plain; charset=utf-8",
        ".json": "application/json; charset=utf-8",
        ".csv": "text/plain; charset=utf-8",
        ".py": "text/plain; charset=utf-8",
        ".log": "text/plain; charset=utf-8",
    }.get(path.suffix.lower(), "application/octet-stream")


def say(text: str, source: str = "host") -> None:
    stamp = time.strftime("%H:%M:%S")
    for raw in str(text).replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if raw == "":
            continue
        print(f"{stamp} [{source}] {raw}", flush=True)


VERSION_TIMEOUT = 20


def probe_backend(folder: Path) -> dict:
    """Read BUILD.json and ask the staged exe for --version. Does not load a model."""
    stamp_path = folder / "BUILD.json"
    try:
        stamp = json.loads(stamp_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return {
            "core": folder.name,
            "program": "",
            "exe": "",
            "cuda_arch": "",
            "backend": "",
            "geometry": "",
            "ok": False,
            "version": "",
            "error": str(exc),
        }
    if not isinstance(stamp, dict):
        stamp = {}
    exe_name = str(stamp.get("exe") or "")
    item = {
        "core": str(stamp.get("core") or folder.name),
        "program": str(stamp.get("program") or ""),
        "exe": exe_name,
        "cuda_arch": str(stamp.get("cuda_arch") or ""),
        "backend": str(stamp.get("backend") or ""),
        "geometry": str(stamp.get("geometry") or ""),
        "ok": False,
        "version": "",
        "error": "",
    }
    exe = folder / exe_name if exe_name else None
    if exe is None or not exe.is_file():
        item["error"] = f"{exe_name or 'engine'} is missing"
        return item
    env = os.environ.copy()
    env["PATH"] = str(folder) + os.pathsep + env.get("PATH", "")
    try:
        done = subprocess.run(
            [str(exe), "--version"],
            capture_output=True,
            text=True,
            timeout=VERSION_TIMEOUT,
            cwd=str(folder),
            env=env,
        )
    except subprocess.TimeoutExpired:
        item["error"] = "--version timed out"
        return item
    except OSError as exc:
        item["error"] = str(exc)
        return item
    text = ((done.stdout or "") + "\n" + (done.stderr or "")).strip()
    line = next((part.strip() for part in text.splitlines() if part.strip()), "")
    if done.returncode != 0:
        item["error"] = line or f"--version exited {done.returncode}"
        return item
    item["ok"] = True
    item["version"] = line
    return item


def check_backends(root: Path) -> dict:
    """Probe every staged engine and write <root>/state/backends.json."""
    root = Path(root)
    engines = root / "engines"
    found = []
    if engines.is_dir():
        for folder in sorted(engines.iterdir(), key=lambda path: path.name.lower()):
            if folder.is_dir() and (folder / "BUILD.json").is_file():
                found.append(probe_backend(folder))
    data = {"checked": time.time(), "backends": found}
    state = root / "state"
    state.mkdir(parents=True, exist_ok=True)
    (state / "backends.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
    return data


def print_backends(data: dict) -> None:
    rows = data.get("backends") if isinstance(data, dict) else None
    if not rows:
        say("no staged backend in this output folder", "backends")
        return
    for item in rows:
        core = item.get("core") or "?"
        if item.get("ok"):
            bits = [core, item.get("program") or "", item.get("version") or ""]
            if item.get("cuda_arch"):
                bits.append("arch " + str(item["cuda_arch"]))
            say(" ".join(part for part in bits if part), "backends")
        else:
            say(f"{core}: {item.get('error') or 'check failed'}", "backends")


SUPPORTED_PARAMETERS = [
    "max_tokens",
    "max_completion_tokens",
    "temperature",
    "top_p",
    "top_k",
    "min_p",
    "presence_penalty",
    "frequency_penalty",
    "repetition_penalty",
    "stop",
    "seed",
    "logit_bias",
    "tools",
    "tool_choice",
    "parallel_tool_calls",
    "response_format",
    "reasoning",
    "reasoning_effort",
    "enable_thinking",
    "thinking_budget_tokens",
    "chat_template_kwargs",
    "stream",
    "stream_options",
    "cache_prompt",
]


def inference_target(path: str) -> str:
    if path in ("/inference/props", "/props"):
        return "/props"
    if path in ("/inference/health", "/v1/health"):
        return "/health"
    if path.startswith("/inference/v1/"):
        return "/v1/" + path[len("/inference/v1/") :]
    if path == "/inference/v1":
        return "/v1"
    if path.startswith("/inference/anthropic/"):
        rest = path[len("/inference/anthropic/") :]
        if rest.startswith("v1/"):
            return "/" + rest
        return "/v1/" + rest
    if path == "/inference/anthropic":
        return "/v1/messages"
    return path


def model_id_from_path(path: str) -> str | None:
    for prefix in ("/inference/v1/models/", "/v1/models/", "/models/"):
        if path.startswith(prefix) and len(path) > len(prefix):
            return path[len(prefix) :]
    return None


def api_request_body(payload: dict, label: str) -> dict:
    out = dict(payload)
    out["model"] = label
    return out


def api_needs_key(path: str) -> bool:
    if path in ("/health", "/inference/health", "/v1/health"):
        return False
    if path in ("/", "/index.html") or path.startswith("/web/") or path.startswith("/api/"):
        return False
    roots = (
        "/inference",
        "/v1",
        "/props",
        "/slots",
        "/tokenize",
        "/detokenize",
        "/metrics",
        "/status",
        "/models",
        "/completion",
        "/apply-template",
    )
    return any(path == root or path.startswith(root + "/") for root in roots)


def max_completion_tokens(context) -> int | None:
    try:
        size = int(context)
    except (TypeError, ValueError):
        return None
    if size <= 0:
        return None
    return min(8192, max(1, size // 4))


class Runtime:
    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self.store = Store(self.root)
        self.web = inside(self.root, self.root / "web")
        self.lock = threading.Lock()
        self.serve_proc: subprocess.Popen | None = None
        self.serve_port: int | None = None
        self.port = 8080
        self.loaded = ""
        self.loading = ""
        self.load_error = ""
        self.adding = False
        self.add_error = ""
        self.backends = {"checked": 0, "backends": []}
        self.context = None
        self.vision = False
        self.generation_lock = threading.Lock()
        self.cancel = threading.Event()
        self.active_chat = ""
        self.live_progress = None
        self.live_timings = None

    def state(self) -> dict:
        models = self.store.list_models()
        for item in models:
            item["loaded"] = item["label"] == self.loaded and not self.loading
            item["defaults"] = self.store.load_defaults(item["label"])
        ui = self.store.ui()
        font = FONT_SIZES.get(ui["font_size"], FONT_SIZES["m"])
        return {
            "root": str(self.root),
            "models": models,
            "loaded": self.loaded,
            "loading": self.loading,
            "load_error": self.load_error,
            "adding": self.adding,
            "add_error": self.add_error,
            "backends": self.backends,
            "context": self.context,
            "vision": self.vision,
            "ui": ui,
            "font": {"size": font[0], "line": font[1], "code": font[2]},
            "chats": self.store.list_chats(),
            "busy": bool(self.active_chat),
            "port": self.port,
            "access": ui.get("access") or "local",
            "tools": self.store.tools(),
            "skills": self.store.skills(),
        }

    def resolve_model(self, name: str) -> str:
        name = str(name or "").strip()
        models = self.store.list_models()
        if not name:
            if self.loaded:
                return self.loaded
            last = str(self.store.ui().get("last_model") or "")
            if last:
                return last
            if len(models) == 1:
                return models[0]["label"]
            raise RuntimeError("no model is loaded")
        for item in models:
            if name in (item["label"], item["name"], item["file"]):
                return item["label"]
        raise FileNotFoundError(f"model is missing: {name}")

    def openai_model_record(self, item: dict) -> dict:
        context = item.get("context")
        config = self.store.model_home(item["label"]) / "config.json"
        try:
            created = int(config.stat().st_mtime)
        except OSError:
            created = 0
        loaded = item["label"] == self.loaded and not self.loading
        vision = bool(self.vision) if loaded else bool(item.get("vision"))
        cap = max_completion_tokens(context)
        return {
            "id": item["label"],
            "object": "model",
            "created": created,
            "owned_by": "strata",
            "name": item["name"],
            "context_length": context,
            "status": {"value": "loaded" if loaded else "unloaded"},
            "architecture": {
                "input_modalities": ["text", "image"] if vision else ["text"],
                "output_modalities": ["text"],
            },
            "supported_parameters": list(SUPPORTED_PARAMETERS),
            "top_provider": {
                "context_length": context,
                "max_completion_tokens": cap,
            },
        }

    def openai_models(self) -> dict:
        return {"object": "list", "data": [self.openai_model_record(item) for item in self.store.list_models()]}

    def openai_model(self, model_id: str) -> dict | None:
        wanted = str(model_id or "").strip()
        for item in self.store.list_models():
            if wanted in (item["label"], item["name"], item["file"]):
                return self.openai_model_record(item)
        return None

    def inference_banner(self) -> str:
        return "\n".join(
            [
                "Strata Portable local service.",
                "",
                "OpenAI-compatible API:     /inference/v1",
                "Anthropic-compatible API:  /inference/anthropic",
                "Available models:          /inference/v1/models",
                "llama.cpp-compatible props: /props  (also /inference/props)",
                "",
            ]
        )

    def host_health(self) -> dict:
        return {
            "status": "ok",
            "loaded": self.loaded,
            "loading": self.loading,
            "context": self.context,
        }

    def _serve_json(self, path: str, timeout: float = 1.5):
        port = self.serve_port
        if not port:
            return None
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (OSError, urllib.error.URLError, json.JSONDecodeError, TimeoutError, TypeError, ValueError):
            return None

    def _progress_timings(self, progress: dict | None) -> dict:
        if not isinstance(progress, dict):
            return {}
        cache = int(progress.get("cache") or 0)
        processed = int(progress.get("processed") or 0)
        total = int(progress.get("total") or 0)
        time_ms = float(progress.get("time_ms") or 0)
        fresh = max(0, processed - cache)
        speed = round(fresh / (time_ms / 1000.0), 1) if fresh and time_ms > 0 else None
        return {
            "cache_n": cache,
            "prompt_n": fresh,
            "prompt_ms": round(time_ms, 1) if time_ms else None,
            "prompt_per_second": speed,
            "predicted_n": 0,
            "prompt_total": total,
        }

    def _live_timings(self, live: dict, progress: dict | None) -> dict:
        state = str(live.get("state") or "")
        if state == "reading":
            timings = self._progress_timings(progress)
            if not timings.get("prompt_per_second") and live.get("prefill_tok_s_mean"):
                timings["prompt_per_second"] = live.get("prefill_tok_s_mean")
            return timings
        if state != "generating":
            return {}
        generated = int(live.get("generated") or 0)
        speed = live.get("tok_s_mean") or live.get("tok_s")
        elapsed = float(live.get("elapsed_s") or 0)
        predicted_ms = None
        if speed and generated:
            predicted_ms = round(generated / float(speed) * 1000.0, 1)
        elif elapsed:
            predicted_ms = round(elapsed * 1000.0, 1)
        reused = int(live.get("reused") or 0)
        prompt_tokens = int(live.get("prompt_tokens") or 0)
        return {
            "cache_n": reused,
            "prompt_n": max(0, prompt_tokens - reused),
            "prompt_per_second": live.get("prefill_tok_s_mean"),
            "predicted_n": generated,
            "predicted_ms": predicted_ms,
            "predicted_per_second": speed,
        }

    def context_stats(self, label: str = "") -> dict:
        total = self.context
        used = 0
        processing = bool(self.active_chat or self.loading)
        timings = {}
        live = {
            "state": "idle",
            "prompt_tokens": None,
            "prompt_read": None,
            "prompt_total": None,
            "generated": None,
            "max_tokens": None,
            "elapsed_s": None,
            "tok_s": None,
            "tok_s_mean": None,
            "prefill_tok_s_mean": None,
            "reused": None,
        }
        prompt_progress = self.live_progress if isinstance(self.live_progress, dict) else None
        slots = self._serve_json("/slots")
        if isinstance(slots, list) and slots:
            slot = slots[0] if isinstance(slots[0], dict) else {}
            total = slot.get("n_ctx") or total
            used = int(slot.get("n_prompt_tokens") or 0)
            processing = processing or bool(slot.get("is_processing"))
        status = self._serve_json("/v1/status")
        if isinstance(status, dict):
            last = status.get("last_timings") if isinstance(status.get("last_timings"), dict) else None
            if last:
                timings = last
            ctx = status.get("context") if isinstance(status.get("context"), dict) else {}
            total = total or ctx.get("max_positions") or status.get("cache_max_tokens")
        metrics = self._serve_json("/metrics")
        raw_live = metrics.get("live") if isinstance(metrics, dict) else None
        if isinstance(raw_live, dict):
            for key in live:
                if key in raw_live:
                    live[key] = raw_live.get(key)
            if live.get("state") in ("reading", "generating"):
                processing = True
                prompt_tokens = int(live.get("prompt_tokens") or used or 0)
                generated = int(live.get("generated") or 0)
                used = prompt_tokens + generated
                if live.get("state") == "reading":
                    read = live.get("prompt_read")
                    prompt_total = live.get("prompt_total")
                    if read is not None and prompt_total:
                        prompt_progress = {
                            "cache": int(live.get("reused") or 0),
                            "processed": int(read),
                            "total": int(prompt_total),
                            "time_ms": int(float(live.get("elapsed_s") or 0) * 1000),
                        }
                        if isinstance(self.live_progress, dict) and self.live_progress.get("time_ms"):
                            prompt_progress["time_ms"] = int(self.live_progress.get("time_ms") or 0)
                        used = max(used, int(read))
                live_timings = self._live_timings(live, prompt_progress)
                if live_timings:
                    timings = live_timings
                    self.live_timings = live_timings
        elif self.live_timings:
            timings = dict(self.live_timings)
            processing = True
        if not total:
            models = self.store.list_models()
            wanted = label or self.loaded or self.loading
            loaded = next((item for item in models if item["label"] == wanted), None)
            if loaded is None and len(models) == 1:
                loaded = models[0]
            total = (loaded or {}).get("context")
        percent = None
        if total:
            try:
                percent = round(100.0 * float(used) / float(total), 1)
            except (TypeError, ValueError, ZeroDivisionError):
                percent = None
        return {
            "loaded": self.loaded,
            "loading": self.loading,
            "total": total,
            "used": used,
            "available": (int(total) - used) if total else None,
            "percent": percent,
            "processing": processing,
            "timings": timings or {},
            "live": live,
            "prompt_progress": prompt_progress,
        }

    def host_props(self) -> dict:
        loaded = next((item for item in self.store.list_models() if item["label"] == self.loaded), None)
        context = self.context or (loaded or {}).get("context")
        model = self.loaded or ""
        props = {
            "n_ctx": context,
            "total_slots": 1,
            "model_path": (loaded or {}).get("file") or "",
            "default_generation_settings": {"n_ctx": context},
        }
        if model:
            props["model"] = model
            props["model_alias"] = model
        return props

    def public_props(self) -> dict:
        props = self._serve_json("/props", timeout=5) if self.serve_port else None
        if not isinstance(props, dict):
            props = self.host_props()
        model = self.loaded or str(props.get("model") or props.get("model_alias") or "")
        if model:
            props["model"] = model
            props.setdefault("model_alias", model)
        return props

    def load_model(self, label: str) -> None:
        label = str(label or "").strip()
        home = self.store.model_home(label)
        config = home / "config.json"
        if not config.is_file():
            raise FileNotFoundError(f"model is missing: {label}")
        with self.lock:
            if self.loading:
                raise RuntimeError("a model is already loading")
            if self.loaded == label and self.serve_proc and self.serve_proc.poll() is None:
                return
            self.loading = label
            self.load_error = ""
        say(f"loading {label}", "host")
        try:
            self.stop_serve(reason=f"switch to {label}")
            self._start_serve(label, config)
            self.store.save_ui({"last_model": label})
            with self.lock:
                self.loaded = label
                self.loading = ""
            say(f"{label} is ready", "host")
        except Exception as exc:  # noqa: BLE001
            with self.lock:
                self.loading = ""
                self.loaded = ""
                self.load_error = str(exc)
            say(f"load failed: {exc}", "host")
            raise

    def unload(self) -> None:
        self.stop_serve(reason="unload")
        with self.lock:
            self.loaded = ""
            self.context = None
            self.vision = False

    def refresh_backends(self) -> dict:
        self.backends = check_backends(self.root)
        return self.backends

    def model_form(self, core: str = "", model: str = "") -> dict:
        from catalog import engine, launch_of, start_choices, start_defaults
        from check import choose_start_core, detect_model_core, staged_start_cores

        cores = staged_start_cores(self.root)
        picked = choose_start_core(self.root, model, core)
        chosen = str(picked.get("core") or (cores[0] if cores else ""))
        if chosen and chosen not in cores:
            chosen = cores[0] if cores else ""
        form = start_defaults(chosen) if chosen else {}
        if model:
            form["model"] = model
        spec = engine(chosen) if chosen else {}
        fields = list(spec.get("start_fields") or ())
        if "cuda_arch" not in fields:
            fields = ["cuda_arch"] + fields
        return {
            "cores": [
                {
                    "core": name,
                    "title": launch_of(name)["title"],
                    "program": launch_of(name)["program"],
                    "fields": ["cuda_arch"] + [key for key in engine(name)["start_fields"] if key != "port"],
                    "choices": {key: list(values) for key, values in start_choices(name).items()},
                    "defaults": start_defaults(name),
                    "cuda_arch": str((picked.get("cuda_arch") if name == chosen else "") or ""),
                }
                for name in cores
            ],
            "core": chosen,
            "fields": fields,
            "defaults": form,
            "choices": {key: list(values) for key, values in start_choices(chosen).items()} if chosen else {},
            "detected": detect_model_core(model) if model else {"core": None, "architecture": "", "note": ""},
            "note": picked.get("note") or "",
            "cuda_arch": picked.get("cuda_arch") or "",
        }

    def add_model(self, raw: dict) -> dict:
        from catalog import engine, start_defaults
        from check import staged_start_cores
        from generate import slug, write_start_files

        if not isinstance(raw, dict):
            raise ValueError("model form is missing")
        core = str(raw.get("core") or "").strip()
        staged = staged_start_cores(self.root)
        if core not in staged:
            raise ValueError(f"{core or 'that core'} is not a staged model backend in this output folder")
        spec = engine(core)
        if not spec.get("start_fields"):
            raise ValueError(f"{core} is a support core, not a model engine")
        profile = start_defaults(core)
        for key in ("model", "label", "context", "kv", "effort", "mmproj", "chat_template", "vision", "mtp", "cuda_arch"):
            if key in raw and raw.get(key) is not None:
                profile[key] = raw.get(key)
        profile["core"] = core
        profile["port"] = str(self.port or profile.get("port") or "8080")
        model = str(profile.get("model") or "").strip()
        if not model:
            raise ValueError("model path is missing")
        if not Path(model).expanduser().exists():
            raise FileNotFoundError(f"model path not found: {model}")
        label = slug(str(profile.get("label") or Path(model).stem))
        home = self.store.model_home(label)
        if (home / "config.json").is_file():
            raise ValueError(f"{label} is already in this output folder")
        os.environ["STRATA_PORTABLE_ROOT"] = str(self.root)
        os.environ["STRATA_PORTABLE_DIST"] = str(self.root)
        written = write_start_files(self.root, profile)
        return {"label": written["label"], "home": str(written["home"])}

    def start_add_model(self, raw: dict) -> None:
        with self.lock:
            if self.adding:
                raise RuntimeError("a model is already being added")
            self.adding = True
            self.add_error = ""
        worker = threading.Thread(target=self._add_model_worker, args=(raw,), daemon=True)
        worker.start()

    def _add_model_worker(self, raw: dict) -> None:
        try:
            written = self.add_model(raw)
            say(f"added {written['label']}", "host")
            with self.lock:
                self.add_error = ""
        except Exception as exc:  # noqa: BLE001
            with self.lock:
                self.add_error = str(exc)
            say(f"add model failed: {exc}", "host")
        finally:
            with self.lock:
                self.adding = False

    def remove_model(self, label: str) -> None:
        home = self.store.model_home(label)
        if not home.is_dir() or not (home / "config.json").is_file():
            raise FileNotFoundError(f"model is missing: {label}")
        if self.loaded == label or self.loading == label:
            self.unload()
        shutil.rmtree(home)
        say(f"removed {label} from this output folder", "host")

    def pick_model_path(self) -> str:
        return self._pick_file("Choose a model file")

    def pick_mmproj_path(self) -> str:
        return self._pick_file("Choose an mmproj file")

    def _pick_file(self, title: str) -> str:
        try:
            import tkinter as tk
            from tkinter import filedialog
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError("this Python cannot open a file dialog") from exc
        root = tk.Tk()
        root.withdraw()
        try:
            root.attributes("-topmost", True)
        except tk.TclError:
            pass
        try:
            chosen = filedialog.askopenfilename(parent=root, title=title)
        finally:
            root.destroy()
        return str(Path(chosen).resolve()) if chosen else ""

    def _start_serve(self, label: str, config: Path) -> None:
        python = venv_python(self.root)
        server = inside(self.root, self.root / "serve" / "server.py")
        if not server.is_file():
            raise FileNotFoundError("serve/server.py is missing from the output directory")
        port = next_port(18080)
        ready = inside(self.root, self.root / "tmp" / f"serve-{label}.ready.json")
        if ready.is_file():
            ready.unlink()
        cmd = [
            str(python),
            str(server),
            "--engine",
            "strata",
            "--config",
            str(config),
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--offline",
            "--no-api-key",
            "--slot-save-path",
            str(inside(self.root, self.root / "slots")),
            "--ready-file",
            str(ready),
        ]
        (self.root / "slots").mkdir(parents=True, exist_ok=True)
        tools = self.store.tools()
        mcp_path = self.store.write_mcp_config(tools)
        if tools.get("mcp_enabled") and tools.get("mcp_servers"):
            cmd.extend(["--mcp-config", str(mcp_path)])
        env = os.environ.copy()
        env["STRATA_PORTABLE_ROOT"] = str(self.root)
        env["STRATA_HOME"] = str(self.root)
        env["PYTHONUTF8"] = "1"
        env["PYTHONUNBUFFERED"] = "1"
        kwargs = {
            "cwd": str(self.root),
            "env": env,
            "stdin": subprocess.DEVNULL,
        }
        say(" ".join(cmd), label)
        proc = subprocess.Popen(cmd, **kwargs)
        deadline = time.time() + 600
        while time.time() < deadline:
            if proc.poll() is not None:
                raise RuntimeError(f"{label} serve exited with {proc.returncode}")
            if ready.is_file() or self._health(port):
                break
            time.sleep(0.25)
        else:
            self._kill(proc)
            raise RuntimeError(f"{label} did not become ready")
        health = self._health_body(port) or {}
        with self.lock:
            self.serve_proc = proc
            self.serve_port = port
            self.context = health.get("max_context")
            self.vision = bool(health.get("images"))

    def _health(self, port: int) -> bool:
        return self._health_body(port) is not None

    def _health_body(self, port: int) -> dict | None:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1.5) as resp:
                if resp.status != 200:
                    return None
                return json.loads(resp.read().decode("utf-8"))
        except (OSError, urllib.error.URLError, json.JSONDecodeError, TimeoutError):
            return None

    def stop_serve(self, reason: str = "stop") -> None:
        proc = None
        with self.lock:
            proc = self.serve_proc
            self.serve_proc = None
            self.serve_port = None
        if proc is None:
            return
        say(reason, "host")
        self._kill(proc)

    def _kill(self, proc: subprocess.Popen) -> None:
        if proc.poll() is not None:
            return
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=CREATE_NO_WINDOW,
                check=False,
            )
        else:
            proc.terminate()
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()

    def ensure_loaded(self, label: str) -> None:
        if self.loaded == label and self.serve_proc and self.serve_proc.poll() is None:
            return
        self.load_model(label)

    def require_loaded(self, label: str = "") -> str:
        if not self.loaded or not self.serve_proc or self.serve_proc.poll() is not None:
            raise RuntimeError("Load a model first.")
        if label and label != self.loaded:
            raise RuntimeError("Chat uses the loaded model. Switch it on the Models page.")
        return self.loaded

    def resolve_attachments(self, attachments: list) -> list:
        found = []
        for item in attachments or []:
            if not isinstance(item, dict):
                continue
            file_id = str(item.get("id") or "")
            match = next(self.store.attach_dir.glob(f"{file_id}-*"), None) if file_id else None
            path = Path(item.get("path") or "")
            if match is not None:
                path = match
            try:
                path = inside(self.root, path)
            except ValueError:
                continue
            if not path.is_file():
                continue
            kind = str(item.get("kind") or "")
            if not kind:
                kind = "image" if path.suffix.lower() in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"} else "file"
            found.append(
                {
                    "id": file_id or path.name.split("-", 1)[0],
                    "name": str(item.get("name") or path.name),
                    "path": str(path),
                    "kind": kind,
                }
            )
        return found

    def apply_defaults(self, body: dict, label: str, stream: bool | None = True, chat: bool = True, chat_skills=None) -> dict:
        defaults = self.store.load_defaults(label)
        out = dict(body)
        if chat:
            messages = list(out.get("messages") or [])
            prompt = str(defaults.get("system_prompt") or "")
            skills = self.store.skills_prompt(chat_skills)
            writes = write_prompt(self.root, self.store.tools())
            extra = "\n\n".join(part for part in (skills, writes) if part)
            if extra:
                prompt = (prompt + "\n\n" + extra).strip() if prompt else extra
            if prompt:
                if messages and messages[0].get("role") == "system":
                    existing = str(messages[0].get("content") or "").strip()
                    if not existing:
                        messages[0] = {"role": "system", "content": prompt}
                    else:
                        addition = []
                        if skills and skills not in existing:
                            addition.append(skills)
                        if writes and writes not in existing:
                            addition.append(writes)
                        if addition:
                            messages[0] = {"role": "system", "content": existing + "\n\n" + "\n\n".join(addition)}
                else:
                    messages.insert(0, {"role": "system", "content": prompt})
            out["messages"] = messages
        sampling = defaults.get("sampling") or {}
        for key, value in sampling.items():
            if key == "stop":
                if "stop" not in out and value:
                    out["stop"] = value
                continue
            if key not in out and value is not None:
                out[key] = value
        if "reasoning_budget_tokens" not in out and defaults.get("reasoning_budget_tokens") is not None:
            out["reasoning_budget_tokens"] = defaults["reasoning_budget_tokens"]
        effort = str(defaults.get("reasoning_effort") or "").strip().lower()
        if "reasoning_effort" not in out and effort and effort != "default":
            out["reasoning_effort"] = defaults["reasoning_effort"]
        if "max_tokens" not in out and defaults.get("max_output_tokens"):
            out["max_tokens"] = defaults["max_output_tokens"]
        if sampling.get("repetition_penalty") is not None and "repeat_penalty" not in out:
            out["repeat_penalty"] = sampling["repetition_penalty"]
        if sampling.get("penalty_last_n") is not None and "repeat_last_n" not in out:
            out["repeat_last_n"] = sampling["penalty_last_n"]
        if stream is not None:
            out["stream"] = stream
        return out

    def messages_for(self, chat: dict) -> list[dict]:
        messages = []
        for node in self.store.path_nodes(chat):
            content = node.get("content") or ""
            attachments = node.get("attachments") or []
            if node.get("role") == "user" and attachments:
                parts = []
                for item in attachments:
                    path = Path(item.get("path") or "")
                    try:
                        inside(self.root, path)
                    except ValueError:
                        continue
                    if item.get("kind") == "image" and path.is_file():
                        import base64

                        raw = path.read_bytes()
                        mime = mime_for(path)
                        parts.append(
                            {
                                "type": "image_url",
                                "image_url": {"url": f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"},
                            }
                        )
                    elif path.is_file():
                        try:
                            text = path.read_text(encoding="utf-8")
                        except (OSError, UnicodeDecodeError):
                            text = f"[file {item.get('name')}]"
                        parts.append({"type": "text", "text": f"{item.get('name')}:\n{text}"})
                if content:
                    parts.append({"type": "text", "text": content})
                messages.append({"role": "user", "content": parts or content})
            else:
                messages.append({"role": node.get("role") or "user", "content": content})
        return messages

    def generate(self, chat_id: str, user_text: str, attachments: list, model: str, on_event=None, skills=None) -> dict:
        if not self.generation_lock.acquire(blocking=False):
            raise RuntimeError("a reply is already running")
        self.cancel.clear()
        chat = self.store.load_chat(chat_id)
        try:
            model = self.require_loaded(model)
            submitted = [str(item).strip() for item in (skills or []) if str(item).strip()]
            self.store.merge_chat_skills(chat, submitted)
            if not str(user_text or "").strip() and not attachments and submitted:
                names = self.store.skill_names(submitted)
                if names:
                    user_text = ", ".join(names)
            parent = chat.get("current")
            user = self.store.add_node(
                chat,
                role="user",
                content=user_text,
                parent=parent,
                model=model,
                extra={"attachments": self.resolve_attachments(attachments)},
            )
            if (chat.get("title") or "New chat") == "New chat" and user_text.strip():
                chat["title"] = user_text.strip().splitlines()[0][:60]
            elif (chat.get("title") or "New chat") == "New chat" and attachments:
                chat["title"] = str((attachments[0] or {}).get("name") or "Attachment")[:60]
            chat["model"] = model
            chat["running"] = True
            self.store.save_chat(chat)
            self.active_chat = chat_id
            assistant = self.store.add_node(chat, role="assistant", content="", parent=user["id"], model=model)
            self.store.save_chat(chat)
            if on_event:
                on_event("snapshot", self.store.public_chat(chat))
            body = self.apply_defaults(
                {"messages": self.messages_for(chat)[:-1]},
                model,
                chat_skills=chat.get("skills") or [],
            )
            text, thinking, timings = self._chat_reply_body(body, assistant, chat, on_event)
            assistant["content"] = text
            assistant["thinking"] = thinking
            if timings:
                assistant["timings"] = timings
            chat["running"] = False
            self.store.save_chat(chat)
            if timings:
                self.store.record_speed(model, timings)
            return self.store.public_chat(chat)
        except Exception:
            chat["running"] = False
            self.store.save_chat(chat)
            raise
        finally:
            self.active_chat = ""
            self.live_progress = None
            self.live_timings = None
            self.generation_lock.release()

    def retry(self, chat_id: str, node_id: str, model: str, on_event=None) -> dict:
        chat = self.store.load_chat(chat_id)
        node = (chat.get("nodes") or {}).get(node_id)
        if not node or node.get("role") != "assistant":
            raise ValueError("retry needs an assistant message")
        parent = node.get("parent")
        chat["current"] = parent
        self.store.save_chat(chat)
        user = (chat.get("nodes") or {}).get(parent) or {}
        return self._continue(
            chat_id,
            model or chat.get("model") or self.loaded,
            user.get("content") or "",
            user.get("attachments") or [],
            parent,
            on_event,
        )

    def edit(self, chat_id: str, node_id: str, text: str, model: str, on_event=None) -> dict:
        chat = self.store.load_chat(chat_id)
        node = (chat.get("nodes") or {}).get(node_id)
        if not node or node.get("role") != "user":
            raise ValueError("edit needs a user message")
        chat["current"] = node.get("parent")
        self.store.save_chat(chat)
        return self.generate(chat_id, text, node.get("attachments") or [], model or chat.get("model") or self.loaded, on_event)

    def _continue(self, chat_id: str, model: str, text: str, attachments: list, parent: str | None, on_event=None) -> dict:
        if not self.generation_lock.acquire(blocking=False):
            raise RuntimeError("a reply is already running")
        self.cancel.clear()
        chat = self.store.load_chat(chat_id)
        try:
            model = self.require_loaded(model)
            chat["current"] = parent
            chat["running"] = True
            assistant = self.store.add_node(chat, role="assistant", content="", parent=parent, model=model)
            self.store.save_chat(chat)
            self.active_chat = chat_id
            if on_event:
                on_event("snapshot", self.store.public_chat(chat))
            body = self.apply_defaults(
                {"messages": self.messages_for(chat)[:-1]},
                model,
                chat_skills=chat.get("skills") or [],
            )
            reply, thinking, timings = self._chat_reply_body(body, assistant, chat, on_event)
            assistant["content"] = reply
            assistant["thinking"] = thinking
            if timings:
                assistant["timings"] = timings
            chat["running"] = False
            self.store.save_chat(chat)
            if timings:
                self.store.record_speed(model, timings)
            return self.store.public_chat(chat)
        except Exception:
            chat["running"] = False
            self.store.save_chat(chat)
            raise
        finally:
            self.active_chat = ""
            self.live_progress = None
            self.live_timings = None
            self.generation_lock.release()

    def save_model_page(self, label: str, raw: dict) -> dict:
        chat = raw.get("chat") if isinstance(raw.get("chat"), dict) else None
        load = raw.get("load") if isinstance(raw.get("load"), dict) else None
        defaults = self.store.save_defaults(label, chat) if chat is not None else self.store.load_defaults(label)
        settings = self.store.load_model_settings(label)
        reload = False
        if load is not None:
            before = dict(settings)
            settings = self.store.save_model_settings(label, load)
            reload = any(
                before.get(key) != settings.get(key)
                for key in ("context", "kv", "prefill", "spec", "mtp", "mmproj", "load_mmproj", "vision", "chat_template")
            )
        if reload and self.loaded == label:
            self.unload()
            self.load_model(label)
        return {"label": label, "chat": defaults, "load": settings, "reloaded": reload}

    def mcp_status(self) -> dict:
        data = self._serve_json("/mcp")
        return data if isinstance(data, dict) else {"servers": [], "tools": 0}

    def serve_parent(self) -> Path:
        if (self.root / "serve" / "frontend.py").is_file():
            return self.root
        checkout = HERE.parent if HERE.name == "profile-configuration" else HERE.parent
        terminal = checkout / "terminal"
        if (terminal / "serve" / "frontend.py").is_file():
            return terminal
        raise FileNotFoundError("serve frontend is missing")

    def template_path(self, label: str) -> Path:
        fallback = self.serve_parent() / "serve" / "chat_template.jinja"
        found = self.store.template_file(label, fallback)
        if found is not None:
            return found
        raise FileNotFoundError(f"chat template is missing for {label}")

    def thinking_modes(self, label: str) -> dict:
        try:
            fallback = self.serve_parent() / "serve" / "chat_template.jinja"
        except FileNotFoundError:
            fallback = None
        return self.store.thinking_modes(label, fallback)

    def pick_skill_folder(self) -> str:
        try:
            import tkinter as tk
            from tkinter import filedialog
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError("this Python cannot open a folder dialog") from exc
        root = tk.Tk()
        root.withdraw()
        try:
            root.attributes("-topmost", True)
        except tk.TclError:
            pass
        try:
            chosen = filedialog.askdirectory(parent=root, title="Choose a skill folder with SKILL.md")
        finally:
            root.destroy()
        return str(Path(chosen).resolve()) if chosen else ""

    def pick_attachment_paths(self) -> list[str]:
        try:
            import tkinter as tk
            from tkinter import filedialog
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError("this Python cannot open a file dialog") from exc
        root = tk.Tk()
        root.withdraw()
        try:
            root.attributes("-topmost", True)
        except tk.TclError:
            pass
        try:
            chosen = filedialog.askopenfilenames(parent=root, title="Attach files")
        finally:
            root.destroy()
        return [str(Path(item).resolve()) for item in chosen or ()]

    def attach_picked_files(self, paths: list[str]) -> list[dict]:
        saved = []
        for raw in paths:
            path = Path(raw)
            if not path.is_file():
                continue
            item = self.store.save_attachment(path.name, path.read_bytes())
            self.store.remember_upload_path(path)
            saved.append(self.store.public_attachment(item))
        return saved

    def render_chat_template(self, label: str, messages: list, tools=None, add_generation_prompt: bool = True) -> str:
        parent = str(self.serve_parent())
        if parent not in sys.path:
            sys.path.insert(0, parent)
        from serve.frontend import ChatTemplate  # noqa: WPS433

        template = ChatTemplate(self.template_path(label))
        return template.render(messages, tools=tools, add_generation_prompt=add_generation_prompt)

    def serve_post_json(self, path: str, payload: dict, timeout: float = 60) -> dict:
        port = self.serve_port
        if not port:
            raise RuntimeError("no model is loaded")
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}{path}",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data if isinstance(data, dict) else {}

    def count_input_tokens(self, body: dict, dialect: str) -> dict:
        label = self.resolve_model(str(body.get("model") or ""))
        self.ensure_loaded(label)
        if dialect == "responses":
            raw = body.get("input")
            if isinstance(raw, str):
                messages = [{"role": "user", "content": raw}]
            elif isinstance(raw, list):
                messages = raw
            else:
                messages = list(body.get("messages") or [])
            if body.get("instructions"):
                messages = [{"role": "system", "content": str(body.get("instructions"))}] + list(messages)
            payload = {"messages": messages}
        else:
            payload = {"messages": list(body.get("messages") or [])}
        if body.get("tools"):
            payload["tools"] = body.get("tools")
        counted = self.serve_post_json("/v1/tokenize", payload)
        return {"object": "response.input_tokens", "input_tokens": int(counted.get("count") or 0)}

    def _chat_tools_body(self, body: dict) -> dict:
        settings = self.store.tools()
        out = dict(body)
        tools = openai_tools(settings)
        if tools:
            out["tools"] = tools
        if settings.get("enabled") and settings.get("mcp_enabled") and settings.get("mcp_servers"):
            out["strata_mcp"] = True
        return out

    def _run_chat_tool(self, call: dict) -> str:
        settings = self.store.tools()
        name = str(((call.get("function") or {}).get("name") or call.get("name") or ""))
        arguments = (call.get("function") or {}).get("arguments") if isinstance(call.get("function"), dict) else call.get("arguments")
        if name.startswith("mcp") or "__" in name:
            if settings.get("mcp_enabled"):
                return "error: MCP tools run in the model server"
            return "error: MCP is off"
        if not allowed_to_run(settings, name):
            return f"error: {name} needs Always allow in Settings → Tools"
        return run_tool(name, arguments, root=self.root, store=self.store, runtime=self, settings=settings)

    def _chat_reply_body(self, body: dict, assistant: dict | None, chat: dict | None, on_event=None) -> tuple[str, str, dict]:
        payload = self._chat_tools_body(body)
        extra = []
        thinking_parts = []
        timings = {}
        text = ""
        tool_log = []
        for _ in range(8):
            req = dict(payload)
            req["messages"] = list(payload.get("messages") or []) + extra
            text, thinking, timings, calls = self._stream_reply(req, assistant, chat, on_event)
            if thinking:
                thinking_parts.append(thinking)
            if not calls or self.cancel.is_set():
                break
            extra.append(
                {
                    "role": "assistant",
                    "content": text or "",
                    "tool_calls": [
                        {
                            "id": call.get("id") or f"call_{index}",
                            "type": "function",
                            "function": {"name": call.get("name") or "", "arguments": call.get("arguments") or "{}"},
                        }
                        for index, call in enumerate(calls)
                    ],
                }
            )
            notes = []
            for call in calls:
                result = self._run_chat_tool(call)
                extra.append({"role": "tool", "tool_call_id": call.get("id") or "", "content": result})
                notes.append(f"{call.get('name')}: {result[:400]}")
                tool_log.append({"name": call.get("name"), "result": result})
            if assistant is not None:
                assistant["tools"] = tool_log
            if on_event and assistant is not None:
                on_event("delta", {"id": assistant["id"], "content": text, "thinking": "\n".join(thinking_parts), "tools": tool_log})
            text = ""
        if assistant is not None and tool_log:
            assistant["tools"] = tool_log
        return text, "\n".join(thinking_parts), timings

    def _stream_reply(self, body: dict, assistant: dict | None = None, chat: dict | None = None, on_event=None) -> tuple[str, str, dict, list]:
        port = self.serve_port
        if not port:
            raise RuntimeError("no model is loaded")
        payload = dict(body)
        payload["stream"] = True
        payload["return_progress"] = True
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/v1/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        text = []
        thinking = []
        timings = {}
        tool_acc = {}
        self.live_progress = None
        self.live_timings = None

        def publish() -> None:
            if assistant is None or chat is None:
                return
            assistant["content"] = "".join(text)
            assistant["thinking"] = "".join(thinking)
            if timings:
                assistant["timings"] = timings
            self.store.save_chat(chat, flush=False)
            if on_event:
                on_event(
                    "delta",
                    {
                        "id": assistant["id"],
                        "content": assistant["content"],
                        "thinking": assistant["thinking"],
                        "timings": assistant.get("timings") or {},
                    },
                )

        with urllib.request.urlopen(req, timeout=600) as resp:
            buf = b""
            while True:
                if self.cancel.is_set():
                    break
                chunk = resp.read(256)
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    piece = line.decode("utf-8", "replace").strip()
                    if not piece.startswith("data:"):
                        continue
                    data = piece[5:].strip()
                    if data == "[DONE]":
                        publish()
                        self.live_progress = None
                        return "".join(text), "".join(thinking), timings, _tool_calls(tool_acc)
                    try:
                        event = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    changed = False
                    progress = event.get("prompt_progress")
                    if isinstance(progress, dict):
                        self.live_progress = progress
                        timings = self._progress_timings(progress)
                        self.live_timings = timings
                        changed = True
                    if isinstance(event.get("timings"), dict):
                        timings = event["timings"]
                        self.live_timings = timings
                        changed = True
                    delta = ((event.get("choices") or [{}])[0].get("delta") or {})
                    if delta.get("content"):
                        text.append(delta["content"])
                        changed = True
                    if delta.get("reasoning_content"):
                        thinking.append(delta["reasoning_content"])
                        changed = True
                    if delta.get("tool_calls"):
                        _merge_tool_deltas(tool_acc, delta.get("tool_calls"))
                    message = ((event.get("choices") or [{}])[0].get("message") or {})
                    if message.get("content") and not delta:
                        text.append(message["content"])
                        changed = True
                    if message.get("tool_calls"):
                        _merge_tool_deltas(tool_acc, message.get("tool_calls"), complete=True)
                    if changed:
                        publish()
        publish()
        self.live_progress = None
        return "".join(text), "".join(thinking), timings, _tool_calls(tool_acc)

    def stop_generation(self) -> None:
        self.cancel.set()
        port = self.serve_port
        if not port:
            return
        try:
            req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/cancel", method="POST", data=b"{}")
            urllib.request.urlopen(req, timeout=2).read()
        except (OSError, urllib.error.URLError):
            pass


RUNTIME: Runtime | None = None


def runtime() -> Runtime:
    if RUNTIME is None:
        raise RuntimeError("host is not started")
    return RUNTIME


class Handler(BaseHTTPRequestHandler):
    server_version = "StrataPortableChat/1"

    def log_message(self, format, *args):  # noqa: A003
        return

    def _json(self, code: int, payload) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _text(self, code: int, text: str) -> None:
        body = str(text).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _given_key(self) -> str:
        header = (self.headers.get("x-api-key") or "").strip()
        if header:
            return header
        auth = (self.headers.get("Authorization") or "").strip()
        if auth.lower().startswith("bearer "):
            return auth[7:].strip()
        return ""

    def _allow_api(self, path: str) -> bool:
        ui = runtime().store.ui()
        if not ui.get("api_key_on") or not api_needs_key(path):
            return True
        expected = str(ui.get("api_key") or "")
        given = self._given_key()
        if expected and given and len(given) == len(expected) and secrets.compare_digest(given, expected):
            return True
        self._json(401, {"error": {"message": "missing or wrong API key", "type": "authentication_error"}})
        return False

    def _sse_begin(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

    def _sse(self, event: str, payload) -> None:
        chunk = f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n".encode("utf-8")
        self.wfile.write(chunk)
        self.wfile.flush()

    def _chat_reply(self, stream: bool, run) -> None:
        if not stream:
            return self._json(200, run(None))
        self._sse_begin()
        try:
            chat = run(lambda event, payload: self._sse(event, payload))
            self._sse("done", chat)
        except Exception as exc:  # noqa: BLE001
            self._sse("error", {"error": str(exc)})

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        if not raw:
            return {}
        data = json.loads(raw.decode("utf-8"))
        return data if isinstance(data, dict) else {}

    def _read_bytes(self) -> bytes:
        length = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(length) if length > 0 else b""

    def do_GET(self) -> None:  # noqa: N802
        try:
            self._get()
        except Exception as exc:  # noqa: BLE001
            self._json(400, {"error": str(exc)})

    def do_POST(self) -> None:  # noqa: N802
        try:
            self._post()
        except Exception as exc:  # noqa: BLE001
            self._json(400, {"error": str(exc)})

    def do_PUT(self) -> None:  # noqa: N802
        try:
            self._put()
        except Exception as exc:  # noqa: BLE001
            self._json(400, {"error": str(exc)})

    def do_DELETE(self) -> None:  # noqa: N802
        try:
            self._delete()
        except Exception as exc:  # noqa: BLE001
            self._json(400, {"error": str(exc)})

    def _get(self) -> None:
        parsed = urlsplit(self.path)
        path = unquote(parsed.path)
        if not self._allow_api(path):
            return
        host = runtime()
        if path in ("/", "/index.html"):
            return self._file(host.web / "index.html")
        if path.startswith("/web/"):
            return self._file(host.web / path[len("/web/") :])
        if path == "/api/state":
            return self._json(200, host.state())
        if path == "/api/backends":
            return self._json(200, host.backends)
        if path == "/api/model-form":
            query = parse_qs(parsed.query)
            return self._json(
                200,
                host.model_form(query.get("core", [""])[0], query.get("model", [""])[0]),
            )
        if path == "/api/context":
            wanted = parse_qs(parsed.query).get("model", [""])[0]
            return self._json(200, host.context_stats(wanted))
        if path == "/api/chats":
            return self._json(200, {"chats": host.store.list_chats()})
        if path.startswith("/api/chats/"):
            chat_id = path.split("/")[3]
            return self._json(200, host.store.public_chat(host.store.load_chat(chat_id)))
        if path.startswith("/api/defaults/"):
            label = path.split("/")[3]
            return self._json(200, host.store.load_defaults(label))
        if path.startswith("/api/model-settings/"):
            label = path.split("/")[3]
            return self._json(
                200,
                {
                    "label": label,
                    "chat": host.store.load_defaults(label),
                    "load": host.store.load_model_settings(label),
                    "thinking": host.thinking_modes(label),
                },
            )
        if path.startswith("/api/thinking-modes/"):
            label = path.split("/")[3]
            return self._json(200, host.thinking_modes(label))
        if path == "/api/upload-history":
            return self._json(200, {"files": host.store.upload_history()})
        if path == "/api/ui":
            return self._json(200, host.store.ui())
        if path == "/api/tools":
            return self._json(200, public_tools(host.store.tools(), host.mcp_status()))
        if path == "/api/skills":
            return self._json(200, host.store.skills())
        if path == "/api/mcp":
            return self._json(200, host.mcp_status())
        if path.startswith("/api/attachments/"):
            attach_id = path.split("/")[-1]
            match = host.store.attachment_file(attach_id)
            if match is None:
                return self._json(404, {"error": "not found"})
            return self._file(match)
        if path == "/inference":
            return self._text(200, host.inference_banner())
        if path in ("/health", "/inference/health", "/v1/health"):
            if host.serve_port:
                return self._proxy("GET", "/health")
            return self._json(200, host.host_health())
        if path in ("/props", "/inference/props"):
            return self._json(200, host.public_props())
        if path in ("/v1", "/inference/v1", "/v1/models", "/inference/v1/models", "/models"):
            return self._json(200, host.openai_models())
        model_id = model_id_from_path(path)
        if model_id is not None:
            item = host.openai_model(model_id)
            if item is None:
                return self._json(
                    404,
                    {
                        "error": {
                            "message": f"The model '{model_id}' does not exist",
                            "type": "invalid_request_error",
                            "param": "model",
                            "code": "model_not_found",
                        }
                    },
                )
            return self._json(200, item)
        mapped = inference_target(path)
        if mapped.startswith("/v1/") or mapped in (
            "/health",
            "/props",
            "/slots",
            "/metrics",
            "/metrics/prometheus",
            "/status",
        ):
            return self._proxy("GET", mapped)
        self._json(404, {"error": "not found"})

    def _post(self) -> None:
        parsed = urlsplit(self.path)
        path = unquote(parsed.path)
        if not self._allow_api(path):
            return
        host = runtime()
        if path == "/api/load":
            body = self._read_json()
            label = str(body.get("label") or "")
            host.load_model(label)
            return self._json(200, host.state())
        if path == "/api/models":
            host.start_add_model(self._read_json())
            return self._json(202, host.state())
        if path == "/api/pick-model":
            return self._json(200, {"path": host.pick_model_path()})
        if path == "/api/pick-mmproj":
            return self._json(200, {"path": host.pick_mmproj_path()})
        if path == "/api/unload":
            host.unload()
            return self._json(200, host.state())
        if path == "/api/chats":
            body = self._read_json()
            chat = host.store.new_chat(str(body.get("model") or host.loaded or ""))
            host.store.save_ui({"last_chat": chat["id"]})
            return self._json(200, host.store.public_chat(chat))
        if path == "/api/attachments":
            name = unquote(self.headers.get("X-Filename") or "file")
            saved = host.store.save_attachment(name, self._read_bytes())
            return self._json(200, host.store.public_attachment(saved))
        if path == "/api/pick-attachments":
            paths = host.pick_attachment_paths()
            return self._json(200, {"files": host.attach_picked_files(paths)})
        if path == "/api/skills/import":
            folder = host.pick_skill_folder()
            if not folder:
                data = host.store.skills()
                data["cancelled"] = True
                return self._json(200, data)
            return self._json(200, host.store.import_skill_folder(folder))
        if path == "/api/attachments/from-path":
            body = self._read_json()
            try:
                saved = host.store.attach_from_history(str(body.get("path") or ""))
            except FileNotFoundError:
                return self._json(410, {"error": "file is no longer available"})
            return self._json(200, host.store.public_attachment(saved))
        parts = path.strip("/").split("/")
        if len(parts) >= 3 and parts[0] == "api" and parts[1] == "chats":
            chat_id = parts[2]
            action = parts[3] if len(parts) > 3 else ""
            body = self._read_json()
            want_stream = bool(body.get("stream")) or "text/event-stream" in (self.headers.get("Accept") or "")
            if action == "send":
                return self._chat_reply(
                    want_stream,
                    lambda on_event: host.generate(
                        chat_id,
                        str(body.get("text") or ""),
                        list(body.get("attachments") or []),
                        str(body.get("model") or host.loaded),
                        on_event,
                        list(body.get("skills") or []),
                    ),
                )
            if action == "stop":
                host.stop_generation()
                return self._json(200, {"ok": True})
            if action == "retry":
                return self._chat_reply(
                    want_stream,
                    lambda on_event: host.retry(chat_id, str(body.get("id") or ""), str(body.get("model") or host.loaded), on_event),
                )
            if action == "edit":
                return self._chat_reply(
                    want_stream,
                    lambda on_event: host.edit(
                        chat_id,
                        str(body.get("id") or ""),
                        str(body.get("text") or ""),
                        str(body.get("model") or host.loaded),
                        on_event,
                    ),
                )
            if action == "select":
                chat = host.store.load_chat(chat_id)
                node_id = str(body.get("id") or "")
                if node_id not in (chat.get("nodes") or {}):
                    raise ValueError("unknown branch")
                chat["current"] = _leaf(chat, node_id)
                host.store.save_chat(chat)
                return self._json(200, host.store.public_chat(chat))
            if action == "fork":
                return self._json(200, _fork(host, chat_id, str(body.get("id") or "")))
            if action == "rename":
                chat = host.store.rename_chat(chat_id, str(body.get("title") or ""))
                return self._json(200, host.store.public_chat(chat))
        mapped = inference_target(path)
        if mapped in ("/v1/chat/completions/input_tokens", "/v1/responses/input_tokens"):
            body = self._read_json()
            dialect = "responses" if mapped.endswith("/responses/input_tokens") else "chat"
            return self._json(200, host.count_input_tokens(body, dialect))
        if mapped == "/apply-template" or path == "/apply-template":
            body = self._read_json()
            messages = body.get("messages")
            if not isinstance(messages, list):
                raise ValueError("messages is required")
            label = host.resolve_model(str(body.get("model") or ""))
            host.ensure_loaded(label)
            prompt = host.render_chat_template(
                label,
                messages,
                tools=body.get("tools"),
                add_generation_prompt=bool(body.get("add_generation_prompt", True)),
            )
            return self._json(200, {"prompt": prompt})
        if (
            mapped.startswith("/v1/")
            or mapped.startswith("/slots/")
            or mapped in ("/v1/cancel", "/completion", "/tokenize", "/detokenize", "/apply-template")
        ):
            return self._proxy("POST", mapped)
        self._json(404, {"error": "not found"})

    def _put(self) -> None:
        path = unquote(urlsplit(self.path).path)
        host = runtime()
        if path.startswith("/api/defaults/"):
            label = path.split("/")[3]
            return self._json(200, host.store.save_defaults(label, self._read_json()))
        if path.startswith("/api/model-settings/"):
            label = path.split("/")[3]
            return self._json(200, host.save_model_page(label, self._read_json()))
        if path == "/api/ui":
            return self._json(200, host.store.save_ui(self._read_json()))
        if path == "/api/tools":
            saved = host.store.save_tools(self._read_json())
            return self._json(200, public_tools(saved, host.mcp_status()))
        if path == "/api/skills":
            return self._json(200, host.store.save_skills(self._read_json()))
        self._json(404, {"error": "not found"})

    def _delete(self) -> None:
        path = unquote(urlsplit(self.path).path)
        host = runtime()
        if path.startswith("/api/chats/"):
            host.store.remove_chat(path.split("/")[3])
            return self._json(200, {"ok": True})
        if path.startswith("/api/attachments/"):
            host.store.remove_attachment(path.split("/")[-1])
            return self._json(200, {"ok": True})
        if path.startswith("/api/models/"):
            host.remove_model(path.split("/")[3])
            return self._json(200, host.state())
        self._json(404, {"error": "not found"})

    def _load_bg(self, label: str) -> None:
        try:
            runtime().load_model(label)
        except Exception:
            pass

    def _file(self, path: Path) -> None:
        host = runtime()
        target = inside(host.root, path)
        allowed = (
            target == host.web
            or host.web in target.parents
            or host.store.attach_dir in target.parents
        )
        if not allowed or not target.is_file():
            self._json(404, {"error": "not found"})
            return
        data = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mime_for(target))
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _proxy(self, method: str, path: str) -> None:
        host = runtime()
        body = self._read_bytes() if method == "POST" else None
        load_paths = {
            "/v1/chat/completions",
            "/v1/completions",
            "/v1/messages",
            "/v1/responses",
            "/completion",
            "/tokenize",
            "/detokenize",
            "/v1/tokenize",
            "/v1/detokenize",
        }
        if method == "POST" and (path in load_paths or path.startswith("/slots/")):
            payload = None
            if body:
                try:
                    payload = json.loads(body.decode("utf-8"))
                except json.JSONDecodeError:
                    payload = None
            model_name = str((payload or {}).get("model") or "") if isinstance(payload, dict) else ""
            if path.startswith("/slots/") or model_name or not host.loaded:
                label = host.resolve_model(model_name)
                host.ensure_loaded(label)
            else:
                label = host.loaded
            if isinstance(payload, dict) and path in load_paths:
                body = json.dumps(api_request_body(payload, label)).encode("utf-8")
        port = host.serve_port
        if not port:
            return self._json(503, {"error": {"message": "no model is loaded"}})
        query = urlsplit(self.path).query
        url = f"http://127.0.0.1:{port}{path}"
        if query:
            url += "?" + query
        req = urllib.request.Request(url, data=body, method=method)
        if body is not None:
            req.add_header("Content-Type", self.headers.get("Content-Type") or "application/json")
        accept = self.headers.get("Accept")
        if accept:
            req.add_header("Accept", accept)
        try:
            resp = urllib.request.urlopen(req, timeout=600)
        except urllib.error.HTTPError as exc:
            data = exc.read()
            self.send_response(exc.code)
            self.send_header("Content-Type", exc.headers.get("Content-Type") or "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        try:
            self.send_response(resp.status)
            content_type = resp.headers.get("Content-Type") or "application/json"
            self.send_header("Content-Type", content_type)
            streaming = "text/event-stream" in content_type
            if not streaming:
                data = resp.read()
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            while True:
                chunk = resp.read(256)
                if not chunk:
                    break
                self.wfile.write(chunk)
                self.wfile.flush()
        finally:
            resp.close()


def _merge_tool_deltas(store: dict, items, complete: bool = False) -> None:
    if not isinstance(items, list):
        return
    for item in items:
        if not isinstance(item, dict):
            continue
        index = int(item.get("index") or 0)
        slot = store.setdefault(index, {"id": "", "name": "", "arguments": ""})
        if item.get("id"):
            slot["id"] = str(item["id"])
        fn = item.get("function") if isinstance(item.get("function"), dict) else {}
        if fn.get("name"):
            slot["name"] = str(fn["name"])
        if fn.get("arguments"):
            piece = str(fn["arguments"])
            slot["arguments"] = piece if complete else (slot["arguments"] + piece)


def _tool_calls(store: dict) -> list[dict]:
    calls = []
    for index in sorted(store):
        item = store[index]
        if item.get("name"):
            calls.append({"id": item.get("id") or f"call_{index}", "name": item["name"], "arguments": item.get("arguments") or "{}"})
    return calls


def _leaf(chat: dict, node_id: str) -> str:
    nodes = chat.get("nodes") or {}
    current = node_id
    changed = True
    while changed:
        changed = False
        children = [item for item in nodes.values() if item.get("parent") == current]
        if not children:
            break
        children.sort(key=lambda item: item.get("created") or 0)
        current = children[-1]["id"]
        changed = True
    return current


def _fork(host: Runtime, chat_id: str, node_id: str) -> dict:
    source = host.store.load_chat(chat_id)
    path = host.store.path_nodes(source)
    keep = []
    for node in path:
        keep.append(node)
        if node["id"] == node_id:
            break
    chat = host.store.new_chat(source.get("model") or "")
    chat["title"] = f"Fork of {source.get('title') or 'chat'}"
    parent = None
    for node in keep:
        copied = host.store.add_node(
            chat,
            role=node["role"],
            content=node.get("content") or "",
            parent=parent,
            model=node.get("model") or "",
            extra={"attachments": node.get("attachments") or [], "thinking": node.get("thinking") or ""},
        )
        parent = copied["id"]
    host.store.save_chat(chat)
    return host.store.public_chat(chat)


def main(argv: list[str] | None = None) -> int:
    global RUNTIME
    root = output_root()
    RUNTIME = Runtime(root)
    backends = RUNTIME.refresh_backends()
    print_backends(backends)
    ui = RUNTIME.store.ui()
    access = RUNTIME.store.ui().get("access") or "local"
    bind = "0.0.0.0" if access == "lan" else "127.0.0.1"
    port = next_port(int(ui.get("port") or 8080), bind)
    RUNTIME.port = port
    RUNTIME.store.save_ui({"port": port})
    httpd = ThreadingHTTPServer((bind, port), Handler)
    url = f"http://127.0.0.1:{port}/"
    say(f"Chat is at {url}", "host")
    say(f"API is at http://127.0.0.1:{port}/inference/v1", "host")
    if access == "lan":
        say("LAN access is on. Other PCs on this network can open the page and the API. Turn on the API key on the API page if clients should send one.", "host")
    print(f"Portable Chat: {url}", flush=True)
    if "--no-browser" not in (argv or sys.argv[1:]):
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        try:
            RUNTIME.store.flush_chats()
        finally:
            RUNTIME.stop_serve(reason="host exit")
            httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
