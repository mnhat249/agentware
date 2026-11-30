from __future__ import annotations

import sqlite3
from datetime import timedelta
from pathlib import Path

import pytest

from agentware.models import Story
from agentware.store import repo, retention
from tests.pipeline.conftest import NOW, make_item, register, store


def _story(
    conn: sqlite3.Connection, ext: str, *, seen_days_ago: float, key: str | None = None
) -> int:
    at = NOW - timedelta(days=seen_days_ago)
    [item] = store(
        conn,
        [make_item("hn", ext, f"Story {ext}", f"https://e.com/{ext}", entity_key=key, canonical_url=f"https://e.com/{ext}")],
    )  # fmt: skip
    sid = repo.create_story(conn, Story(title=f"Story {ext}", first_seen_at=at, last_seen_at=at))
    repo.attach_item_to_story(conn, sid, item.id, seen_at=at)  # type: ignore[arg-type]
    return sid


def test_old_unsaved_stories_are_deleted_and_tombstoned(conn: sqlite3.Connection) -> None:
    register(conn, {"hn": "hackernews"})
    old = _story(conn, "old", seen_days_ago=31, key="gh:o/old")
    saved = _story(conn, "saved", seen_days_ago=40)
    fresh = _story(conn, "fresh", seen_days_ago=2)
    repo.toggle_saved(conn, saved, at=NOW)
    result = retention.cleanup(conn, now=NOW, retention_days=30)
    assert result.stories_deleted == 1 and result.items_deleted == 1
    assert repo.get_story(conn, old) is None
    assert repo.get_story(conn, saved) is not None and repo.get_story(conn, fresh) is not None
    assert repo.is_tombstoned(conn, "gh:o/old")
    assert repo.is_tombstoned(conn, retention.url_fingerprint("https://e.com/old"))
    assert result.tombstones_added == 2


def test_old_dropped_items_are_deleted(conn: sqlite3.Connection) -> None:
    register(conn, {"hn": "hackernews"})
    old = make_item("hn", "x", "dropped", now=NOW - timedelta(days=40))
    store(conn, [old])
    result = retention.cleanup(conn, now=NOW, retention_days=30)
    assert result.items_deleted == 1 and repo.get_raw_item(conn, old.id or 0) is None


def test_backup_replaces_existing_and_keeps_six(conn: sqlite3.Connection, tmp_path: Path) -> None:
    backups = tmp_path / "backups"
    for day in range(8):
        retention.backup(conn, backups, now=NOW - timedelta(days=7 * (8 - day)), keep=6)
    first = retention.backup(conn, backups, now=NOW, keep=6)
    again = retention.backup(conn, backups, now=NOW, keep=6)  # same day: target exists
    assert first == again and again.exists()
    files = sorted(backups.glob("agentware-*.db"))
    assert len(files) == 6 and files[-1] == again
    copy = sqlite3.connect(again)
    assert (
        copy.execute("SELECT count(*) FROM sqlite_master WHERE name = 'stories'").fetchone()[0] == 1
    )
    copy.close()


def test_due_and_mark_done(conn: sqlite3.Connection) -> None:
    every = timedelta(days=1)
    assert retention.due(conn, "job", now=NOW, every=every)
    retention.mark_done(conn, "job", now=NOW)
    assert not retention.due(conn, "job", now=NOW + timedelta(hours=23), every=every)
    assert retention.due(conn, "job", now=NOW + timedelta(hours=25), every=every)


def test_failed_backup_leaves_no_temp_file(
    conn: sqlite3.Connection, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(_src: object, _dst: object) -> None:
        raise OSError("rename refused")

    monkeypatch.setattr(retention.os, "replace", fail)
    backups = tmp_path / "backups"
    with pytest.raises(OSError, match="rename refused"):
        retention.backup(conn, backups, now=NOW)
    assert list(backups.iterdir()) == []  # the VACUUM INTO temp file was removed
