"""Typed repository functions. All SQL in Agentware lives in this package."""

from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from agentware.models import (
    DropReason,
    Field,
    FieldsSource,
    GlossaryTerm,
    RawItem,
    RunRecord,
    RunStatus,
    SourceState,
    SourceStatus,
    Story,
    StoryLabel,
    StorySource,
    Summary,
    SummaryStatus,
    TermStatus,
    UserState,
)
from agentware.store.db import transaction
from agentware.timeutil import from_iso, to_iso


@dataclass(frozen=True)
class HttpCacheEntry:
    url: str
    etag: str | None
    last_modified: str | None
    fetched_at: datetime


# --- conversion helpers -------------------------------------------------------------


def _ts(value: datetime | None) -> str | None:
    return to_iso(value) if value is not None else None


def _dt(value: str | None) -> datetime | None:
    return from_iso(value) if value else None


def _req_dt(value: str) -> datetime:
    return from_iso(value)


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def _row_to_raw_item(row: sqlite3.Row) -> RawItem:
    return RawItem(
        id=row["id"],
        source_id=row["source_id"],
        external_id=row["external_id"],
        url=row["url"],
        canonical_url=row["canonical_url"],
        entity_key=row["entity_key"],
        discussion_url=row["discussion_url"],
        title=row["title"],
        text=row["text"],
        author=row["author"],
        published_at=_dt(row["published_at"]),
        date_is_estimated=bool(row["date_is_estimated"]),
        metric_name=row["metric_name"],
        metric_value=row["metric_value"],
        fetched_at=_req_dt(row["fetched_at"]),
        source_tags=json.loads(row["source_tags"]),
        drop_reason=DropReason(row["drop_reason"]) if row["drop_reason"] else None,
        probation_until=_dt(row["probation_until"]),
    )


def _row_to_story(row: sqlite3.Row) -> Story:
    return Story(
        id=row["id"],
        title=row["title"],
        first_seen_at=_req_dt(row["first_seen_at"]),
        last_seen_at=_req_dt(row["last_seen_at"]),
        score=row["score"],
        label=StoryLabel(row["label"]),
        importance=row["importance"],
        topics=json.loads(row["topics"]),
        fields=[Field(v) for v in json.loads(row["fields"])],
        fields_source=FieldsSource(row["fields_source"]) if row["fields_source"] else None,
    )


def _row_to_source(row: sqlite3.Row) -> SourceStatus:
    return SourceStatus(
        source_id=row["id"],
        kind=row["kind"],
        name=row["name"],
        enabled=bool(row["enabled"]),
        interval_min=row["interval_min"],
        state=SourceState(row["state"]),
        fail_count=row["fail_count"],
        paused_until=_dt(row["paused_until"]),
        last_ok_at=_dt(row["last_ok_at"]),
        last_error=row["last_error"],
        last_item_count=row["last_item_count"],
    )


def _row_to_run(row: sqlite3.Row) -> RunRecord:
    return RunRecord(
        id=row["id"],
        started_at=_req_dt(row["started_at"]),
        finished_at=_dt(row["finished_at"]),
        status=RunStatus(row["status"]),
        trace_file=row["trace_file"],
        counts=json.loads(row["counts"]),
    )


# --- sources ------------------------------------------------------------------------


def upsert_source(
    conn: sqlite3.Connection,
    *,
    source_id: str,
    kind: str,
    name: str,
    enabled: bool = True,
    interval_min: int = 60,
) -> SourceStatus:
    """Register a source, or update its configuration. Health fields are kept."""
    with transaction(conn):
        conn.execute(
            """
            INSERT INTO sources (id, kind, name, enabled, interval_min)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                kind = excluded.kind,
                name = excluded.name,
                enabled = excluded.enabled,
                interval_min = excluded.interval_min
            """,
            (source_id, kind, name, int(enabled), interval_min),
        )
    status = get_source_status(conn, source_id)
    assert status is not None
    return status


def get_source_status(conn: sqlite3.Connection, source_id: str) -> SourceStatus | None:
    row = conn.execute("SELECT * FROM sources WHERE id = ?", (source_id,)).fetchone()
    return _row_to_source(row) if row else None


def list_source_statuses(conn: sqlite3.Connection) -> list[SourceStatus]:
    rows = conn.execute("SELECT * FROM sources ORDER BY kind, name").fetchall()
    return [_row_to_source(r) for r in rows]


