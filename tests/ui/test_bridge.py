"""The pywebview JS bridge (S07 T00): JSON-safe results, no arbitrary links, kill switch."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from agentware.app import monitor
from agentware.app.service import AppService
from agentware.models import Field, StoryLabel
from agentware.safety.killswitch import KillSwitch
from agentware.ui.bridge import Bridge
from agentware.ui.shell import static_dir
from tests.app.conftest import NOW, add_story, clock, write_status
from tests.app.test_monitor import EVENTS, make_run


def bridge(opened: list[str] | None = None) -> Bridge:
    sink = opened if opened is not None else []
    return Bridge(
        service=AppService(clock=clock, key_lookup=lambda: {"GEMINI_API_KEY": False}),
        open_url=sink.append,
    )


def test_every_result_is_json(db: sqlite3.Connection) -> None:
    add_story(db, 1, label=StoryLabel.HOT, fields=[Field.NLP], summary="An intro.")
    b = bridge()
    for value in (b.app_state(), b.list_stories(), b.filter_options(), b.run_status(),
                  b.sources(), b.usage_today(), b.open_story(b.list_stories()["items"][0]["id"])):  # fmt: skip
        json.dumps(value)


def test_list_stories_applies_and_saves_the_filter(db: sqlite3.Connection) -> None:
    add_story(db, 1, fields=[Field.NLP])
    add_story(db, 2, fields=[Field.CV])
    b = bridge()
    page = b.list_stories({"read": "all", "field": "CV"}, 1)
    assert [s["title"] for s in page["items"]] == ["Story 2 title"]
    assert b.list_stories()["filter"]["field"] == "CV"  # remembered across calls
    bad = b.list_stories({"read": "nonsense", "field": "Astrology"}, 1)
    assert bad["filter"] == {"read": "all", "source": None, "topic": None, "field": None}


def test_open_link_only_for_the_storys_own_links(db: sqlite3.Connection) -> None:
    sid = add_story(db, 1)
    opened: list[str] = []
    b = bridge(opened)
    assert b.open_link(sid, "https://example.org/1") == {"ok": True}
    refused = b.open_link(sid, "https://evil.example/phish")
    assert refused["ok"] is False and opened == ["https://example.org/1"]
    assert b.open_link(999, "https://example.org/1")["ok"] is False


def test_open_story_marks_read_and_toggle_saved(db: sqlite3.Connection) -> None:
    sid = add_story(db, 1)
    b = bridge()
    assert b.open_story(sid)["card"]["read"] is True
    assert b.toggle_saved(sid) is True
    b.mark_unread(sid)
    assert b.list_stories({"read": "unread"}, 1)["items"][0]["id"] == sid


def test_kill_switch_and_run_now(db: sqlite3.Connection) -> None:
    write_status("idle", updated=NOW)
    b = bridge()
    assert b.run_now() == "requested"
    assert b.stop()["kill_switch"] is True and KillSwitch().is_stopped()
    assert b.run_now() == "killed"
    assert b.resume()["kill_switch"] is False


def test_run_progress_accumulates_and_names_sources(db: sqlite3.Connection, tmp_path: Path) -> None:
    trace = make_run(db, tmp_path, EVENTS[:3])
    b = bridge()
    first = b.run_progress("r_1")
    assert first["sources"] == [
        {"source_id": "hackernews", "state": "ok", "items": 29, "message": None, "ms": 3500,
         "name": "Hacker News"}
    ]  # fmt: skip
    with trace.open("a", encoding="utf-8") as fh:
        for e in EVENTS[3:]:
            fh.write(json.dumps({"run_id": "r_1", **e}) + "\n")
    second = b.run_progress("r_1")
    assert len(second["sources"]) == 4 and second["llm_calls"] == 1
    assert second["dropped"] == {"course": 1, "off_topic": 1}
    assert "should-never-show" not in json.dumps(second)


def test_source_and_feed_errors_come_back_as_messages(
    db: sqlite3.Connection, tmp_path: Path
) -> None:
    b = bridge()
    assert b.set_source_enabled("nope", False)["ok"] is False
    assert "http" in b.add_custom_feed("x1", "X", "ftp://x")["error"]


def test_custom_topics_and_feeds(db: sqlite3.Connection, tmp_path: Path) -> None:
    b = bridge()
    assert b.add_topic("Robots", "humanoid, robot arm")["ok"] is True
    assert b.topics() == [{"name": "Robots", "keywords": ["humanoid", "robot arm"]}]
    assert b.filter_options()["topics"] == ["Robots"]
    assert b.add_topic("Empty", [])["ok"] is False
    assert b.remove_topic("robots") == {"ok": True}
    assert b.remove_custom_feed("hackernews")["ok"] is False  # built-in sources stay


class FakeProc:
    def __init__(self) -> None:
        self.alive = True

    def poll(self) -> int | None:
        return None if self.alive else 0


def test_agent_off_state_and_start_agent_once(db: sqlite3.Connection) -> None:
    spawned: list[FakeProc] = []

    def spawn() -> FakeProc:
        spawned.append(FakeProc())
        return spawned[-1]

    b = Bridge(service=AppService(clock=clock, key_lookup=lambda: {}), spawn_agent=spawn)
    state = b.app_state()  # no status.json: no serve process
    assert state["primary"] == "agent_off" and state["action"] == "start_agent"
    assert b.start_agent() == {"ok": True, "started": True}
    assert b.start_agent() == {"ok": True, "started": False}  # still alive: no second copy
    spawned[0].alive = False
    assert b.start_agent()["started"] is True and len(spawned) == 2

    write_status("idle", updated=NOW)  # a live agent: nothing to start
    live = Bridge(service=AppService(clock=clock, key_lookup=lambda: {}), spawn_agent=spawn,
                  status=lambda: monitor.run_status(now=NOW))  # fmt: skip
    assert live.app_state()["primary"] != "agent_off"
    assert live.start_agent() == {"ok": True, "started": False} and len(spawned) == 2


def test_onboarding_starts_the_agent_and_requests_a_run(db: sqlite3.Connection) -> None:
    spawned: list[FakeProc] = []
    b = Bridge(service=AppService(clock=clock, key_lookup=lambda: {}),
               spawn_agent=lambda: spawned.append(FakeProc()) or spawned[-1])  # fmt: skip
    assert b.onboarding()["done"] is False
    out = b.finish_onboarding(True)
    assert out["ok"] and out["run"] == "requested" and out["started"] is True
    assert b.onboarding()["done"] is True
    KillSwitch().stop()
    assert b.finish_onboarding(True)["run"] == "killed"


def test_built_ui_is_packaged() -> None:
    assert (static_dir() / "index.html").is_file(), "run `npm run build` in src/ui/web"
