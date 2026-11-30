"""Live status: ``status.json`` (atomic writes) and a TraceSink tee that keeps it current.

``watch`` and the app API read the file; a ``running`` status whose ``updated_at`` is older
than 120 s is stale (see :meth:`StatusSnapshot.is_stale`). Writing the status is best
effort: a failure never stops a run.

Scheduler-owned fields (``next_run_at`` and the ``paused`` state) are preserved: a writer
seeds itself from the existing file and a run never clears them. ``serve`` should still
share ONE writer between the scheduler and the runner (``RunnerDeps.status_writer``).
"""

from __future__ import annotations

import contextlib
import os
import threading
import time
import uuid
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from agentware.agent.contracts import StatusSnapshot, StatusState
from agentware.timeutil import utcnow
from agentware.trace.writer import TraceSink, redact

REPLACE_RETRIES = 3
RETRY_DELAY_S = 0.05
MAX_ERROR_CHARS = 300
TOOL_CALL_MIN_INTERVAL_S = 1.0

# One lock per status file, shared by every writer in this process.
_PATH_LOCKS: dict[str, threading.Lock] = {}
_PATH_LOCKS_GUARD = threading.Lock()


def _path_lock(path: Path) -> threading.Lock:
    key = os.path.normcase(os.path.abspath(path))
    with _PATH_LOCKS_GUARD:
        lock = _PATH_LOCKS.get(key)
        if lock is None:
            lock = _PATH_LOCKS[key] = threading.Lock()
        return lock


def read_status(path: Path) -> StatusSnapshot | None:
    """The snapshot in ``path``, or None when it is missing or unreadable."""
    try:
        return StatusSnapshot.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, ValidationError):
        return None


class StatusWriter:
    """Holds the current snapshot in memory and writes it to ``path`` on every change."""

    def __init__(
        self,
        path: Path,
        *,
        pid: int | None = None,
        clock: Callable[[], datetime] = utcnow,
        replace: Callable[[Path, Path], None] = os.replace,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.path = path
        self._pid = pid if pid is not None else os.getpid()
        self._clock = clock
        self._replace = replace
        self._sleep = sleep
        self._lock = threading.Lock()
        self._file_lock = _path_lock(path)
        self._resume_state: StatusState = "idle"
        self._snapshot = StatusSnapshot(pid=self._pid, state="idle", updated_at=clock())
        self._seed()

    def _seed(self) -> None:
        """Keep the scheduler-owned fields of an existing file (next run, paused)."""
        existing = read_status(self.path)
        if existing is None:
            return
        changes: dict[str, Any] = {}
        if existing.next_run_at is not None:
            changes["next_run_at"] = existing.next_run_at
        if existing.state == "paused":
            changes["state"] = "paused"
        if changes:
            self._snapshot = self._snapshot.model_copy(update=changes)

    @property
    def snapshot(self) -> StatusSnapshot:
        with self._lock:
            return self._snapshot.model_copy()

    def stage(self, **changes: Any) -> None:
        """Change the in-memory snapshot without writing (the next write carries it)."""
        with self._lock:
            self._snapshot = self._merge(changes)

    def update(self, **changes: Any) -> bool:
        """Merge ``changes`` into the snapshot and write it. Returns False if the write failed."""
        with self._lock:
            self._snapshot = self._merge(changes)
            snapshot = self._snapshot
        return self._write(snapshot)

    def _merge(self, changes: dict[str, Any]) -> StatusSnapshot:
        data = self._snapshot.model_dump()
        data.update(changes)
        data["updated_at"] = self._clock()
        return StatusSnapshot.model_validate(data)

    def begin_run(self, run_id: str) -> bool:
        with self._lock:
            current = self._snapshot.state
        if current != "running":
            self._seed()  # another writer may have set next_run_at / paused meanwhile
            with self._lock:
                self._resume_state = "paused" if self._snapshot.state == "paused" else "idle"
        return self.update(
            run_id=run_id,
            state="running",
            step="start",
            source=None,
            items=0,
            llm_calls=0,
            usage={},
            last_error=None,
        )

    def end_run(self, state: StatusState = "idle") -> bool:
        """``killed`` wins; otherwise go back to ``paused`` if the run started paused."""
        final: StatusState = state
        if state == "idle":
            final = self._resume_state
        return self.update(state=final, step=None, source=None)

    def _write(self, snapshot: StatusSnapshot) -> bool:
        unique = f"{os.getpid()}.{threading.get_ident()}.{uuid.uuid4().hex[:8]}"
        tmp = self.path.with_name(f"{self.path.name}.{unique}.tmp")
        with self._file_lock:
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                tmp.write_text(snapshot.model_dump_json(), encoding="utf-8")
            except OSError:
                return False
            for attempt in range(REPLACE_RETRIES + 1):
                try:
                    self._replace(tmp, self.path)
                    return True
                except PermissionError:  # a reader holds the file open on Windows
                    if attempt < REPLACE_RETRIES:
                        self._sleep(RETRY_DELAY_S * (attempt + 1))
                except OSError:
                    break
            with contextlib.suppress(OSError):
                tmp.unlink()
            return False


class StatusTrace:
    """A TraceSink that forwards every event and mirrors progress into ``status.json``.

    ``tool_call`` events are written at most once per ``min_interval_s`` (the latest source
    is kept in memory and goes out with the next write).
    """

    def __init__(
        self,
        inner: TraceSink,
        writer: StatusWriter,
        *,
        monotonic: Callable[[], float] = time.monotonic,
        min_interval_s: float = TOOL_CALL_MIN_INTERVAL_S,
    ) -> None:
        self.inner = inner
        self.writer = writer
        self._monotonic = monotonic
        self._min_interval_s = min_interval_s
        self._last_tool_write: float | None = None

    def emit(self, step: str, event: str, **fields: Any) -> None:
        self.inner.emit(step, event, **fields)
        with contextlib.suppress(Exception):  # status is best effort, the trace is not
            self._mirror(step, event, fields)

    def _mirror(self, step: str, event: str, raw: dict[str, Any]) -> None:
        fields = redact(raw)  # status.json is read by other processes: no secrets in it
        current = self.writer.snapshot
        if event == "tool_call":
            source = fields.get("source")
            changes = {"step": step, "source": str(source) if source else current.source}
            now = self._monotonic()
            last = self._last_tool_write
            if last is not None and now - last < self._min_interval_s:
                self.writer.stage(**changes)
            else:
                self._last_tool_write = now
                self.writer.update(**changes)
        elif event == "llm_call":
            self.writer.update(step=step, llm_calls=current.llm_calls + 1)
        elif event == "error":
            parts = [step, str(fields.get("error") or "error")]
            if fields.get("message"):
                parts.append(str(fields["message"]))
            self.writer.update(last_error=": ".join(parts)[:MAX_ERROR_CHARS])
        elif event == "decision" and fields.get("decision") == "source_ok":
            items = fields.get("items")
            added = items if isinstance(items, int) else 0
            self.writer.update(step=step, source=None, items=current.items + added)