def record_source_result(
    conn: sqlite3.Connection,
    source_id: str,
    *,
    ok: bool,
    at: datetime,
    item_count: int = 0,
    error: str | None = None,
    paused_until: datetime | None = None,
    note: str | None = None,
    keep_note: bool = False,
) -> SourceStatus:
    """Record one fetch outcome. The circuit-breaker policy (when to pause) is the caller's.

    On success, ``note`` (e.g. "moved to <url>" or "stale") is kept in ``last_error`` so
    status can show it; a success without a note clears it, unless ``keep_note`` is set
    (a 304 carries no new information, so the previous note stays).
    """
    if get_source_status(conn, source_id) is None:
        raise KeyError(f"unknown source: {source_id}")
    with transaction(conn):
        if ok:
            conn.execute(
                """
                UPDATE sources SET state = 'ok', fail_count = 0, paused_until = NULL,
                    last_ok_at = ?, last_item_count = ?,
                    last_error = CASE WHEN ? THEN last_error ELSE ? END
                WHERE id = ?
                """,
                (_ts(at), item_count, int(keep_note and note is None), note, source_id),
            )
        else:
            state = SourceState.PAUSED if paused_until is not None else SourceState.ERROR
            conn.execute(
                """
                UPDATE sources SET state = ?, fail_count = fail_count + 1,
                    paused_until = ?, last_error = ?
                WHERE id = ?
                """,
                (state.value, _ts(paused_until), error or "unknown error", source_id),
            )
    status = get_source_status(conn, source_id)
    assert status is not None
    return status


# --- raw items ----------------------------------------------------------------------


def upsert_raw_item(conn: sqlite3.Connection, item: RawItem) -> int:
    """Insert or refresh an item keyed by (source_id, external_id). Returns its id.

    A refresh updates content and metrics but keeps ``drop_reason`` and
    ``probation_until`` (those belong to the pipeline, see :func:`set_item_disposition`).
    """
    with transaction(conn):
        row = conn.execute(
            """
            INSERT INTO raw_items (
                source_id, external_id, url, canonical_url, entity_key, discussion_url,
                title, text, author, published_at, date_is_estimated, metric_name,
                metric_value, source_tags, fetched_at, drop_reason, probation_until
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(source_id, external_id) DO UPDATE SET
                url = excluded.url,
                canonical_url = COALESCE(excluded.canonical_url, raw_items.canonical_url),
                entity_key = COALESCE(excluded.entity_key, raw_items.entity_key),
                discussion_url = COALESCE(excluded.discussion_url, raw_items.discussion_url),
                title = excluded.title,
                text = excluded.text,
                author = excluded.author,
                published_at = CASE
                    WHEN excluded.date_is_estimated = 1 AND raw_items.published_at IS NOT NULL
                    THEN raw_items.published_at ELSE excluded.published_at END,
                date_is_estimated = CASE
                    WHEN excluded.date_is_estimated = 1 AND raw_items.published_at IS NOT NULL
                    THEN raw_items.date_is_estimated ELSE excluded.date_is_estimated END,
                metric_name = excluded.metric_name,
                metric_value = excluded.metric_value,
                source_tags = excluded.source_tags,
                fetched_at = excluded.fetched_at
            RETURNING id
            """,
            (
                item.source_id,
                item.external_id,
                item.url,
                item.canonical_url,
                item.entity_key,
                item.discussion_url,
                item.title,
                item.text,
                item.author,
                _ts(item.published_at),
                int(item.date_is_estimated),
                item.metric_name,
                item.metric_value,
                _json(item.source_tags),
                _ts(item.fetched_at),
                item.drop_reason.value if item.drop_reason else None,
                _ts(item.probation_until),
            ),
        ).fetchone()
    return int(row[0])


def get_raw_item(conn: sqlite3.Connection, item_id: int) -> RawItem | None:
    row = conn.execute("SELECT * FROM raw_items WHERE id = ?", (item_id,)).fetchone()
    return _row_to_raw_item(row) if row else None


def set_item_disposition(
    conn: sqlite3.Connection,
    item_id: int,
    *,
    drop_reason: DropReason | None,
    probation_until: datetime | None = None,
) -> None:
    with transaction(conn):
        conn.execute(
            "UPDATE raw_items SET drop_reason = ?, probation_until = ? WHERE id = ?",
            (drop_reason.value if drop_reason else None, _ts(probation_until), item_id),
        )


def list_story_items(conn: sqlite3.Connection, story_id: int) -> list[RawItem]:
    rows = conn.execute(
        """
        SELECT r.* FROM raw_items r JOIN story_items si ON si.raw_item_id = r.id
        WHERE si.story_id = ? ORDER BY r.fetched_at, r.id
        """,
        (story_id,),
    ).fetchall()
    return [_row_to_raw_item(r) for r in rows]


# --- stories ------------------------------------------------------------------------


def create_story(conn: sqlite3.Connection, story: Story) -> int:
    with transaction(conn):
        row = conn.execute(
            """
            INSERT INTO stories (title, first_seen_at, last_seen_at, score, label,
                                 importance, topics, fields, fields_source)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            RETURNING id
            """,
            (
                story.title,
                _ts(story.first_seen_at),
                _ts(story.last_seen_at),
                story.score,
                story.label.value,
                story.importance,
                _json(story.topics),
                _json([f.value for f in story.fields]),
                story.fields_source.value if story.fields_source else None,
            ),
        ).fetchone()
    return int(row[0])


