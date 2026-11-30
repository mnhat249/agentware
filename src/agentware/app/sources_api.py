"""Sources screen API (S06 T04): health rows, on/off, custom RSS feeds.

* On/off is a user override in the settings table (``sources.disabled``) that the registry
  applies on every run, so ``feeds.toml`` stays the source of truth for URLs.
* Custom feeds are appended as ``[[custom_rss]]`` to ``<data dir>/feeds.toml`` (the file the
  registry already reads); the first run checks that the URL really is a feed.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import tomllib
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import tomli_w

from agentware import paths
from agentware.collectors.registry import KEY_DISABLED_SOURCES, user_disabled_sources
from agentware.store import connect, repo

_ID = re.compile(r"^[a-z0-9][a-z0-9-]{1,40}$")


class SourceError(ValueError):
    pass


@dataclass(frozen=True)
class SourceView:
    source_id: str
    name: str
    kind: str
    enabled: bool
    state: str  # ok | paused | error
    message: str | None  # readable error or note ("moved to …", "stale")
    last_ok_at: datetime | None
    paused_until: datetime | None
    last_item_count: int
    custom: bool


def source_statuses(
    *, conn_factory: Callable[[], sqlite3.Connection] = connect
) -> list[SourceView]:
    with closing(conn_factory()) as conn:
        disabled = user_disabled_sources(conn)
        return [
            SourceView(
                source_id=s.source_id,
                name=s.name,
                kind=s.kind,
                enabled=s.enabled and s.source_id not in disabled,
                state=s.state.value,
                message=s.last_error,
                last_ok_at=s.last_ok_at,
                paused_until=s.paused_until,
                last_item_count=s.last_item_count,
                custom=s.source_id.startswith("rss:custom:"),
            )
            for s in repo.list_source_statuses(conn)
        ]


def set_source_enabled(
    source_id: str, enabled: bool, *, conn_factory: Callable[[], sqlite3.Connection] = connect
) -> None:
    with closing(conn_factory()) as conn:
        if repo.get_source_status(conn, source_id) is None:
            raise SourceError(f"Unknown source: {source_id}")
        disabled = user_disabled_sources(conn)
        if enabled:
            disabled.discard(source_id)
        else:
            disabled.add(source_id)
        repo.set_setting(conn, KEY_DISABLED_SOURCES, json.dumps(sorted(disabled)))


def add_custom_feed(
    feed_id: str,
    name: str,
    url: str,
    *,
    interval_min: int | None = None,
    feeds_file: Path | None = None,
) -> str:
    """Add a feed; returns its source id (``rss:custom:<id>``)."""
    clean_id = feed_id.strip().lower()
    if not _ID.match(clean_id):
        raise SourceError("Use 2-41 lowercase letters, digits or dashes for the id.")
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise SourceError("The feed URL must start with http:// or https://.")
    if not name.strip():
        raise SourceError("Give the feed a name.")
    if interval_min is not None and not 5 <= interval_min <= 1440:
        raise SourceError("The interval must be between 5 and 1440 minutes.")
    target = feeds_file or paths.user_feeds_file()
    data = _read(target)
    feeds = data.setdefault("custom_rss", [])
    if any(str(f.get("id", "")).lower() == clean_id for f in feeds if isinstance(f, dict)):
        raise SourceError(f"A feed with the id {clean_id!r} already exists.")
    entry: dict[str, Any] = {"id": clean_id, "name": name.strip(), "url": url.strip()}
    if interval_min is not None:
        entry["interval_min"] = interval_min
    feeds.append(entry)
    _write(target, data)
    return f"rss:custom:{clean_id}"


def remove_custom_feed(feed_id: str, *, feeds_file: Path | None = None) -> bool:
    target = feeds_file or paths.user_feeds_file()
    data = _read(target)
    feeds = [f for f in data.get("custom_rss", []) if isinstance(f, dict)]
    left = [f for f in feeds if str(f.get("id", "")).lower() != feed_id.strip().lower()]
    if len(left) == len(feeds):
        return False
    data["custom_rss"] = left
    _write(target, data)
    return True


def _read(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return tomllib.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise SourceError(
            f"{path.name} is not valid TOML; fix or remove it first ({exc})."
        ) from exc


def _write(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".toml.tmp")
    tmp.write_text(tomli_w.dumps(data), encoding="utf-8")
    os.replace(tmp, path)
