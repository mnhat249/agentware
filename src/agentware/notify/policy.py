"""When to notify: eligibility, once-per-story, rolling token bucket, quiet hours.

State lives in the ``settings`` table so it survives restarts:
``notify.sent_story_ids`` (30 days), ``notify.sent_log`` (timestamps for the bucket).
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter
from collections.abc import Sequence
from datetime import datetime, timedelta, tzinfo
from typing import Any

from agentware.agent.contracts import (
    KEY_NOTIFY_SENT_IDS,
    KEY_NOTIFY_SENT_LOG,
    DigestStory,
    NotifyResult,
    ToastSender,
)
from agentware.config import NotifySettings
from agentware.models import StoryLabel, TraceEventType
from agentware.store import repo
from agentware.timeutil import ensure_aware, from_iso, to_iso
from agentware.trace.writer import TraceSink

KEY_NOTIFY_LAST_OVERFLOW = "notify.last_overflow_at"
SENT_IDS_RETENTION = timedelta(days=30)
SENT_LOG_RETENTION = timedelta(days=2)
OVERFLOW_COOLDOWN = timedelta(hours=1)
_MAX_BODY_CHARS = 200
_URL = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)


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


def _remaining_budget(
    settings: NotifySettings, sent_log: list[datetime], now: datetime, local_now: datetime
) -> int:
    hour_ago = now - timedelta(hours=1)
    last_hour = sum(1 for t in sent_log if hour_ago < t <= now)
    today = local_now.date()
    tz = local_now.tzinfo
    today_count = sum(1 for t in sent_log if t <= now and t.astimezone(tz).date() == today)
    return max(0, min(settings.max_per_hour - last_hour, settings.max_per_day - today_count))


def _is_hot(story: DigestStory) -> bool:
    return story.label == StoryLabel.HOT


def _is_eligible(story: DigestStory, settings: NotifySettings) -> bool:
    return _is_hot(story) or len(story.sources) >= settings.min_sources


def _toast_text(story: DigestStory) -> tuple[str, str]:
    """Title only, from our own title fields; any URL-like text is dropped."""
    text = _URL.sub("", story.title_en or story.title)
    text = " ".join(text.split())[:_MAX_BODY_CHARS] or "New AI story"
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


def _overflow_recently_sent(conn: sqlite3.Connection, now: datetime) -> bool:
    raw = repo.get_setting(conn, KEY_NOTIFY_LAST_OVERFLOW)
    if raw is None:
        return False
    try:
        return now - from_iso(raw) < OVERFLOW_COOLDOWN
    except ValueError:
        return False


def _trace_story(trace: TraceSink, story: DigestStory, status: str, reason: str | None) -> None:
    fields: dict[str, Any] = {
        "story_id": story.story_id,
        "title": (story.title_en or story.title)[:120],
        "status": status,
    }
    if reason:
        fields["reason"] = reason
    trace.emit("notify", TraceEventType.NOTIFY, **fields)


def _send_overflow(
    conn: sqlite3.Connection,
    overflow: int,
    *,
    settings: NotifySettings,
    now: datetime,
    sender: ToastSender,
    trace: TraceSink,
    sent_log: list[datetime],
    reasons: Counter[str],
) -> None:
    """One 'N more hot stories' toast per run (at most one per hour); counts if sent."""
    can_toast = settings.max_per_hour > 0 and settings.max_per_day > 0
    if can_toast and not _overflow_recently_sent(conn, now):
        if _deliver(sender, "Agentware", f"{overflow} more hot stories", trace):
            reasons["sender_error"] += 1
        sent_log.append(now)
        repo.set_setting(conn, KEY_NOTIFY_LAST_OVERFLOW, to_iso(now))
        trace.emit(
            "notify",
            TraceEventType.NOTIFY,
            overflow_count=overflow,
            title="more hot stories",
            status="sent",
        )
        return
    trace.emit(
        "notify",
        TraceEventType.NOTIFY,
        overflow_count=overflow,
        title="more hot stories",
        status="suppressed",
        reason="overflow_cooldown" if can_toast else "no_budget",
    )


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
    local_now = now.astimezone(local_tz)
    sent_ids = _load_sent_ids(conn, now, trace)
    sent_log = _load_sent_log(conn, now, trace)
    eligible = [s for s in stories if s.story_id not in sent_ids and _is_eligible(s, settings)]
    reasons: Counter[str] = Counter()

    if eligible and in_quiet_hours(settings, local_now):
        for story in eligible:
            _trace_story(trace, story, "suppressed", "quiet_hours")
        reasons["quiet_hours"] = len(eligible)
        return NotifyResult(suppressed=len(eligible), reasons=dict(reasons))

    budget = _remaining_budget(settings, sent_log, now, local_now)
    sent = overflow = 0
    for story in eligible:
        if budget <= 0:
            overflow += 1
            _trace_story(trace, story, "suppressed", "over_budget")
            continue
        header, body = _toast_text(story)
        if _deliver(sender, header, body, trace):
            reasons["sender_error"] += 1
        budget -= 1
        sent += 1
        sent_ids[story.story_id] = now
        sent_log.append(now)
        _trace_story(trace, story, "sent", None)
    if overflow:
        reasons["over_budget"] = overflow
        _send_overflow(
            conn,
            overflow,
            settings=settings,
            now=now,
            sender=sender,
            trace=trace,
            sent_log=sent_log,
            reasons=reasons,
        )
    if sent or overflow:
        _save_state(conn, sent_ids, sent_log)
    return NotifyResult(sent=sent, suppressed=overflow, overflow=overflow, reasons=dict(reasons))
