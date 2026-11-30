"""When to notify: eligibility, once-per-story, rolling token bucket, quiet hours.

State lives in the ``settings`` table so it survives restarts:
``notify.sent_story_ids`` (30 days), ``notify.sent_log`` (timestamps for the bucket).
"""

from __future__ import annotations

import json
import re
import sqlite3
import unicodedata
from collections import Counter
from collections.abc import Sequence
from datetime import datetime, timedelta, tzinfo
from typing import Any, cast

from agentware.agent.contracts import (
    KEY_NOTIFY_SENT_IDS,
    KEY_NOTIFY_SENT_LOG,
    DigestStory,
    NotifyResult,
    ToastSender,
)
from agentware.config import NotifySettings
from agentware.models import StoryLabel, TraceEventType
from agentware.store import repo, transaction
from agentware.timeutil import ensure_aware, from_iso, to_iso
from agentware.trace.writer import TraceSink

KEY_NOTIFY_LAST_OVERFLOW = "notify.last_overflow_at"
SENT_IDS_RETENTION = timedelta(days=30)
SENT_LOG_RETENTION = timedelta(days=2)
OVERFLOW_COOLDOWN = timedelta(hours=1)
_MAX_BODY_CHARS = 120
_URL_TOKEN = re.compile(r"^(?:https?://|www\.)|[a-z0-9-]+\.[a-z]{2,}(?:[/:?#]|$)", re.IGNORECASE)
_BAD_CATEGORIES = frozenset({"Cc", "Cf", "Co", "Cs"})


def _load_json_list(conn: sqlite3.Connection, key: str, trace: TraceSink) -> list[Any]:
    raw = repo.get_setting(conn, key)
    if raw is None:
        return []
    try:
        data = json.loads(raw)
    except ValueError:
        data = None
    if not isinstance(data, list):
        trace.emit("notify", TraceEventType.WARNING, message="corrupt notify state reset", key=key)
        return []
    return data


def _load_sent_ids(
    conn: sqlite3.Connection, now: datetime, trace: TraceSink
) -> dict[int, datetime]:
    """story_id -> when it was notified, dropping entries older than 30 days."""
    out: dict[int, datetime] = {}
    cutoff = now - SENT_IDS_RETENTION
    for entry in _load_json_list(conn, KEY_NOTIFY_SENT_IDS, trace):
        try:
            sid = int(entry["id"])
            at = from_iso(str(entry["at"]))
        except (KeyError, TypeError, ValueError):
            continue
        if at >= cutoff:
            out[sid] = at
    return out


def _load_sent_log(conn: sqlite3.Connection, now: datetime, trace: TraceSink) -> list[datetime]:
    out: list[datetime] = []
    cutoff = now - SENT_LOG_RETENTION
    for entry in _load_json_list(conn, KEY_NOTIFY_SENT_LOG, trace):
        try:
            at = from_iso(str(entry))
        except ValueError:
            continue
        if at >= cutoff:
            out.append(at)
    return out


def _save_state(
    conn: sqlite3.Connection, sent_ids: dict[int, datetime], sent_log: list[datetime]
) -> None:
    ids = [{"id": sid, "at": to_iso(at)} for sid, at in sorted(sent_ids.items())]
    repo.set_setting(conn, KEY_NOTIFY_SENT_IDS, json.dumps(ids))
    repo.set_setting(conn, KEY_NOTIFY_SENT_LOG, json.dumps([to_iso(t) for t in sent_log]))


def _minutes(hhmm: str) -> int:
    hours, minutes = hhmm.split(":")
    return int(hours) * 60 + int(minutes)


def in_quiet_hours(settings: NotifySettings, local_now: datetime) -> bool:
    """True inside ``[start, end)``; the window may span midnight; start == end means none."""
    start = _minutes(settings.quiet_hours_start)
    end = _minutes(settings.quiet_hours_end)
    if start == end:
        return False
    current = local_now.hour * 60 + local_now.minute
    if start < end:
        return start <= current < end
    return current >= start or current < end


def _count_today(sent_log: list[datetime], now: datetime, local_now: datetime) -> int:
    today = local_now.date()
    tz = local_now.tzinfo
    return sum(1 for t in sent_log if t <= now and t.astimezone(tz).date() == today)


