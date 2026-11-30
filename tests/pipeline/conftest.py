from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from agentware.models import RawItem
from agentware.store import repo

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)
FIXTURE = Path(__file__).resolve().parent.parent / "fixtures" / "pipeline" / "clusters.json"


def register(conn: sqlite3.Connection, sources: dict[str, str]) -> None:
    for source_id, kind in sources.items():
        repo.upsert_source(conn, source_id=source_id, kind=kind, name=source_id)


def make_item(
    source_id: str,
    external_id: str,
    title: str,
    url: str | None = None,
    *,
    now: datetime = NOW,
    published_hours_ago: float = 1,
    **extra: Any,
) -> RawItem:
    return RawItem(
        source_id=source_id,
        external_id=external_id,
        url=url or f"https://example.org/{external_id}",
        title=title,
        fetched_at=now,
        published_at=now - timedelta(hours=published_hours_ago),
        **extra,
    )


def store(conn: sqlite3.Connection, items: list[RawItem]) -> list[RawItem]:
    for item in items:
        item.id = repo.upsert_raw_item(conn, item)
    return items


def load_fixture(now: datetime = NOW) -> tuple[dict[str, str], list[tuple[str, RawItem]]]:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    items: list[tuple[str, RawItem]] = []
    for row in data["items"]:
        extra = {
            k: row[k] for k in ("metric_value", "source_tags", "discussion_url", "text") if k in row
        }
        items.append(
            (
                row["label"],
                make_item(
                    row["source_id"],
                    row["external_id"],
                    row["title"],
                    row["url"],
                    now=now,
                    published_hours_ago=row["published"],
                    **extra,
                ),
            )
        )
    return data["sources"], items
