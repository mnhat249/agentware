"""``paper_cards`` storage (migration 0005) and the glossary terms a paper card builds on."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from typing import Any

from agentware.store.db import transaction
from agentware.store.repo import _json, _ts

MIN_ABSTRACT_CHARS = 200


def get_card(conn: sqlite3.Connection, arxiv_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT card, model FROM paper_cards WHERE arxiv_id = ?", (arxiv_id,)
    ).fetchone()
    if row is None:
        return None
    card = dict(json.loads(row["card"]))
    card["model"] = row["model"]
    return card


def save_card(
    conn: sqlite3.Connection, arxiv_id: str, card: dict[str, Any], *, model: str, now: datetime
) -> None:
    with transaction(conn):
        conn.execute(
            """
            INSERT INTO paper_cards (arxiv_id, card, model, created_at) VALUES (?, ?, ?, ?)
            ON CONFLICT(arxiv_id) DO UPDATE SET
                card = excluded.card, model = excluded.model, created_at = excluded.created_at
            """,
            (arxiv_id, _json(card), model, _ts(now)),
        )


def cards_written_since(conn: sqlite3.Connection, since: datetime) -> int:
    row = conn.execute(
        "SELECT COUNT(*) FROM paper_cards WHERE created_at >= ?", (_ts(since),)
    ).fetchone()
    return int(row[0])


def papers_needing_card(conn: sqlite3.Connection, *, limit: int) -> list[tuple[str, str, str]]:
    """``(arxiv_id, title, abstract)`` of papers with an abstract and no card, best story
    first. Papers without a story come last."""
    rows = conn.execute(
        """
        SELECT p.arxiv_id, p.title, p.abstract
        FROM paper_meta p
        LEFT JOIN stories s ON s.id = p.story_id
        LEFT JOIN paper_cards c ON c.arxiv_id = p.arxiv_id
        WHERE c.arxiv_id IS NULL AND p.title != '' AND length(p.abstract) >= ?
        ORDER BY s.score DESC NULLS LAST, p.fetched_at DESC
        LIMIT ?
        """,
        (MIN_ABSTRACT_CHARS, limit),
    ).fetchall()
    return [(r["arxiv_id"], r["title"], r["abstract"]) for r in rows]


def paper_for_story(conn: sqlite3.Connection, story_id: int) -> str | None:
    row = conn.execute(
        "SELECT arxiv_id FROM paper_meta WHERE story_id = ? AND title != ''"
        " ORDER BY arxiv_id LIMIT 1",
        (story_id,),
    ).fetchone()
    return str(row[0]) if row else None


def prerequisites(
    conn: sqlite3.Connection, story_id: int, *, limit: int = 5
) -> list[dict[str, Any]]:
    """Glossary terms mentioned by the story, most widely used (most basic) first."""
    rows = conn.execute(
        """
        SELECT g.id, g.term, g.expansion, g.explanation
        FROM glossary_mentions m JOIN glossary g ON g.id = m.term_id
        WHERE m.story_id = ? AND g.status IN ('curated', 'approved', 'auto')
        ORDER BY g.mention_count DESC, g.term
        LIMIT ?
        """,
        (story_id, limit),
    ).fetchall()
    return [
        {"id": r["id"], "term": r["term"], "expansion": r["expansion"], "meaning": r["explanation"]}
        for r in rows
    ]
