"""Weekly reading history and notes scoped to a profile or research thread."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, time, timedelta
from typing import Any

from agentware.learn.state import ReaderError, clean_text, local_day
from agentware.notify.policy import _default_tz
from agentware.store.db import transaction
from agentware.timeutil import to_iso


def options(conn: sqlite3.Connection) -> list[dict[str, str]]:
    choices = [{"id": "all", "name": "All activity"}]
    choices += [
        {"id": f"profile:{r[0]}", "name": r[1]}
        for r in conn.execute("SELECT id, name FROM profiles ORDER BY id")
    ]
    choices += [
        {"id": f"thread:{r[0]}", "name": f"Thread: {r[1]}"}
        for r in conn.execute("SELECT id, name FROM threads ORDER BY id")
    ]
    return choices


def _week(value: str | None, now: datetime) -> date:
    today = local_day(now)
    previous = today - timedelta(days=today.weekday() + 7)
    if not value:
        return previous
    try:
        week = date.fromisoformat(value)
    except ValueError as exc:
        raise ReaderError("Choose a valid week.") from exc
    if week.weekday() != 0 or week > previous or week < previous - timedelta(days=91):
        raise ReaderError("Choose one of the recent completed weeks.")
    return week


def get(
    conn: sqlite3.Connection,
    value: str | None,
    scope: str,
    now: datetime,
) -> dict[str, Any]:
    week = _week(value, now)
    available = options(conn)
    if scope not in {s["id"] for s in available}:
        raise ReaderError("This reflection group is no longer available.")
    timezone = _default_tz()
    start = to_iso(datetime.combine(week, time.min, timezone))
    end = to_iso(datetime.combine(week + timedelta(days=7), time.min, timezone))
    query = """
        SELECT kind, story_key, max(story_id) AS story_id, title, max(at) AS last_at
        FROM reader_events e WHERE at>=? AND at<?
    """
    args: list[str | int] = [start, end]
    if scope.startswith("profile:"):
        query += " AND profile_id=?"
        args.append(int(scope[8:]))
    elif scope.startswith("thread:"):
        query += """
            AND EXISTS (
                SELECT 1 FROM thread_papers tp JOIN paper_meta p ON p.arxiv_id=tp.arxiv_id
                WHERE tp.thread_id=? AND p.story_id=e.story_id
            )
        """
        args.append(int(scope[7:]))
    groups: dict[str, list[dict[str, Any]]] = {"read": [], "save": [], "like": []}
    for row in conn.execute(query + " GROUP BY kind, story_key ORDER BY last_at DESC", args):
        groups[row["kind"]].append({"story_id": row["story_id"], "title": row["title"]})
    note = conn.execute(
        "SELECT note FROM reflections WHERE week=? AND scope=?",
        (week.isoformat(), scope),
    ).fetchone()
    return {
        "week": week.isoformat(),
        "scope": scope,
        "scopes": available,
        "groups": groups,
        "note": note[0] if note else "",
    }


def save(
    conn: sqlite3.Connection,
    value: str,
    scope: str,
    note: str,
    now: datetime,
) -> dict[str, Any]:
    note = clean_text(note, 4000, "a reflection")
    with transaction(conn):
        view = get(conn, value, scope, now)
        conn.execute(
            """
            INSERT INTO reflections VALUES (?, ?, ?)
            ON CONFLICT(week, scope) DO UPDATE SET note=excluded.note
            """,
            (view["week"], scope, note),
        )
        view["note"] = note
    return view
