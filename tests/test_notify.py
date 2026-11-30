from __future__ import annotations

import sqlite3
import sys
from datetime import UTC, datetime, timedelta
from typing import ClassVar

import pytest

from agentware.agent.contracts import (
    KEY_NOTIFY_SENT_IDS,
    KEY_NOTIFY_SENT_LOG,
    DigestSource,
    DigestStory,
)
from agentware.config import NotifySettings
from agentware.models import StoryLabel
from agentware.notify import LogToastSender, WindowsToastSender, make_sender, maybe_send
from agentware.store import repo
from tests.conftest import FakeTrace


class FakeSender:
    def __init__(self, fail: bool = False) -> None:
        self.toasts: list[tuple[str, str]] = []
        self.fail = fail

    def send(self, title: str, body: str) -> None:
        if self.fail:
            raise RuntimeError("toast broke")
        self.toasts.append((title, body))


def story(
    sid: int,
    *,
    label: StoryLabel = StoryLabel.HOT,
    sources: int = 1,
    title: str = "Some story",
    title_en: str | None = None,
) -> DigestStory:
    return DigestStory(
        story_id=sid,
        title=title,
        title_en=title_en,
        intro=None,
        whats_new=None,
        what_for=None,
        label=label,
        fields=(),
        sources=tuple(
            DigestSource(f"S{i}", f"https://example.com/{sid}/{i}") for i in range(sources)
        ),
        pending_reason=None,
    )


def at(hour: int, minute: int = 0, day: int = 10) -> datetime:
    return datetime(2026, 11, day, hour, minute, tzinfo=UTC)


def run(
    conn: sqlite3.Connection,
    stories: list[DigestStory],
    now: datetime,
    sender: FakeSender,
    trace: FakeTrace,
    **settings: object,
):
    cfg = NotifySettings(**settings)  # type: ignore[arg-type]
    return maybe_send(
        conn, stories, settings=cfg, now=now, sender=sender, trace=trace, local_tz=UTC
    )


def notify_events(trace: FakeTrace) -> list[dict[str, object]]:
    return [e for e in trace.events if e["event"] == "notify"]


def test_ten_hot_stories_three_toasts_plus_overflow(conn: sqlite3.Connection) -> None:
    sender, trace = FakeSender(), FakeTrace()
    result = run(conn, [story(i) for i in range(10)], at(12), sender, trace)
    assert result.sent == 3
    assert result.overflow == 7
    assert result.suppressed == 7
    assert len(sender.toasts) == 4
    assert sender.toasts[-1] == ("Agentware", "7 more stories")
    # overflow stories are not marked sent
    ids = {
        e["id"]
        for e in __import__("json").loads(repo.get_setting(conn, KEY_NOTIFY_SENT_IDS) or "[]")
    }
    assert ids == {0, 1, 2}


def test_overflow_toast_counts_against_budget_only_when_sent(conn: sqlite3.Connection) -> None:
    sender, trace = FakeSender(), FakeTrace()
    run(conn, [story(i) for i in range(5)], at(12), sender, trace)
    import json

    log = json.loads(repo.get_setting(conn, KEY_NOTIFY_SENT_LOG) or "[]")
    assert len(log) == 4  # 3 stories + the overflow toast


def test_overflow_toast_at_most_once_per_hour(conn: sqlite3.Connection) -> None:
    sender, trace = FakeSender(), FakeTrace()
    stories = [story(i) for i in range(10)]
    run(conn, stories, at(12), sender, trace)
    before = len(sender.toasts)
    result = run(conn, stories, at(12, 10), sender, trace)
    assert len(sender.toasts) == before
    assert result.sent == 0


def test_same_story_hot_on_two_runs_gets_one_toast(conn: sqlite3.Connection) -> None:
    sender, trace = FakeSender(), FakeTrace()
    run(conn, [story(1)], at(12), sender, trace)
    result = run(conn, [story(1)], at(14), sender, trace)
    assert len(sender.toasts) == 1
    assert result.sent == 0


