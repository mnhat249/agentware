"""Live monitoring + audit API (S06 T04) on top of S05's status.json and traces."""

from __future__ import annotations

import json
import sqlite3
from datetime import timedelta
from pathlib import Path

from agentware.app import monitor
from agentware.safety.killswitch import KillSwitch
from agentware.store import repo
from tests.app.conftest import NOW, write_status

EVENTS = [
    {"event": "run_start", "step": "run", "trigger": "run_now"},
    {"event": "tool_call", "step": "collect", "source": "hackernews", "output": {"status": 200}},
    {
        "event": "decision",
        "step": "collect",
        "decision": "source_ok",
        "source": "hackernews",
        "items": 29,
        "ms": 3500,
    },
    {
        "event": "tool_call",
        "step": "collect",
        "source": "rss:deepmind",
        "output": {"status": 304, "not_modified": True},
    },
    {
        "event": "decision",
        "step": "collect",
        "decision": "source_ok",
        "source": "rss:deepmind",
        "items": 0,
    },
    {
        "event": "error",
        "step": "collect",
        "source": "rss:custom:broken",
        "error": "HttpStatusError",
        "message": "HTTP 404 - feed moved?",
    },
    {
        "event": "decision",
        "step": "collect",
        "decision": "skip_source",
        "source": "bluesky:hf.co",
        "reason": "disabled",
    },
    {
        "event": "decision",
        "step": "pipeline",
        "decision": "drop",
        "reason": "course",
        "title": "Free course on LLMs",
    },
    {
        "event": "decision",
        "step": "pipeline",
        "decision": "drop",
        "reason": "off_topic",
        "title": "Pizza",
    },
    {
        "event": "decision",
        "step": "pipeline",
        "decision": "merge",
        "layer": "entity_key",
        "title": "Base-7B-GGUF",
    },
    {
        "event": "decision",
        "step": "pipeline",
        "decision": "new_story",
        "source": "hackernews",
        "story": 7,
        "title": "x",
    },
    {"event": "decision", "step": "pipeline", "decision": "probation", "item": 3},
    {
        "event": "llm_call",
        "step": "summarize",
        "provider": "gemini",
        "ok": True,
        "items": 5,
        "total_tokens": 1200,
        "api_key": "should-never-show",
    },
]


def make_run(
    db: sqlite3.Connection, tmp_path: Path, events: list[dict[str, object]], run_id: str = "r_1"
) -> Path:
    trace = tmp_path / f"{run_id}.jsonl"
    trace.write_text(
        "\n".join(json.dumps({"ts": "x", "run_id": run_id, **e}) for e in events) + "\n",
        encoding="utf-8",
    )
    repo.start_run(db, run_id, started_at=NOW, trace_file=str(trace))
    repo.upsert_source(db, source_id="hackernews", kind="hackernews", name="Hacker News")
    return trace


def test_status_not_running_running_stale_killed(db: sqlite3.Connection) -> None:
    assert monitor.run_status(now=NOW).state == "not_running"
    write_status(
        "running", run_id="r_1", step="collect", source="hackernews", items=12, llm_calls=0
    )
    live = monitor.run_status(now=NOW)
    assert (live.state, live.step, live.source, live.items) == (
        "running",
        "collect",
        "hackernews",
        12,
    )
    assert monitor.run_status(now=NOW + timedelta(minutes=3)).state == "stale"
    write_status("idle")
    KillSwitch().stop()
    killed = monitor.run_status(now=NOW)
    assert killed.state == "killed" and killed.kill_switch


def test_progress_rows_counts_and_log(db: sqlite3.Connection, tmp_path: Path) -> None:
    make_run(db, tmp_path, EVENTS)
    p = monitor.run_progress("r_1")
    assert p.sources["hackernews"].state == "ok" and p.sources["hackernews"].items == 29
    assert p.sources["rss:deepmind"].message == "not modified"
    assert p.sources["rss:custom:broken"].state == "error"
    assert p.sources["rss:custom:broken"].message == "HTTP 404 - feed moved?"
    assert p.sources["bluesky:hf.co"].state == "skipped"
    assert p.dropped == {"course": 1, "off_topic": 1} and p.merged == 1 and p.new_stories == 1
    assert p.probation == 1 and p.llm_calls == 1 and not p.finished
    assert "Hacker News: 29 posts" in p.log  # friendly source name, reader words
    assert "Skipped “Free course on LLMs” — a course or tutorial" in p.log
    assert [(u.source_id, u.story_id, u.title) for u in p.updates] == [("hackernews", 7, "x")]
    assert "Wrote 5 summaries" in p.log
    assert "should-never-show" not in json.dumps(p.log)


def test_progress_is_incremental_and_ends_killed(db: sqlite3.Connection, tmp_path: Path) -> None:
    trace = make_run(db, tmp_path, EVENTS[:3])
    first = monitor.run_progress("r_1")
    assert first.next_after == 3 and first.sources["hackernews"].items == 29
    with trace.open("a", encoding="utf-8") as fh:
        fh.write(
            json.dumps(
                {
                    "event": "error",
                    "step": "run",
                    "error": "KillSwitchTriggered",
                    "message": "stopped",
                }
            )
            + "\n"
        )
        fh.write(json.dumps({"event": "run_end", "step": "run", "status": "killed"}) + "\n")
    more = monitor.run_progress("r_1", after=first.next_after, progress=first)
    assert more.finished and more.status == "killed"
    assert more.log[-1] == "Stopped by you — the check ended early"
    assert more.sources["hackernews"].items == 29  # kept from the first read


def test_progress_tolerates_missing_or_bad_trace(db: sqlite3.Connection, tmp_path: Path) -> None:
    assert monitor.run_progress("nope").log == []
    trace = make_run(db, tmp_path, [])
    trace.write_text('not json\n{"event": "run_end", "status": "ok"}\n', encoding="utf-8")
    p = monitor.run_progress("r_1")
    assert p.finished and p.status == "ok"


def test_stop_resume_and_runs(db: sqlite3.Connection, tmp_path: Path) -> None:
    make_run(db, tmp_path, EVENTS)
    monitor.stop()
    assert KillSwitch().is_stopped()
    assert monitor.resume() is True and not KillSwitch().is_stopped()
    [run] = monitor.list_runs()
    assert run.id == "r_1" and run.has_trace and run.status == "running"
