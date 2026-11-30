"""Shared reader validation, event history and local time conventions."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta

from agentware.notify.policy import _default_tz
from agentware.timeutil import to_iso


class ReaderError(ValueError):
    """An actionable reader input or state error."""


def clean_text(value: str, limit: int, label: str, *, required: bool = False) -> str:
    if not isinstance(value, str):
        raise ReaderError(f"Enter {label} as text.")
    value = value.strip()
    if len(value) > limit or (required and not value):
        raise ReaderError(f"Enter {label} with up to {limit:,} characters.")
    return value


def local_day(now: datetime) -> date:
    return now.astimezone(_default_tz()).date()


def story_info(conn: sqlite3.Connection, story_id: int) -> tuple[str, str | None]:
    row = conn.execute(
        """
        SELECT coalesce(nullif(m.title_en, ''), s.title),
               (SELECT url FROM story_sources WHERE story_id = s.id ORDER BY url LIMIT 1)
        FROM stories s LEFT JOIN summaries m ON m.story_id = s.id WHERE s.id = ?
        """,
        (story_id,),
    ).fetchone()
    if row is None:
        raise ReaderError("This story is no longer available.")
    return str(row[0]), row[1]


def event(
    conn: sqlite3.Connection,
    profile_id: int | None,
    story_id: int,
    kind: str,
    now: datetime,
) -> None:
    title, _ = story_info(conn, story_id)
    conn.execute(
        "INSERT INTO reader_events(profile_id, story_id, story_key, title, kind, at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (profile_id, story_id, story_id, title, kind, to_iso(now)),
    )


def trim_history(conn: sqlite3.Connection, now: datetime) -> None:
    conn.execute("DELETE FROM reader_events WHERE at < ?", (to_iso(now - timedelta(days=90)),))
    old = (local_day(now) - timedelta(days=90)).isoformat()
    conn.execute("DELETE FROM review_daily WHERE day < ?", (old,))
    conn.execute("DELETE FROM briefing_daily WHERE day < ?", (old,))
