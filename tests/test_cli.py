from __future__ import annotations

import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest

from agentware import cli, paths
from agentware.store import connect, repo
from agentware.trace.writer import read_events


def _only_trace(traces_path: Path) -> list[dict[str, object]]:
    files = sorted(traces_path.glob("run-*.jsonl"))
    assert len(files) == 1, files
    return read_events(files[0])


def test_help_exits_zero() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "agentware", "--help"], capture_output=True, text=True
    )
    assert result.returncode == 0
    assert "run" in result.stdout and "status" in result.stdout


def test_dry_run_writes_trace_with_start_and_end(traces_path: Path) -> None:
    assert cli.main(["run", "--once", "--dry-run"]) == cli.EXIT_OK
    events = _only_trace(traces_path)
    names = [e["event"] for e in events]
    assert names[0] == "run_start" and names[-1] == "run_end"
    assert events[0]["dry_run"] is True
    assert events[-1]["status"] == "ok"
    assert len({e["run_id"] for e in events}) == 1


def test_run_is_recorded_and_shown_in_status(capsys: pytest.CaptureFixture[str]) -> None:
    cli.main(["run", "--once", "--dry-run"])
    with closing(connect()) as db:
        runs = repo.list_runs(db)
    assert len(runs) == 1 and runs[0].status.value == "ok"
    capsys.readouterr()
    assert cli.main(["status"]) == cli.EXIT_OK
    out = capsys.readouterr().out
    assert runs[0].id in out
    assert "Kill switch: off" in out


def test_stop_then_run_is_killed(traces_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["stop"]) == cli.EXIT_OK
    assert paths.stop_file().exists()
    assert cli.main(["run", "--once"]) == cli.EXIT_KILLED
    assert "stopped by kill switch" in capsys.readouterr().out
    events = _only_trace(traces_path)
    errors = [e for e in events if e["event"] == "error"]
    assert errors and errors[0]["error"] == "KillSwitchTriggered"
    assert events[-1]["event"] == "run_end" and events[-1]["status"] == "killed"


def test_status_shows_active_kill_switch(capsys: pytest.CaptureFixture[str]) -> None:
    cli.main(["stop"])
    capsys.readouterr()
    cli.main(["status"])
    assert "ACTIVE" in capsys.readouterr().out


def test_resume_clears_kill_switch() -> None:
    cli.main(["stop"])
    assert cli.main(["resume"]) == cli.EXIT_OK
    assert not paths.stop_file().exists()
    assert cli.main(["run", "--once", "--dry-run"]) == cli.EXIT_OK


def test_run_without_once_is_a_usage_error() -> None:
    assert cli.main(["run"]) == cli.EXIT_USAGE


def test_unreadable_settings_give_defaults_and_trace_warning(traces_path: Path) -> None:
    paths.settings_file().write_text("interval_min = [not toml", encoding="utf-8")
    assert cli.main(["run", "--once", "--dry-run"]) == cli.EXIT_OK
    warnings = [e for e in _only_trace(traces_path) if e["event"] == "warning"]
    assert warnings and "using defaults" in str(warnings[0]["message"])


def test_sources_only_run_collects_through_registry(
    monkeypatch: pytest.MonkeyPatch, traces_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from agentware.collectors.base import SourceConfig
    from tests.collectors.test_registry import FakeCollector

    monkeypatch.setattr(
        cli, "load_sources", lambda _f: [SourceConfig(id="fake:1", kind="fake", name="Fake")]
    )
    monkeypatch.setattr(cli, "default_collectors", lambda: {"fake": FakeCollector()})
    assert cli.main(["run", "--once", "--sources-only"]) == cli.EXIT_OK
    out = capsys.readouterr().out
    assert "fake:1" in out and "1 items from 1 sources" in out
    events = _only_trace(traces_path)
    assert events[-1]["counts"]["items"] == 1
    with closing(connect()) as db:
        assert repo.get_source_status(db, "fake:1") is not None


def test_unknown_source_id_fails_the_run(traces_path: Path) -> None:
    assert cli.main(["run", "--once", "--source", "does-not-exist"]) == cli.EXIT_ERROR
    errors = [e for e in _only_trace(traces_path) if e["event"] == "error"]
    assert "unknown source id" in str(errors[0]["message"])


def test_unwritable_traces_dir_falls_back(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    blocker = tmp_path / "not-a-dir"
    blocker.write_text("file in the way", encoding="utf-8")
    monkeypatch.setenv("AGENTWARE_TRACES_DIR", str(blocker / "traces"))
    assert cli.main(["run", "--once", "--dry-run"]) == cli.EXIT_OK
    assert list(paths.fallback_traces_dir().glob("run-*.jsonl"))


def test_locked_db_at_start_fails_cleanly(
    monkeypatch: pytest.MonkeyPatch, traces_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    import sqlite3

    def locked(*_a: object, **_k: object) -> None:
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(cli.repo, "start_run", locked)
    assert cli.main(["run", "--once", "--dry-run"]) == cli.EXIT_ERROR
    assert "failed; see the trace" in capsys.readouterr().err
    events = _only_trace(traces_path)
    errors = [e for e in events if e["event"] == "error"]
    assert errors and errors[0]["error"] == "OperationalError"
    assert events[-1]["event"] == "run_end" and events[-1]["status"] == "failed"


def test_backup_failure_keeps_the_run_ok(
    monkeypatch: pytest.MonkeyPatch, traces_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from agentware.collectors.base import SourceConfig
    from agentware.store import retention
    from tests.collectors.test_registry import FakeCollector

    def boom(*_a: object, **_k: object) -> Path:
        raise OSError("backup disk unplugged")

    monkeypatch.setattr(retention, "backup", boom)
    monkeypatch.setattr(
        cli, "load_sources", lambda _f: [SourceConfig(id="fake:1", kind="fake", name="Fake")]
    )
    monkeypatch.setattr(cli, "default_collectors", lambda: {"fake": FakeCollector()})
    assert cli.main(["run", "--once"]) == cli.EXIT_OK
    assert "finished: ok" in capsys.readouterr().out
    events = _only_trace(traces_path)
    errors = [e for e in events if e["event"] == "error"]
    assert len(errors) == 1 and errors[0]["job"] == "backup" and errors[0]["error"] == "OSError"
    assert events[-1]["status"] == "ok"
    with closing(connect()) as db:
        assert repo.get_setting(db, "backup_last_run") is None
        assert repo.list_runs(db, limit=1)[0].status.value == "ok"
