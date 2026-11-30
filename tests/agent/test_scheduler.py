from __future__ import annotations

import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from agentware.agent import KEY_NEXT_RUN_AT, KEY_PAUSED, KEY_RUN_NOW, StatusSnapshot
from agentware.agent.scheduler import (
    SKIPPED,
    Scheduler,
    TickResult,
    read_status,
    write_status_atomic,
)
from agentware.config import Settings, save_settings
from agentware.models import TraceEventType
from agentware.safety.killswitch import KillSwitch
from agentware.store import connect, repo
from agentware.timeutil import from_iso, to_iso
from tests.conftest import FakeTrace

T0 = datetime(2026, 11, 30, 9, 0, tzinfo=UTC)


class FakeClock:
    def __init__(self, start: datetime = T0) -> None:
        self.now = start
        self.sleeps: list[float] = []

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.advance(seconds)


class Harness:
    def __init__(self, tmp_path: Path, *, run_s: float = 5.0) -> None:
        self.db_path = tmp_path / "sched.db"
        self.clock = FakeClock()
        self.trace = FakeTrace()
        self.ks = KillSwitch(stop_file=tmp_path / "STOP")
        self.runs: list[tuple[str, datetime]] = []
        self.run_s = run_s
        self.during_run: Callable[[], None] | None = None
        self.raise_in_run: BaseException | None = None
        self.sched = Scheduler(
            self.run,
            self.conn_factory,
            self.ks,
            clock=self.clock,
            sleep=self.clock.sleep,
            tick_s=30,
            wake_grace_s=60,
            trace=self.trace,
        )

    def conn_factory(self) -> sqlite3.Connection:
        return connect(self.db_path)

    def run(self, trigger: str) -> object:
        self.runs.append((trigger, self.clock.now))
        if self.during_run is not None:
            self.during_run()
        self.clock.advance(self.run_s)
        if self.raise_in_run is not None:
            raise self.raise_in_run
        return None

    def get(self, key: str) -> str | None:
        conn = self.conn_factory()
        try:
            return repo.get_setting(conn, key)
        finally:
            conn.close()

    def set(self, key: str, value: str) -> None:
        conn = self.conn_factory()
        try:
            repo.set_setting(conn, key, value)
        finally:
            conn.close()

    def next_run_at(self) -> datetime:
        raw = self.get(KEY_NEXT_RUN_AT)
        assert raw is not None
        return from_iso(raw)

    def skipped(self) -> list[dict[str, object]]:
        return [
            e
            for e in self.trace.events
            if e["event"] == TraceEventType.DECISION and e.get("decision") == SKIPPED
        ]


@pytest.fixture
def h(tmp_path: Path) -> Harness:
    return Harness(tmp_path)


def test_missing_next_run_at_runs_now_and_schedules_next(h: Harness) -> None:
    assert h.sched.tick() is TickResult.RAN
    assert h.runs == [("scheduled", T0)]
    finish = T0 + timedelta(seconds=5)
    assert h.next_run_at() == finish + timedelta(minutes=Settings().interval_min)
    status = read_status()
    assert status is not None
    assert status.state == "idle"
    assert status.next_run_at == h.next_run_at()


def test_not_due_does_not_run(h: Harness) -> None:
    h.set(KEY_NEXT_RUN_AT, to_iso(T0 + timedelta(minutes=10)))
    assert h.sched.tick() is TickResult.NOT_DUE
    assert h.runs == []
    status = read_status()
    assert status is not None and status.next_run_at == T0 + timedelta(minutes=10)


def test_long_run_waits_interval_after_finish_without_overlap(tmp_path: Path) -> None:
    h = Harness(tmp_path, run_s=2 * 3600)  # 2 h run, 60 min interval
    nested: list[TickResult] = []
    h.during_run = lambda: nested.append(h.sched.tick())
    assert h.sched.tick() is TickResult.RAN
    assert nested == [TickResult.BUSY]  # a tick during a run never starts a second run
    assert len(h.runs) == 1
    finish = T0 + timedelta(hours=2)
    assert h.next_run_at() == finish + timedelta(minutes=60)

    h.during_run = None
    h.clock.advance(30)
    assert h.sched.tick() is TickResult.NOT_DUE
    h.clock.now = finish + timedelta(minutes=60)
    assert h.sched.tick() is TickResult.RAN
    assert len(h.runs) == 2


