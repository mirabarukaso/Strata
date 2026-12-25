"""Session log for the portable CONFIG window. Each call overwrites the previous file."""

from __future__ import annotations

import sys
import threading
import traceback
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOG_PATH = HERE / "config.log"
_LOCK = threading.Lock()
_STARTED = False


def log_path() -> Path:
    return LOG_PATH


def begin_log(reason: str = "CONFIG window") -> Path:
    """Start a new log. The previous config.log is replaced."""
    global _STARTED
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    text = (
        f"{stamp} {reason}\n"
        f"python: {sys.executable}\n"
        f"version: {sys.version.split()[0]}\n"
    )
    with _LOCK:
        LOG_PATH.write_text(text, encoding="utf-8")
        _STARTED = True
    _install_hooks()
    return LOG_PATH


def log(message: str) -> None:
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"{stamp} {message.rstrip()}\n"
    with _LOCK:
        if not _STARTED and not LOG_PATH.is_file():
            LOG_PATH.write_text("", encoding="utf-8")
        with LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write(line)


def log_exception(prefix: str, exc: BaseException) -> None:
    log(f"{prefix}: {exc}")
    log(traceback.format_exc())


def _install_hooks() -> None:
    def handle(exc_type, exc, tb) -> None:
        log("uncaught exception")
        log("".join(traceback.format_exception(exc_type, exc, tb)))
        sys.__excepthook__(exc_type, exc, tb)

    def thread_handle(args) -> None:
        log(f"uncaught thread exception in {args.thread.name if args.thread else 'thread'}")
        log("".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback)))

    sys.excepthook = handle
    threading.excepthook = thread_handle
