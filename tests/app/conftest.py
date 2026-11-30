"""Seeded stores for the app API tests (S06). Uses the per-test data dir from tests/conftest.py."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from agentware import paths
from agentware.agent.contracts import status_file
from agentware.models import Field, Story, StoryLabel, Summary, SummaryStatus
from agentware.safety.killswitch import KillSwitch
from agentware.store import connect, repo
from tests.pipeline.conftest import make_item, register, store

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)


def clock() -> datetime:
    return NOW


@pytest.fixture
def db() -> Iterator[sqlite3.Connection]:
    """A connection to the per-test default database (the one the API opens)."""
    with closing(connect()) as conn:
        yield conn


def add_story(
    conn: sqlite3.Connection,
    n: int,
    *,
    source: str = "hn",
    hours_ago: float = 1,
    label: StoryLabel = StoryLabel.NONE,
    fields: list[Field] | None = None,
    topics: list[str] | None = None,
    summary: str | None = None,  # None = pending, else intro text
    score: float | None = None,
    extra_sources: list[str] | None = None,
) -> int:
    register(conn, {"hn": "hackernews", "gh": "github_search", "rss:deepmind": "rss"})
    seen = NOW - timedelta(hours=hours_ago)
    [item] = store(conn, [make_item(source, f"x{n}-{source}", f"Story {n} title",
                                    f"https://example.org/{n}", now=seen, text=f"Feed text {n}")])  # fmt: skip
    sid = repo.create_story(
        conn,
        Story(title=f"Story {n} title", first_seen_at=seen, last_seen_at=seen, label=label,
              fields=fields or [], topics=topics or [], score=score if score is not None else 100 - n),
    )  # fmt: skip
    repo.attach_item_to_story(conn, sid, item.id or 0, seen_at=seen)
    for other in extra_sources or []:
        [more] = store(conn, [make_item(other, f"x{n}-{other}", f"Story {n} title",
                                        f"https://{other.replace(':', '-')}.example/{n}", now=seen)])  # fmt: skip
        repo.attach_item_to_story(conn, sid, more.id or 0, seen_at=seen)
    if summary is None:
        repo.set_summary(conn, Summary(story_id=sid, status=SummaryStatus.PENDING,
                                       reason="no API key set", created_at=seen))  # fmt: skip
    else:
        repo.set_summary(
            conn,
            Summary(story_id=sid, status=SummaryStatus.DONE, title_en=f"English title {n}",
                    intro=summary, whats_new="New things.", what_for="For builders.",
                    model="gemini:test", created_at=seen),
        )  # fmt: skip
    return sid


def write_status(state: str, *, updated: datetime = NOW, **extra: Any) -> Path:
    path = status_file(paths.data_dir())
    payload = {"pid": 1, "state": state, "updated_at": updated.isoformat(), **extra}
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


@pytest.fixture
def ks(tmp_path: Path) -> KillSwitch:
    return KillSwitch()  # STOP file inside the per-test data dir
