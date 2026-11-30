"""UI-agnostic service API (S06 T01).

The window (whatever toolkit S07 picks) talks to the agent only through this module and its
siblings: no SQL, HTTP or LLM calls in UI code. Every method opens a short-lived database
connection, so it is safe to call from any UI thread. Results are plain frozen dataclasses
(``dataclasses.asdict`` gives JSON-ready dicts for a web view).

Steering a running ``serve`` (S05) happens through the settings keys the scheduler reads on
every tick: ``agent.run_now`` and ``agent.paused``.
"""

from __future__ import annotations

import json
import math
import sqlite3
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass, field
from datetime import UTC, datetime, time, timedelta
from pathlib import Path
from typing import Any, Literal

from pydantic import ValidationError

from agentware import keys, paths
from agentware.agent.contracts import KEY_PAUSED, KEY_RUN_NOW, status_file
from agentware.agent.status import read_status
from agentware.app.profiles import profile_id
from agentware.config import Settings, load_settings, save_settings
from agentware.glossary.search import find_terms_in_text
from agentware.learn import queue
from agentware.learn.state import event, local_day
from agentware.models import Field, SummaryStatus
from agentware.notify.policy import _default_tz
from agentware.safety.killswitch import KillSwitch
from agentware.store import connect, repo, transaction
from agentware.summarize.budget import day_key
from agentware.timeutil import to_iso, utcnow
from agentware.topics import CustomTopics

PAGE_SIZE = 6
WINDOW = timedelta(days=7)
KEY_UI_FILTER = "ui.filter"
KEY_ONBOARDED = "ui.onboarded"
AI_KEYS = ("GEMINI_API_KEY", "GROQ_API_KEY")

ReadFilter = Literal["all", "unread", "saved"]


# --- shapes the UI renders -------------------------------------------------------------


@dataclass(frozen=True)
class StoryFilter:
    read: ReadFilter = "all"
    source: str | None = None  # source id, e.g. "hackernews" or "rss:openai"
    topic: str | None = None  # LLM topic ("Agents") or a custom topic name
    field: Field | None = None

    def to_json(self) -> str:
        return json.dumps(
            {"read": self.read, "source": self.source, "topic": self.topic,
             "field": self.field.value if self.field else None}
        )  # fmt: skip

    @classmethod
    def from_json(cls, raw: str | None) -> StoryFilter:
        try:
            data = json.loads(raw or "{}")
            read = data.get("read", "all")
            return cls(
                read=read if read in ("all", "unread", "saved") else "all",
                source=data.get("source") or None,
                topic=data.get("topic") or None,
                field=Field(data["field"]) if data.get("field") else None,
            )
        except (ValueError, TypeError, AttributeError):
            return cls()


@dataclass(frozen=True)
class SourceLink:
    source_id: str
    name: str
    url: str


@dataclass(frozen=True)
class StoryCard:
    id: int
    label: str  # hot | notable | none
    title: str  # English title when summarized, else the original
    original_title: str
    intro: str | None
    summary_status: str  # done | pending | failed | none
    pending_reason: str | None
    fields: list[str]
    topics: list[str]
    sources: list[str]  # source names, deduplicated
    n_sources: int
    age_hours: float
    read: bool
    saved: bool
    score: float


@dataclass(frozen=True)
class StoryPage:
    items: list[StoryCard]
    page: int
    pages: int
    total: int
    filter: StoryFilter


@dataclass(frozen=True)
class TermSpan:
    start: int
    end: int
    term_id: int
    text: str


@dataclass(frozen=True)
class StoryDetail:
    card: StoryCard
    whats_new: str | None
    what_for: str | None
    model: str | None
    links: list[SourceLink]  # every source with its own link (never built from summary text)
    feed_text: str  # shown when there is no summary
    intro_terms: list[TermSpan]  # glossary terms inside the intro, for clickable spans


@dataclass(frozen=True)
class AppState:
    """What the window must show right now. ``states`` lists every flag that is on;
    ``primary`` is the one the banner shows, with its message and single action."""

    states: list[str]
    primary: str
    message: str
    action: str | None


