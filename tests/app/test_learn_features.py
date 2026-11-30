"""Track 2 behavior against migrated SQLite databases and a real reader bridge."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from icalendar import Calendar, Event

from agentware.app import feedback, profiles
from agentware.app.service import AppService
from agentware.config import NotifySettings
from agentware.export import obsidian
from agentware.learn import deadlines, ideas, queue, reflection, review
from agentware.learn.state import ReaderError
from agentware.notify.policy import maybe_review_reminder
from agentware.pipeline import importance, personal
from agentware.safety.killswitch import KillSwitch
from agentware.store import connect, repo
from agentware.timeutil import to_iso
from agentware.tools.cache import HttpCache
from agentware.tools.http import HttpGateway
from agentware.trace.writer import TraceEventType
from agentware.ui.reader import ReaderBridge

NOW = datetime(2026, 11, 30, 12, tzinfo=UTC)


@pytest.fixture
def conn(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    with closing(connect(tmp_path / "reader.sqlite3")) as db:
        yield db


def _story(conn: sqlite3.Connection, title: str, *, at: datetime = NOW, arxiv: str = "") -> int:
    stamp = to_iso(at)
    story_id = conn.execute(
        "INSERT INTO stories(title,first_seen_at,last_seen_at,score) VALUES (?,?,?,1) RETURNING id",
        (title, stamp, stamp),
    ).fetchone()[0]
    if arxiv:
        conn.execute("INSERT OR IGNORE INTO sources(id,kind,name) VALUES ('ax','arxiv','arXiv')")
        raw_id = conn.execute(
            """
            INSERT INTO raw_items(source_id, external_id, url, entity_key, title, text, fetched_at)
            VALUES ('ax', ?, ?, ?, ?, ?, ?) RETURNING id
            """,
            (arxiv, "https://arxiv.org/abs/" + arxiv, "arxiv:" + arxiv, title, title, stamp),
        ).fetchone()[0]
        conn.execute("INSERT INTO story_items VALUES (?, ?)", (story_id, raw_id))
    return int(story_id)


def test_wave0_upgrade_preserves_latest_vote_and_legacy_save(tmp_path: Path) -> None:
    root = Path(__file__).parents[2] / "src" / "agentware" / "store"
    path = tmp_path / "wave.sqlite3"
    with closing(sqlite3.connect(path, isolation_level=None)) as old:
        for sql in ("schema.sql", "0002_article_cache.sql", "0003_paper.sql", "0004_reader.sql"):
            old.executescript((root / sql).read_text(encoding="utf-8"))
        old.execute("PRAGMA user_version=4")
        sid = _story(old, "Saved before the update")
        old.execute("INSERT INTO user_state(story_id,saved_at) VALUES (?,?)", (sid, to_iso(NOW)))
        old.executemany(
            "INSERT INTO feedback VALUES (?, ?, NULL, ?)",
            [
                (sid, "dislike", to_iso(NOW - timedelta(days=1))),
                (sid, "like", to_iso(NOW)),
            ],
        )
    with closing(connect(path)) as upgraded:
        assert feedback.votes(upgraded, profiles.default_id(upgraded)) == {sid: "like"}
        assert queue.items(upgraded, NOW)[sid]["bucket"] == "week"
        assert queue.items(upgraded, NOW)[sid]["added_at"] == to_iso(NOW)
        assert not upgraded.execute("PRAGMA foreign_key_check").fetchall()


def test_profiles_rank_holdout_and_persist_rating(conn: sqlite3.Connection) -> None:
    seeds = [f"2410.{12340 + i}" for i in range(5)]
    for i, seed in enumerate(seeds):
        _story(conn, f"Efficient quantization for transformer inference methods {i}", arxiv=seed)
    before = [_story(conn, f"Geology and planetary ocean observations {i}") for i in range(12)]
    held_out = _story(conn, "Efficient inference and quantization for transformer architectures")
    # Predict the held-out story without drawing it as an unseen weak negative.
    repo.mark_read(conn, held_out, at=NOW)
    after = [_story(conn, f"Chemical reaction conditions and catalysis {i}") for i in range(16)]
    result = profiles.save_profile(conn, None, "Inference", "transformer quantization", seeds, NOW)
    pid = result["active"]
    assert all(seed["matched"] for seed in result["profiles"][1]["seeds"])
    global_order = [*before, held_out, *after]
    scores = dict.fromkeys(global_order, 1.0)
    estimates = personal.relevance(conn, pid, global_order)
    assert held_out in personal.order(global_order, estimates, scores)[:10]
    assert estimates[held_out].why
    assert (
        personal.order(
            global_order,
            personal.relevance(
                conn,
                profiles.default_id(conn),
                global_order,
            ),
            scores,
        )
        == global_order
    )
    feedback.set_feedback(conn, pid, held_out, "like", NOW)
    after_like = personal.order(global_order, personal.relevance(conn, pid, global_order), scores)
    feedback.set_feedback(conn, pid, held_out, "dislike", NOW)
    after_dislike = personal.order(
        global_order, personal.relevance(conn, pid, global_order), scores
    )
    assert after_like.index(held_out) < after_dislike.index(held_out)
    feedback.set_feedback(conn, pid, held_out, None, NOW)
    assert feedback.votes(conn, pid) == {}

    card = personal.session(conn, pid)["story"]
    assert card
    saved = personal.submit(conn, pid, card["id"], "skip", NOW)
    assert saved["position"] == 2 and personal.session(conn, pid) == saved
    assert personal.submit(conn, pid, card["id"], "like", NOW) == saved  # Double submit.
    assert card["id"] not in feedback.votes(conn, pid)


def test_reader_bridge_feedback_is_scoped(tmp_path: Path) -> None:
    path = tmp_path / "bridge.sqlite3"
    with closing(connect(path)) as db:
        story = _story(db, "A local story")

    def factory() -> sqlite3.Connection:
        return connect(path)

    reader = ReaderBridge(
        conn_factory=factory, service=AppService(conn_factory=factory, clock=lambda: NOW)
    )
    first = reader.list_profiles()["default"]
    other = reader.save_profile(None, "Robotics", "Robotics control", [])["active"]
    assert reader.set_story_feedback(other, story, "like")["vote"] == "like"
    assert reader.set_story_feedback(other, story, "like")["ok"]  # Idempotent.
    assert reader.story_preferences(story)["vote"] == "like"
    assert reader.select_profile(first)["ok"]
    assert reader.story_preferences(story)["vote"] is None
    assert not reader.set_story_feedback(other, 1000, "like")["ok"]


def test_importance_slots_and_catch_up_snapshot(conn: sqlite3.Connection) -> None:
    sid = _story(conn, "News", at=NOW - timedelta(hours=4))
    repo.set_setting(conn, importance.LAST_VISIT, to_iso(NOW - timedelta(days=3)))
    ids = [sid, *range(11, 25)]
    assert importance.daily_slots(conn, NOW, ids) == ids[:10]
    assert importance.daily_slots(conn, NOW, list(reversed(ids))) == ids[:10]
    assert importance.daily_slots(conn, NOW + timedelta(days=1), ids[::-1]) == ids[::-1][:10]
    snapshot = importance.catch_up(conn, NOW)
    assert snapshot and snapshot["ids"] == [sid]
    later = NOW + timedelta(hours=1)
    _story(conn, "Arrived after the catch-up window", at=later)
    assert importance.catch_up(conn, later) == snapshot
    cursor = snapshot["cursor"]
    assert isinstance(cursor, str)
    importance.mark_caught_up(conn, cursor)
    assert importance.catch_up(conn, later) is None


def test_queue_expiry_restore_and_saved_state(conn: sqlite3.Connection) -> None:
    sid = _story(conn, "Read this later")
    queue.set_item(conn, sid, "someday", "Try the technique", NOW)
    expiry = NOW + timedelta(days=30)
    assert not queue.items(conn, expiry - timedelta(milliseconds=1))[sid]["expired"]
    assert queue.items(conn, expiry)[sid]["expired"]
    assert repo.get_user_state(conn, sid).saved_at == NOW
    queue.set_item(conn, sid, "now", "Try the technique", expiry, restore=True)
    queue.purge(conn, expiry + timedelta(days=10))
    assert queue.items(conn, expiry + timedelta(days=10))[sid]["bucket"] == "now"
    assert repo.get_user_state(conn, sid).saved_at == NOW
    queue.set_item(conn, sid, "someday", "", expiry)
    queue.purge(conn, expiry + timedelta(days=37))
    assert sid not in queue.items(conn, expiry + timedelta(days=37))
    assert repo.get_user_state(conn, sid).saved_at is None


def test_queue_undo_never_replaces_newer_save(conn: sqlite3.Connection) -> None:
    sid = _story(conn, "Keep dates")
    original = queue.set_item(conn, sid, "now", "Original", NOW)
    queue.remove_item(conn, sid)
    restored = queue.undo_remove(
        conn,
        sid,
        "now",
        "Original",
        original["added_at"],
        NOW + timedelta(hours=1),
    )
    assert restored["added_at"] == original["added_at"]
    queue.set_item(conn, sid, "week", "Newer change", NOW + timedelta(hours=2))
    with pytest.raises(ReaderError, match="changed in Saved"):
        queue.undo_remove(conn, sid, "now", "Original", original["added_at"], NOW)
    assert queue.items(conn, NOW)[sid]["why"] == "Newer change"


def test_daily_review_preserves_cap_and_applies_grades_once(conn: sqlite3.Connection) -> None:
    for i in range(7):
        sid = _story(conn, f"Paper {i}")
        review.save_takeaway(conn, sid, None, f"Takeaway {i}", f"Question {i}", NOW)
    initial = review.daily(conn, NOW)
    assert initial["total"] == len(initial["cards"]) == review.LIMIT
    card = initial["cards"][0]
    graded = review.rate(conn, card["id"], card["revision"], "good", initial["day"], NOW)
    assert graded["done"] == 1
    assert review.rate(conn, card["id"], 0, "again", initial["day"], NOW) == graded
    assert review.daily(conn, NOW)["total"] == review.LIMIT
    assert review.daily(conn, NOW + timedelta(days=1))["total"] == review.LIMIT


def test_reminder_records_at_most_one_attempt(conn: sqlite3.Connection) -> None:
    sent: list[tuple[str, str]] = []

    class Sender:
        def send(self, title: str, body: str) -> None:
            sent.append((title, body))

    class Trace:
        def emit(self, step: str, event: TraceEventType | str, **fields: object) -> None:
            pass

    settings = NotifySettings(
        max_per_hour=3, max_per_day=3, quiet_hours_start="00:00", quiet_hours_end="00:00"
    )
    assert repo.get_setting(conn, review.REMINDER) is None
    assert maybe_review_reminder(conn, settings, NOW, Sender(), Trace())
    assert not maybe_review_reminder(conn, settings, NOW, Sender(), Trace())
    assert len(sent) == 1


def test_reflection_deduplicates_and_restores_note(conn: sqlite3.Connection) -> None:
    sid = _story(conn, "Read last week")
    pid = profiles.default_id(conn)
    when = NOW - timedelta(days=2)
    from agentware.learn.state import event

    event(conn, pid, sid, "read", when)
    event(conn, pid, sid, "read", when + timedelta(hours=1))
    feedback.set_feedback(conn, pid, sid, "like", when)
    feedback.set_feedback(conn, pid, sid, None, when + timedelta(hours=2))
    result = reflection.get(conn, None, "all", NOW)
    assert len(result["groups"]["read"]) == len(result["groups"]["like"]) == 1
    saved = reflection.save(conn, result["week"], "all", "The evaluation surprised me.", NOW)
    assert reflection.get(conn, saved["week"], "all", NOW)["note"] == saved["note"]


def test_ideas_export_preserves_manual_bytes_and_reuses_note_name(
    conn: sqlite3.Connection,
    tmp_path: Path,
) -> None:
    sid = _story(conn, "A linked paper")
    idea = ideas.save(conn, None, "Đề xuất mới", "Compare methods", [sid], NOW)
    assert ideas.list_ideas(conn, "đỀ XUẤT")["ideas"][0]["id"] == idea["id"]
    vault = tmp_path / "vault"
    vault.mkdir()
    output = obsidian.export(conn, [idea["id"]], vault)
    assert not output["failures"]
    dest = vault / output["files"][0]
    note = b"\r\nPersonal remarks\r\n"
    dest.write_bytes(dest.read_bytes().replace(b"\n", b"\r\n") + note)
    conn.execute("DELETE FROM stories WHERE id=?", (sid,))
    ideas.save(conn, idea["id"], "New title", "Revised", [sid], NOW)
    again = obsidian.export(conn, [idea["id"]], vault)
    assert again == output
    assert dest.read_bytes().endswith(note) and b"Revised\r\n" in dest.read_bytes()
    assert b"agentware-idea-" in (vault / f"agentware-story-{sid}.md").read_bytes()
    ideas.save(conn, idea["id"], "New title", "Revised", [], NOW)
    assert obsidian.export(conn, [idea["id"]], vault) == output
    assert b"agentware-idea-" not in (vault / f"agentware-story-{sid}.md").read_bytes()


def test_calendar_throttles_and_keeps_cache_after_failure(
    conn: sqlite3.Connection,
    tmp_path: Path,
) -> None:
    feed = Calendar()
    feed.add("version", "2.0")
    event = Event()
    event.add("uid", "arbitrary-calendar-event")
    event.add("summary", "Example AI Submission Deadline")
    event.add("dtstart", NOW + timedelta(days=5))
    event.add("x-ccfddl-id", "example27")
    feed.add_component(event)
    requests: list[httpx.Request] = []

    def reply(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if len(requests) == 1:
            return httpx.Response(200, content=feed.to_ical(), headers={"etag": '"initial"'})
        if len(requests) == 2:
            return httpx.Response(304)
        return httpx.Response(503)

    with HttpGateway(
        killswitch=KillSwitch(tmp_path / "STOP"),
        transport=httpx.MockTransport(reply),
        cache=HttpCache(conn),
        retries=3,
    ) as http:
        assert deadlines.refresh(conn, http, NOW)
        assert not deadlines.refresh(conn, http, NOW + timedelta(hours=23))
        assert deadlines.refresh(conn, http, NOW + timedelta(days=1))
        with pytest.raises(Exception, match="503"):
            deadlines.refresh(conn, http, NOW + timedelta(days=2))
    assert len(requests) == 3 and requests[1].headers["if-none-match"] == '"initial"'
    view = deadlines.list_deadlines(conn, NOW)
    assert view["stale"] and len(view["items"]) == 1
    output = deadlines.calendar_bytes(conn, [view["items"][0]["id"]], NOW)
    component = Calendar.from_ical(output).walk("VEVENT")[0]
    assert component["DTSTART"].dt == NOW + timedelta(days=5)
    assert str(component["UID"]).endswith("@agentware.local")