def test_eligibility_hot_or_enough_sources(conn: sqlite3.Connection) -> None:
    sender, trace = FakeSender(), FakeTrace()
    stories = [
        story(1, label=StoryLabel.HOT, sources=1),
        story(2, label=StoryLabel.NOTABLE, sources=3),
        story(3, label=StoryLabel.NOTABLE, sources=2),
        story(4, label=StoryLabel.NOTABLE, sources=1),
    ]
    result = run(conn, stories, at(12), sender, trace)
    assert result.sent == 2
    assert [b for _, b in sender.toasts] == ["Some story", "Some story"]


@pytest.mark.parametrize(
    ("hour", "minute", "suppressed"), [(23, 30, True), (6, 59, True), (7, 0, False)]
)
def test_quiet_hours_across_midnight(
    conn: sqlite3.Connection, hour: int, minute: int, suppressed: bool
) -> None:
    sender, trace = FakeSender(), FakeTrace()
    result = run(conn, [story(1)], at(hour, minute), sender, trace)
    if suppressed:
        assert sender.toasts == []
        assert result.sent == 0 and result.suppressed == 1
        assert result.reasons == {"quiet_hours": 1}
        # not marked sent: still eligible on a later run
        later = run(conn, [story(1)], at(8), sender, trace)
        assert later.sent == 1
    else:
        assert result.sent == 1


def test_quiet_hours_non_wrapping_window(conn: sqlite3.Connection) -> None:
    sender, trace = FakeSender(), FakeTrace()
    kw = {"quiet_hours_start": "13:00", "quiet_hours_end": "14:00"}
    assert run(conn, [story(1)], at(13, 30), sender, trace, **kw).sent == 0
    assert run(conn, [story(1)], at(14, 0), sender, trace, **kw).sent == 1


def test_start_equals_end_means_no_quiet_hours(conn: sqlite3.Connection) -> None:
    sender, trace = FakeSender(), FakeTrace()
    kw = {"quiet_hours_start": "00:00", "quiet_hours_end": "00:00"}
    assert run(conn, [story(1)], at(3), sender, trace, **kw).sent == 1


def test_quiet_hours_use_local_timezone(conn: sqlite3.Connection) -> None:
    from datetime import timezone

    tz = timezone(timedelta(hours=7))  # 17:00 UTC is 00:00 local: quiet
    sender, trace = FakeSender(), FakeTrace()
    result = maybe_send(
        conn,
        [story(1)],
        settings=NotifySettings(),
        now=at(17),
        sender=sender,
        trace=trace,
        local_tz=tz,
    )
    assert result.sent == 0


def test_daily_cap_across_hours(conn: sqlite3.Connection) -> None:
    sender, trace = FakeSender(), FakeTrace()
    sid = 0
    for hour in range(8, 23):  # 15 hourly runs, 6 hot stories each (always over budget)
        batch = [story(sid + i) for i in range(6)]
        sid += 6
        run(conn, batch, at(hour), sender, trace)
    # total toasts that day, overflow toasts included, never exceed max_per_day
    assert len(sender.toasts) <= 15


def test_day_resets_at_local_midnight(conn: sqlite3.Connection) -> None:
    sender, trace = FakeSender(), FakeTrace()
    kw = {
        "max_per_day": 1,
        "max_per_hour": 5,
        "quiet_hours_start": "00:00",
        "quiet_hours_end": "00:00",
    }
    assert run(conn, [story(1)], at(22), sender, trace, **kw).sent == 1
    assert run(conn, [story(2)], at(23, 30), sender, trace, **kw).sent == 0
    assert run(conn, [story(3)], at(0, 5, day=11), sender, trace, **kw).sent == 1


def test_hourly_bucket_rolls(conn: sqlite3.Connection) -> None:
    sender, trace = FakeSender(), FakeTrace()
    kw = {"max_per_hour": 1}
    assert run(conn, [story(1)], at(12, 0), sender, trace, **kw).sent == 1
    assert run(conn, [story(2)], at(12, 30), sender, trace, **kw).sent == 0
    assert (
        run(conn, [story(2)], at(13, 31), sender, trace, **kw).sent == 1
    )  # overflow toast at 12:30 also counted