@dataclass(frozen=True)
class UsageLine:
    provider: str
    requests: int
    tokens: int
    exhausted: bool


@dataclass
class SettingsResult:
    ok: bool
    errors: list[str] = field(default_factory=list)
    settings: dict[str, Any] = field(default_factory=dict)


STATE_MESSAGES: dict[str, tuple[str, str | None]] = {
    "killed": ("Stopped. No runs will start until you resume.", "resume"),
    "stale": ("The agent stopped responding (no update for 2 minutes).", "open_traces"),
    "running": ("A run is in progress.", "stop"),
    "first_run": ("Welcome. The first run takes about a minute.", "run_now"),
    "no_stories": ("No stories yet. The first run takes about a minute.", "run_now"),
    "offline": ("Can't reach the internet. Showing what you already have.", "run_now"),
    "quota_used": (
        "Today's free AI limit is used up. Summaries continue after midnight Pacific.",
        None,
    ),
    "no_ai_key": (
        "Summaries are off until you add a free Gemini key. Stories still arrive.",
        "key_help",
    ),
    "paused": ("Scheduled runs are paused.", "resume_schedule"),
    "ok": ("", None),
}
STATE_PRIORITY = (
    "killed", "stale", "running", "first_run", "no_stories", "offline", "quota_used",
    "no_ai_key", "paused",
)  # fmt: skip


# --- the service ---------------------------------------------------------------------


