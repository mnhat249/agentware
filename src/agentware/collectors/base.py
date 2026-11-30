"""Collector interface and shared parsing helpers.

A collector turns one configured source into ``RawItem``s. It only reads the network
through ``ctx.http`` and never writes to the database; the registry stores what it returns.
"""

from __future__ import annotations

import calendar
import hashlib
import html
import re
import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from agentware.models import RawItem
from agentware.tools.http import HttpResponse, NotModified
from agentware.trace.writer import TraceSink


class HttpClient(Protocol):
    def get(
        self,
        url: str,
        *,
        source: str,
        conditional: bool = True,
        params: Mapping[str, str | int] | None = None,
        headers: Mapping[str, str] | None = None,
        step: str = "collect",
        retry_on_429: bool = True,
    ) -> HttpResponse | NotModified: ...


class CollectorError(Exception):
    """A source answered, but with something we cannot use (bad JSON, not a feed...)."""


@dataclass(frozen=True)
class SourceConfig:
    """One configured source, loaded from ``feeds.toml``."""

    id: str
    kind: str
    name: str
    interval_min: int = 60
    enabled: bool = True
    options: Mapping[str, Any] = field(default_factory=dict)

    def opt(self, key: str, default: Any = None) -> Any:
        return self.options.get(key, default)


@dataclass
class CollectContext:
    http: HttpClient
    trace: TraceSink
    config: SourceConfig
    now: datetime
    since: datetime | None = None  # last successful fetch of this source
    secrets: Mapping[str, str] = field(default_factory=dict)  # e.g. GITHUB_TOKEN
    notes: list[str] = field(default_factory=list)  # shown in status, e.g. "stale"
    unchanged: bool = False  # the source answered 304: keep its previous note
    _skips: dict[str, int] = field(default_factory=dict)

    def note(self, message: str) -> None:
        if message not in self.notes:
            self.notes.append(message)

    def skip(self, reason: str, *, item: str | None = None, **fields: Any) -> None:
        """Record one skipped item as a trace decision."""
        self.trace.emit(
            "collect",
            "decision",
            decision="skip",
            source=self.config.id,
            reason=reason,
            item=item,
            **fields,
        )

    def skip_quietly(self, reason: str) -> None:
        """Count a routine skip (e.g. old entries); one summary event per reason is emitted."""
        self._skips[reason] = self._skips.get(reason, 0) + 1

    def flush_skips(self) -> None:
        for reason, count in sorted(self._skips.items()):
            self.trace.emit(
                "collect",
                "decision",
                decision="skip",
                source=self.config.id,
                reason=reason,
                count=count,
            )
        self._skips.clear()


class Collector(Protocol):
    kind: str

    def fetch(self, ctx: CollectContext) -> list[RawItem]: ...


# --- helpers ------------------------------------------------------------------------

_TAG = re.compile(r"<[^>]+>")
_BLOCK = re.compile(r"(?is)<(script|style)\b.*?</\1>")
_SPACE = re.compile(r"\s+")
MAX_CLEAN_INPUT = 20_000  # bounds the regex work (unclosed <script> blocks)


def clean_text(value: str | None, *, limit: int = 2000) -> str:
    """Strip HTML tags, scripts and entities; collapse whitespace."""
    if not value:
        return ""
    text = _BLOCK.sub(" ", value[:MAX_CLEAN_INPUT])
    text = _TAG.sub(" ", text)
    text = html.unescape(text)
    return _SPACE.sub(" ", text).strip()[:limit]


def parse_dt(value: Any) -> datetime | None:
    """ISO-8601 text, Unix seconds, or a ``time.struct_time`` (UTC) → aware datetime."""
    if value is None or value == "":
        return None
    try:
        if isinstance(value, int | float):
            return datetime.fromtimestamp(float(value), UTC)
        if isinstance(value, str):
            parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
            return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)
        if isinstance(value, time.struct_time):  # feedparser's *_parsed fields are UTC
            return datetime.fromtimestamp(calendar.timegm(value), UTC)
    except (ValueError, OverflowError, OSError, TypeError):
        return None
    return None


def stable_id(*parts: str) -> str:
    """Short deterministic id for entries that have no id of their own."""
    return hashlib.sha1("\x1f".join(parts).encode("utf-8")).hexdigest()[:16]


def too_old(published: datetime | None, now: datetime, max_age_days: float | None) -> bool:
    if published is None or not max_age_days:
        return False
    return published < now - timedelta(days=float(max_age_days))


def first_line(text: str, *, limit: int = 120) -> str:
    line = text.strip().splitlines()[0] if text.strip() else ""
    return line if len(line) <= limit else line[: limit - 1].rstrip() + "…"
