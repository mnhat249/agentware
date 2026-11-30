"""Local ideas and story backlinks, with snapshots for stories removed by retention."""

from __future__ import annotations

import sqlite3
import unicodedata
from datetime import datetime
from typing import Any

from agentware.learn.state import ReaderError, clean_text, story_info
from agentware.store.db import transaction
from agentware.timeutil import to_iso


def get(conn: sqlite3.Connection, idea_id: int) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM ideas WHERE id=?", (idea_id,)).fetchone()
    if row is None:
        raise ReaderError("This idea is no longer available.")
    links = [
        dict(link)
        for link in conn.execute(
            "SELECT story_key, story_id, title, url FROM idea_links "
            "WHERE idea_id=? ORDER BY story_key",
            (idea_id,),
        )
    ]
    return {**dict(row), "links": links}


def _fold(text: str) -> str:
    return unicodedata.normalize("NFKC", text).casefold()


def list_ideas(
    conn: sqlite3.Connection,
    query: str = "",
    offset: int = 0,
    story_id: int | None = None,
) -> dict[str, Any]:
    query = _fold(clean_text(query, 200, "a search query"))
    offset = max(0, offset)
    if story_id is None:
        rows = conn.execute("SELECT id, title, text FROM ideas ORDER BY updated_at DESC, id DESC")
    else:
        rows = conn.execute(
            """
            SELECT i.id, i.title, i.text FROM ideas i JOIN idea_links l ON l.idea_id=i.id
            WHERE l.story_id=? ORDER BY i.updated_at DESC, i.id DESC
            """,
            (story_id,),
        )
    ids = [r[0] for r in rows if not query or query in _fold(r[1] + "\n" + r[2])]
    batch = ids[offset : offset + 30]
    next_offset = offset + len(batch)
    return {
        "ideas": [get(conn, sid) for sid in batch],
        "next": next_offset if next_offset < len(ids) else None,
    }


def save(
    conn: sqlite3.Connection,
    idea_id: int | None,
    title: str,
    body: str,
    story_ids: list[int],
    now: datetime,
) -> dict[str, Any]:
    title = clean_text(title, 120, "a title", required=True)
    body = clean_text(body, 20_000, "the idea")
    ids = list(dict.fromkeys(story_ids))
    if len(ids) > 50:
        raise ReaderError("Link up to 50 stories to one idea.")
    stamp = to_iso(now)
    with transaction(conn):
        if idea_id is None:
            row = conn.execute(
                "INSERT INTO ideas(title,text,created_at,updated_at) VALUES (?,?,?,?) RETURNING id",
                (title, body, stamp, stamp),
            ).fetchone()
            idea_id = int(row[0])
            # Existing links retain the snapshot when the underlying story expires.
            current: dict[int, dict[str, Any]] = {}
        else:
            old = get(conn, idea_id)
            current = {link["story_key"]: link for link in old["links"]}
            conn.execute(
                "UPDATE ideas SET title=?, text=?, updated_at=? WHERE id=?",
                (title, body, stamp, idea_id),
            )
        conn.execute("DELETE FROM idea_links WHERE idea_id=?", (idea_id,))
        for sid in ids:
            if sid in current:
                link = current[sid]
                item = (idea_id, sid, link["story_id"], link["title"], link["url"])
            else:
                name, url = story_info(conn, sid)
                item = (idea_id, sid, sid, name, url)
            conn.execute("INSERT INTO idea_links VALUES (?, ?, ?, ?, ?)", item)
    return get(conn, idea_id)


def delete(conn: sqlite3.Connection, idea_id: int) -> None:
    with transaction(conn):
        conn.execute("DELETE FROM ideas WHERE id=?", (idea_id,))