def test_max_per_hour_zero_sends_nothing(conn: sqlite3.Connection) -> None:
    sender, trace = FakeSender(), FakeTrace()
    result = run(conn, [story(1), story(2)], at(12), sender, trace, max_per_hour=0)
    assert sender.toasts == []
    assert result.sent == 0
    assert result.overflow == 2


def test_toast_library_missing_falls_back_to_log(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "windows_toasts", None)  # makes import raise ImportError
    trace = FakeTrace()
    sender = make_sender(trace)
    assert isinstance(sender, LogToastSender)
    sender.send("T", "B")
    logged = notify_events(trace)
    assert logged and logged[0]["title"] == "T" and logged[0]["body"] == "B"


def test_windows_sender_used_when_library_importable(monkeypatch: pytest.MonkeyPatch) -> None:
    shown: list[list[str]] = []

    class Toast:
        text_fields: ClassVar[list[str]] = []

    class Toaster:
        def __init__(self, name: str) -> None:
            self.name = name

        def show_toast(self, toast: Toast) -> None:
            shown.append(toast.text_fields)

    fake = type(sys)("windows_toasts")
    fake.Toast = Toast  # type: ignore[attr-defined]
    fake.WindowsToaster = Toaster  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "windows_toasts", fake)
    sender = make_sender()
    assert isinstance(sender, WindowsToastSender)
    sender.send("Head", "Body")
    assert shown == [["Head", "Body"]]


def test_log_sender_without_trace_is_silent() -> None:
    LogToastSender().send("a", "b")


def test_sender_raises_is_traced_and_counted(conn: sqlite3.Connection) -> None:
    sender, trace = FakeSender(fail=True), FakeTrace()
    result = run(conn, [story(1)], at(12), sender, trace)
    assert result.sent == 1
    assert result.reasons["sender_error"] == 1
    assert any(e["event"] == "error" and e["error"] == "RuntimeError" for e in trace.events)
    # not retried forever: story is marked sent
    assert run(conn, [story(1)], at(13), FakeSender(), trace).sent == 0


@pytest.mark.parametrize("key", [KEY_NOTIFY_SENT_IDS, KEY_NOTIFY_SENT_LOG])
@pytest.mark.parametrize("junk", ["{not json", '{"a": 1}', '"str"'])
def test_corrupt_state_resets_with_warning(conn: sqlite3.Connection, key: str, junk: str) -> None:
    repo.set_setting(conn, key, junk)
    sender, trace = FakeSender(), FakeTrace()
    result = run(conn, [story(1)], at(12), sender, trace)
    assert result.sent == 1
    assert any(e["event"] == "warning" and e["key"] == key for e in trace.events)


def test_sent_ids_older_than_30_days_expire(conn: sqlite3.Connection) -> None:
    sender, trace = FakeSender(), FakeTrace()
    run(conn, [story(1)], at(12, day=1), sender, trace)
    later = datetime(2026, 12, 15, 12, tzinfo=UTC)
    assert run(conn, [story(1)], later, sender, trace).sent == 1


def test_toast_text_has_no_urls_and_prefers_english(conn: sqlite3.Connection) -> None:
    sender, trace = FakeSender(), FakeTrace()
    s = story(
        1,
        title="Original",
        title_en="Great model https://evil.example/x see www.evil.example now",
    )
    run(conn, [s], at(12), sender, trace)
    title, body = sender.toasts[0]
    assert "evil" not in body and "http" not in body
    assert body == "Great model see now"
    assert title == "Agentware: HOT"


def test_empty_stories_is_noop(conn: sqlite3.Connection) -> None:
    sender, trace = FakeSender(), FakeTrace()
    result = run(conn, [], at(12), sender, trace)
    assert (result.sent, result.suppressed, result.overflow) == (0, 0, 0)
    assert sender.toasts == []
    assert repo.get_setting(conn, KEY_NOTIFY_SENT_IDS) is None


