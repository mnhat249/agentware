"""Live status: ``status.json`` (atomic writes) and a TraceSink tee that keeps it current.

``watch`` and the app API read the file; a ``running`` status whose ``updated_at`` is older
than 120 s is stale (see :meth:`StatusSnapshot.is_stale`). Writing the status is best
effort: a failure never stops a run.
"""

from __future__ import annotations

import contextlib
import os
import threading
import time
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
        self._clock = clock
        self._replace = replace
        self._sleep = sleep
        self._lock = threading.Lock()
        self._snapshot = StatusSnapshot(
            pid=pid if pid is not None else os.getpid(), state="idle", updated_at=clock()
        )

    @property
    def snapshot(self) -> StatusSnapshot:
        with self._lock:
            return self._snapshot.model_copy()

    def update(self, **changes: Any) -> bool:
        """Merge ``changes`` into the snapshot and write it. Returns False if the write failed."""
        with self._lock:
            data = self._snapshot.model_dump()
            data.update(changes)
            data["updated_at"] = self._clock()
            self._snapshot = StatusSnapshot.model_validate(data)
            return self._write(self._snapshot)

    def begin_run(self, run_id: str) -> bool:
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
        return self.update(state=state, step=None, source=None)

    def _write(self, snapshot: StatusSnapshot) -> bool:
        tmp = self.path.with_name(f"{self.path.name}.{os.getpid()}.tmp")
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
    """A TraceSink that forwards every event and mirrors progress into ``status.json``."""

    def __init__(self, inner: TraceSink, writer: StatusWriter) -> None:
        self.inner = inner
        self.writer = writer

    def emit(self, step: str, event: str, **fields: Any) -> None:
        self.inner.emit(step, event, **fields)
        with contextlib.suppress(Exception):  # status is best effort, the trace is not
            self._mirror(step, event, fields)

    def _mirror(self, step: str, event: str, raw: dict[str, Any]) -> None:
        fields = redact(raw)  # status.json is read by other processes: no secrets in it
        current = self.writer.snapshot
        if event == "tool_call":
            source = fields.get("source")
            self.writer.update(step=step, source=str(source) if source else current.source)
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