class AppService:
    def __init__(
        self,
        *,
        conn_factory: Callable[[], sqlite3.Connection] = connect,
        clock: Callable[[], datetime] = utcnow,
        data_dir: Callable[[], Path] = paths.data_dir,
        killswitch: KillSwitch | None = None,
        settings_path: Path | None = None,
        key_lookup: Callable[[], dict[str, bool]] = keys.key_status,
    ) -> None:
        self._connect = conn_factory
        self._clock = clock
        self._data_dir = data_dir
        self._killswitch = killswitch
        self._settings_path = settings_path
        self._key_lookup = key_lookup

    def _ks(self) -> KillSwitch:
        return self._killswitch or KillSwitch()

    # --- stories --------------------------------------------------------------------

    def list_stories(
        self, filt: StoryFilter | None = None, page: int = 1, page_size: int = PAGE_SIZE
    ) -> StoryPage:
        with closing(self._connect()) as conn:
            filt = filt or StoryFilter.from_json(repo.get_setting(conn, KEY_UI_FILTER))
            now = self._clock()
            since = datetime(1970, 1, 1, tzinfo=UTC) if filt.read == "saved" else now - WINDOW
            topics = CustomTopics.load(conn)
            names = _source_names(conn)
            cards = []
            for story in repo.stories_seen_since(conn, since=since):
                card = _card(conn, story.id or 0, now=now, names=names, topics=topics)
                if card is not None and _matches(conn, card, filt):
                    cards.append(card)
            size = max(1, page_size)
            pages = max(1, math.ceil(len(cards) / size))
            page = min(max(1, page), pages)  # a page beyond the end shows the last page
            chunk = cards[(page - 1) * size : page * size]
            return StoryPage(items=chunk, page=page, pages=pages, total=len(cards), filter=filt)

    def save_filter(self, filt: StoryFilter) -> None:
        """Remember the filter across restarts (UC-004)."""
        with closing(self._connect()) as conn:
            repo.set_setting(conn, KEY_UI_FILTER, filt.to_json())

    def get_story(self, story_id: int) -> StoryDetail | None:
        with closing(self._connect()) as conn:
            now = self._clock()
            card = _card(conn, story_id, now=now, names=_source_names(conn),
                         topics=CustomTopics.load(conn))  # fmt: skip
            if card is None:
                return None
            summary = repo.get_summary(conn, story_id)
            names = _source_names(conn)
            links = [
                SourceLink(s.source_id, names.get(s.source_id, s.source_id), s.url)
                for s in repo.list_story_sources(conn, story_id)
            ]
            items = repo.list_story_items(conn, story_id)
            feed_text = next((i.text for i in items if i.text), "")[:300]
            intro = card.intro or ""
            spans = [
                TermSpan(s.start, s.end, s.term_id, s.text) for s in find_terms_in_text(conn, intro)
            ]
            done = summary is not None and summary.status is SummaryStatus.DONE
            return StoryDetail(
                card=card,
                whats_new=summary.whats_new if done and summary else None,
                what_for=summary.what_for if done and summary else None,
                model=summary.model if done and summary else None,
                links=links,
                feed_text=feed_text,
                intro_terms=spans,
            )

    def open_story(self, story_id: int) -> StoryDetail | None:
        """Get a story and mark it read (opening a story reads it, UC-002)."""
        detail = self.get_story(story_id)
        if detail is not None:
            self.mark_read(story_id)
        return self.get_story(story_id) if detail is not None else None

    def mark_read(self, story_id: int) -> None:
        with closing(self._connect()) as conn, transaction(conn):
            now = self._clock()
            repo.mark_read(conn, story_id, at=now)
            day_start = to_iso(datetime.combine(local_day(now), time.min, _default_tz()))
            pid = profile_id(conn)
            seen = conn.execute(
                "SELECT 1 FROM reader_events WHERE kind='read' AND story_id=? "
                "AND profile_id=? AND at>=? LIMIT 1",
                (story_id, pid, day_start),
            ).fetchone()
            if not seen:
                event(conn, pid, story_id, "read", now)

    def mark_unread(self, story_id: int) -> None:
        with closing(self._connect()) as conn:
            repo.mark_unread(conn, story_id)

    def toggle_saved(self, story_id: int) -> bool:
        with closing(self._connect()) as conn:
            return queue.toggle(conn, story_id, self._clock())

    # --- agent control ----------------------------------------------------------------

    def run_now(self) -> str:
        """Ask ``serve`` for a run. Returns ``requested``, ``already_running`` or ``killed``."""
        if self._ks().is_stopped():
            return "killed"
        snapshot = read_status(status_file(self._data_dir()))
        if (
            snapshot is not None
            and snapshot.state == "running"
            and not snapshot.is_stale(self._clock())
        ):
            return "already_running"
        with closing(self._connect()) as conn:
            repo.set_setting(conn, KEY_RUN_NOW, "1")
        return "requested"

    def pause(self) -> None:
        with closing(self._connect()) as conn:
            repo.set_setting(conn, KEY_PAUSED, "1")

    def resume_schedule(self) -> None:
        with closing(self._connect()) as conn:
            repo.set_setting(conn, KEY_PAUSED, "0")

    # --- settings and usage -----------------------------------------------------------

    def get_settings(self) -> dict[str, Any]:
        settings, _ = load_settings(self._settings_path)
        return settings.model_dump(mode="json")

    def update_settings(self, changes: dict[str, Any]) -> SettingsResult:
        """Validate and save a partial update (nested dicts allowed, e.g. ``{"notify":
        {"max_per_hour": 2}}``). Invalid values are refused with readable messages."""
        current, _ = load_settings(self._settings_path)
        merged = _deep_merge(current.model_dump(mode="json"), changes)
        try:
            updated = Settings.model_validate(merged)
        except ValidationError as exc:
            errors = [f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()]
            return SettingsResult(ok=False, errors=errors, settings=current.model_dump(mode="json"))
        save_settings(updated, self._settings_path)
        return SettingsResult(ok=True, settings=updated.model_dump(mode="json"))

    def usage_today(self) -> list[UsageLine]:
        with closing(self._connect()) as conn:
            now = self._clock()
            lines = []
            for provider in ("gemini", "groq"):
                rows = [
                    u
                    for u in repo.usage_for_day(conn, day_key(provider, now))
                    if u.provider == provider
                ]
                lines.append(
                    UsageLine(
                        provider=provider,
                        requests=sum(u.requests for u in rows),
                        tokens=sum(u.tokens for u in rows),
                        exhausted=bool(rows)
                        and all(
                            u.exhausted_until is not None and u.exhausted_until > now for u in rows
                        ),
                    )
                )
            return lines

    def key_status(self) -> dict[str, bool]:
        """Which keys are set — never their values."""
        return self._key_lookup()

    # --- app state ----------------------------------------------------------------------

    def app_state(self) -> AppState:
        now = self._clock()
        states: list[str] = []
        if self._ks().is_stopped():
            states.append("killed")
        snapshot = read_status(status_file(self._data_dir()))
        if snapshot is not None and snapshot.state == "running":
            states.append("stale" if snapshot.is_stale(now) else "running")
        with closing(self._connect()) as conn:
            runs = repo.list_runs(conn, limit=1)
            if not runs:
                states.append("first_run")
            elif not repo.stories_seen_since(conn, since=now - WINDOW):
                states.append("no_stories")
            if (
                runs
                and runs[0].counts.get("sources", 1) == 0
                and runs[0].counts.get("sources_failed", 0) > 0
            ):
                states.append("offline")
            if repo.get_setting(conn, KEY_PAUSED) == "1":
                states.append("paused")
        key_set = self.key_status()
        if not any(key_set.get(k) for k in AI_KEYS):
            states.append("no_ai_key")
        else:
            usage = self.usage_today()
            configured = [u for u, k in zip(usage, AI_KEYS, strict=True) if key_set.get(k)]
            if configured and all(u.exhausted for u in configured):
                states.append("quota_used")
        primary = next((s for s in STATE_PRIORITY if s in states), "ok")
        message, action = STATE_MESSAGES[primary]
        return AppState(states=states, primary=primary, message=message, action=action)

    def onboarded(self) -> bool:
        with closing(self._connect()) as conn:
            return repo.get_setting(conn, KEY_ONBOARDED) == "1"

    def set_onboarded(self) -> None:
        with closing(self._connect()) as conn:
            repo.set_setting(conn, KEY_ONBOARDED, "1")


