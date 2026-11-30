"""Reading queue with durable save state and a recovery window for Someday."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from typing import Any

from agentware.app.profiles import profile_id
from agentware.learn.state import ReaderError, clean_text, event, story_info
from agentware.store.db import transaction
from agentware.timeutil import from_iso, to_iso

BUCKETS = {"now", "week", "someday"}
GRACE = timedelta(days=7)


def items(conn: sqlite3.Connection, now: datetime) -> dict[int, dict[str, Any]]:
    cutoff = to_iso(now - GRACE)
    return {
        r["story_id"]: {
            **dict(r),
            "expired": bool(r["expires_at"] and r["expires_at"] <= to_iso(now)),
        }
        for r in conn.execute(
            "SELECT * FROM queue WHERE expires_at IS NULL OR expires_at>? ORDER BY added_at DESC",
            (cutoff,),
        )
    }


def set_item(
    conn: sqlite3.Connection,
    story_id: int,
    bucket: str,
    why: str,
    now: datetime,
    *,
    restore: bool = False,
) -> dict[str, Any]:
    if bucket not in BUCKETS:
        raise ReaderError("Choose Now, This week or Someday.")
    why = clean_text(why, 160, "a reason")
    if len(why.splitlines()) > 1:
        raise ReaderError("Keep the reason to one line.")
    with transaction(conn):
        story_info(conn, story_id)
        row = conn.execute("SELECT * FROM queue WHERE story_id=?", (story_id,)).fetchone()
        stamp = to_iso(now)
        expired = bool(row and row["expires_at"] and row["expires_at"] <= stamp)
        if expired and row["expires_at"] <= to_iso(now - GRACE):
            remove_item(conn, story_id)
            row = None
            if restore:
                raise ReaderError("The recovery window for this story has ended.")
        added = row["added_at"] if row else stamp
        expires = None
        if bucket == "someday":
            expires = (
                row["expires_at"]
                if row and row["bucket"] == "someday" and not (restore or expired)
                else to_iso(now + timedelta(days=30))
            )
        conn.execute(
            """
            INSERT INTO queue(story_id, bucket, why, added_at, expires_at) VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(story_id) DO UPDATE SET bucket=excluded.bucket, why=excluded.why,
                expires_at=excluded.expires_at, revision=queue.revision+1
            """,
            (story_id, bucket, why, added, expires),
        )
        conn.execute(
            """
            INSERT INTO user_state(story_id, saved_at) VALUES (?, ?)
            ON CONFLICT(story_id) DO UPDATE SET saved_at=excluded.saved_at
            """,
            (story_id, added),
        )
        if row is None or expired:
            event(conn, profile_id(conn), story_id, "save", now)
    return items(conn, now)[story_id]


def remove_item(conn: sqlite3.Connection, story_id: int) -> None:
    with transaction(conn):
        conn.execute("DELETE FROM queue WHERE story_id=?", (story_id,))
        conn.execute("UPDATE user_state SET saved_at=NULL WHERE story_id=?", (story_id,))


def undo_remove(
    conn: sqlite3.Connection,
    story_id: int,
    bucket: str,
    why: str,
    added_at: str,
    now: datetime,
) -> dict[str, Any]:
    try:
        added = from_iso(added_at)
    except (ValueError, TypeError) as exc:
        raise ReaderError("This saved story has an invalid timestamp.") from exc
    if added > now:
        raise ReaderError("This saved story has an invalid timestamp.")
    with transaction(conn):
        if conn.execute("SELECT 1 FROM queue WHERE story_id=?", (story_id,)).fetchone():
            raise ReaderError("This story changed in Saved. Refresh before restoring it.")
        set_item(conn, story_id, bucket, why, now)
        stamp = to_iso(added)
        conn.execute("UPDATE queue SET added_at=? WHERE story_id=?", (stamp, story_id))
        conn.execute("UPDATE user_state SET saved_at=? WHERE story_id=?", (stamp, story_id))
    return items(conn, now)[story_id]


def purge(conn: sqlite3.Connection, now: datetime) -> None:
    cutoff = to_iso(now - GRACE)
    with transaction(conn):
        conn.execute(
            """
            UPDATE user_state SET saved_at=NULL WHERE story_id IN
                (SELECT story_id FROM queue WHERE expires_at<=?)
            """,
            (cutoff,),
        )
        conn.execute("DELETE FROM queue WHERE expires_at<=?", (cutoff,))


def toggle(conn: sqlite3.Connection, story_id: int, now: datetime) -> bool:
    with transaction(conn):
        current = items(conn, now).get(story_id)
        if current and not current["expired"]:
            remove_item(conn, story_id)
            return False
        set_item(conn, story_id, "week", current["why"] if current else "", now)
        return True
