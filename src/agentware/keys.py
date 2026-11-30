"""API keys for the app, without ever logging them.

Lookup order: environment variable → ``.env`` in the repo checkout → ``.env`` in the data
dir. S08 puts Windows Credential Manager (keyring) in front of this. Values are never
written to traces, logs or the database.
"""

from __future__ import annotations

import os
from pathlib import Path

from agentware import paths

KEY_NAMES = ("GEMINI_API_KEY", "GROQ_API_KEY", "KEENABLE_API_KEY", "GITHUB_TOKEN", "HF_TOKEN")


def _parse_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return values
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export ") :]
        name, _, value = line.partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        elif " #" in value:
            value = value.split(" #", 1)[0].rstrip()
        values[name.strip()] = value
    return values


def env_files() -> list[Path]:
    files: list[Path] = []
    root = paths.repo_root()
    if root is not None:
        files.append(root / ".env")
    files.append(paths.data_dir() / ".env")
    return files


def get_key(name: str) -> str | None:
    value = os.environ.get(name, "").strip()
    if value:
        return value
    for path in env_files():
        if path.is_file():
            found = _parse_env_file(path).get(name, "").strip()
            if found:
                return found
    return None


def load_keys(names: tuple[str, ...] = KEY_NAMES) -> dict[str, str]:
    """Every configured key, by name. Missing ones are simply absent."""
    return {name: value for name in names if (value := get_key(name))}


def key_status(names: tuple[str, ...] = KEY_NAMES) -> dict[str, bool]:
    """For status screens: which keys are set (never their values)."""
    keys = load_keys(names)
    return {name: name in keys for name in names}
