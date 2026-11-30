"""Separate importance signals, daily briefing slots and a durable catch-up window."""

from __future__ import annotations

import math
import sqlite3
from datetime import datetime, timedelta
from typing import Any

from agentware.learn.state import ReaderError, local_day
from agentware.store import repo
from agentware.store.db import transaction
from agentware.timeutil import from_iso, to_iso

SIGNALS = {"upvotes": ("Hugging Face upvotes", 20), "points": ("Hacker News points", 30)}
DAILY_LIMIT = 10
LAST_VISIT = "reader.last_visit"
CATCH_START = "reader.catch_start"
CATCH_END = "reader.catch_end"


def important(conn: sqlite3.Connection, now: datetime) -> dict[int, str]:
    since = to_iso(now - timedelta(days=7))
    found: dict[int, dict[str, float]] = {}
    for row in conn.execute(
        """
        SELECT si.story_id, s.kind, r.metric_name, r.metric_value, r.entity_key
        FROM raw_items r JOIN story_items si ON si.raw_item_id=r.id
        JOIN sources s ON s.id=r.source_id WHERE r.fetched_at>=?
        """,
        (since,),
    ):
        sid, source, key, value, entity = row
        if (source, key) in {("hf_papers", "upvotes"), ("hackernews", "points")}:
            if value is not None and math.isfinite(value):
                signals = found.setdefault(sid, {})
                signals[key] = max(signals.get(key, 0), value)
        elif key == "stars" and entity and source == "github_search":
            velocity = repo.star_velocity(conn, entity, now=now)
            if velocity and 0 < velocity.span_hours <= 48 and math.isfinite(velocity.gained):
                signals = found.setdefault(sid, {})
                signals["stars"] = max(signals.get("stars", 0), velocity.gained)
    # The paper metadata table is part of Wave 0. Empty tables are expected on Track 2.
    for row in conn.execute(
        """
        SELECT p.story_id, p.influential_count FROM paper_meta p
        JOIN stories s ON s.id=p.story_id WHERE s.last_seen_at>=? AND p.influential_count>0
        """,
        (since,),
    ):
        found.setdefault(row[0], {})["citations"] = float(row[1])
    limits = {
        **SIGNALS,
        "stars": ("GitHub stars gained", 15),
        "citations": ("influential citations", 5),
    }
    thresholds: dict[str, float] = {}
    for key, (_, minimum) in limits.items():
        values = sorted(m[key] for m in found.values() if key in m)
        thresholds[key] = max(minimum, values[int(0.8 * (len(values) - 1))]) if values else minimum
    result = {}
    for sid, signals in found.items():
        eligible = [k for k, value in signals.items() if value >= thresholds[k]]
        if eligible:
            key = max(eligible, key=lambda k: signals[k] / thresholds[k])
            result[sid] = f"{signals[key]:,.0f} {limits[key][0]}"
    return result


def daily_slots(conn: sqlite3.Connection, now: datetime, ids: list[int]) -> list[int]:
    day = local_day(now).isoformat()
    with transaction(conn):
        rows = list(
            conn.execute(
                "SELECT story_key FROM briefing_daily WHERE day=? ORDER BY position",
                (day,),
            )
        )
        selected = [int(row[0]) for row in rows]
        extra = [sid for sid in dict.fromkeys(ids) if sid not in selected][
            : max(0, DAILY_LIMIT - len(selected))
        ]
        conn.executemany(
            "INSERT INTO briefing_daily VALUES (?, ?, ?)",
            [(day, sid, pos) for pos, sid in enumerate(extra, start=len(selected))],
        )
    return selected + extra


def catch_up(conn: sqlite3.Connection, now: datetime) -> dict[str, Any] | None:
    with transaction(conn):
        since, end = repo.get_setting(conn, CATCH_START), repo.get_setting(conn, CATCH_END)
        saved = repo.get_setting(conn, LAST_VISIT)
        last = from_iso(saved) if saved else None
        now_iso = to_iso(now)
        if not (since and end) and last and (local_day(now) - local_day(last)).days >= 2:
            since, end = to_iso(last), now_iso
            repo.set_setting(conn, CATCH_START, since)
            repo.set_setting(conn, CATCH_END, end)
        if last is None or local_day(now) != local_day(last):
            repo.set_setting(conn, LAST_VISIT, now_iso)
    if not (since and end):
        return None
    scores = {
        row[0]: float(row[1])
        for row in conn.execute(
            """
            SELECT s.id, s.score FROM stories s LEFT JOIN user_state u ON u.story_id=s.id
            WHERE s.first_seen_at>? AND s.first_seen_at<=? AND u.read_at IS NULL
            ORDER BY s.score DESC, s.id LIMIT 100
            """,
            (since, end),
        )
    }
    return {"since": since, "cursor": end, "ids": list(scores), "scores": scores}


def mark_caught_up(conn: sqlite3.Connection, cursor: str) -> None:
    with transaction(conn):
        if not cursor or repo.get_setting(conn, CATCH_END) != cursor:
            raise ReaderError("Open Catch up again before marking it complete.")
        repo.set_setting(conn, CATCH_START, "")
        repo.set_setting(conn, CATCH_END, "")
        repo.set_setting(conn, LAST_VISIT, cursor)