def test_wake_after_8h_sleep_runs_exactly_once_after_grace(h: Harness) -> None:
    assert h.sched.tick() is TickResult.RAN
    h.clock.advance(30)
    assert h.sched.tick() is TickResult.NOT_DUE
    h.clock.advance(8 * 3600)  # laptop slept; many intervals were missed
    wake_at = h.clock.now
    h.clock.sleeps.clear()
    assert h.sched.tick() is TickResult.RAN
    assert len(h.runs) == 2
    trigger, started = h.runs[1]
    assert trigger == "wake"
    assert started == wake_at + timedelta(seconds=60)
    assert sum(h.clock.sleeps) == 60
    # coalesced: further ticks do not replay missed intervals
    for _ in range(5):
        h.clock.advance(30)
        assert h.sched.tick() is TickResult.NOT_DUE
    assert len(h.runs) == 2
    assert any(e.get("decision") == "wake_detected" for e in h.trace.events)


def test_wake_grace_interrupted_by_kill_switch(h: Harness) -> None:
    h.sched.tick()
    h.clock.advance(8 * 3600)
    calls = {"n": 0}
    orig_sleep = h.clock.sleep

    def tripping_sleep(seconds: float) -> None:
        calls["n"] += 1
        if calls["n"] == 3:
            h.ks.stop("test")
        orig_sleep(seconds)

    h.sched._sleep = tripping_sleep
    assert h.sched.tick() is TickResult.KILLED
    assert len(h.runs) == 1
    assert sum(h.clock.sleeps) < 60 + 1e-9


def test_gap_of_exactly_three_ticks_is_not_a_wake(h: Harness) -> None:
    h.set(KEY_NEXT_RUN_AT, to_iso(T0 + timedelta(seconds=90)))
    assert h.sched.tick() is TickResult.NOT_DUE
    h.clock.advance(90)  # == 3 * tick_s: a slow tick, not a sleep
    assert h.sched.tick() is TickResult.RAN
    assert h.runs == [("scheduled", T0 + timedelta(seconds=90))]
    assert h.clock.sleeps == []


def test_pause_then_resume(h: Harness) -> None:
    h.set(KEY_PAUSED, "1")
    for _ in range(3):
        assert h.sched.tick() is TickResult.PAUSED
        h.clock.advance(30)
    assert h.runs == []
    status = read_status()
    assert status is not None and status.state == "paused"
    assert len(h.skipped()) == 1  # logged once per pause, not on every tick

    h.set(KEY_PAUSED, "0")
    assert h.sched.tick() is TickResult.RAN
    status = read_status()
    assert status is not None and status.state == "idle"


def test_run_now_while_idle(h: Harness) -> None:
    h.set(KEY_NEXT_RUN_AT, to_iso(T0 + timedelta(hours=5)))
    h.set(KEY_RUN_NOW, "1")
    assert h.sched.tick() is TickResult.RAN
    assert h.runs == [("run_now", T0)]
    assert h.get(KEY_RUN_NOW) == "0"
    h.clock.advance(30)
    assert h.sched.tick() is TickResult.NOT_DUE


def test_run_now_while_running_is_ignored_and_traced(h: Harness) -> None:
    # Cross-process request arriving mid-run (single-threaded serve loop).
    h.during_run = lambda: h.set(KEY_RUN_NOW, "1")
    assert h.sched.tick() is TickResult.RAN
    assert h.get(KEY_RUN_NOW) == "0"
    assert len(h.skipped()) == 1
    h.during_run = None
    h.clock.advance(30)
    assert h.sched.tick() is TickResult.NOT_DUE
    assert len(h.runs) == 1


def test_run_now_from_another_thread_during_run_is_busy(h: Harness) -> None:
    def nested() -> None:
        h.set(KEY_RUN_NOW, "1")
        assert h.sched.tick() is TickResult.BUSY

    h.during_run = nested
    assert h.sched.tick() is TickResult.RAN
    assert len(h.runs) == 1
    assert h.get(KEY_RUN_NOW) == "0"
    assert h.skipped()[0]["reason"] == "run in progress"


def test_run_now_while_paused_is_cleared(h: Harness) -> None:
    h.set(KEY_PAUSED, "1")
    h.set(KEY_RUN_NOW, "1")
    assert h.sched.tick() is TickResult.PAUSED
    assert h.get(KEY_RUN_NOW) == "0"
    assert h.runs == []


