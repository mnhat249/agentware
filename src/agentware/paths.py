"""Where Agentware keeps its data.

* Data dir: ``%LOCALAPPDATA%\\Agentware`` (override with ``AGENTWARE_HOME``; falls back to
  ``~/.agentware`` when ``%LOCALAPPDATA%`` is missing).
* Traces: ``<repo>/traces`` when run from a source checkout, otherwise ``<data dir>/traces``
  (override with ``AGENTWARE_TRACES_DIR``).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "Agentware"


def repo_root() -> Path | None:
    """The source checkout this package runs from, or None when installed or frozen."""
    if getattr(sys, "frozen", False):
        return None
    candidate = Path(__file__).resolve().parents[2]
    if (candidate / "pyproject.toml").is_file() and (candidate / "src" / "agentware").is_dir():
        return candidate
    return None


def data_dir() -> Path:
    override = os.environ.get("AGENTWARE_HOME", "").strip()
    if override:
        base = Path(override)
    else:
        local = os.environ.get("LOCALAPPDATA", "").strip()
        base = Path(local) / APP_NAME if local else Path.home() / ".agentware"
    base.mkdir(parents=True, exist_ok=True)
    return base


def traces_dir() -> Path:
    override = os.environ.get("AGENTWARE_TRACES_DIR", "").strip()
    if override:
        return Path(override)
    root = repo_root()
    if root is not None:
        return root / "traces"
    return data_dir() / "traces"


def fallback_traces_dir() -> Path:
    """Used when the main traces dir is not writable."""
    return data_dir() / "traces"


def db_path() -> Path:
    return data_dir() / "agentware.db"


def stop_file() -> Path:
    return data_dir() / "STOP"


def settings_file() -> Path:
    return data_dir() / "settings.toml"


def backups_dir() -> Path:
    return data_dir() / "backups"


def user_feeds_file() -> Path:
    """Optional ``[[custom_rss]]`` feeds the user adds."""
    return data_dir() / "feeds.toml"
