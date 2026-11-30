"""SQLite connection: WAL, busy timeout, foreign keys, one writer at a time."""

from __future__ import annotations

import sqlite3
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from agentware import paths
from agentware.store.migrations import migrate


class StoreLockedError(RuntimeError):
    """The database stayed locked by another process."""


def _is_lock_error(exc: sqlite3.OperationalError) -> bool:
    text = str(exc).lower()
    return "locked" in text or "busy" in text


def connect(
    path: Path | None = None,
    *,
    busy_timeout_ms: int = 5000,
    attempts: int = 3,
    retry_delay_s: float = 0.5,
) -> sqlite3.Connection:
    """Open (and migrate) the Agentware database.

    Connections are in autocommit mode; group writes with :func:`transaction`.
    """
    db_file = path or paths.db_path()
    db_file.parent.mkdir(parents=True, exist_ok=True)
    last_error: sqlite3.OperationalError | None = None
    for attempt in range(max(1, attempts)):
        conn = sqlite3.connect(db_file, timeout=busy_timeout_ms / 1000, isolation_level=None)
        try:
            conn.row_factory = sqlite3.Row
            conn.execute(f"PRAGMA busy_timeout = {int(busy_timeout_ms)}")
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("PRAGMA synchronous = NORMAL")
            migrate(conn)
            return conn
        except sqlite3.OperationalError as exc:
            conn.close()
            if not _is_lock_error(exc):
                raise
            last_error = exc
            time.sleep(retry_delay_s * (attempt + 1))
        except BaseException:
            conn.close()
            raise
    raise StoreLockedError(
        f"The database at {db_file} is locked by another process (tried {attempts} times). "
        "Close other Agentware windows and try again."
    ) from last_error


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Single-writer transaction (BEGIN IMMEDIATE). Nested calls join the outer one."""
    if conn.in_transaction:
        yield conn
        return
    try:
        conn.execute("BEGIN IMMEDIATE")
    except sqlite3.OperationalError as exc:
        if _is_lock_error(exc):
            raise StoreLockedError(
                "The database is busy with another writer; try again in a moment."
            ) from exc
        raise
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")
