"""Run traces: one JSONL file per run in ``traces/``.

Each line is one event::

    {"ts": "...Z", "run_id": "r_...", "step": "collect", "event": "tool_call", ...}

Secrets are redacted by field name and by value shape; strings longer than 300 characters
are truncated. If the traces dir is not writable the writer falls back to a second dir, and
if that fails too it keeps events in memory and warns on stderr: a trace problem never
stops a run.
"""

from __future__ import annotations

import json
import re
import sys
import threading
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from types import TracebackType
from typing import IO, Any, Protocol, Self

from agentware.models import TraceEventType
from agentware.timeutil import compact, to_iso, utcnow

MAX_STRING = 300
MAX_MEMORY_EVENTS = 1_000
REDACTED = "[REDACTED]"

# Field names that hold secrets. Deliberately narrow: "entity_key" and "tokens" (a usage
# count) must stay readable.
_SECRET_NAME = re.compile(
    r"(api[_-]?key|access[_-]?key|secret|password|passwd|authorization|cookie|credential"
    r"|(^|[_-])token($|[_-])|^key$)",
    re.IGNORECASE,
)
# Values that look like credentials whatever their field name.
_SECRET_VALUE = re.compile(
    r"(AIza[0-9A-Za-z_\-]{20,}|gsk_[0-9A-Za-z]{20,}|gh[pousr]_[0-9A-Za-z]{20,}"
    r"|github_pat_[0-9A-Za-z_]{20,}|hf_[0-9A-Za-z]{20,}|sk-[0-9A-Za-z_\-]{20,}"
    r"|Bearer\s+[0-9A-Za-z._\-]{8,})"
)

# Query parameters that carry credentials (``?api_key=...``): value redacted in traced URLs.
_SECRET_QUERY = re.compile(
    r"([?&](?:key|api[_-]?key|token|access[_-]?token|secret|client[_-]?secret|password|sig"
    r"|signature)=)[^&#\s]*",
    re.IGNORECASE,
)

_EVENT_NAMES = {e.value for e in TraceEventType}


class TraceSink(Protocol):
    """What tools need from a trace: one method."""

    def emit(self, step: str, event: str, **fields: Any) -> None: ...


def _clean(value: Any, *, name: str = "") -> Any:
    if name and _SECRET_NAME.search(name) and value not in (None, "", 0):
        return REDACTED
    if isinstance(value, dict):
        return {str(k): _clean(v, name=str(k)) for k, v in value.items()}
    if isinstance(value, list | tuple | set):
        return [_clean(v) for v in value]
    if isinstance(value, datetime):
        return to_iso(value)
    if isinstance(value, Path):
        value = str(value)
    if isinstance(value, str):
        value = _SECRET_VALUE.sub(REDACTED, value)
        value = _SECRET_QUERY.sub(lambda m: m.group(1) + REDACTED, value)
        if len(value) > MAX_STRING:
            return f"{value[:MAX_STRING]}…[+{len(value) - MAX_STRING} chars]"
        return value
    if value is None or isinstance(value, bool | int | float):
        return value
    return _clean(repr(value))


def redact(fields: dict[str, Any]) -> dict[str, Any]:
    """Return a JSON-safe copy of ``fields`` with secrets removed and long text cut."""
    cleaned = _clean(fields)
    assert isinstance(cleaned, dict)
    return cleaned


class RunTrace:
    """Context manager that writes one run's events as JSON lines."""

    def __init__(
        self,
        run_id: str,
        path: Path | None,
        *,
        clock: Callable[[], datetime] = utcnow,
    ) -> None:
        self.run_id = run_id
        self.path = path
        self._clock = clock
        self._lock = threading.Lock()
        self._fh: IO[str] | None = None
        self.memory: list[dict[str, Any]] = []
        if path is not None:
            self._fh = path.open("a", encoding="utf-8", newline="\n")

    @classmethod
    def open(
        cls,
        traces_dir: Path,
        *,
        run_id: str,
        started_at: datetime | None = None,
        fallback_dir: Path | None = None,
        clock: Callable[[], datetime] = utcnow,
    ) -> RunTrace:
        stamp = compact(started_at or clock())
        for directory in (traces_dir, fallback_dir):
            if directory is None:
                continue
            try:
                directory.mkdir(parents=True, exist_ok=True)
                path = _unique_path(directory, stamp)
                return cls(run_id, path, clock=clock)
            except OSError as exc:
                print(
                    f"warning: cannot write traces to {directory} ({exc})",
                    file=sys.stderr,
                )
        print("warning: trace kept in memory only for this run", file=sys.stderr)
        return cls(run_id, None, clock=clock)

    def emit(self, step: str, event: str, **fields: Any) -> None:
        if event not in _EVENT_NAMES:
            raise ValueError(f"unknown trace event {event!r}; allowed: {sorted(_EVENT_NAMES)}")
        record: dict[str, Any] = {
            "ts": to_iso(self._clock(), timespec="seconds"),
            "run_id": self.run_id,
            "step": step,
            "event": event,
        }
        for key, value in redact(fields).items():
            if key not in record:
                record[key] = value
        line = json.dumps(record, ensure_ascii=False)
        with self._lock:
            if self._fh is not None:
                try:
                    self._fh.write(line + "\n")
                    self._fh.flush()
                    return
                except OSError as exc:
                    print(f"warning: trace write failed ({exc})", file=sys.stderr)
                    self._fh = None
            if len(self.memory) < MAX_MEMORY_EVENTS:
                self.memory.append(record)

    def close(self) -> None:
        with self._lock:
            if self._fh is not None:
                self._fh.close()
                self._fh = None

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()


def _unique_path(directory: Path, stamp: str) -> Path:
    candidate = directory / f"run-{stamp}.jsonl"
    n = 2
    while candidate.exists():
        candidate = directory / f"run-{stamp}-{n}.jsonl"
        n += 1
    # Create it now so an unwritable dir fails here, inside the fallback loop.
    candidate.touch(exist_ok=False)
    return candidate


def read_events(path: Path) -> list[dict[str, Any]]:
    """Load a trace file (used by tests, `status`, and later `watch`)."""
    events: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            events.append(json.loads(line))
    return events
