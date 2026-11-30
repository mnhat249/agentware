"""Scheduler for ``serve``: wall-clock ticks, wake coalescing, pause, run-now, one run at a time.

Cross-process state lives in the settings table (``agent.next_run_at``, ``agent.paused``,
``agent.run_now``) so the app API can steer a running ``serve`` process. Every tick
re-reads that state; nothing is cached between ticks except the last tick time (used to
detect a wake from sleep) and the last status written.
"""

from __future__ import annotations

import contextlib
import logging
import os
import sqlite3
import threading
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from agentware.agent.contracts import (
    KEY_NEXT_RUN_AT,
    KEY_PAUSED,
    KEY_RUN_NOW,
    StatusSnapshot,
    StatusState,
    status_file,
)
from agentware.config import Settings, load_settings
from agentware.models import TraceEventType
from agentware.safety.killswitch import KillSwitch
from agentware.store import repo
from agentware.timeutil import from_iso, to_iso, utcnow
from agentware.trace.writer import TraceSink

log = logging.getLogger(__name__)

STEP = "scheduler"
SKIPPED = "schedule_tick_skipped"
_GRACE_SLICE_S = 1.0
_REPLACE_ATTEMPTS = 3


class TickResult(StrEnum):
    RAN = "ran"
    NOT_DUE = "not_due"
    PAUSED = "paused"
    KILLED = "killed"
    BUSY = "busy"
    STOPPED = "stopped"


class _NullTrace:
    def emit(self, step: str, event: str, **fields: Any) -> None:
        return None


def _load_settings() -> Settings:
    return load_settings()[0]


def write_status_atomic(
    snapshot: StatusSnapshot,
    target: Path | None = None,
    *,
    sleep: Callable[[float], None] = time.sleep,
) -> None:
    """Write ``status.json`` via temp file + replace; retry with backoff on PermissionError."""
    path = target or status_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".sched.tmp")
    tmp.write_text(snapshot.model_dump_json(), encoding="utf-8")
    for attempt in range(_REPLACE_ATTEMPTS):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == _REPLACE_ATTEMPTS - 1:
                raise
            sleep(0.05 * (attempt + 1))


def read_status(target: Path | None = None) -> StatusSnapshot | None:
    """The current ``status.json`` or None when missing or unreadable."""
    path = target or status_file()
    try:
        return StatusSnapshot.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, ValidationError):
        return None


