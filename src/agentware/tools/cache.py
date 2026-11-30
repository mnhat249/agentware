"""Conditional-GET validators (ETag / Last-Modified), stored through ``store.repo``."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Mapping
from datetime import datetime

from agentware.store import repo
from agentware.timeutil import utcnow


class HttpCache:
    def __init__(self, conn: sqlite3.Connection, *, clock: Callable[[], datetime] = utcnow) -> None:
        self._conn = conn
        self._clock = clock

    def validators(self, url: str) -> dict[str, str]:
        """Request headers for a conditional GET of ``url`` (empty when nothing is cached)."""
        entry = repo.get_http_cache(self._conn, url)
        headers: dict[str, str] = {}
        if entry is None:
            return headers
        if entry.etag:
            headers["If-None-Match"] = entry.etag
        if entry.last_modified:
            headers["If-Modified-Since"] = entry.last_modified
        return headers

    def remember(self, url: str, response_headers: Mapping[str, str]) -> None:
        """Store the validators from a 200 response (only when it sent some)."""
        lowered = {k.lower(): v for k, v in response_headers.items()}
        etag = lowered.get("etag")
        last_modified = lowered.get("last-modified")
        if not etag and not last_modified:
            return
        repo.put_http_cache(
            self._conn,
            repo.HttpCacheEntry(
                url=url, etag=etag, last_modified=last_modified, fetched_at=self._clock()
            ),
        )

    def touch(self, url: str) -> None:
        """A 304 confirmed the cached copy; update its fetch time."""
        entry = repo.get_http_cache(self._conn, url)
        if entry is None:
            return
        repo.put_http_cache(
            self._conn,
            repo.HttpCacheEntry(
                url=url,
                etag=entry.etag,
                last_modified=entry.last_modified,
                fetched_at=self._clock(),
            ),
        )