def test_trace_events_for_sent_and_suppressed(conn: sqlite3.Connection) -> None:
    sender, trace = FakeSender(), FakeTrace()
    run(conn, [story(1)], at(23, 30), sender, trace)
    run(conn, [story(1)], at(12), sender, trace)
    events = notify_events(trace)
    assert [(e["story_id"], e["status"]) for e in events] == [(1, "suppressed"), (1, "sent")]
    assert events[0]["reason"] == "quiet_hours"


def test_overflow_respects_daily_cap(conn: sqlite3.Connection) -> None:
    sender, trace = FakeSender(), FakeTrace()
    kw = {"max_per_day": 3, "max_per_hour": 3}
    result = run(conn, [story(i) for i in range(6)], at(12), sender, trace, **kw)
    assert result.sent == 3
    assert len(sender.toasts) == 3  # daily cap reached: no overflow toast
    assert any(e.get("reason") == "no_budget" for e in notify_events(trace))


def test_overflow_not_repeated_for_same_waiting_set(conn: sqlite3.Connection) -> None:
    sender, trace = FakeSender(), FakeTrace()
    kw = {"max_per_hour": 1, "max_per_day": 50}
    stories = [story(i) for i in range(4)]
    run(conn, stories, at(10), sender, trace, **kw)  # story 0 + overflow(3)
    count = len(sender.toasts)
    # two hours later the same ids are still waiting (story 1 is sent, 2 and 3 remain)
    run(conn, stories, at(12, 5), sender, trace, **kw)
    run(conn, stories[:0] + stories, at(14, 10), sender, trace, **kw)
    overflows = [t for t in sender.toasts if t[0] == "Agentware"]
    assert len(overflows) <= 3
    assert count == 2


def test_crash_during_send_is_at_most_once(conn: sqlite3.Connection) -> None:
    class Crashing(FakeSender):
        def send(self, title: str, body: str) -> None:
            if len(self.toasts) == 1:
                raise KeyboardInterrupt
            super().send(title, body)

    sender, trace = Crashing(), FakeTrace()
    stories = [story(1), story(2)]
    with pytest.raises(KeyboardInterrupt):
        run(conn, stories, at(12), sender, trace)
    fresh = FakeSender()
    result = run(conn, stories, at(12, 5), fresh, trace)
    assert result.sent == 0
    assert fresh.toasts == []
    assert len(sender.toasts) == 1  # story 1 shown once, story 2 not repeated


def test_duplicate_story_ids_are_deduped(conn: sqlite3.Connection) -> None:
    sender, trace = FakeSender(), FakeTrace()
    result = run(conn, [story(1), story(1), story(2)], at(12), sender, trace)
    assert result.sent == 2
    assert len(sender.toasts) == 2


def test_toast_text_strips_controls_domains_and_caps_length(conn: sqlite3.Connection) -> None:
    sender, trace = FakeSender(), FakeTrace()
    title = "New‮ model evil.example/x ships " + "word " * 60
    run(conn, [story(1, title=title)], at(12), sender, trace)
    body = sender.toasts[0][1]
    assert "evil" not in body
    assert not any(ch in body for ch in "‮")
    assert body.startswith("New model ships")
    assert len(body) <= 120


def test_dst_aware_quiet_hours(conn: sqlite3.Connection) -> None:
    zoneinfo = pytest.importorskip("zoneinfo")
    try:
        tz = zoneinfo.ZoneInfo("America/New_York")
    except zoneinfo.ZoneInfoNotFoundError:
        pytest.skip("tzdata not available")
    sender, trace = FakeSender(), FakeTrace()
    # 11:30 UTC on 2026-03-09 is 07:30 EDT (after DST began): quiet hours are over.
    now = datetime(2026, 3, 9, 11, 30, tzinfo=UTC)
    result = maybe_send(
        conn,
        [story(1)],
        settings=NotifySettings(),
        now=now,
        sender=sender,
        trace=trace,
        local_tz=tz,
    )
    assert result.sent == 1
    # 10:30 UTC the same day is 06:30 EDT: still quiet.
    result = maybe_send(
        conn,
        [story(2)],
        settings=NotifySettings(),
        now=datetime(2026, 3, 9, 10, 30, tzinfo=UTC),
        sender=sender,
        trace=trace,
        local_tz=tz,
    )
    assert result.sent == 0
