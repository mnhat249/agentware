from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from agentware.store import connect


class FakeKeyring:
    """In-memory stand-in for the Windows Credential Manager backend."""

    def __init__(self) -> None:
        self.store: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, name: str) -> str | None:
        return self.store.get((service, name))

    def set_password(self, service: str, name: str, value: str) -> None:
        self.store[(service, name)] = value

    def delete_password(self, service: str, name: str) -> None:
        if (service, name) not in self.store:
            from keyring.errors import PasswordDeleteError

            raise PasswordDeleteError("not found")
        del self.store[(service, name)]


@pytest.fixture(autouse=True)
def fake_keyring(monkeypatch: pytest.MonkeyPatch) -> FakeKeyring:
    """No test ever reads or writes the real Credential Manager."""
    from agentware import keys

    backend = FakeKeyring()
    monkeypatch.setattr(keys, "_backend", lambda: backend)
    monkeypatch.setattr(keys, "_keyring_warning", None)
    return backend


@pytest.fixture(autouse=True)
def isolated_home(
    fake_keyring: FakeKeyring, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Path:
    """Every test gets its own data dir and traces dir; nothing touches %LOCALAPPDATA%."""
    home = tmp_path / "home"
    monkeypatch.setenv("AGENTWARE_HOME", str(home))
    monkeypatch.setenv("AGENTWARE_TRACES_DIR", str(tmp_path / "traces"))
    # Never pick up real keys from the environment or a developer's .env file.
    from agentware import keys

    for name in keys.KEY_NAMES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(keys, "env_files", lambda: [])
    return home


@pytest.fixture
def traces_path(tmp_path: Path) -> Path:
    return tmp_path / "traces"


@pytest.fixture
def conn(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    db = connect(tmp_path / "test.db")
    try:
        yield db
    finally:
        db.close()


class FakeTrace:
    """Collects emitted events in memory."""

    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []

    def emit(self, step: str, event: str, **fields: Any) -> None:
        self.events.append({"step": step, "event": event, **fields})


@pytest.fixture
def fake_trace() -> FakeTrace:
    return FakeTrace()