def test_kill_switch_active_then_resume(h: Harness) -> None:
    h.ks.stop("test")
    for _ in range(3):
        assert h.sched.tick() is TickResult.KILLED
        h.clock.advance(30)
    assert h.runs == []
    status = read_status()
    assert status is not None and status.state == "killed"
    assert [e["reason"] for e in h.skipped()] == ["killed"]

    h.ks.resume()
    assert h.sched.tick() is TickResult.RAN
    status = read_status()
    assert status is not None and status.state == "idle"


def test_interval_change_in_settings_toml_is_honoured(h: Harness) -> None:
    save_settings(Settings(interval_min=10))
    h.sched.tick()
    first_finish = T0 + timedelta(seconds=5)
    assert h.next_run_at() == first_finish + timedelta(minutes=10)

    save_settings(Settings(interval_min=120))
    h.clock.now = h.next_run_at()
    assert h.sched.tick() is TickResult.RAN
    assert h.next_run_at() == h.clock.now + timedelta(minutes=120)


@pytest.mark.parametrize("raw", ["not-a-date", "2026-13-45T99:00:00Z", ""])
def test_corrupt_next_run_at_means_run_now(h: Harness, raw: str) -> None:
    h.set(KEY_NEXT_RUN_AT, raw)
    assert h.sched.tick() is TickResult.RAN
    assert h.next_run_at() > T0


def test_run_raising_survives_and_schedules_next(h: Harness) -> None:
    h.raise_in_run = RuntimeError("boom")
    assert h.sched.tick() is TickResult.RAN
    errors = [e for e in h.trace.events if e["event"] == TraceEventType.ERROR]
    assert errors and errors[0]["error"] == "RuntimeError"
    assert h.next_run_at() == T0 + timedelta(seconds=5, minutes=60)
    assert not h.sched.is_running

    h.raise_in_run = None
    h.clock.now = h.next_run_at()
    assert h.sched.tick() is TickResult.RAN
    assert len(h.runs) == 2


def test_status_preserves_runner_fields(h: Harness) -> None:
    write_status_atomic(
        StatusSnapshot(pid=1, run_id="r1", state="idle", last_error="x", items=7, updated_at=T0)
    )
    h.set(KEY_NEXT_RUN_AT, to_iso(T0 + timedelta(minutes=5)))
    h.sched.tick()
    status = read_status()
    assert status is not None
    assert (status.run_id, status.last_error, status.items) == ("r1", "x", 7)
    assert status.next_run_at == T0 + timedelta(minutes=5)


def test_run_forever_stops_on_stop_event(h: Harness) -> None:
    ticks = {"n": 0}

    def sleep(seconds: float) -> None:
        ticks["n"] += 1
        h.clock.advance(seconds)
        if ticks["n"] == 3:
            h.sched.stop()

    h.sched._sleep = sleep
    h.sched.run_forever()
    assert h.sched.stopped
    assert len(h.runs) == 1  # first tick ran, later ticks not due
    assert h.sched.tick() is TickResult.STOPPED


def test_run_forever_exits_cleanly_on_ctrl_c(h: Harness) -> None:
    def sleep(seconds: float) -> None:
        raise KeyboardInterrupt

    h.sched._sleep = sleep
    h.sched.run_forever()  # must not raise
    assert h.sched.stopped


def test_run_forever_survives_tick_errors(h: Harness) -> None:
    calls = {"n": 0}

    def bad_factory() -> sqlite3.Connection:
        calls["n"] += 1
        if calls["n"] == 1:
            raise sqlite3.OperationalError("locked")
        return connect(h.db_path)

    h.sched._conn_factory = bad_factory

    def sleep(seconds: float) -> None:
        h.clock.advance(seconds)
        if calls["n"] >= 2:
            h.sched.stop()

    h.sched._sleep = sleep
    h.sched.run_forever()
    assert len(h.runs) == 1
    assert any(e["event"] == TraceEventType.ERROR for e in h.trace.events)


def test_default_sleep_is_interruptible_by_stop(tmp_path: Path) -> None:
    ks = KillSwitch(stop_file=tmp_path / "STOP")
    sched = Scheduler(lambda _t: None, lambda: connect(tmp_path / "d.db"), ks, tick_s=30)
    sched.stop()
    sched._sleep(5)  # Event.wait returns immediately once stop() was called
    sched.run_forever()
    assert sched.stopped


