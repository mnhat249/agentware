from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from agentware.store import connect


@pytest.fixture(autouse=True)
def isolated_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Every test gets its own data dir and traces dir; nothing touches %LOCALAPPDATA%."""
    home = tmp_path / "home"
    monkeypatch.setenv("AGENTWARE_HOME", str(home))
    monkeypatch.setenv("AGENTWARE_TRACES_DIR", str(tmp_path / "traces"))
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