def _default_tz() -> tzinfo:
    """The user's real zone via ``tzlocal`` when installed (DST-aware); else the current fixed
    UTC offset of the system zone, which is wrong across a DST change until the next run."""
    try:
        import tzlocal  # type: ignore[import-not-found,unused-ignore]

        return cast(tzinfo, tzlocal.get_localzone())
    except Exception:
        tz = datetime.now().astimezone().tzinfo
        assert tz is not None
        return tz


def _remaining_budget(
    settings: NotifySettings, sent_log: list[datetime], now: datetime, local_now: datetime
) -> int:
    hour_ago = now - timedelta(hours=1)
    last_hour = sum(1 for t in sent_log if hour_ago < t <= now)
    today_count = _count_today(sent_log, now, local_now)
    return max(0, min(settings.max_per_hour - last_hour, settings.max_per_day - today_count))


def _is_hot(story: DigestStory) -> bool:
    return story.label == StoryLabel.HOT


def _is_eligible(story: DigestStory, settings: NotifySettings) -> bool:
    return _is_hot(story) or len(story.sources) >= settings.min_sources


def _clean_text(text: str) -> str:
    """Drop control/format/private-use characters and URL-like or bare-domain tokens."""
    kept = "".join(
        " " if ch.isspace() else ch
        for ch in text
        if unicodedata.category(ch) not in _BAD_CATEGORIES
    )
    tokens = [t for t in kept.split() if not _URL_TOKEN.search(t.strip("()[]{}<>\"'.,;:!?"))]
    return " ".join(tokens)[:_MAX_BODY_CHARS].strip()


def _toast_text(story: DigestStory) -> tuple[str, str]:
    """Title only, from our own title fields; URL-like text is dropped, length capped."""
    text = _clean_text(story.title_en or story.title) or "New AI story"
    return ("Agentware: HOT" if _is_hot(story) else "Agentware: notable"), text


def _deliver(sender: ToastSender, title: str, body: str, trace: TraceSink) -> bool:
    """Send one toast; a failing sender is traced and never propagates. True if it raised."""
    try:
        sender.send(title, body)
    except Exception as exc:  # the run must not depend on the toast library
        trace.emit(
            "notify",
            TraceEventType.ERROR,
            message="toast sender failed",
            error=type(exc).__name__,
        )
        return True
    return False


def _last_overflow(conn: sqlite3.Connection) -> tuple[datetime | None, set[int]]:
    raw = repo.get_setting(conn, KEY_NOTIFY_LAST_OVERFLOW)
    if raw is None:
        return None, set()
    try:
        data = json.loads(raw)
        return from_iso(str(data["at"])), {int(i) for i in data["ids"]}
    except (ValueError, KeyError, TypeError):
        return None, set()


def _trace_story(trace: TraceSink, story: DigestStory, status: str, reason: str | None) -> None:
    fields: dict[str, Any] = {
        "story_id": story.story_id,
        "title": (story.title_en or story.title)[:120],
        "status": status,
    }
    if reason:
        fields["reason"] = reason
    trace.emit("notify", TraceEventType.NOTIFY, **fields)


def _persist(
    conn: sqlite3.Connection,
    sent_ids: dict[int, datetime],
    sent_log: list[datetime],
    overflow: tuple[datetime, list[int]] | None = None,
) -> None:
    """Write all notify state in one transaction (before the toast is shown: at-most-once)."""
    with transaction(conn):
        _save_state(conn, sent_ids, sent_log)
        if overflow is not None:
            at, ids = overflow
            repo.set_setting(
                conn, KEY_NOTIFY_LAST_OVERFLOW, json.dumps({"at": to_iso(at), "ids": ids})
            )


