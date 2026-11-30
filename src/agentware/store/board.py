"""Related-work board storage (migration 0007) and paper lookups for exports."""

from __future__ import annotations

import sqlite3
from typing import Any

from agentware.scholar.models import PaperMeta
from agentware.store import paper_cards, papers
from agentware.store.db import transaction


def add_claim(conn: sqlite3.Connection, thread_id: int, text: str) -> int:
    with transaction(conn):
        row = conn.execute(
            "SELECT COALESCE(MAX(position), 0) + 1 FROM board_claims WHERE thread_id = ?",
            (thread_id,),
        ).fetchone()
        cur = conn.execute(
            "INSERT INTO board_claims (thread_id, text, position) VALUES (?, ?, ?)",
            (thread_id, text, row[0]),
        )
    return int(cur.lastrowid or 0)


def delete_claim(conn: sqlite3.Connection, claim_id: int) -> None:
    with transaction(conn):
        conn.execute("DELETE FROM board_claims WHERE id = ?", (claim_id,))


def claim_thread(conn: sqlite3.Connection, claim_id: int) -> int | None:
    row = conn.execute("SELECT thread_id FROM board_claims WHERE id = ?", (claim_id,)).fetchone()
    return int(row[0]) if row else None


def set_assigned(conn: sqlite3.Connection, claim_id: int, arxiv_id: str, on: bool) -> None:
    with transaction(conn):
        if on:
            conn.execute(
                "INSERT OR IGNORE INTO board_claim_papers (claim_id, arxiv_id) VALUES (?, ?)",
                (claim_id, arxiv_id),
            )
        else:
            conn.execute(
                "DELETE FROM board_claim_papers WHERE claim_id = ? AND arxiv_id = ?",
                (claim_id, arxiv_id),
            )


def claims(conn: sqlite3.Connection, thread_id: int) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for row in conn.execute(
        "SELECT id, text FROM board_claims WHERE thread_id = ? ORDER BY position, id", (thread_id,)
    ):
        ids = [
            str(r[0])
            for r in conn.execute(
                "SELECT arxiv_id FROM board_claim_papers WHERE claim_id = ? ORDER BY arxiv_id",
                (row["id"],),
            )
        ]
        out.append({"id": row["id"], "text": row["text"], "papers": ids})
    return out


def metas(conn: sqlite3.Connection, arxiv_ids: list[str]) -> list[PaperMeta]:
    """Known metadata for these papers (unknown ids are skipped)."""
    found = (papers.get_paper(conn, i) for i in dict.fromkeys(arxiv_ids))
    return [m for m in found if m is not None and m.title]


def saved_paper_ids(conn: sqlite3.Connection) -> list[str]:
    rows = conn.execute(
        """
        SELECT p.arxiv_id FROM paper_meta p JOIN user_state u ON u.story_id = p.story_id
        WHERE u.saved_at IS NOT NULL AND p.title != '' ORDER BY p.arxiv_id
        """
    ).fetchall()
    return [str(r[0]) for r in rows]


def paper_ids_for_stories(conn: sqlite3.Connection, story_ids: list[int]) -> list[str]:
    found = (paper_cards.paper_for_story(conn, sid) for sid in story_ids)
    return [i for i in found if i is not None]


def comparable(conn: sqlite3.Connection, *, limit: int = 200) -> list[dict[str, Any]]:
    """One paper per story (the one :func:`paper_cards.paper_for_story` picks), newest first."""
    rows = conn.execute(
        """
        SELECT story_id, title, year, MIN(arxiv_id) FROM paper_meta
        WHERE story_id IS NOT NULL AND title != ''
        GROUP BY story_id ORDER BY MAX(fetched_at) DESC LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [{"story_id": r["story_id"], "title": r["title"], "year": r["year"]} for r in rows]
