"""paths.py behaviour inside a PyInstaller-frozen exe (simulated via sys.frozen)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from agentware import paths


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("AGENTWARE_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("AGENTWARE_TRACES_DIR", raising=False)
    return tmp_path / "home"


def test_frozen_repo_root_is_none(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert paths.repo_root() is None


def test_frozen_traces_default_to_data_dir(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert paths.traces_dir() == home / "traces"


def test_frozen_env_override_wins(
    home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    custom = tmp_path / "my traces"
    monkeypatch.setenv("AGENTWARE_TRACES_DIR", str(custom))
    assert paths.traces_dir() == custom


def test_not_frozen_unchanged(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delattr(sys, "frozen", raising=False)
    root = paths.repo_root()
    assert root is not None
    assert paths.traces_dir() == root / "traces"