def _send_overflow(
    conn: sqlite3.Connection,
    overflow_ids: list[int],
    *,
    settings: NotifySettings,
    now: datetime,
    local_now: datetime,
    sender: ToastSender,
    trace: TraceSink,
    sent_ids: dict[int, datetime],
    sent_log: list[datetime],
    reasons: Counter[str],
) -> None:
    """One neutral 'N more stories' toast per run.

    Hard limits: never beyond ``max_per_day``, at most once per hour, and not again for the
    same set of waiting stories. It is the one toast allowed to exceed ``max_per_hour``.
    """
    last_at, last_ids = _last_overflow(conn)
    today = _count_today(sent_log, now, local_now)
    reason: str | None = None
    if settings.max_per_hour <= 0 or today >= settings.max_per_day:
        reason = "no_budget"
    elif last_at is not None and now - last_at < OVERFLOW_COOLDOWN:
        reason = "overflow_cooldown"
    elif set(overflow_ids) == last_ids:
        reason = "overflow_unchanged"
    if reason is None:
        sent_log.append(now)
        _persist(conn, sent_ids, sent_log, (now, sorted(overflow_ids)))
        if _deliver(sender, "Agentware", f"{len(overflow_ids)} more stories", trace):
            reasons["sender_error"] += 1
    trace.emit(
        "notify",
        TraceEventType.NOTIFY,
        overflow_count=len(overflow_ids),
        title="more stories",
        status="suppressed" if reason else "sent",
        **({"reason": reason} if reason else {}),
    )


def maybe_review_reminder(
    conn: sqlite3.Connection,
    settings: NotifySettings,
    now: datetime,
    sender: ToastSender,
    trace: TraceSink,
) -> bool:
    """Spend one normal notification slot on a local, once-a-day review reminder."""
    local_now = now.astimezone(_default_tz())
    day = local_now.date().isoformat()
    key = "reader.review_reminder_last_attempt"
    with transaction(conn):
        log = _load_sent_log(conn, now, trace)
        if repo.get_setting(conn, key) == day or in_quiet_hours(settings, local_now):
            return False
        if not _remaining_budget(settings, log, now, local_now):
            return False
        repo.set_setting(conn, key, day)
        repo.set_setting(conn, KEY_NOTIFY_SENT_LOG, json.dumps([to_iso(t) for t in [*log, now]]))
    return not _deliver(sender, "Review is ready", "Review your takeaways and AI terms.", trace)


def maybe_send(
    conn: sqlite3.Connection,
    stories: Sequence[DigestStory],
    *,
    settings: NotifySettings,
    now: datetime,
    sender: ToastSender,
    trace: TraceSink,
    local_tz: tzinfo | None = None,
) -> NotifyResult:
    """Toast the stories that deserve it, within the quiet-hours and rate limits.

    ``local_tz`` defaults to the system time zone; quiet hours and the daily reset use it.
    """
    now = ensure_aware(now)
    local_now = now.astimezone(local_tz or _default_tz())
    sent_ids = _load_sent_ids(conn, now, trace)
    sent_log = _load_sent_log(conn, now, trace)
    unique: dict[int, DigestStory] = {}
    for candidate in stories:
        unique.setdefault(candidate.story_id, candidate)
    eligible = [
        s for s in unique.values() if s.story_id not in sent_ids and _is_eligible(s, settings)
    ]
    reasons: Counter[str] = Counter()

    if eligible and in_quiet_hours(settings, local_now):
        for story in eligible:
            _trace_story(trace, story, "suppressed", "quiet_hours")
        reasons["quiet_hours"] = len(eligible)
        return NotifyResult(suppressed=len(eligible), reasons=dict(reasons))

    budget = _remaining_budget(settings, sent_log, now, local_now)
    sent = 0
    overflow_ids: list[int] = []
    for story in eligible:
        if budget <= 0:
            overflow_ids.append(story.story_id)
            _trace_story(trace, story, "suppressed", "over_budget")
            continue
        header, body = _toast_text(story)
        budget -= 1
        sent += 1
        sent_ids[story.story_id] = now
        sent_log.append(now)
        _persist(conn, sent_ids, sent_log)  # before showing the toast: at-most-once
        if _deliver(sender, header, body, trace):
            reasons["sender_error"] += 1
        _trace_story(trace, story, "sent", None)
    overflow = len(overflow_ids)
    if overflow:
        reasons["over_budget"] = overflow
        _send_overflow(
            conn,
            overflow_ids,
            settings=settings,
            now=now,
            local_now=local_now,
            sender=sender,
            trace=trace,
            sent_ids=sent_ids,
            sent_log=sent_log,
            reasons=reasons,
        )
    return NotifyResult(sent=sent, suppressed=overflow, overflow=overflow, reasons=dict(reasons))
