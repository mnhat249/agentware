"""Source registry: loads ``feeds.toml``, runs collectors, stores items, trips breakers.

Circuit breaker: each failure adds one to ``fail_count``; from the 3rd consecutive failure
the source is paused for 30 min, doubling per further failure up to 12 h. A success resets
it. A rate limit pauses the source until the time the server gave. One failing source never
stops the others.
"""

from __future__ import annotations

import json
import sqlite3
import time
import tomllib
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from importlib import resources
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from agentware.collectors.base import (
    CollectContext,
    Collector,
    CollectorError,
    HttpClient,
    SourceConfig,
)
from agentware.models import RawItem, SourceState, SourceStatus
from agentware.safety.killswitch import KillSwitch, KillSwitchTriggered
from agentware.store import repo
from agentware.tools.http import HttpError, HttpStatusError, RateLimitedError
from agentware.trace.writer import TraceSink

BREAKER_THRESHOLD = 3
BREAKER_BASE = timedelta(minutes=30)
BREAKER_MAX = timedelta(hours=12)
SNAPSHOT_METRICS = frozenset({"stars"})


# --- config -------------------------------------------------------------------------


class FeedConfigError(ValueError):
    pass


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


class SourceList(list[SourceConfig]):
    """A list of sources that also carries warnings about skipped custom entries."""

    warnings: list[str]

    def __init__(self, items: list[SourceConfig], warnings: list[str] | None = None) -> None:
        super().__init__(items)
        self.warnings = list(warnings or [])


