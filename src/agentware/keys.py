"""API keys for the app, without ever logging them.

Lookup order: environment variable → Windows Credential Manager (``keyring``, service
``Agentware``, user name = the variable name) → ``.env`` in the repo checkout → ``.env`` in
the data dir. Values are never written to traces, logs, the database or exception messages.
A broken keyring never raises on read: the key just counts as "not in the keyring".
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any, Literal

from agentware import paths

SERVICE = "Agentware"
MAX_KEY_LENGTH = 1_200
KeySource = Literal["environment", "Credential Manager", ".env"]

KEY_NAMES = ("GEMINI_API_KEY", "GROQ_API_KEY", "KEENABLE_API_KEY", "GITHUB_TOKEN", "HF_TOKEN")


class KeyStoreUnavailable(Exception):
    """The keyring cannot store or delete a key (no backend, locked, access denied)."""


_keyring_warning: str | None = None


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


def _backend() -> Any:
    """The keyring backend: Windows Credential Manager on Windows, else the default one."""
    import keyring

    if sys.platform == "win32":
        from keyring.backends.Windows import WinVaultKeyring

        return WinVaultKeyring()  # type: ignore[no-untyped-call]
    return keyring.get_keyring()


def reset_keyring_warning() -> None:
    """Forget an earlier keyring failure (``keys status`` calls this once, then reads)."""
    global _keyring_warning
    _keyring_warning = None


def keyring_warning() -> str | None:
    """One line about the last failed keyring read, or None (for ``keys status``)."""
    return _keyring_warning


def _keyring_get(name: str) -> str | None:
    global _keyring_warning
    try:
        value = _backend().get_password(SERVICE, name)
    except Exception as exc:  # any backend failure just means "not in the keyring"
        _keyring_warning = f"Credential Manager unavailable ({type(exc).__name__})"
        return None
    text = str(value).strip() if value is not None else ""
    return text or None


def _file_get(name: str) -> str | None:
    for path in env_files():
        if path.is_file():
            found = _parse_env_file(path).get(name, "").strip()
            if found:
                return found
    return None


def set_key(name: str, value: str) -> None:
    """Store a key in the keyring. Error messages never include the value."""
    text = value.strip()
    if not text:
        raise ValueError("key is empty")
    if len(text) > MAX_KEY_LENGTH:
        raise ValueError(f"key is longer than {MAX_KEY_LENGTH} characters")
    if not (text.isascii() and text.isprintable()) or any(c.isspace() for c in text):
        raise ValueError("key must be printable ASCII with no spaces")
    try:
        _backend().set_password(SERVICE, name, text)
    except Exception as exc:
        raise KeyStoreUnavailable(f"keyring cannot store {name} ({type(exc).__name__})") from None


def delete_key(name: str) -> bool:
    """Remove a key from the keyring. False when nothing was stored."""
    try:
        backend = _backend()
        if backend.get_password(SERVICE, name) is None:
            return False
        backend.delete_password(SERVICE, name)
    except Exception as exc:
        raise KeyStoreUnavailable(f"keyring cannot delete {name} ({type(exc).__name__})") from None
    return True


def key_source(name: str) -> KeySource | None:
    """Where :func:`get_key` finds ``name``, never the value itself."""
    if os.environ.get(name, "").strip():
        return "environment"
    if _keyring_get(name):
        return "Credential Manager"
    if _file_get(name):
        return ".env"
    return None


def get_key(name: str) -> str | None:
    value = os.environ.get(name, "").strip()
    if value:
        return value
    return _keyring_get(name) or _file_get(name)


def load_keys(names: tuple[str, ...] = KEY_NAMES) -> dict[str, str]:
    """Every configured key, by name. Missing ones are simply absent."""
    return {name: value for name in names if (value := get_key(name))}


def key_status(names: tuple[str, ...] = KEY_NAMES) -> dict[str, bool]:
    """For status screens: which keys are set (never their values)."""
    keys = load_keys(names)
    return {name: name in keys for name in names}