def update_story(conn: sqlite3.Connection, story: Story) -> None:
    """Write every mutable column of an existing story (title, score, label, fields...)."""
    if story.id is None:
        raise ValueError("update_story needs a story with an id")
    with transaction(conn):
        cur = conn.execute(
            """
            UPDATE stories SET title = ?, first_seen_at = ?, last_seen_at = ?, score = ?,
                label = ?, importance = ?, topics = ?, fields = ?, fields_source = ?
            WHERE id = ?
            """,
            (
                story.title,
                _ts(story.first_seen_at),
                _ts(story.last_seen_at),
                story.score,
                story.label.value,
                story.importance,
                _json(story.topics),
                _json([f.value for f in story.fields]),
                story.fields_source.value if story.fields_source else None,
                story.id,
            ),
        )
        if cur.rowcount == 0:
            raise KeyError(f"unknown story: {story.id}")


def get_story(conn: sqlite3.Connection, story_id: int) -> Story | None:
    row = conn.execute("SELECT * FROM stories WHERE id = ?", (story_id,)).fetchone()
    return _row_to_story(row) if row else None


def get_story_by_key(conn: sqlite3.Connection, key: str) -> Story | None:
    """Find the story holding an item whose entity key or canonical URL equals ``key``."""
    row = conn.execute(
        """
        SELECT s.* FROM stories s
        JOIN story_items si ON si.story_id = s.id
        JOIN raw_items r ON r.id = si.raw_item_id
        WHERE r.entity_key = ? OR r.canonical_url = ?
        ORDER BY s.last_seen_at DESC
        LIMIT 1
        """,
        (key, key),
    ).fetchone()
    return _row_to_story(row) if row else None


def attach_item_to_story(
    conn: sqlite3.Connection, story_id: int, raw_item_id: int, *, seen_at: datetime
) -> None:
    """Add an item to a story's cluster and record its source (and links) as 'seen in'."""
    item = get_raw_item(conn, raw_item_id)
    if item is None:
        raise KeyError(f"unknown raw item: {raw_item_id}")
    with transaction(conn):
        existing = conn.execute(
            "SELECT story_id FROM story_items WHERE raw_item_id = ?", (raw_item_id,)
        ).fetchone()
        if existing is not None:
            if existing[0] == story_id:
                return
            raise ValueError(f"raw item {raw_item_id} already belongs to story {existing[0]}")
        conn.execute(
            "INSERT INTO story_items (story_id, raw_item_id) VALUES (?, ?)",
            (story_id, raw_item_id),
        )
        for url in (item.url, item.discussion_url):
            if url:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO story_sources (story_id, source_id, url, first_seen_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (story_id, item.source_id, url, _ts(seen_at)),
                )
        conn.execute(
            "UPDATE stories SET last_seen_at = MAX(last_seen_at, ?) WHERE id = ?",
            (_ts(seen_at), story_id),
        )


def list_story_sources(conn: sqlite3.Connection, story_id: int) -> list[StorySource]:
    rows = conn.execute(
        "SELECT * FROM story_sources WHERE story_id = ? ORDER BY first_seen_at, source_id",
        (story_id,),
    ).fetchall()
    return [
        StorySource(
            story_id=r["story_id"],
            source_id=r["source_id"],
            url=r["url"],
            first_seen_at=_req_dt(r["first_seen_at"]),
        )
        for r in rows
    ]


# --- summaries ----------------------------------------------------------------------


def set_summary(conn: sqlite3.Connection, summary: Summary) -> None:
    with transaction(conn):
        conn.execute(
            """
            INSERT INTO summaries (story_id, status, reason, title_en, intro, whats_new,
                                   what_for, model, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(story_id) DO UPDATE SET
                status = excluded.status, reason = excluded.reason,
                title_en = excluded.title_en, intro = excluded.intro,
                whats_new = excluded.whats_new, what_for = excluded.what_for,
                model = excluded.model, created_at = excluded.created_at
            """,
            (
                summary.story_id,
                summary.status.value,
                summary.reason,
                summary.title_en,
                summary.intro,
                summary.whats_new,
                summary.what_for,
                summary.model,
                _ts(summary.created_at),
            ),
        )


def get_summary(conn: sqlite3.Connection, story_id: int) -> Summary | None:
    row = conn.execute("SELECT * FROM summaries WHERE story_id = ?", (story_id,)).fetchone()
    if row is None:
        return None
    return Summary(
        story_id=row["story_id"],
        status=SummaryStatus(row["status"]),
        reason=row["reason"],
        title_en=row["title_en"],
        intro=row["intro"],
        whats_new=row["whats_new"],
        what_for=row["what_for"],
        model=row["model"],
        created_at=_req_dt(row["created_at"]),
    )


# --- user state ---------------------------------------------------------------------