def test_status_write_retries_permission_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import agentware.agent.scheduler as mod

    real_replace = mod.os.replace
    fails = {"n": 2}

    def flaky(src: str | Path, dst: str | Path) -> None:
        if fails["n"] > 0:
            fails["n"] -= 1
            raise PermissionError("locked")
        real_replace(src, dst)

    monkeypatch.setattr(mod.os, "replace", flaky)
    target = tmp_path / "status.json"
    waits: list[float] = []
    write_status_atomic(
        StatusSnapshot(pid=1, state="idle", updated_at=T0), target, sleep=waits.append
    )
    assert waits == [0.05, 0.1]  # backoff between the retries
    status = read_status(target)
    assert status is not None and status.state == "idle"


def test_read_status_corrupt_returns_none(tmp_path: Path) -> None:
    target = tmp_path / "status.json"
    target.write_text("{not json", encoding="utf-8")
    assert read_status(target) is None


def test_resume_from_another_process_clears_in_process_event(h: Harness, tmp_path: Path) -> None:
    h.ks.stop("test")  # sets this process's event and writes STOP
    assert h.sched.tick() is TickResult.KILLED
    other = KillSwitch(stop_file=tmp_path / "STOP")  # `agentware resume` elsewhere
    assert other.resume() is True
    assert h.ks.is_stopped()  # the event alone still says stopped
    assert h.sched.tick() is TickResult.RAN
    assert not h.ks.is_stopped()
    assert any(e.get("decision") == "kill_switch_resumed" for e in h.trace.events)


def test_failed_next_run_at_write_does_not_cause_repeat_runs(
    h: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    import agentware.agent.scheduler as mod

    real_set = mod.repo.set_setting

    def locked(conn: sqlite3.Connection, key: str, value: str) -> None:
        if key == KEY_NEXT_RUN_AT:
            raise sqlite3.OperationalError("database is locked")
        real_set(conn, key, value)

    monkeypatch.setattr(mod.repo, "set_setting", locked)
    assert h.sched.tick() is TickResult.RAN
    assert h.get(KEY_NEXT_RUN_AT) is None
    errors = [e for e in h.trace.events if e["event"] == TraceEventType.ERROR]
    assert errors and errors[0]["where"] == "after_run"
    status = read_status()
    assert status is not None and status.next_run_at == T0 + timedelta(seconds=5, minutes=60)
    for _ in range(3):
        h.clock.advance(30)
        assert h.sched.tick() is TickResult.NOT_DUE
    assert len(h.runs) == 1


def test_db_value_later_than_memory_wins(h: Harness) -> None:
    h.sched.tick()
    later = h.next_run_at() + timedelta(minutes=10)
    h.set(KEY_NEXT_RUN_AT, to_iso(later))
    h.clock.now = later - timedelta(minutes=5)
    assert h.sched.tick() is TickResult.NOT_DUE


def test_long_run_is_not_mistaken_for_wake(tmp_path: Path) -> None:
    h = Harness(tmp_path, run_s=2 * 3600)
    save_settings(Settings(interval_min=5))
    assert h.sched.tick() is TickResult.RAN
    # Regular 30 s ticks after a 2 h run: no gap is ever seen.
    results = []
    for _ in range(10):
        h.clock.advance(30)
        results.append(h.sched.tick())
    assert results.count(TickResult.RAN) == 1
    assert h.runs[-1][0] == "scheduled"
    assert h.clock.sleeps == []  # no wake grace was applied
    assert not any(e.get("decision") == "wake_detected" for e in h.trace.events)


def test_next_run_at_clamped_after_backward_clock_jump(h: Harness) -> None:
    h.set(KEY_NEXT_RUN_AT, to_iso(T0 + timedelta(days=10)))
    assert h.sched.tick() is TickResult.NOT_DUE
    status = read_status()
    assert status is not None and status.next_run_at == T0 + timedelta(minutes=60)
    h.clock.now = T0 + timedelta(minutes=60)
    assert h.sched.tick() is TickResult.RAN


def test_run_now_cleared_while_killed_is_traced(h: Harness) -> None:
    h.ks.stop("test")
    h.set(KEY_RUN_NOW, "1")
    assert h.sched.tick() is TickResult.KILLED
    assert h.get(KEY_RUN_NOW) == "0"
    assert "run_now while killed" in [e["reason"] for e in h.skipped()]
