"""Retention: 30-day cleanup with tombstones, and a weekly ``VACUUM INTO`` backup.

Saved stories are never deleted. Before a story is deleted, each of its items leaves
fingerprints (entity key and a canonical-URL hash) in ``tombstones`` so the ingest step can
drop the same thing if a source serves it again.
"""

from __future__ import annotations

import contextlib
import hashlib
import os
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from agentware.store import repo
from agentware.store.db import transaction
from agentware.timeutil import to_iso


def url_fingerprint(url: str) -> str:
    return "url:" + hashlib.sha1(url.encode("utf-8")).hexdigest()[:20]


def item_fingerprints(entity_key: str | None, canonical_url: str | None) -> list[str]:
    """What identifies an item after it is deleted. Shared with the ingest check."""
    prints: list[str] = []
    if entity_key:
        prints.append(entity_key)
    if canonical_url:
        prints.append(url_fingerprint(canonical_url))
    return prints


@dataclass(frozen=True)
class CleanupResult:
    stories_deleted: int
    items_deleted: int
    tombstones_added: int


def cleanup(conn: sqlite3.Connection, *, now: datetime, retention_days: int) -> CleanupResult:
    cutoff = now - timedelta(days=retention_days)
    with transaction(conn):
        story_ids = repo.expired_story_ids(conn, cutoff=cutoff)
        added = 0
        for story_id in story_ids:
            for item in repo.list_story_items(conn, story_id):
                for fingerprint in item_fingerprints(
                    item.entity_key, item.canonical_url or item.url
                ):
                    if not repo.is_tombstoned(conn, fingerprint):
                        repo.add_tombstone(conn, fingerprint, at=now)
                        added += 1
        items = repo.delete_stories(conn, story_ids)
        items += repo.delete_orphan_raw_items(conn, cutoff=cutoff)
        repo.prune_star_snapshots(conn, cutoff=now - timedelta(days=14))
    return CleanupResult(
        stories_deleted=len(story_ids), items_deleted=items, tombstones_added=added
    )


def backup(conn: sqlite3.Connection, backups_dir: Path, *, now: datetime, keep: int = 6) -> Path:
    """Write ``agentware-<date>.db`` with ``VACUUM INTO`` and keep the newest ``keep`` files.

    ``VACUUM INTO`` needs a target that does not exist, so it writes a temp name and renames;
    an existing backup for the same day is replaced.
    """
    backups_dir.mkdir(parents=True, exist_ok=True)
    target = backups_dir / f"agentware-{now.date().isoformat()}.db"
    tmp = backups_dir / f".{target.name}.{os.getpid()}.tmp"
    if tmp.exists():
        tmp.unlink()
    if conn.in_transaction:
        raise RuntimeError("backup must not run inside a transaction")
    try:
        conn.execute("VACUUM INTO ?", (str(tmp),))
        os.replace(tmp, target)
    except BaseException:
        # Never leave a half-written temp file behind.
        with contextlib.suppress(OSError):
            tmp.unlink(missing_ok=True)
        raise
    backups = sorted(backups_dir.glob("agentware-*.db"))
    for old in backups[:-keep] if keep > 0 else []:
        old.unlink()
    return target


def due(conn: sqlite3.Connection, key: str, *, now: datetime, every: timedelta) -> bool:
    """True when the job named ``key`` last ran more than ``every`` ago (or never)."""
    last = repo.get_setting(conn, key)
    if last is None:
        return True
    try:
        return datetime.fromisoformat(last.replace("Z", "+00:00")) + every <= now
    except ValueError:
        return True


def mark_done(conn: sqlite3.Connection, key: str, *, now: datetime) -> None:
    repo.set_setting(conn, key, to_iso(now))
