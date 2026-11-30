"""Research threads, followed authors and cached citation links (migrations 0003, 0006).

All SQL for these features lives here. Papers are identified by arXiv id.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from agentware.scholar.graph import Neighbor
from agentware.store.db import transaction
from agentware.store.repo import _dt, _json, _ts

LINKS_REFRESH = timedelta(days=7)


@dataclass(frozen=True)
class Thread:
    id: int
    name: str
    keywords: list[str]
    created_at: datetime
    seen_at: datetime | None


def _thread(row: sqlite3.Row) -> Thread:
    return Thread(
        id=row["id"],
        name=row["name"],
        keywords=list(json.loads(row["keywords"])),
        created_at=datetime.fromisoformat(row["created_at"]),
        seen_at=_dt(row["seen_at"]),
    )


def create_thread(conn: sqlite3.Connection, name: str, keywords: list[str], now: datetime) -> int:
    with transaction(conn):
        cur = conn.execute(
            "INSERT INTO threads (name, keywords, created_at) VALUES (?, ?, ?)",
            (name, _json(keywords), _ts(now)),
        )
    return int(cur.lastrowid or 0)


def list_threads(conn: sqlite3.Connection) -> list[Thread]:
    return [_thread(r) for r in conn.execute("SELECT * FROM threads ORDER BY created_at DESC, id")]


def get_thread(conn: sqlite3.Connection, thread_id: int) -> Thread | None:
    row = conn.execute("SELECT * FROM threads WHERE id = ?", (thread_id,)).fetchone()
    return _thread(row) if row else None


def delete_thread(conn: sqlite3.Connection, thread_id: int) -> None:
    with transaction(conn):
        conn.execute("DELETE FROM threads WHERE id = ?", (thread_id,))


def mark_seen(conn: sqlite3.Connection, thread_id: int, now: datetime) -> None:
    with transaction(conn):
        conn.execute("UPDATE threads SET seen_at = ? WHERE id = ?", (_ts(now), thread_id))


def add_paper(
    conn: sqlite3.Connection, thread_id: int, arxiv_id: str, *, seed: bool, now: datetime
) -> None:
    with transaction(conn):
        conn.execute(
            """
            INSERT INTO thread_papers (thread_id, arxiv_id, is_seed, added_at) VALUES (?, ?, ?, ?)
            ON CONFLICT(thread_id, arxiv_id) DO UPDATE SET is_seed = MAX(is_seed, excluded.is_seed)
            """,
            (thread_id, arxiv_id, int(seed), _ts(now)),
        )


def remove_paper(conn: sqlite3.Connection, thread_id: int, arxiv_id: str) -> None:
    with transaction(conn):
        conn.execute(
            "DELETE FROM thread_papers WHERE thread_id = ? AND arxiv_id = ?", (thread_id, arxiv_id)
        )


def thread_papers(conn: sqlite3.Connection, thread_id: int) -> list[dict[str, Any]]:
    """The reader's papers of a thread with whatever metadata is known so far."""
    rows = conn.execute(
        """
        SELECT tp.arxiv_id, tp.is_seed, p.title, p.abstract, p.story_id, p.year
        FROM thread_papers tp LEFT JOIN paper_meta p ON p.arxiv_id = tp.arxiv_id
        WHERE tp.thread_id = ? ORDER BY tp.is_seed DESC, tp.added_at, tp.arxiv_id
        """,
        (thread_id,),
    ).fetchall()
    return [
        {
            "arxiv_id": r["arxiv_id"],
            "seed": bool(r["is_seed"]),
            "title": r["title"] or "",
            "abstract": r["abstract"] or "",
            "story_id": r["story_id"],
            "year": r["year"],
        }
        for r in rows
    ]


def candidate_stories(
    conn: sqlite3.Connection, since: datetime, *, limit: int = 1500
) -> list[dict[str, Any]]:
    """Recent stories with the text a thread is matched against (title, feed text, intro)."""
    rows = conn.execute(
        """
        SELECT s.id, s.title, s.first_seen_at, s.score,
               COALESCE(sm.title_en, '') AS title_en, COALESCE(sm.intro, '') AS intro,
               COALESCE((SELECT r.text FROM story_items si JOIN raw_items r ON r.id = si.raw_item_id
                         WHERE si.story_id = s.id AND r.text != '' LIMIT 1), '') AS text
        FROM stories s LEFT JOIN summaries sm ON sm.story_id = s.id
        WHERE s.first_seen_at >= ? ORDER BY s.first_seen_at DESC LIMIT ?
        """,
        (_ts(since), limit),
    ).fetchall()
    return [dict(r) for r in rows]


# --- followed authors -------------------------------------------------------------------


def follow_author(conn: sqlite3.Connection, author_id: str, name: str, now: datetime) -> None:
    with transaction(conn):
        conn.execute(
            "INSERT OR IGNORE INTO followed_authors (author_id, name, followed_at) VALUES (?,?,?)",
            (author_id, name, _ts(now)),
        )


def unfollow_author(conn: sqlite3.Connection, author_id: str) -> None:
    with transaction(conn):
        conn.execute("DELETE FROM followed_authors WHERE author_id = ?", (author_id,))