# --- helpers -----------------------------------------------------------------------------


def _source_names(conn: sqlite3.Connection) -> dict[str, str]:
    return {s.source_id: s.name for s in repo.list_source_statuses(conn)}


def _card(
    conn: sqlite3.Connection,
    story_id: int,
    *,
    now: datetime,
    names: dict[str, str],
    topics: CustomTopics,
) -> StoryCard | None:
    story = repo.get_story(conn, story_id)
    if story is None:
        return None
    summary = repo.get_summary(conn, story_id)
    state = repo.get_user_state(conn, story_id)
    sources = repo.list_story_sources(conn, story_id)
    source_ids = list(dict.fromkeys(s.source_id for s in sources))
    done = summary is not None and summary.status is SummaryStatus.DONE
    title = summary.title_en if done and summary and summary.title_en else story.title
    intro = summary.intro if done and summary else None
    text = f"{story.title}\n{intro or ''}"
    all_topics = list(dict.fromkeys([*story.topics, *topics.match(text)]))
    return StoryCard(
        id=story_id,
        label=story.label.value,
        title=title,
        original_title=story.title,
        intro=intro,
        summary_status=summary.status.value if summary else "none",
        pending_reason=None if done or summary is None else summary.reason,
        fields=[f.value for f in story.fields],
        topics=all_topics,
        sources=[names.get(s, s) for s in source_ids],
        n_sources=len(source_ids),
        age_hours=round(max(0.0, (now - story.first_seen_at).total_seconds() / 3600), 1),
        read=state.read_at is not None,
        saved=state.saved_at is not None,
        score=story.score,
    )


def _matches(conn: sqlite3.Connection, card: StoryCard, filt: StoryFilter) -> bool:
    if filt.read == "unread" and card.read:
        return False
    if filt.read == "saved" and not card.saved:
        return False
    if filt.field is not None and filt.field.value not in card.fields:
        return False
    if filt.topic and filt.topic.strip().lower() not in {t.lower() for t in card.topics}:
        return False
    if filt.source:
        ids = {s.source_id for s in repo.list_story_sources(conn, card.id)}
        if filt.source not in ids:
            return False
    return True


def _deep_merge(base: dict[str, Any], changes: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for key, value in changes.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out
