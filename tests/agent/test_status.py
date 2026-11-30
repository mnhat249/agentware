from __future__ import annotations

import json
import os
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

from agentware.agent import StatusSnapshot, status_file
from agentware.agent.status import REPLACE_RETRIES, StatusTrace, StatusWriter, read_status
from tests.conftest import FakeTrace

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)


def _writer(path: Path, **kwargs: object) -> StatusWriter:
    return StatusWriter(path, pid=42, clock=lambda: NOW, sleep=lambda _s: None, **kwargs)  # type: ignore[arg-type]


def test_update_writes_atomically_and_round_trips(tmp_path: Path) -> None:
    path = tmp_path / "sub" / "status.json"
    writer = _writer(path)
    assert writer.begin_run("r_1")
    snap = read_status(path)
    assert snap is not None
    assert (snap.pid, snap.run_id, snap.state, snap.step) == (42, "r_1", "running", "start")
    assert snap.updated_at == NOW
    assert not list(path.parent.glob("*.tmp"))


def test_end_run_sets_idle_and_keeps_next_run(tmp_path: Path) -> None:
    path = tmp_path / "status.json"
    writer = _writer(path)
    writer.begin_run("r_1")
    writer.update(next_run_at=NOW + timedelta(minutes=60), step="collect", source="hn")
    writer.end_run()
    snap = read_status(path)
    assert snap is not None and snap.state == "idle"
    assert snap.step is None and snap.source is None
    assert snap.next_run_at == NOW + timedelta(minutes=60)
    assert snap.run_id == "r_1"


def test_replace_fails_twice_then_succeeds(tmp_path: Path) -> None:
    path = tmp_path / "status.json"
    calls: list[int] = []

    def flaky(src: Path, dst: Path) -> None:
        calls.append(1)
        if len(calls) <= 2:
            raise PermissionError("file in use by watch")
        os.replace(src, dst)

    writer = _writer(path, replace=flaky)
    assert writer.update(step="collect") is True
    assert len(calls) == 3
    snap = read_status(path)
    assert snap is not None and snap.step == "collect"


def test_replace_always_fails_is_best_effort(tmp_path: Path) -> None:
    path = tmp_path / "status.json"
    calls: list[int] = []

    def locked(_src: Path, _dst: Path) -> None:
        calls.append(1)
        raise PermissionError("locked")

    writer = _writer(path, replace=locked)
    assert writer.update(step="collect") is False
    assert len(calls) == REPLACE_RETRIES + 1
    assert not path.exists() and not list(tmp_path.glob("*.tmp"))
    assert writer.snapshot.step == "collect"  # in-memory state still current


def test_stale_status_is_detected(tmp_path: Path) -> None:
    path = tmp_path / "status.json"
    _writer(path).begin_run("r_1")
    snap = read_status(path)
    assert snap is not None
    assert not snap.is_stale(NOW + timedelta(seconds=60))
    assert snap.is_stale(NOW + timedelta(seconds=121))
    idle = snap.model_copy(update={"state": "idle"})
    assert not idle.is_stale(NOW + timedelta(hours=5))


def test_read_status_missing_or_corrupt(tmp_path: Path) -> None:
    assert read_status(tmp_path / "nope.json") is None
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert read_status(bad) is None


def test_status_file_respects_home(isolated_home: Path) -> None:
    assert status_file() == isolated_home / "status.json"


def test_status_trace_forwards_and_mirrors(tmp_path: Path) -> None:
    inner = FakeTrace()
    writer = _writer(tmp_path / "status.json")
    writer.begin_run("r_1")
    trace = StatusTrace(inner, writer)

    trace.emit("collect", "tool_call", tool="http.get", source="hackernews", url="https://x")
    assert writer.snapshot.source == "hackernews" and writer.snapshot.step == "collect"
    trace.emit("collect", "decision", decision="source_ok", source="hackernews", items=7)
    trace.emit("collect", "decision", decision="source_ok", source="rss", items=3)
    assert writer.snapshot.items == 10
    trace.emit("summarize", "llm_call", model="m")
    trace.emit("summarize", "llm_call", model="m")
    assert writer.snapshot.llm_calls == 2
    trace.emit("digest", "error", error="OSError", message="disk full")
    assert writer.snapshot.last_error == "digest: OSError: disk full"
    assert len(inner.events) == 6  # every event reaches the real trace