def get_user_state(conn: sqlite3.Connection, story_id: int) -> UserState:
    row = conn.execute("SELECT * FROM user_state WHERE story_id = ?", (story_id,)).fetchone()
    if row is None:
        return UserState(story_id=story_id)
    return UserState(story_id=story_id, read_at=_dt(row["read_at"]), saved_at=_dt(row["saved_at"]))


def mark_read(conn: sqlite3.Connection, story_id: int, *, at: datetime) -> None:
    with transaction(conn):
        conn.execute(
            """
            INSERT INTO user_state (story_id, read_at) VALUES (?, ?)
            ON CONFLICT(story_id) DO UPDATE SET read_at = excluded.read_at
            """,
            (story_id, _ts(at)),
        )


def mark_unread(conn: sqlite3.Connection, story_id: int) -> None:
    with transaction(conn):
        conn.execute("UPDATE user_state SET read_at = NULL WHERE story_id = ?", (story_id,))


def toggle_saved(conn: sqlite3.Connection, story_id: int, *, at: datetime) -> bool:
    """Flip the saved flag. Returns True when the story is now saved."""
    with transaction(conn):
        current = get_user_state(conn, story_id)
        new_value = None if current.saved_at else _ts(at)
        conn.execute(
            """
            INSERT INTO user_state (story_id, saved_at) VALUES (?, ?)
            ON CONFLICT(story_id) DO UPDATE SET saved_at = excluded.saved_at
            """,
            (story_id, new_value),
        )
    return new_value is not None


# --- tombstones ---------------------------------------------------------------------


def add_tombstone(conn: sqlite3.Connection, fingerprint: str, *, at: datetime) -> None:
    with transaction(conn):
        conn.execute(
            "INSERT OR IGNORE INTO tombstones (fingerprint, deleted_at) VALUES (?, ?)",
            (fingerprint, _ts(at)),
        )


def is_tombstoned(conn: sqlite3.Connection, fingerprint: str) -> bool:
    row = conn.execute("SELECT 1 FROM tombstones WHERE fingerprint = ?", (fingerprint,)).fetchone()
    return row is not None


# --- pipeline queries (S03) ---------------------------------------------------------


@dataclass(frozen=True)
class StoryCandidate:
    """A recent story the dedupe step may attach an item to."""

    story_id: int
    title: str
    first_seen_at: datetime
    entity_keys: frozenset[str]
    titles: tuple[str, ...]


@dataclass(frozen=True)
class RankingRow:
    """One item of a recent story, with what ranking needs."""

    story_id: int
    source_id: str
    kind: str
    metric_value: float | None
    published_at: datetime | None
    first_seen_at: datetime
    importance: int | None


def set_item_keys(
    conn: sqlite3.Connection, item_id: int, *, canonical_url: str | None, entity_key: str | None
) -> None:
    with transaction(conn):
        conn.execute(
            "UPDATE raw_items SET canonical_url = ?, entity_key = ? WHERE id = ?",
            (canonical_url, entity_key, item_id),
        )


def touch_story(conn: sqlite3.Connection, story_id: int, *, at: datetime) -> None:
    """A source served this story again: move ``last_seen_at`` forward."""
    with transaction(conn):
        conn.execute(
            "UPDATE stories SET last_seen_at = MAX(last_seen_at, ?) WHERE id = ?",
            (_ts(at), story_id),
        )


def detach_item(conn: sqlite3.Connection, raw_item_id: int) -> int | None:
    """Remove an item from its story (and that story's source link); delete the story if it
    is left empty. Returns the story id it was in."""
    story_id = story_id_for_item(conn, raw_item_id)
    item = get_raw_item(conn, raw_item_id)
    if story_id is None or item is None:
        return None
    with transaction(conn):
        conn.execute("DELETE FROM story_items WHERE raw_item_id = ?", (raw_item_id,))
        for url in (item.url, item.discussion_url):
            if url:
                conn.execute(
                    "DELETE FROM story_sources WHERE story_id = ? AND source_id = ? AND url = ?",
                    (story_id, item.source_id, url),
                )
        left = conn.execute(
            "SELECT count(*) FROM story_items WHERE story_id = ?", (story_id,)
        ).fetchone()[0]
        if left == 0:
            conn.execute("DELETE FROM stories WHERE id = ?", (story_id,))
    return story_id


def story_id_for_item(conn: sqlite3.Connection, raw_item_id: int) -> int | None:
    row = conn.execute(
        "SELECT story_id FROM story_items WHERE raw_item_id = ?", (raw_item_id,)
    ).fetchone()
    return int(row[0]) if row else None


def find_story_by_url(conn: sqlite3.Connection, canonical_url: str) -> int | None:
    row = conn.execute(
        """
        SELECT si.story_id FROM story_items si JOIN raw_items r ON r.id = si.raw_item_id
        WHERE r.canonical_url = ? ORDER BY si.story_id DESC LIMIT 1
        """,
        (canonical_url,),
    ).fetchone()
    return int(row[0]) if row else None


