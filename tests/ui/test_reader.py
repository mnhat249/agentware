"""Reader bridge (S07b redesign): setup, topics, briefing, agent status, feeds by URL."""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from agentware.app import monitor
from agentware.app.service import AppService
from agentware.models import Field, StoryLabel
from agentware.safety.killswitch import KillSwitch
from agentware.store import repo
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
        clock=lambda: NOW,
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


def test_activity_lists_new_articles_per_source(db: sqlite3.Connection, tmp_path: Path) -> None:
    keep = add_story(db, 1, summary="Intro", source="hn")
    gone = add_story(db, 2, source="hn")
    many = [add_story(db, n, source="gh") for n in range(10, 23)]  # 13 stories from one source
    db.execute("DELETE FROM stories WHERE id = ?", (gone,))
    db.commit()
    new = lambda sid, src, title: {  # noqa: E731
        "event": "decision", "step": "pipeline", "decision": "new_story",
        "source": src, "story": sid, "title": title,
    }  # fmt: skip
    events = [
        {"event": "decision", "step": "collect", "decision": "source_ok", "source": "hn", "items": 30},
        {"event": "decision", "step": "collect", "decision": "source_ok", "source": "gh", "items": 50},
        {"event": "decision", "step": "collect", "decision": "source_ok", "source": "quiet", "items": 4},
        new(keep, "hn", "Story 1 <b>title</b>"),
        new(gone, "hn", "Deleted"),
        *[new(sid, "gh", "x") for sid in many],
    ]  # fmt: skip
    trace = tmp_path / "r_1.jsonl"
    lines = [json.dumps({"ts": "x", "run_id": "r_1", **e}) for e in events]
    trace.write_text("\n".join(lines), encoding="utf-8")
    repo.start_run(db, "r_1", started_at=NOW, trace_file=str(trace))
    write_status("idle", run_id="r_1")
    out = reader().activity()
    assert "log" not in out
    by_source = {u["source_id"]: u for u in out["updates"]}
    assert out["updates"][0]["source_id"] == "gh"  # most new first
    assert by_source["gh"]["fetched"] == 50 and len(by_source["gh"]["new"]) == 10
    assert by_source["gh"]["more"] == 3
    assert by_source["hn"]["new"] == [{"id": keep, "title": "English title 1"}]
    assert by_source["quiet"]["new"] == [] and by_source["quiet"]["fetched"] == 4
    json.dumps(out)


def test_activity_and_term_are_json(db: sqlite3.Connection) -> None:
    r = reader()
    json.dumps(r.activity())
    assert r.term(999999) is None


def test_scholar_status_never_returns_a_key(db: sqlite3.Connection, monkeypatch: Any) -> None:
    monkeypatch.setenv("SEMANTIC_SCHOLAR_API_KEY", "s3cret-value")
    out = reader().scholar_status()
    assert out == {"papers": 0, "key": True} and "s3cret" not in json.dumps(out)


def test_paper_card_and_links_are_limited_to_the_paper(db: sqlite3.Connection) -> None:
    from agentware.scholar.models import Link, PaperMeta
    from agentware.store import paper_cards, papers

    sid = add_story(db, 1, summary="Intro")
    papers.upsert_paper(
        db,
        PaperMeta(
            arxiv_id="2611.00009", title="T", abstract="A" * 300, story_id=sid,
            code_url="https://github.com/a/b", models=[Link("a/m", "https://huggingface.co/a/m")],
        ),
        NOW,
    )  # fmt: skip
    paper_cards.save_card(db, "2611.00009", {"fields": {}, "questions": []}, model="m", now=NOW)
    opened: list[str] = []
    r = reader()
    r._open_url = opened.append  # type: ignore[method-assign]
    card = r.paper_card(sid)
    assert card is not None and card["pdf_url"] == "https://arxiv.org/pdf/2611.00009"
    assert card["card"]["model"] == "m" and r.paper_card(99999) is None
    json.dumps(card)
    assert r.open_paper_link(sid, "https://github.com/a/b") == {"ok": True}
    assert r.open_paper_link(sid, "https://evil.example/x")["ok"] is False
    assert r.open_paper_link(99999, "https://github.com/a/b")["ok"] is False
    assert opened == ["https://github.com/a/b"]


def test_thread_bridge_roundtrip_and_errors(db: sqlite3.Connection) -> None:
    r = reader()
    bad = r.create_thread("T", [], ["nonsense"])
    assert bad["ok"] is False and "arXiv" in bad["error"]
    made = r.create_thread("Efficient RL", ["offline RL"], ["2611.00001"])
    assert made["ok"] is True
    assert r.add_thread_paper(made["id"], "https://arxiv.org/abs/2611.00002")["ok"] is True
    assert r.add_thread_paper(9999, "2611.00002")["ok"] is False
    [summary] = r.threads()
    assert summary["papers"] == 2 and summary["new"] == 0
    view = r.thread(made["id"])
    assert view is not None and len(view["papers"]) == 2
    json.dumps(view)
    assert r.set_author_followed("A1", "Ada L.", True) == {"ok": True}
    assert r.followed_authors()["authors"] == [{"id": "A1", "name": "Ada L."}]
    assert r.paper_neighbors(99999) is None
    assert r.delete_thread(made["id"])["ok"] is True and r.thread(made["id"]) is None


def test_agent_started_by_the_window_stays_alive_after_a_cli_run(db: sqlite3.Connection) -> None:
    # Found while recording the demo: `agentware run --once` beside the window rewrote
    # status.json with its own pid and exited. The window's paused agent only republishes on
    # change, so the status line said "Starting…" forever.
    spawned: list[Any] = []
    r = reader(spawned=spawned, alive=False)  # the pid in status.json is gone
    assert r.ensure_agent()["started"] is True
    assert r.status()["state"] == "starting"  # nothing written since the agent was started
    write_status("paused", updated=NOW + timedelta(minutes=1))  # left by the finished CLI run
    r.pause_schedule()
    assert r.status()["state"] == "paused"
    assert r.ensure_agent()["started"] is False  # still one agent
    spawned[0].poll = lambda: 0  # the window's agent exits
    assert r.status()["state"] == "not_responding"


def test_no_bridge_method_shadows_a_browser_global() -> None:
    # pywebview builds each JS stub from the Python parameter names, so a parameter called
    # `window` hides the page's window object inside the stub and the call can never return
    # (found while recording the demo: Deadlines always said "Couldn't load deadlines.").
    import inspect

    reserved = {"window", "document", "self_", "globalThis", "pywebview", "arguments"}
    bad = [
        f"{name}({param})"
        for name, fn in inspect.getmembers(ReaderBridge, inspect.isfunction)
        if not name.startswith("_")
        for param in inspect.signature(fn).parameters
        if param in reserved
    ]
    assert bad == []
