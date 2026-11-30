"""Takeaways, glossary review and one durable spaced-review session per day."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, time, timedelta
from typing import Any

from agentware.learn.state import ReaderError, clean_text, local_day, story_info
from agentware.notify.policy import _default_tz
from agentware.store.db import transaction
from agentware.timeutil import to_iso

LIMIT = 5
REMINDER = "reader.review_reminder"
GRADES = {"again", "hard", "good", "easy"}
_CARD_SQL = """
    SELECT c.id, c.kind, c.ref_id, c.due_at, c.interval_d, c.ease, c.revision, c.repetitions,
           g.term, g.explanation, t.story_title, t.cue, t.text, t.story_id
    FROM review_cards c
    LEFT JOIN glossary g ON c.kind='term' AND g.id=c.ref_id AND g.status!='rejected'
    LEFT JOIN takeaways t ON c.kind='takeaway' AND t.id=c.ref_id
"""
_EXISTS = "(g.id IS NOT NULL OR t.id IS NOT NULL)"


def paper_suggestion(conn: sqlite3.Connection, story_id: int) -> str | None:
    """Reuse validated paper-card text when Track 1 has installed its card table."""
    if not conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='paper_cards'"
    ).fetchone():
        return None
    row = conn.execute(
        """
        SELECT c.card FROM paper_cards c JOIN paper_meta p ON p.arxiv_id=c.arxiv_id
        WHERE p.story_id=? ORDER BY c.created_at DESC LIMIT 1
        """,
        (story_id,),
    ).fetchone()
    if row is None:
        return None
    try:
        data = json.loads(row[0])
    except ValueError:
        return None
    fields = data.get("fields") if isinstance(data, dict) else None
    if not isinstance(fields, dict):
        return None
    for name in ("results", "method", "problem"):
        field = fields.get(name)
        if isinstance(field, dict) and isinstance(field.get("text"), str) and field.get("quote"):
            return str(field["text"])[:600]
    return None


def takeaways(conn: sqlite3.Connection, story_id: int | None = None) -> list[dict[str, Any]]:
    query = "SELECT * FROM takeaways"
    args: tuple[int, ...] = ()
    if story_id is not None:
        query += " WHERE story_id=?"
        args = (story_id,)
    return [dict(r) for r in conn.execute(query + " ORDER BY id", args)]


def save_takeaway(
    conn: sqlite3.Connection,
    story_id: int | None,
    takeaway_id: int | None,
    text: str,
    cue: str,
    now: datetime,
) -> list[dict[str, Any]]:
    text = clean_text(text, 600, "a takeaway", required=True)
    cue = clean_text(cue, 160, "a question")
    with transaction(conn):
        if takeaway_id is None:
            if story_id is None:
                raise ReaderError("Open a story before adding a takeaway.")
            title, url = story_info(conn, story_id)
            count = conn.execute(
                "SELECT count(*) FROM takeaways WHERE story_id=?",
                (story_id,),
            ).fetchone()[0]
            if count >= 3:
                raise ReaderError("Each story can have up to three takeaways.")
            row = conn.execute(
                """
                INSERT INTO takeaways(story_id, text, cue, story_title, story_url, created_at)
                VALUES (?, ?, ?, ?, ?, ?) RETURNING id
                """,
                (story_id, text, cue, title, url, to_iso(now)),
            ).fetchone()
            tid = int(row[0])
            _ensure_card(conn, "takeaway", tid, now)
        else:
            updated = conn.execute(
                "UPDATE takeaways SET text=?, cue=? WHERE id=? AND story_id IS ?",
                (text, cue, takeaway_id, story_id),
            )
            if updated.rowcount != 1:
                raise ReaderError("This takeaway is no longer available.")
    return takeaways(conn, story_id)


def delete_takeaway(conn: sqlite3.Connection, takeaway_id: int) -> None:
    with transaction(conn):
        conn.execute("DELETE FROM takeaways WHERE id=?", (takeaway_id,))
        conn.execute("DELETE FROM review_cards WHERE kind='takeaway' AND ref_id=?", (takeaway_id,))


def _ensure_card(conn: sqlite3.Connection, kind: str, ref_id: int, now: datetime) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO review_cards(kind, ref_id, due_at) VALUES (?, ?, ?)",
        (kind, ref_id, to_iso(now)),
    )


def record_term_open(conn: sqlite3.Connection, term_id: int, now: datetime) -> None:
    with transaction(conn):
        term = conn.execute("SELECT status FROM glossary WHERE id=?", (term_id,)).fetchone()
        if term and term[0] != "rejected":
            _ensure_card(conn, "term", term_id, now)


def _due(conn: sqlite3.Connection, now: datetime) -> list[sqlite3.Row]:
    return list(
        conn.execute(
            _CARD_SQL + f" WHERE {_EXISTS} AND c.due_at<=? ORDER BY c.due_at, c.id LIMIT 100",
            (to_iso(now),),
        )
    )


def has_due(conn: sqlite3.Connection, now: datetime) -> bool:
    return bool(_due(conn, now))


def daily(conn: sqlite3.Connection, now: datetime) -> dict[str, Any]:
    day = local_day(now).isoformat()
    with transaction(conn):
        slots = list(
            conn.execute(
                "SELECT * FROM review_daily WHERE day=? ORDER BY position",
                (day,),
            )
        )
        selected = {r["card_id"] for r in slots}
        candidates = [r for r in _due(conn, now) if r["id"] not in selected]
        if not slots and candidates:
            first = candidates[0]["kind"]
            other = next((r for r in candidates if r["kind"] != first), None)
            if other is not None:
                primary = candidates[:1]
                candidates = [*primary, other, *(r for r in candidates[1:] if r != other)]
        overflow = candidates[: max(0, LIMIT - len(slots))]
        conn.executemany(
            "INSERT INTO review_daily(day, card_id, position) VALUES (?, ?, ?)",
            [(day, row["id"], pos) for pos, row in enumerate(overflow, start=len(slots))],
        )
        rows = list(
            conn.execute(
                _CARD_SQL
                + f"""
            JOIN review_daily d ON d.card_id=c.id
            WHERE {_EXISTS} AND d.day=? AND d.grade IS NULL ORDER BY d.position
            """,
                (day,),
            )
        )
        done = sum(r["grade"] is not None for r in slots)
    return {
        "day": day,
        "done": done,
        "total": len(slots) + len(overflow),
        "cards": [
            {
                "id": r["id"],
                "kind": r["kind"],
                "revision": r["revision"],
                "question": r["term"]
                or r["cue"]
                or (f"Recall takeaway #{r['ref_id']} from {r['story_title'] or 'this story'}"),
                "answer": r["explanation"] or r["text"],
                "story_id": r["story_id"],
            }
            for r in rows
        ],
    }


def _schedule(card: sqlite3.Row, grade: str) -> tuple[int, float, int]:
    interval, ease, repetitions = card["interval_d"], card["ease"], card["repetitions"]
    if grade == "again":
        return 1, max(1.3, ease - 0.2), 0
    good = 1 if repetitions == 0 else 6 if repetitions == 1 else round(interval * ease)
    if grade == "hard":
        return max(1, min(365, round(good * 0.65))), max(1.3, ease - 0.15), repetitions + 1
    if grade == "easy":
        return min(365, max(3, round(good * 1.35))), min(3.0, ease + 0.15), repetitions + 1
    return min(365, good), ease, repetitions + 1


def rate(
    conn: sqlite3.Connection,
    card_id: int,
    revision: int,
    grade: str,
    day: str,
    now: datetime,
) -> dict[str, Any]:
    if grade not in GRADES:
        raise ReaderError("Choose a review grade.")
    if day != local_day(now).isoformat():
        raise ReaderError("A new review day has started. Refresh today's cards.")
    with transaction(conn):
        slot = conn.execute(
            "SELECT grade FROM review_daily WHERE day=? AND card_id=?",
            (day, card_id),
        ).fetchone()
        if not slot:
            raise ReaderError("Open today's review before grading.")
        if slot[0] is not None:
            return daily(conn, now)
        card = conn.execute(_CARD_SQL + f" WHERE {_EXISTS} AND c.id=?", (card_id,)).fetchone()
        if not card or card["revision"] != revision:
            raise ReaderError("This card changed. Refresh today's review.")
        interval, ease, repetitions = _schedule(card, grade)
        date_due = local_day(now) + timedelta(days=interval)
        due = datetime.combine(date_due, time.min, _default_tz())
        conn.execute(
            """
            UPDATE review_cards
            SET interval_d=?, ease=?, repetitions=?, due_at=?, revision=revision+1
            WHERE id=?
            """,
            (interval, ease, repetitions, to_iso(due), card_id),
        )
        conn.execute(
            "UPDATE review_daily SET grade=? WHERE day=? AND card_id=?",
            (grade, day, card_id),
        )
    return daily(conn, now)