def find_story_by_entity_key(conn: sqlite3.Connection, entity_key: str) -> int | None:
    row = conn.execute(
        """
        SELECT si.story_id FROM story_items si JOIN raw_items r ON r.id = si.raw_item_id
        WHERE r.entity_key = ? ORDER BY si.story_id DESC LIMIT 1
        """,
        (entity_key,),
    ).fetchone()
    return int(row[0]) if row else None


def recent_story_candidates(conn: sqlite3.Connection, *, since: datetime) -> list[StoryCandidate]:
    rows = conn.execute(
        """
        SELECT s.id, s.title, s.first_seen_at, r.entity_key, r.title AS item_title
        FROM stories s
        JOIN story_items si ON si.story_id = s.id
        JOIN raw_items r ON r.id = si.raw_item_id
        WHERE s.first_seen_at >= ?
        ORDER BY s.id
        """,
        (_ts(since),),
    ).fetchall()
    grouped: dict[int, tuple[str, str, set[str], list[str]]] = {}
    for row in rows:
        entry = grouped.setdefault(row["id"], (row["title"], row["first_seen_at"], set(), []))
        if row["entity_key"]:
            entry[2].add(row["entity_key"])
        entry[3].append(row["item_title"])
    return [
        StoryCandidate(
            story_id=sid,
            title=title,
            first_seen_at=_req_dt(first_seen),
            entity_keys=frozenset(keys),
            titles=tuple(titles),
        )
        for sid, (title, first_seen, keys, titles) in grouped.items()
    ]


def source_kinds(conn: sqlite3.Connection) -> dict[str, str]:
    return {r["id"]: r["kind"] for r in conn.execute("SELECT id, kind FROM sources")}


def stories_with_source_kind(
    conn: sqlite3.Connection, story_ids: list[int], *, kind: str
) -> list[int]:
    """Those of ``story_ids`` with an item from a source of ``kind``, best-ranked first."""
    if not story_ids:
        return []
    rows = conn.execute(
        f"""
        SELECT s.id FROM stories s
        WHERE s.id IN ({",".join("?" * len(story_ids))}) AND EXISTS (
            SELECT 1 FROM story_items si
            JOIN raw_items r ON r.id = si.raw_item_id
            JOIN sources src ON src.id = r.source_id
            WHERE si.story_id = s.id AND src.kind = ?
        )
        ORDER BY s.score DESC, s.last_seen_at DESC, s.id DESC
        """,
        (*story_ids, kind),
    )
    return [int(r[0]) for r in rows]


def ranking_rows(conn: sqlite3.Connection, *, since: datetime) -> list[RankingRow]:
    """Every item of every story seen since ``since``."""
    rows = conn.execute(
        """
        SELECT s.id AS story_id, r.source_id, src.kind, r.metric_value, r.published_at,
               s.first_seen_at, s.importance
        FROM stories s
        JOIN story_items si ON si.story_id = s.id
        JOIN raw_items r ON r.id = si.raw_item_id
        JOIN sources src ON src.id = r.source_id
        WHERE s.last_seen_at >= ?
        """,
        (_ts(since),),
    ).fetchall()
    return [
        RankingRow(
            story_id=r["story_id"],
            source_id=r["source_id"],
            kind=r["kind"],
            metric_value=r["metric_value"],
            published_at=_dt(r["published_at"]),
            first_seen_at=_req_dt(r["first_seen_at"]),
            importance=r["importance"],
        )
        for r in rows
    ]


def stories_seen_since(conn: sqlite3.Connection, *, since: datetime) -> list[Story]:
    rows = conn.execute(
        "SELECT * FROM stories WHERE last_seen_at >= ? ORDER BY score DESC, id", (_ts(since),)
    ).fetchall()
    return [_row_to_story(r) for r in rows]


def update_story_rank(
    conn: sqlite3.Connection, scores: list[tuple[int, float, StoryLabel]]
) -> None:
    with transaction(conn):
        conn.executemany(
            "UPDATE stories SET score = ?, label = ? WHERE id = ?",
            [(score, label.value, sid) for sid, score, label in scores],
        )


def story_ids_without_done_summary(conn: sqlite3.Connection, story_ids: list[int]) -> list[int]:
    if not story_ids:
        return []
    done = {
        r[0]
        for r in conn.execute(
            f"SELECT story_id FROM summaries WHERE status = 'done' AND story_id IN "
            f"({','.join('?' * len(story_ids))})",
            story_ids,
        )
    }
    return [sid for sid in story_ids if sid not in done]


# --- retention (S03) -----------------------------------------------------------------