def followed_authors(conn: sqlite3.Connection) -> list[dict[str, str]]:
    rows = conn.execute("SELECT author_id, name FROM followed_authors ORDER BY name").fetchall()
    return [{"id": r["author_id"], "name": r["name"]} for r in rows]


def authors_of(conn: sqlite3.Connection, arxiv_id: str) -> list[dict[str, Any]]:
    """Authors of a paper that Semantic Scholar gave an id, with whether they are followed."""
    rows = conn.execute(
        """
        SELECT a.author_id, a.name, f.author_id IS NOT NULL AS followed
        FROM paper_authors a LEFT JOIN followed_authors f ON f.author_id = a.author_id
        WHERE a.arxiv_id = ? ORDER BY a.position
        """,
        (arxiv_id,),
    ).fetchall()
    return [
        {"id": r["author_id"], "name": r["name"], "followed": bool(r["followed"])}
        for r in rows
        if r["author_id"]
    ]


def papers_by_followed_authors(
    conn: sqlite3.Connection, *, limit: int = 30
) -> list[dict[str, Any]]:
    """Newest known papers written by someone the reader follows."""
    rows = conn.execute(
        """
        SELECT p.arxiv_id, p.title, p.story_id, p.fetched_at,
               group_concat(DISTINCT f.name) AS who
        FROM paper_meta p
        JOIN paper_authors a ON a.arxiv_id = p.arxiv_id
        JOIN followed_authors f ON f.author_id = a.author_id
        WHERE p.title != '' AND p.fetched_at >= f.followed_at
        GROUP BY p.arxiv_id ORDER BY p.fetched_at DESC LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [
        {
            "arxiv_id": r["arxiv_id"],
            "title": r["title"],
            "story_id": r["story_id"],
            "who": str(r["who"]).split(","),
        }
        for r in rows
    ]


# --- citation links -------------------------------------------------------------------------


def save_links(
    conn: sqlite3.Connection,
    arxiv_id: str,
    direction: str,
    neighbors: list[Neighbor],
    now: datetime,
) -> None:
    with transaction(conn):
        conn.execute(
            "DELETE FROM paper_links WHERE arxiv_id = ? AND direction = ?", (arxiv_id, direction)
        )
        conn.executemany(
            "INSERT OR REPLACE INTO paper_links VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                (arxiv_id, direction, n.arxiv_id, n.title, n.year, int(n.influential), _ts(now))
                for n in neighbors
            ],
        )


def mark_links_fetched(conn: sqlite3.Connection, arxiv_id: str, now: datetime) -> None:
    with transaction(conn):
        conn.execute(
            "INSERT OR REPLACE INTO paper_links_fetched (arxiv_id, fetched_at) VALUES (?, ?)",
            (arxiv_id, _ts(now)),
        )


def links_for(conn: sqlite3.Connection, arxiv_id: str, direction: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT l.other_id, l.title, l.year, l.influential, p.story_id
        FROM paper_links l LEFT JOIN paper_meta p ON p.arxiv_id = l.other_id
        WHERE l.arxiv_id = ? AND l.direction = ?
        ORDER BY l.influential DESC, l.year DESC, l.title
        """,
        (arxiv_id, direction),
    ).fetchall()
    return [
        {
            "arxiv_id": r["other_id"],
            "title": r["title"],
            "year": r["year"],
            "influential": bool(r["influential"]),
            "story_id": r["story_id"],
        }
        for r in rows
    ]


def papers_needing_links(conn: sqlite3.Connection, now: datetime, *, limit: int) -> list[str]:
    """Papers in any thread whose references and citations were never fetched, or not for a
    week. Seeds first."""
    rows = conn.execute(
        """
        SELECT tp.arxiv_id FROM thread_papers tp
        LEFT JOIN paper_links_fetched f ON f.arxiv_id = tp.arxiv_id
        WHERE f.arxiv_id IS NULL OR f.fetched_at < ?
        GROUP BY tp.arxiv_id ORDER BY MAX(tp.is_seed) DESC, MIN(tp.added_at) LIMIT ?
        """,
        (_ts(now - LINKS_REFRESH), limit),
    ).fetchall()
    return [str(r[0]) for r in rows]


def scoop_candidates(
    conn: sqlite3.Connection, thread_id: int, *, minimum: int = 2
) -> list[dict[str, Any]]:
    """Papers (not yet in the thread) that cite at least ``minimum`` of the thread's seeds."""
    rows = conn.execute(
        """
        SELECT l.other_id, MIN(l.title) AS title, COUNT(DISTINCT l.arxiv_id) AS n, p.story_id
        FROM paper_links l
        JOIN thread_papers tp ON tp.arxiv_id = l.arxiv_id AND tp.thread_id = ? AND tp.is_seed = 1
        LEFT JOIN paper_meta p ON p.arxiv_id = l.other_id
        WHERE l.direction = 'citations'
          AND l.other_id NOT IN (SELECT arxiv_id FROM thread_papers WHERE thread_id = ?)
        GROUP BY l.other_id HAVING n >= ? ORDER BY n DESC, l.other_id
        """,
        (thread_id, thread_id, minimum),
    ).fetchall()
    return [
        {"arxiv_id": r["other_id"], "title": r["title"], "cites": r["n"], "story_id": r["story_id"]}
        for r in rows
    ]
