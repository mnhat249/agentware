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


def test_run_without_once_starts_serve(capsys: pytest.CaptureFixture[str]) -> None:
    cli.main(["stop"])  # kill switch on: the scheduler ticks but never runs
    assert cli.main(["run", "--tick-s", "0.01", "--max-ticks", "2"]) == cli.EXIT_OK
    out = capsys.readouterr().out
    assert "Agentware is running" in out and "Kill switch is active" in out
    with closing(connect()) as db:
        assert repo.list_runs(db) == []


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


def test_finish_run_failure_keeps_killed_status(
    monkeypatch: pytest.MonkeyPatch, traces_path: Path
) -> None:
    import sqlite3

    def locked(*_a: object, **_k: object) -> None:
        raise sqlite3.OperationalError("database is locked")

    assert cli.main(["stop"]) == cli.EXIT_OK
    monkeypatch.setattr(cli.repo, "finish_run", locked)
    assert cli.main(["run", "--once", "--dry-run"]) == cli.EXIT_KILLED
    events = _only_trace(traces_path)
    assert events[-1]["event"] == "run_end" and events[-1]["status"] == "killed"
    assert any(e.get("error") == "OperationalError" for e in events)


def test_printing_never_crashes_on_a_cp1252_console(
    monkeypatch: pytest.MonkeyPatch, traces_path: Path
) -> None:
    import io
    import sys
    from datetime import UTC, datetime

    from agentware.models import Story, StoryLabel
    from agentware.pipeline import PipelineResult
    from agentware.pipeline.rank import Ranked

    raw = io.BytesIO()
    console = io.TextIOWrapper(raw, encoding="cp1252", errors="strict")
    monkeypatch.setattr(sys, "stdout", console)
    # The CLI entry point makes the stream safe; the dry run itself prints fine.
    assert cli.main(["run", "--once", "--dry-run"]) == cli.EXIT_OK
    assert console.encoding == "cp1252"

    title = "New model → 中文 😀 release"
    now = datetime(2026, 11, 30, 12, tzinfo=UTC)
    with closing(connect()) as db:
        sid = repo.create_story(
            db, Story(title=title, first_seen_at=now, last_seen_at=now, label=StoryLabel.HOT)
        )
        result = PipelineResult(processed=1, created=[sid])
        result.ranked = [Ranked(sid, 0.5, 0.5, 1.0, 1, 1.0, StoryLabel.HOT)]
        cli._print_pipeline(db, result)  # must not raise UnicodeEncodeError
    console.flush()
    out = raw.getvalue().decode("cp1252")
    assert "processed 1 -> dropped 0" in out
    assert "[HOT] New model ? ?? ? release" in out


def test_embed_download_command(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from agentware.pipeline import embed

    calls: list[bool] = []

    def fake_download() -> Path:
        calls.append(True)
        return tmp_path / "models"

    monkeypatch.setattr(embed, "download_model", fake_download)
    assert cli.main(["embed", "--download"]) == cli.EXIT_OK
    assert calls and f"saved in {tmp_path / 'models'}" in capsys.readouterr().out

    assert cli.main(["embed"]) == cli.EXIT_OK  # no flag: only says where and how
    assert "agentware embed --download" in capsys.readouterr().out


def test_embed_download_errors_are_clear(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from agentware.pipeline import embed

    def not_installed() -> Path:
        raise ImportError("No module named 'fastembed'")

    def offline() -> Path:
        raise ConnectionError("no network")

    monkeypatch.setattr(embed, "download_model", not_installed)
    assert cli.main(["embed", "--download"]) == cli.EXIT_ERROR
    assert ".[embed]" in capsys.readouterr().err
    monkeypatch.setattr(embed, "download_model", offline)
    assert cli.main(["embed", "--download"]) == cli.EXIT_ERROR
    assert "model download failed: ConnectionError: no network" in capsys.readouterr().err


def test_summary_printing_is_cp1252_safe(monkeypatch: pytest.MonkeyPatch) -> None:
    import io
    import sys
    from collections import Counter

    from agentware.summarize import SummaryResult

    raw = io.BytesIO()
    console = io.TextIOWrapper(raw, encoding="cp1252", errors="strict")
    monkeypatch.setattr(sys, "stdout", console)
    cli._safe_console()
    result = SummaryResult(
        done=[1],
        pending={2: "quota → tomorrow", 3: "quota → tomorrow"},
        new_terms=["中文 term"],
        text_sources=Counter({"keenable": 1}),
        notes=["Gemini 😀 busy"],
    )
    cli._print_summary(result, "usage: gemini 1/250")  # must not raise UnicodeEncodeError
    console.flush()
    out = raw.getvalue().decode("cp1252")
    assert "summaries: 1 done, 2 pending (2x quota ? tomorrow), 0 failed | not AI: 0" in out
    assert "article text: keenable 1" in out and "usage: gemini 1/250" in out