def expired_story_ids(conn: sqlite3.Connection, *, cutoff: datetime) -> list[int]:
    """Stories last seen before ``cutoff`` that are not saved."""
    rows = conn.execute(
        """
        SELECT s.id FROM stories s LEFT JOIN user_state u ON u.story_id = s.id
        WHERE s.last_seen_at < ? AND u.saved_at IS NULL
        ORDER BY s.id
        """,
        (_ts(cutoff),),
    ).fetchall()
    return [int(r[0]) for r in rows]


def delete_stories(conn: sqlite3.Connection, story_ids: list[int]) -> int:
    """Delete stories with their items and summaries. Returns the number of items deleted."""
    if not story_ids:
        return 0
    marks = ",".join("?" * len(story_ids))
    with transaction(conn):
        item_ids = [
            r[0]
            for r in conn.execute(
                f"SELECT raw_item_id FROM story_items WHERE story_id IN ({marks})", story_ids
            )
        ]
        conn.execute(f"DELETE FROM stories WHERE id IN ({marks})", story_ids)
        if item_ids:
            conn.execute(
                f"DELETE FROM raw_items WHERE id IN ({','.join('?' * len(item_ids))})", item_ids
            )
    return len(item_ids)


def delete_orphan_raw_items(conn: sqlite3.Connection, *, cutoff: datetime) -> int:
    """Delete items fetched before ``cutoff`` that never joined a story (dropped ones)."""
    with transaction(conn):
        cur = conn.execute(
            """
            DELETE FROM raw_items WHERE fetched_at < ?
              AND id NOT IN (SELECT raw_item_id FROM story_items)
            """,
            (_ts(cutoff),),
        )
    return cur.rowcount


def prune_star_snapshots(conn: sqlite3.Connection, *, cutoff: datetime) -> int:
    with transaction(conn):
        cur = conn.execute("DELETE FROM star_snapshots WHERE taken_at < ?", (_ts(cutoff),))
    return cur.rowcount


# --- summaries queue, LLM usage, article cache (S04) ----------------------------------


@dataclass(frozen=True)
class Usage:
    provider: str
    model: str
    day: str
    requests: int
    tokens: int
    exhausted_until: datetime | None