class Scheduler:
    """Decides when to call ``run(trigger)``; never runs two at once."""

    def __init__(
        self,
        run: Callable[[str], object],
        conn_factory: Callable[[], sqlite3.Connection],
        killswitch: KillSwitch,
        clock: Callable[[], datetime] = utcnow,
        sleep: Callable[[float], None] | None = None,
        tick_s: float = 30,
        wake_grace_s: float = 60,
        *,
        trace: TraceSink | None = None,
        settings_loader: Callable[[], Settings] = _load_settings,
        status_writer: Callable[[StatusSnapshot], None] = write_status_atomic,
        status_reader: Callable[[], StatusSnapshot | None] = read_status,
    ) -> None:
        self._run = run
        self._conn_factory = conn_factory
        self._killswitch = killswitch
        self._clock = clock
        self._stop = threading.Event()
        self._sleep = sleep if sleep is not None else self._stop.wait
        self._tick_s = tick_s
        self._wake_grace_s = wake_grace_s
        self._trace: TraceSink = trace if trace is not None else _NullTrace()
        self._settings_loader = settings_loader
        self._status_writer = status_writer
        self._status_reader = status_reader
        self._lock = threading.Lock()
        self._last_tick: datetime | None = None
        # Last next_run_at this process decided; guards against a failed DB write.
        self._next_run_at: datetime | None = None
        self._last_status: tuple[StatusState, datetime | None] | None = None

    # --- public API ---------------------------------------------------------------

    def stop(self) -> None:
        """Ask ``run_forever`` to return after the current tick."""
        self._stop.set()

    @property
    def stopped(self) -> bool:
        return self._stop.is_set()

    @property
    def is_running(self) -> bool:
        return self._lock.locked()

    def run_forever(self) -> None:
        """Tick every ``tick_s`` seconds until :meth:`stop` or Ctrl+C."""
        try:
            while not self._stop.is_set():
                try:
                    self.tick()
                except Exception as exc:
                    self._error("tick", exc)
                if self._stop.is_set():
                    break
                self._sleep(self._tick_s)
        except KeyboardInterrupt:
            log.info("scheduler interrupted; exiting")
        finally:
            self._stop.set()

    def tick(self) -> TickResult:
        """One scheduling decision. Safe to call from tests or another thread."""
        if self._stop.is_set():
            return TickResult.STOPPED
        try:
            return self._tick()
        finally:
            # Measured at the end so a long run is not mistaken for a sleep.
            self._last_tick = self._clock()

    def _tick(self) -> TickResult:
        now = self._clock()
        woke = self._detect_wake(now)
        paused, run_now, db_next = self._read_state()
        next_run_at = self._effective_next(db_next, now)

        self._sync_external_resume()
        if self._killswitch.is_stopped():
            return self._skip_killed(next_run_at, run_now)
        if paused:
            return self._skip_paused(next_run_at, run_now)
        if self._lock.locked():
            return self._skip_busy(run_now)

        due = run_now or next_run_at is None or next_run_at <= now
        if not due:
            self._publish_status("idle", next_run_at)
            return TickResult.NOT_DUE

        trigger = "run_now" if run_now else "scheduled"
        if woke and not run_now:
            trigger = "wake"
            if not self._wait_grace():
                return self._abort_after_grace(next_run_at)
        return self._do_run(trigger, run_now)

    # --- tick helpers ---------------------------------------------------------------

    def _detect_wake(self, now: datetime) -> bool:
        last = self._last_tick
        if last is None:
            return False
        gap = (now - last).total_seconds()
        if gap > 3 * self._tick_s:
            self._decision("wake_detected", gap_s=round(gap, 1))
            return True
        return False

    def _sync_external_resume(self) -> None:
        """``agentware resume`` in another process deletes STOP but cannot clear our event."""
        ks = self._killswitch
        if ks.is_stopped() and not ks.stop_file.exists():
            ks.resume()
            self._decision("kill_switch_resumed", reason="STOP file removed")

    def _effective_next(self, db_next: datetime | None, now: datetime) -> datetime | None:
        """max(DB value, in-memory value), clamped to at most now + interval."""
        candidates = [d for d in (db_next, self._next_run_at) if d is not None]
        if not candidates:
            return None
        chosen = max(candidates)
        limit = now + timedelta(minutes=self._interval_min())
        if chosen > limit:
            # Backward clock jump (or a bogus value): never wait longer than one interval.
            self._trace.emit(
                STEP,
                TraceEventType.WARNING,
                message="agent.next_run_at beyond one interval; clamped",
            )
            chosen = limit
            self._next_run_at = limit
            self._persist_next(limit)
        return chosen

    def _persist_next(self, value: datetime) -> None:
        try:
            conn = self._conn_factory()
            try:
                repo.set_setting(conn, KEY_NEXT_RUN_AT, to_iso(value))
            finally:
                conn.close()
        except Exception as exc:
            self._error("persist_next", exc)

    def _interval_min(self) -> int:
        try:
            return self._settings_loader().interval_min
        except Exception as exc:
            self._error("settings", exc)
            return Settings().interval_min

    def _read_state(self) -> tuple[bool, bool, datetime | None]:
        conn = self._conn_factory()
        try:
            paused = repo.get_setting(conn, KEY_PAUSED) == "1"
            run_now = repo.get_setting(conn, KEY_RUN_NOW) == "1"
            raw_next = repo.get_setting(conn, KEY_NEXT_RUN_AT)
        finally:
            conn.close()
        return paused, run_now, self._parse_next(raw_next)

    def _parse_next(self, raw: str | None) -> datetime | None:
        if raw is None or raw == "":
            return None
        try:
            return from_iso(raw)
        except (TypeError, ValueError):
            self._trace.emit(
                STEP,
                TraceEventType.WARNING,
                message="corrupt agent.next_run_at; treating as run now",
            )
            return None

    def _skip_killed(self, next_run_at: datetime | None, run_now: bool) -> TickResult:
        if run_now:
            self._clear_run_now()
            self._decision(SKIPPED, reason="run_now while killed")
        if self._last_status is None or self._last_status[0] != "killed":
            self._decision(SKIPPED, reason="killed")
            log.info("kill switch active: scheduled runs are skipped until resume")
        self._publish_status("killed", next_run_at)
        return TickResult.KILLED

    def _skip_paused(self, next_run_at: datetime | None, run_now: bool) -> TickResult:
        if run_now:
            self._clear_run_now()
            self._decision(SKIPPED, reason="run_now while paused")
        elif self._last_status is None or self._last_status[0] != "paused":
            self._decision(SKIPPED, reason="paused")
        self._publish_status("paused", next_run_at)
        return TickResult.PAUSED

    def _skip_busy(self, run_now: bool) -> TickResult:
        if run_now:
            self._clear_run_now()
        self._decision(SKIPPED, reason="run in progress", run_now=run_now)
        return TickResult.BUSY

    def _wait_grace(self) -> bool:
        """Sleep ``wake_grace_s`` in slices; False when stopped or killed meanwhile."""
        remaining = self._wake_grace_s
        while remaining > 0:
            if self._stop.is_set() or self._killswitch.is_stopped():
                return False
            step = min(_GRACE_SLICE_S, remaining)
            self._sleep(step)
            remaining -= step
        return not (self._stop.is_set() or self._killswitch.is_stopped())

    def _abort_after_grace(self, next_run_at: datetime | None) -> TickResult:
        if self._stop.is_set():
            return TickResult.STOPPED
        return self._skip_killed(next_run_at, run_now=False)

    def _do_run(self, trigger: str, run_now: bool) -> TickResult:
        if not self._lock.acquire(blocking=False):
            return self._skip_busy(run_now)
        try:
            if run_now:
                self._clear_run_now()
            self._decision("schedule_run", trigger=trigger)
            try:
                self._run(trigger)
            except Exception as exc:
                self._error("run", exc)
        finally:
            self._lock.release()
        try:
            self._after_run()
        except Exception as exc:
            self._error("after_run", exc)
        return TickResult.RAN

    def _after_run(self) -> None:
        finish = self._clock()
        next_run_at = finish + timedelta(minutes=self._interval_min())
        self._next_run_at = next_run_at  # kept even if the DB write below fails
        self._last_status = None  # the runner rewrote status.json; always republish
        try:
            self._persist_after_run(next_run_at)
        finally:
            self._publish_status("idle", next_run_at)

    def _persist_after_run(self, next_run_at: datetime) -> None:
        conn = self._conn_factory()
        try:
            repo.set_setting(conn, KEY_NEXT_RUN_AT, to_iso(next_run_at))
            if repo.get_setting(conn, KEY_RUN_NOW) == "1":
                # Requested while the run was in progress: ignored, not queued.
                repo.set_setting(conn, KEY_RUN_NOW, "0")
                self._decision(SKIPPED, reason="run in progress", run_now=True)
        finally:
            conn.close()

    def _clear_run_now(self) -> None:
        conn = self._conn_factory()
        try:
            repo.set_setting(conn, KEY_RUN_NOW, "0")
        finally:
            conn.close()

    # --- status + trace ------------------------------------------------------------

    def _publish_status(self, state: StatusState, next_run_at: datetime | None) -> None:
        key = (state, next_run_at)
        if self._last_status == key:
            return
        previous = self._status_reader()
        base: dict[str, Any] = (
            previous.model_dump() if previous is not None else {"pid": os.getpid()}
        )
        base.update(
            pid=os.getpid(),
            state=state,
            step=None,
            source=None,
            next_run_at=next_run_at,
            updated_at=self._clock(),
        )
        try:
            self._status_writer(StatusSnapshot.model_validate(base))
        except OSError as exc:
            self._error("status", exc)
            return
        self._last_status = key

    def _decision(self, decision: str, **fields: Any) -> None:
        self._trace.emit(STEP, TraceEventType.DECISION, decision=decision, **fields)

    def _error(self, where: str, exc: BaseException) -> None:
        log.warning("scheduler %s failed: %s", where, type(exc).__name__)
        with contextlib.suppress(Exception):
            self._trace.emit(
                STEP,
                TraceEventType.ERROR,
                where=where,
                error=type(exc).__name__,
                message=str(exc),
            )