def test_status_trace_redacts_secrets(tmp_path: Path) -> None:
    writer = _writer(tmp_path / "status.json")
    trace = StatusTrace(FakeTrace(), writer)
    trace.emit("collect", "error", error="HttpError", message="bad token ghp_" + "a" * 36)
    assert writer.snapshot.last_error is not None
    assert "ghp_" + "a" * 36 not in writer.snapshot.last_error
    assert "ghp_" + "a" * 36 not in (tmp_path / "status.json").read_text(encoding="utf-8")


def test_status_trace_never_breaks_the_trace(tmp_path: Path) -> None:
    class BrokenWriter(StatusWriter):
        def update(self, **_changes: object) -> bool:
            raise RuntimeError("status broken")

    inner = FakeTrace()
    trace = StatusTrace(inner, BrokenWriter(tmp_path / "s.json", pid=1, clock=lambda: NOW))
    trace.emit("collect", "tool_call", source="x")
    assert inner.events[0]["source"] == "x"


def test_snapshot_parses_written_json(tmp_path: Path) -> None:
    path = tmp_path / "status.json"
    _writer(path).update(usage={"gemini": 3}, last_error="x")
    snap = StatusSnapshot.model_validate_json(path.read_text(encoding="utf-8"))
    assert snap.usage == {"gemini": 3} and snap.last_error == "x"


def test_writer_seeds_scheduler_fields_from_file(tmp_path: Path) -> None:
    path = tmp_path / "status.json"
    later = NOW + timedelta(minutes=30)
    _writer(path).update(state="paused", next_run_at=later)

    writer = _writer(path)  # a new writer (e.g. a separate run) keeps them
    assert writer.snapshot.state == "paused" and writer.snapshot.next_run_at == later
    writer.begin_run("r_2")
    mid = read_status(path)
    assert mid is not None and mid.state == "running"
    writer.end_run()
    snap = read_status(path)
    assert snap is not None and snap.state == "paused" and snap.next_run_at == later


def test_killed_wins_over_paused(tmp_path: Path) -> None:
    path = tmp_path / "status.json"
    _writer(path).update(state="paused")
    writer = _writer(path)
    writer.begin_run("r_1")
    writer.end_run("killed")
    snap = read_status(path)
    assert snap is not None and snap.state == "killed"


def test_begin_run_picks_up_next_run_written_by_another_writer(tmp_path: Path) -> None:
    path = tmp_path / "status.json"
    runner_writer = _writer(path)
    later = NOW + timedelta(minutes=5)
    _writer(path).update(next_run_at=later)  # e.g. the scheduler
    runner_writer.begin_run("r_1")
    runner_writer.end_run()
    snap = read_status(path)
    assert snap is not None and snap.next_run_at == later


def test_two_writers_in_threads_never_collide(tmp_path: Path) -> None:
    path = tmp_path / "status.json"
    writers = [StatusWriter(path, pid=1), StatusWriter(path, pid=2)]
    errors: list[BaseException] = []
    results: list[bool] = []

    def hammer(writer: StatusWriter) -> None:
        try:
            for i in range(50):
                results.append(writer.update(items=i))
        except BaseException as exc:  # pragma: no cover - the assertion reports it
            errors.append(exc)

    threads = [threading.Thread(target=hammer, args=(w,)) for w in writers]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert errors == []
    assert all(results) and len(results) == 100
    json.loads(path.read_text(encoding="utf-8"))
    assert read_status(path) is not None
    assert not list(tmp_path.glob("*.tmp"))


def test_tool_call_writes_are_throttled(tmp_path: Path) -> None:
    path = tmp_path / "status.json"
    writes: list[int] = []

    def counting(src: Path, dst: Path) -> None:
        writes.append(1)
        os.replace(src, dst)

    writer = _writer(path, replace=counting)
    clock = [100.0]
    trace = StatusTrace(FakeTrace(), writer, monotonic=lambda: clock[0])
    trace.emit("collect", "tool_call", source="a")
    trace.emit("collect", "tool_call", source="b")
    clock[0] += 0.5
    trace.emit("collect", "tool_call", source="c")
    assert len(writes) == 1
    assert writer.snapshot.source == "c"  # kept in memory
    first = read_status(path)
    assert first is not None and first.source == "a"
    clock[0] += 0.6
    trace.emit("collect", "tool_call", source="d")
    second = read_status(path)
    assert len(writes) == 2 and second is not None and second.source == "d"
    trace.emit("collect", "error", error="E")  # errors are never throttled
    assert len(writes) == 3