def pending_story_ids(conn: sqlite3.Connection, *, limit: int = 200) -> list[int]:
    """Stories whose summary is pending, best-ranked first (the persistent queue)."""
    rows = conn.execute(
        """
        SELECT s.id FROM summaries m JOIN stories s ON s.id = m.story_id
        WHERE m.status = 'pending' ORDER BY s.score DESC, s.id LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [int(r[0]) for r in rows]


def get_usage(conn: sqlite3.Connection, provider: str, model: str, day: str) -> Usage:
    row = conn.execute(
        "SELECT * FROM llm_usage WHERE provider = ? AND model = ? AND day_pt = ?",
        (provider, model, day),
    ).fetchone()
    if row is None:
        return Usage(provider, model, day, 0, 0, None)
    return Usage(provider, model, day, row["requests"], row["tokens"], _dt(row["exhausted_until"]))


def add_usage(
    conn: sqlite3.Connection, provider: str, model: str, day: str, *, requests: int, tokens: int
) -> None:
    with transaction(conn):
        conn.execute(
            """
            INSERT INTO llm_usage (provider, model, day_pt, requests, tokens) VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(provider, model, day_pt) DO UPDATE SET
                requests = requests + excluded.requests, tokens = tokens + excluded.tokens
            """,
            (provider, model, day, requests, tokens),
        )


def set_exhausted(
    conn: sqlite3.Connection, provider: str, model: str, day: str, *, until: datetime
) -> None:
    with transaction(conn):
        conn.execute(
            """
            INSERT INTO llm_usage (provider, model, day_pt, exhausted_until) VALUES (?, ?, ?, ?)
            ON CONFLICT(provider, model, day_pt)
            DO UPDATE SET exhausted_until = excluded.exhausted_until
            """,
            (provider, model, day, _ts(until)),
        )


def usage_for_day(conn: sqlite3.Connection, day: str) -> list[Usage]:
    rows = conn.execute("SELECT * FROM llm_usage WHERE day_pt = ? ORDER BY provider, model", (day,))
    return [
        Usage(r["provider"], r["model"], day, r["requests"], r["tokens"], _dt(r["exhausted_until"]))
        for r in rows
    ]


def get_article(conn: sqlite3.Connection, url: str, *, since: datetime) -> tuple[str, str] | None:
    row = conn.execute(
        "SELECT text, source FROM article_cache WHERE url = ? AND fetched_at >= ?",
        (url, _ts(since)),
    ).fetchone()
    return (row["text"], row["source"]) if row else None


def put_article(
    conn: sqlite3.Connection, url: str, text: str, source: str, *, at: datetime
) -> None:
    with transaction(conn):
        conn.execute(
            """
            INSERT INTO article_cache (url, text, source, fetched_at) VALUES (?, ?, ?, ?)
            ON CONFLICT(url) DO UPDATE SET text = excluded.text, source = excluded.source,
                fetched_at = excluded.fetched_at
            """,
            (url, text, source, _ts(at)),
        )


def prune_articles(conn: sqlite3.Connection, *, cutoff: datetime) -> int:
    with transaction(conn):
        cur = conn.execute("DELETE FROM article_cache WHERE fetched_at < ?", (_ts(cutoff),))
    return cur.rowcount


# --- glossary (S04) -----------------------------------------------------------------


def _row_to_term(row: sqlite3.Row) -> GlossaryTerm:
    return GlossaryTerm(
        id=row["id"],
        term=row["term"],
        norm_term=row["norm_term"],
        expansion=row["expansion"],
        explanation=row["explanation"],
        aliases=json.loads(row["aliases"]),
        fields=[Field(v) for v in json.loads(row["fields"])],
        status=TermStatus(row["status"]),
        first_story_id=row["first_story_id"],
        mention_count=row["mention_count"],
        created_at=_req_dt(row["created_at"]),
        updated_at=_req_dt(row["updated_at"]),
    )


def list_terms(
    conn: sqlite3.Connection, *, status: TermStatus | None = None, field: Field | None = None
) -> list[GlossaryTerm]:
    rows = conn.execute(
        "SELECT * FROM glossary WHERE (? IS NULL OR status = ?) ORDER BY norm_term",
        (status.value if status else None, status.value if status else None),
    ).fetchall()
    terms = [_row_to_term(r) for r in rows]
    if field is not None:
        terms = [t for t in terms if field in t.fields]
    return terms


def get_term(conn: sqlite3.Connection, term_id: int) -> GlossaryTerm | None:
    row = conn.execute("SELECT * FROM glossary WHERE id = ?", (term_id,)).fetchone()
    return _row_to_term(row) if row else None


def insert_term(conn: sqlite3.Connection, term: GlossaryTerm) -> int:
    with transaction(conn):
        row = conn.execute(
            """
            INSERT INTO glossary (term, norm_term, expansion, explanation, aliases, fields, status,
                                  first_story_id, mention_count, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING id
            """,
            (
                term.term,
                term.norm_term,
                term.expansion,
                term.explanation,
                _json(term.aliases),
                _json([f.value for f in term.fields]),
                term.status.value,
                term.first_story_id,
                term.mention_count,
                _ts(term.created_at),
                _ts(term.updated_at),
            ),
        ).fetchone()
    return int(row[0])


def update_term(conn: sqlite3.Connection, term: GlossaryTerm) -> None:
    if term.id is None:
        raise ValueError("update_term needs an id")
    with transaction(conn):
        conn.execute(
            """
            UPDATE glossary SET term = ?, norm_term = ?, expansion = ?, explanation = ?,
                aliases = ?, fields = ?, status = ?, updated_at = ? WHERE id = ?
            """,
            (
                term.term,
                term.norm_term,
                term.expansion,
                term.explanation,
                _json(term.aliases),
                _json([f.value for f in term.fields]),
                term.status.value,
                _ts(term.updated_at),
                term.id,
            ),
        )


def add_mention(conn: sqlite3.Connection, term_id: int, story_id: int, *, at: datetime) -> bool:
    """Link a term to a story. Returns False when that link already existed."""
    with transaction(conn):
        cur = conn.execute(
            "INSERT OR IGNORE INTO glossary_mentions (term_id, story_id, seen_at) VALUES (?, ?, ?)",
            (term_id, story_id, _ts(at)),
        )
        if cur.rowcount:
            conn.execute(
                "UPDATE glossary SET mention_count = mention_count + 1 WHERE id = ?", (term_id,)
            )
    return bool(cur.rowcount)


def term_story_ids(conn: sqlite3.Connection, term_id: int) -> list[int]:
    rows = conn.execute(
        "SELECT story_id FROM glossary_mentions WHERE term_id = ? ORDER BY seen_at", (term_id,)
    )
    return [int(r[0]) for r in rows]


def fts_term_ids(conn: sqlite3.Connection, query: str, *, limit: int = 20) -> list[int]:
    """Full-text search over term, aliases and expansion (prefix match on each word)."""
    words = [w for w in re.findall(r"\w+", query) if w]
    if not words:
        return []
    match = " ".join(f'"{w}"*' for w in words)
    try:
        rows = conn.execute(
            "SELECT rowid FROM glossary_fts WHERE glossary_fts MATCH ? ORDER BY rank LIMIT ?",
            (match, limit),
        ).fetchall()
    except sqlite3.OperationalError:
        return []
    return [int(r[0]) for r in rows]


# --- star snapshots (GitHub / HF velocity) ------------------------------------------


@dataclass(frozen=True)
class StarVelocity:
    """Stars gained between two snapshots, and how many hours apart they were."""

    gained: float
    span_hours: float


def add_star_snapshot(
    conn: sqlite3.Connection, entity_key: str, value: float, *, at: datetime
) -> None:
    with transaction(conn):
        conn.execute(
            """
            INSERT OR REPLACE INTO star_snapshots (entity_key, metric_value, taken_at)
            VALUES (?, ?, ?)
            """,
            (entity_key, value, _ts(at)),
        )


def star_velocity(
    conn: sqlite3.Connection,
    entity_key: str,
    *,
    now: datetime,
    window: timedelta = timedelta(hours=24),
) -> StarVelocity | None:
    """Stars gained over (about) ``window`` up to ``now``.

    Compares the newest snapshot at or before ``now`` with the newest one at or before
    ``now - window``; if there is none that old, with the oldest snapshot in the window.
    Returns None (velocity unknown, not zero) with fewer than two snapshots.
    """
    latest = conn.execute(
        """
        SELECT metric_value, taken_at FROM star_snapshots
        WHERE entity_key = ? AND taken_at <= ? ORDER BY taken_at DESC LIMIT 1
        """,
        (entity_key, _ts(now)),
    ).fetchone()
    if latest is None:
        return None
    reference = conn.execute(
        """
        SELECT metric_value, taken_at FROM star_snapshots
        WHERE entity_key = ? AND taken_at <= ? ORDER BY taken_at DESC LIMIT 1
        """,
        (entity_key, _ts(now - window)),
    ).fetchone()
    if reference is None:
        reference = conn.execute(
            """
            SELECT metric_value, taken_at FROM star_snapshots
            WHERE entity_key = ? AND taken_at < ? ORDER BY taken_at ASC LIMIT 1
            """,
            (entity_key, latest["taken_at"]),
        ).fetchone()
    if reference is None:
        return None
    span = _req_dt(latest["taken_at"]) - _req_dt(reference["taken_at"])
    return StarVelocity(
        gained=float(latest["metric_value"]) - float(reference["metric_value"]),
        span_hours=span.total_seconds() / 3600,
    )


# --- runs ---------------------------------------------------------------------------


def start_run(
    conn: sqlite3.Connection, run_id: str, *, started_at: datetime, trace_file: str | None
) -> None:
    with transaction(conn):
        conn.execute(
            "INSERT INTO runs (id, started_at, status, trace_file) VALUES (?, ?, ?, ?)",
            (run_id, _ts(started_at), RunStatus.RUNNING.value, trace_file),
        )


def finish_run(
    conn: sqlite3.Connection,
    run_id: str,
    *,
    status: RunStatus,
    finished_at: datetime,
    counts: dict[str, int],
) -> None:
    with transaction(conn):
        cur = conn.execute(
            "UPDATE runs SET status = ?, finished_at = ?, counts = ? WHERE id = ?",
            (status.value, _ts(finished_at), _json(counts), run_id),
        )
        if cur.rowcount == 0:
            raise KeyError(f"unknown run: {run_id}")


def get_run(conn: sqlite3.Connection, run_id: str) -> RunRecord | None:
    row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    return _row_to_run(row) if row else None


def list_runs(conn: sqlite3.Connection, *, limit: int = 10) -> list[RunRecord]:
    rows = conn.execute(
        "SELECT * FROM runs ORDER BY started_at DESC, id DESC LIMIT ?", (limit,)
    ).fetchall()
    return [_row_to_run(r) for r in rows]


# --- settings (key/value) -----------------------------------------------------------


def get_setting(conn: sqlite3.Connection, key: str) -> str | None:
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return str(row[0]) if row else None


def set_setting(conn: sqlite3.Connection, key: str, value: str) -> None:
    with transaction(conn):
        conn.execute(
            """
            INSERT INTO settings (key, value) VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (key, value),
        )


# --- HTTP cache (used by agentware.tools.cache) ---------------------------------------


def get_http_cache(conn: sqlite3.Connection, url: str) -> HttpCacheEntry | None:
    row = conn.execute("SELECT * FROM http_cache WHERE url = ?", (url,)).fetchone()
    if row is None:
        return None
    return HttpCacheEntry(
        url=row["url"],
        etag=row["etag"],
        last_modified=row["last_modified"],
        fetched_at=_req_dt(row["fetched_at"]),
    )


def delete_http_cache(conn: sqlite3.Connection, url: str) -> None:
    with transaction(conn):
        conn.execute("DELETE FROM http_cache WHERE url = ?", (url,))


def put_http_cache(conn: sqlite3.Connection, entry: HttpCacheEntry) -> None:
    with transaction(conn):
        conn.execute(
            """
            INSERT INTO http_cache (url, etag, last_modified, fetched_at) VALUES (?, ?, ?, ?)
            ON CONFLICT(url) DO UPDATE SET etag = excluded.etag,
                last_modified = excluded.last_modified, fetched_at = excluded.fetched_at
            """,
            (entry.url, entry.etag, entry.last_modified, _ts(entry.fetched_at)),
        )
