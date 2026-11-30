"""Explicit per-profile story feedback."""

from __future__ import annotations

import sqlite3
from datetime import datetime

from agentware.app.profiles import profile_id
from agentware.learn.state import ReaderError, event, story_info
from agentware.store.db import transaction
from agentware.timeutil import to_iso


def votes(conn: sqlite3.Connection, pid: int) -> dict[int, str]:
    return dict(conn.execute("SELECT story_id, kind FROM feedback WHERE profile_id=?", (pid,)))


def set_feedback(
    conn: sqlite3.Connection,
    pid: int,
    story_id: int,
    value: str | None,
    now: datetime,
) -> str | None:
    if value not in (None, "like", "dislike"):
        raise ReaderError("Choose Like or Dislike.")
    with transaction(conn):
        profile_id(conn, pid)
        story_info(conn, story_id)
        row = conn.execute(
            "SELECT kind FROM feedback WHERE story_id=? AND profile_id=?",
            (story_id, pid),
        ).fetchone()
        if (row[0] if row else None) == value:
            return value
        if value is None:
            conn.execute("DELETE FROM feedback WHERE story_id=? AND profile_id=?", (story_id, pid))
        else:
            conn.execute(
                """
                INSERT INTO feedback(story_id, profile_id, kind, created_at) VALUES (?, ?, ?, ?)
                ON CONFLICT(story_id, profile_id) DO UPDATE SET
                    kind=excluded.kind, created_at=excluded.created_at
                """,
                (story_id, pid, value, to_iso(now)),
            )
            if value == "like":
                event(conn, pid, story_id, "like", now)
        conn.execute("UPDATE profiles SET revision=revision+1 WHERE id=?", (pid,))
    return value
