"""``paper_meta`` storage (migration 0003). All SQL for scholar metadata lives here.

Static fields (title, abstract, bibtex, authors...) are kept once found; counts are
refreshed every :data:`REFRESH_AFTER`; a paper the APIs do not know is not asked again for
:data:`MISS_TTL`.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta

from agentware.scholar.models import Link, PaperMeta
from agentware.store.db import transaction
from agentware.store.repo import _dt, _json, _ts

REFRESH_AFTER = timedelta(days=3)
MISS_TTL = timedelta(hours=24)


def _links(raw: str) -> list[Link]:
    try:
        rows = json.loads(raw)
    except ValueError:
        return []
    return [Link(str(r["name"]), str(r["url"])) for r in rows if isinstance(r, dict)]


def _row_to_meta(row: sqlite3.Row) -> PaperMeta:
    return PaperMeta(
        arxiv_id=row["arxiv_id"],
        story_id=row["story_id"],
        title=row["title"],
        authors=json.loads(row["authors"]),
        abstract=row["abstract"],
        tldr=row["tldr"],
        venue=row["venue"],
        year=row["year"],
        bibtex=row["bibtex"],
        code_url=row["code_url"],
        models=_links(row["models"]),
        datasets=_links(row["datasets"]),
        citation_count=row["citation_count"],
        influential_count=row["influential_count"],
        fetched_at=_dt(row["fetched_at"]),
        refreshed_at=_dt(row["refreshed_at"]),
        not_found_until=_dt(row["not_found_until"]),
    )


def get_paper(conn: sqlite3.Connection, arxiv_id: str) -> PaperMeta | None:
    row = conn.execute("SELECT * FROM paper_meta WHERE arxiv_id = ?", (arxiv_id,)).fetchone()
    return _row_to_meta(row) if row else None


def count_papers(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT COUNT(*) FROM paper_meta WHERE title != ''").fetchone()
    return int(row[0])


def upsert_paper(conn: sqlite3.Connection, meta: PaperMeta, now: datetime) -> None:
    """Insert or refresh a found paper. A missing new value never erases an old one."""
    with transaction(conn):
        conn.execute(
            """
            INSERT INTO paper_meta (arxiv_id, story_id, title, authors, abstract, tldr, venue,
                year, bibtex, code_url, models, datasets, citation_count, influential_count,
                fetched_at, refreshed_at, not_found_until)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)
            ON CONFLICT(arxiv_id) DO UPDATE SET
                story_id = COALESCE(excluded.story_id, story_id),
                title = CASE WHEN excluded.title != '' THEN excluded.title ELSE title END,
                authors = CASE WHEN excluded.authors != '[]' THEN excluded.authors ELSE authors END,
                abstract = COALESCE(excluded.abstract, abstract),
                tldr = COALESCE(excluded.tldr, tldr),
                venue = COALESCE(excluded.venue, venue),
                year = COALESCE(excluded.year, year),
                bibtex = COALESCE(excluded.bibtex, bibtex),
                code_url = COALESCE(excluded.code_url, code_url),
                models = CASE WHEN excluded.models != '[]' THEN excluded.models ELSE models END,
                datasets = CASE WHEN excluded.datasets != '[]'
                               THEN excluded.datasets ELSE datasets END,
                citation_count = COALESCE(excluded.citation_count, citation_count),
                influential_count = COALESCE(excluded.influential_count, influential_count),
                refreshed_at = excluded.refreshed_at,
                not_found_until = NULL
            """,
            (
                meta.arxiv_id,
                meta.story_id,
                meta.title,
                _json(meta.authors),
                meta.abstract,
                meta.tldr,
                meta.venue,
                meta.year,
                meta.bibtex,
                meta.code_url,
                _json([{"name": x.name, "url": x.url} for x in meta.models]),
                _json([{"name": x.name, "url": x.url} for x in meta.datasets]),
                meta.citation_count,
                meta.influential_count,
                _ts(now),
                _ts(now),
            ),
        )
        if meta.authors:
            conn.execute("DELETE FROM paper_authors WHERE arxiv_id = ?", (meta.arxiv_id,))
            conn.executemany(
                "INSERT INTO paper_authors (arxiv_id, author_id, name, position) VALUES (?,?,?,?)",
                [
                    (meta.arxiv_id, meta.author_ids[i] if i < len(meta.author_ids) else None, n, i)
                    for i, n in enumerate(meta.authors)
                ],
            )


def mark_not_found(
    conn: sqlite3.Connection, arxiv_id: str, story_id: int | None, now: datetime
) -> None:
    """Remember that the APIs do not know this paper yet, so it is not asked again today."""
    with transaction(conn):
        conn.execute(
            """
            INSERT INTO paper_meta (arxiv_id, story_id, title, fetched_at, not_found_until)
            VALUES (?, ?, '', ?, ?)
            ON CONFLICT(arxiv_id) DO UPDATE SET
                story_id = COALESCE(excluded.story_id, story_id),
                not_found_until = excluded.not_found_until
            """,
            (arxiv_id, story_id, _ts(now), _ts(now + MISS_TTL)),
        )


def papers_to_sync(
    conn: sqlite3.Connection, now: datetime, *, limit: int = 200
) -> list[tuple[str, int | None]]:
    """arXiv papers among the collected items that have no metadata yet or whose counts are
    older than :data:`REFRESH_AFTER`, newest first, skipping cached misses."""
    rows = conn.execute(
        """
        SELECT substr(r.entity_key, 7) AS wanted_id, MAX(si.story_id) AS story_id,
               MAX(r.fetched_at) AS seen
        FROM raw_items r
        LEFT JOIN story_items si ON si.raw_item_id = r.id
        LEFT JOIN paper_meta p ON p.arxiv_id = substr(r.entity_key, 7)
        WHERE r.entity_key LIKE 'arxiv:%'
          AND (p.arxiv_id IS NULL
               OR (p.not_found_until IS NULL AND (p.refreshed_at IS NULL OR p.refreshed_at < ?))
               OR p.not_found_until < ?)
        GROUP BY wanted_id
        ORDER BY seen DESC
        LIMIT ?
        """,
        (_ts(now - REFRESH_AFTER), _ts(now), limit),
    ).fetchall()
    wanted = [(str(r["wanted_id"]), r["story_id"]) for r in rows]
    # Papers the reader put in a thread are looked up too, collected or not.
    have = {w for w, _ in wanted}
    extra = conn.execute(
        """
        SELECT DISTINCT tp.arxiv_id FROM thread_papers tp
        LEFT JOIN paper_meta p ON p.arxiv_id = tp.arxiv_id
        WHERE p.arxiv_id IS NULL OR (p.title = '' AND p.not_found_until < ?)
        """,
        (_ts(now),),
    ).fetchall()
    mine = [(str(r[0]), None) for r in extra if str(r[0]) not in have]
    return (mine + wanted)[:limit]