def load_sources(user_file: Path | None = None) -> SourceList:
    """Sources from the packaged ``feeds.toml``, plus ``[[custom_rss]]`` from ``user_file``.

    A bad packaged file raises; a bad ``[[custom_rss]]`` entry is skipped and reported in
    ``result.warnings`` (the registry writes them to the trace), the rest still load.
    """
    warnings: list[str] = []
    text = resources.files("agentware.collectors").joinpath("feeds.toml").read_text("utf-8")
    sources = parse_sources(tomllib.loads(text))
    if user_file is not None and user_file.exists():
        try:
            # utf-8-sig: Notepad and PowerShell 5 save UTF-8 with a BOM.
            user = tomllib.loads(user_file.read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
            # A broken user file must not stop the run: packaged sources still load.
            detail = type(exc).__name__ if isinstance(exc, OSError) else str(exc)
            warnings.append(f"{user_file.name} ignored, using packaged sources only: {detail}")
            user = {}
        defaults = user.get("defaults")
        packaged = tomllib.loads(text).get("defaults") or {}
        merged = {**packaged, **(defaults if isinstance(defaults, Mapping) else {})}
        if "interval_min" in merged and not _valid_interval(merged["interval_min"]):
            warnings.append(f"defaults.interval_min {merged['interval_min']!r} ignored")
            merged["interval_min"] = packaged.get("interval_min", 60)
        taken = {s.id for s in sources}
        custom = _custom_rss(_as_list(user.get("custom_rss")), merged, taken, warnings.append)
        sources += custom
    ids = [s.id for s in sources]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        raise FeedConfigError(f"duplicate source ids: {', '.join(duplicates)}")
    return SourceList(sources, warnings)


def parse_sources(data: Mapping[str, Any]) -> list[SourceConfig]:
    defaults: Mapping[str, Any] = data.get("defaults") or {}
    base_interval = int(defaults.get("interval_min", 60))
    shared = {k: v for k, v in defaults.items() if k != "interval_min"}
    out: list[SourceConfig] = []

    def make(sid: str, kind: str, name: str, section: Mapping[str, Any]) -> SourceConfig:
        options = {**shared, **{k: v for k, v in section.items() if k not in _META}}
        return SourceConfig(
            id=sid,
            kind=kind,
            name=str(section.get("name", name)),
            interval_min=int(section.get("interval_min", base_interval)),
            enabled=bool(section.get("enabled", True)),
            options=options,
        )

    for kind in ("arxiv", "github_search", "hf_papers", "hf_models", "hackernews"):
        section = data.get(kind)
        if isinstance(section, Mapping):
            out.append(make(kind, kind, kind, section))

    for entry in _as_list(data.get("github_releases")):
        repo_name = str(_require(entry, "repo", "github_releases"))
        out.append(
            make(f"github_releases:{repo_name.lower()}", "github_releases", repo_name, entry)
        )

    for entry in _as_list(data.get("rss")):
        sid = str(_require(entry, "id", "rss"))
        _require(entry, "url", f"rss {sid}")
        out.append(make(f"rss:{sid}", "rss", sid, entry))

    bluesky = data.get("bluesky")
    if isinstance(bluesky, Mapping):
        for handle in _as_list(bluesky.get("handles")):
            section = {**{k: v for k, v in bluesky.items() if k != "handles"}, "handle": handle}
            out.append(make(f"bluesky:{handle}", "bluesky", f"Bluesky: {handle}", section))
    return out


_META = frozenset({"name", "interval_min", "enabled", "id"})


def _valid_interval(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _check_custom(entry: Any, seen: set[str]) -> str:
    """Return the entry's id, or raise FeedConfigError saying what is wrong."""
    if not isinstance(entry, Mapping):
        raise FeedConfigError("entry is not a table")
    sid = entry.get("id")
    if not isinstance(sid, str) or not sid.strip():
        raise FeedConfigError("missing 'id'")
    url = entry.get("url")
    if not isinstance(url, str) or not url.strip():
        raise FeedConfigError("missing 'url'")
    try:
        parts = urlsplit(url.strip())
        host = parts.hostname
    except ValueError as exc:
        raise FeedConfigError(f"invalid url ({exc})") from exc
    if parts.scheme not in ("http", "https") or not host:
        raise FeedConfigError("url must be an http(s) address")
    if "interval_min" in entry and not _valid_interval(entry["interval_min"]):
        raise FeedConfigError("interval_min must be a whole number above 0")
    if f"custom:{sid}" in seen:
        raise FeedConfigError("duplicate id")
    return sid


def _custom_rss(
    entries: list[Any],
    defaults: Mapping[str, Any],
    taken: set[str],
    warn: Callable[[str], None],
) -> list[SourceConfig]:
    """Each entry is validated on its own; a bad one is skipped with a warning."""
    feeds: list[dict[str, Any]] = []
    seen = set(taken)
    for index, entry in enumerate(entries, start=1):
        try:
            sid = _check_custom(entry, seen)
        except FeedConfigError as exc:
            label = entry.get("id") if isinstance(entry, Mapping) else None
            warn(f"custom_rss #{index}{f' ({label})' if label else ''} skipped: {exc}")
            continue
        seen.add(f"custom:{sid}")
        feeds.append({**entry, "id": f"custom:{sid}", "custom": True})
    return parse_sources({"defaults": defaults, "rss": feeds})


def _require(entry: Any, key: str, where: str) -> Any:
    if not isinstance(entry, Mapping) or not entry.get(key):
        raise FeedConfigError(f"{where} entry is missing '{key}'")
    return entry[key]


# --- results ------------------------------------------------------------------------


@dataclass
class SourceRun:
    source_id: str
    outcome: str  # "ok", "error", "skipped"
    items: list[RawItem] = field(default_factory=list)
    message: str | None = None
    ms: int = 0


@dataclass
class CollectResult:
    runs: list[SourceRun] = field(default_factory=list)
    statuses: list[SourceStatus] = field(default_factory=list)

    @property
    def items(self) -> list[RawItem]:
        return [item for run in self.runs for item in run.items]

    def count(self, outcome: str) -> int:
        return sum(1 for run in self.runs if run.outcome == outcome)


def describe_error(exc: BaseException) -> str:
    """One human-readable line for the status screen."""
    if isinstance(exc, HttpError | CollectorError):
        return str(exc)
    return f"Unexpected error: {type(exc).__name__}: {exc}"


KEY_DISABLED_SOURCES = "sources.disabled"


def user_disabled_sources(conn: sqlite3.Connection) -> set[str]:
    """Source ids the user turned off in the app (settings key ``sources.disabled``)."""
    raw = repo.get_setting(conn, KEY_DISABLED_SOURCES)
    if not raw:
        return set()
    try:
        value = json.loads(raw)
    except ValueError:
        return set()
    return {str(v) for v in value} if isinstance(value, list) else set()


def breaker_pause(fail_count: int) -> timedelta | None:
    """How long to pause after ``fail_count`` consecutive failures (None = no pause)."""
    if fail_count < BREAKER_THRESHOLD:
        return None
    pause: timedelta = BREAKER_BASE * (2.0 ** (fail_count - BREAKER_THRESHOLD))
    return min(BREAKER_MAX, pause)


# --- registry -----------------------------------------------------------------------


class Registry:
    def __init__(
        self,
        conn: sqlite3.Connection,
        sources: list[SourceConfig],
        collectors: Mapping[str, Collector],
        warnings: list[str] | None = None,
    ) -> None:
        self._conn = conn
        self._sources = sources
        self._warnings = list(warnings or getattr(sources, "warnings", []))
        self._collectors = collectors
        missing = sorted({s.kind for s in sources} - set(collectors))
        if missing:
            raise FeedConfigError(f"no collector for kind(s): {', '.join(missing)}")

    @property
    def sources(self) -> list[SourceConfig]:
        return list(self._sources)

    def sync(self) -> None:
        """Register every configured source in the store (health fields are kept).

        A source is enabled when ``feeds.toml`` enables it AND the user has not turned it
        off in the app (settings key ``sources.disabled``, a JSON list of source ids).
        """
        disabled = user_disabled_sources(self._conn)
        for cfg in self._sources:
            repo.upsert_source(
                self._conn,
                source_id=cfg.id,
                kind=cfg.kind,
                name=cfg.name,
                enabled=cfg.enabled and cfg.id not in disabled,
                interval_min=cfg.interval_min,
            )

    def collect_all(
        self,
        *,
        http: HttpClient,
        trace: TraceSink,
        killswitch: KillSwitch,
        now: datetime,
        force: bool = False,
        secrets: Mapping[str, str] | None = None,
        only: set[str] | None = None,
    ) -> CollectResult:
        """Fetch every due source. ``force`` ignores intervals (Run now), never pauses."""
        self.sync()
        for message in self._warnings:
            trace.emit("collect", "warning", message=message)
        self._warnings = []
        result = CollectResult()
        for cfg in self._sources:
            if only is not None and cfg.id not in only:
                continue
            killswitch.check()
            status = repo.get_source_status(self._conn, cfg.id)
            assert status is not None
            skip = self._skip_reason(cfg, status, now, force)
            if skip is not None:
                trace.emit(
                    "collect", "decision", decision="skip_source", source=cfg.id, reason=skip
                )
                result.runs.append(SourceRun(cfg.id, "skipped", message=skip))
                continue
            result.runs.append(self._collect_one(cfg, status, http, trace, now, secrets or {}))
        result.statuses = repo.list_source_statuses(self._conn)
        return result

    # --- internals ------------------------------------------------------------------

    @staticmethod
    def _skip_reason(
        cfg: SourceConfig, status: SourceStatus, now: datetime, force: bool
    ) -> str | None:
        if not cfg.enabled or not status.enabled:
            return "disabled"
        paused_until = status.paused_until
        if status.state is SourceState.PAUSED and paused_until is not None and paused_until > now:
            return f"paused until {paused_until.isoformat(timespec='minutes')}"
        if force or status.last_ok_at is None or status.state is not SourceState.OK:
            return None
        due = status.last_ok_at + timedelta(minutes=cfg.interval_min)
        if due > now:
            return f"not due until {due.isoformat(timespec='minutes')}"
        return None

    def _collect_one(
        self,
        cfg: SourceConfig,
        status: SourceStatus,
        http: HttpClient,
        trace: TraceSink,
        now: datetime,
        secrets: Mapping[str, str],
    ) -> SourceRun:
        ctx = CollectContext(
            http=http,
            trace=trace,
            config=cfg,
            now=now,
            since=status.last_ok_at,
            secrets=secrets,
        )
        started = time.monotonic()
        _call(http, "discard_validators", cfg.id)
        try:
            items = self._collectors[cfg.kind].fetch(ctx)
            ctx.flush_skips()
            stored = self._store(items, now)
        except KillSwitchTriggered:
            _call(http, "discard_validators", cfg.id)
            raise
        except Exception as exc:  # one source failing never stops the run
            ctx.flush_skips()
            _call(http, "discard_validators", cfg.id)
            return self._record_failure(cfg, status, trace, now, exc, started)
        # Items are stored: only now is it safe to send conditional requests next time.
        _call(http, "commit_validators", cfg.id)
        note = "; ".join(ctx.notes) or None
        repo.record_source_result(
            self._conn,
            cfg.id,
            ok=True,
            at=now,
            item_count=len(stored),
            note=note,
            keep_note=ctx.unchanged,
        )
        ms = int((time.monotonic() - started) * 1000)
        trace.emit(
            "collect",
            "decision",
            decision="source_ok",
            source=cfg.id,
            items=len(stored),
            note=note,
            ms=ms,
        )
        return SourceRun(cfg.id, "ok", items=stored, message=note, ms=ms)

    def _record_failure(
        self,
        cfg: SourceConfig,
        status: SourceStatus,
        trace: TraceSink,
        now: datetime,
        exc: Exception,
        started: float,
    ) -> SourceRun:
        message = describe_error(exc)
        fail_count = status.fail_count + 1
        pause = breaker_pause(fail_count)
        paused_until = now + pause if pause is not None else None
        if isinstance(exc, RateLimitedError) and exc.retry_at is not None:
            paused_until = max(paused_until or exc.retry_at, exc.retry_at)
        repo.record_source_result(
            self._conn, cfg.id, ok=False, at=now, error=message, paused_until=paused_until
        )
        ms = int((time.monotonic() - started) * 1000)
        trace.emit(
            "collect",
            "error",
            source=cfg.id,
            error=type(exc).__name__,
            message=message,
            status=exc.status if isinstance(exc, HttpStatusError) else None,
            fail_count=fail_count,
            paused_until=paused_until,
            ms=ms,
        )
        return SourceRun(cfg.id, "error", message=message, ms=ms)

    def _store(self, items: list[RawItem], now: datetime) -> list[RawItem]:
        stored: list[RawItem] = []
        for item in items:
            item.id = repo.upsert_raw_item(self._conn, item)
            if (
                item.entity_key
                and item.metric_name in SNAPSHOT_METRICS
                and item.metric_value is not None
            ):
                repo.add_star_snapshot(self._conn, item.entity_key, item.metric_value, at=now)
            stored.append(item)
        return stored


def _call(http: HttpClient, method: str, source_id: str) -> None:
    """Call an optional gateway hook (fakes in tests may not have it)."""
    hook = getattr(http, method, None)
    if callable(hook):
        hook(source_id)


def default_collectors() -> dict[str, Collector]:
    from agentware.collectors.arxiv import ArxivCollector
    from agentware.collectors.bluesky import BlueskyCollector
    from agentware.collectors.github import GitHubReleasesCollector, GitHubSearchCollector
    from agentware.collectors.hackernews import HackerNewsCollector
    from agentware.collectors.huggingface import HFModelsCollector, HFPapersCollector
    from agentware.collectors.rss import RssCollector

    collectors: list[Collector] = [
        ArxivCollector(),
        GitHubSearchCollector(),
        GitHubReleasesCollector(),
        HFPapersCollector(),
        HFModelsCollector(),
        HackerNewsCollector(),
        RssCollector(),
        BlueskyCollector(),
    ]
    return {c.kind: c for c in collectors}
