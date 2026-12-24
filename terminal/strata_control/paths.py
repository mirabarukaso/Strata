"""Per-user state locations, one rule for the terminal and the host.

POSIX keeps $XDG_STATE_HOME (default ~/.local/state) under ``strata/``. Windows has no such place: state goes to
``%LOCALAPPDATA%\\Strata``. The Node host (app/host/server/platform-paths.mjs) resolves the same folders.

When ``STRATA_PORTABLE_ROOT`` is set, Strata-owned state goes to ``<root>/state``. A dedicated ``STRATA_*``
variable still wins for its own path. When the portable root is unset, the defaults above stay as they are.
"""

from __future__ import annotations

import os
from pathlib import Path

PORTABLE_ROOT_ENV = "STRATA_PORTABLE_ROOT"


def portable_root(environ=None) -> Path | None:
    """The portable data root, or None when ``STRATA_PORTABLE_ROOT`` is unset or empty."""
    environ = os.environ if environ is None else environ
    raw = str(environ.get(PORTABLE_ROOT_ENV) or "").strip()
    if not raw:
        return None
    return Path(raw).expanduser()


def portable_path(*parts: str, environ=None) -> Path | None:
    """A path under the portable root, or None when the root is unset."""
    root = portable_root(environ)
    return None if root is None else root.joinpath(*parts)


def state_base(environ=None, *, windows: bool | None = None, home: Path | None = None) -> Path:
    """The folder that holds Strata's per-user state: runtime/, tuning/, time-skip/."""
    environ = os.environ if environ is None else environ
    portable = portable_path("state", environ=environ)
    if portable is not None:
        return portable
    windows = os.name == "nt" if windows is None else windows
    home = Path.home() if home is None else home
    if windows:
        local = environ.get("LOCALAPPDATA") or str(home / "AppData" / "Local")
        return Path(local) / "Strata"
    return Path(environ.get("XDG_STATE_HOME") or str(home / ".local" / "state")) / "strata"
