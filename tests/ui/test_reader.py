"""Reader bridge (S07b redesign): setup, topics, briefing, agent status, feeds by URL."""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime
from typing import Any

from agentware.app import monitor
from agentware.app.service import AppService
from agentware.models import Field, StoryLabel
from agentware.safety.killswitch import KillSwitch
from agentware.ui.process import process_alive
from agentware.ui.reader import TOPIC_NAMES, ReaderBridge
from tests.app.conftest import NOW, add_story, clock, write_status


class FakeProc:
    def poll(self) -> int | None:
        return None


def reader(
    keys: dict[str, bool] | None = None,
    spawned: list[Any] | None = None,
    alive: bool = True,
) -> ReaderBridge:
    sink = spawned if spawned is not None else []
    return ReaderBridge(
        service=AppService(clock=clock, key_lookup=lambda: keys or {}),
        status=lambda: monitor.run_status(now=NOW),
        spawn_agent=lambda: sink.append(FakeProc()) or sink[-1],
        alive=lambda pid, seen_at: alive,
    )


def test_twelve_plain_topics_and_following(db: sqlite3.Connection) -> None:
    r = reader()
    topics = r.followed_topics()["topics"]
    assert len(topics) == len(TOPIC_NAMES) == len(Field) and all(t["on"] for t in topics)
    assert {"id": "NLP", "name": "Language models", "on": True} in topics
    assert r.set_topic_followed("Robotics", False) == {"ok": True}
    assert {"id": "Robotics", "name": "Robotics", "on": False} in r.followed_topics()["topics"]
    assert r.set_topic_followed("Astrology", False)["ok"] is False


def test_setup_saves_choices_starts_agent_and_asks_for_a_check(db: sqlite3.Connection) -> None:
    spawned: list[Any] = []
    r = reader({"GEMINI_API_KEY": True}, spawned)
    state = r.setup_state()
    assert state["done"] is False and state["summaries"] == "on"
    out = r.finish_setup(["RL"], interval_min=180, notify=False)
    assert out["ok"] and out["check"] == "requested" and out["agent_started"] is True
    assert len(spawned) == 1
    after = r.setup_state()
    assert after["done"] and after["interval_min"] == 180 and after["notify"] is False
    assert {"id": "RL", "name": "Reinforcement learning", "on": False} in after["topics"]
    assert reader().summaries() == "off"


def test_briefing_top_stories_topics_off_and_topic_filter(db: sqlite3.Connection) -> None:
    for n in range(1, 6):
        add_story(db, n, hours_ago=n, label=StoryLabel.HOT, fields=[Field.NLP])
    add_story(db, 6, hours_ago=30, fields=[Field.ROBOTICS])
    add_story(db, 7, hours_ago=2, fields=[])
    r = reader()
    b = r.briefing()
    assert [c["title"] for c in b["top"]] == ["Story 1 title", "Story 2 title", "Story 3 title"]
    assert len(b["top"]) + len(b["stories"]) == 7
    assert b["top"][0]["topic"] == "Language models"
    r.set_topic_followed("Robotics", False)
    titles = {c["title"] for c in r.briefing()["stories"]}
    assert "Story 6 title" not in titles and "Story 7 title" in titles  # untagged stays
    only = r.briefing("Robotics")  # an explicit topic still shows it
    assert [c["title"] for c in only["top"] + only["stories"]] == ["Story 6 title"]
    json.dumps(b)


def test_status_states_and_stop_start(db: sqlite3.Connection) -> None:
    spawned: list[Any] = []
    r = reader(spawned=spawned)
    assert r.status()["state"] == "starting"  # no agent yet
    write_status("idle", updated=NOW, next_run_at="2026-11-30T13:00:00+00:00")
    assert r.status()["state"] == "waiting" and r.status()["next_check_at"]
    write_status("running", updated=NOW, step="pipeline", run_id="r_1")
    s = r.status()
    assert s["state"] == "checking" and s["step"] == "pipeline"
    assert r.stop_agent()["state"] == "stopped" and KillSwitch().is_stopped()
    assert r.ensure_agent()["started"] is False  # stopped by the reader: no restart
    write_status("idle", updated=NOW)
    assert r.start_agent_again()["state"] == "waiting" and not KillSwitch().is_stopped()


def test_a_dead_idle_agent_is_started_again(db: sqlite3.Connection) -> None:
    write_status("idle", updated=NOW)  # left behind by a process that is gone
    spawned: list[Any] = []
    r = reader(spawned=spawned, alive=False)
    assert r.status()["state"] == "not_responding"
    assert r.ensure_agent()["started"] is True and len(spawned) == 1
    assert r.status()["state"] == "starting"
    assert r.ensure_agent()["started"] is False  # no second copy while it starts


def test_check_now_says_when_checks_are_paused(db: sqlite3.Connection) -> None:
    write_status("paused", updated=NOW)
    r = reader()
    r.pause_schedule()
    assert r.check_now() == {"check": "paused", "agent_started": False}
    assert r.status()["paused"] is True


def test_process_alive_checks_the_real_process() -> None:
    assert process_alive(os.getpid(), datetime.now(UTC)) is True
    assert process_alive(os.getpid(), datetime(2000, 1, 1, tzinfo=UTC)) is False  # reused id
    done = subprocess.Popen([sys.executable, "-c", "pass"])
    done.wait()
    assert process_alive(done.pid, datetime.now(UTC)) is False


def test_add_feed_by_url_only(db: sqlite3.Connection) -> None:
    r = reader()
    first = r.add_feed("https://www.example.org/feed.xml")
    assert first == {"ok": True, "source_id": "rss:custom:example-org", "name": "example.org"}
    assert r.add_feed("ftp://nope")["ok"] is False


def test_activity_and_term_are_json(db: sqlite3.Connection) -> None:
    r = reader()
    json.dumps(r.activity())
    assert r.term(999999) is None
