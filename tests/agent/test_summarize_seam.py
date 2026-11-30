from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

from agentware.agent import NewTerm, RunContext
from agentware.agent.summarize_seam import (
    MODULE,
    NOT_INSTALLED,
    adapt_result,
    make_summarize_step,
    summarize_step,
)
from agentware.config import Settings
from agentware.models import Field, Story
from agentware.safety.killswitch import KillSwitch, KillSwitchTriggered
from agentware.store import repo
from agentware.tools.http import HttpGateway
from tests.conftest import FakeTrace

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)


@pytest.fixture
def ctx(conn: sqlite3.Connection, fake_trace: FakeTrace, tmp_path: Path) -> Any:
    killswitch = KillSwitch(tmp_path / "STOP")
    with HttpGateway(killswitch=killswitch) as http:
        yield RunContext(
            run_id="r_test",
            trigger="test",
            now=NOW,
            conn=conn,
            trace=fake_trace,
            killswitch=killswitch,
            http=http,
            settings=Settings(),
            data_dir=tmp_path,
        )


def _stories(conn: sqlite3.Connection, n: int = 2) -> list[int]:
    return [
        repo.create_story(conn, Story(title=f"Story {i}", first_seen_at=NOW, last_seen_at=NOW))
        for i in range(n)
    ]


def _module(run: Any) -> ModuleType:
    mod = ModuleType(MODULE)
    mod.run = run  # type: ignore[attr-defined]
    return mod


def _importer(result: ModuleType | BaseException) -> Any:
    def importer(name: str) -> ModuleType:
        assert name == MODULE
        if isinstance(result, BaseException):
            raise result
        return result

    return importer


def test_missing_module_marks_every_story_pending(ctx: RunContext) -> None:
    ids = _stories(ctx.conn)
    missing = ModuleNotFoundError(f"No module named {MODULE!r}", name=MODULE)
    outcome = make_summarize_step(_importer(missing))(ctx, ids)
    assert outcome.available is False
    assert outcome.pending == {sid: NOT_INSTALLED for sid in ids}
    trace: FakeTrace = ctx.trace  # type: ignore[assignment]
    decisions = [e for e in trace.events if e.get("decision") == "summarize_unavailable"]
    assert len(decisions) == 1 and decisions[0]["stories"] == 2
    assert not [e for e in trace.events if e["event"] == "error"]


def test_real_import_without_s04(ctx: RunContext) -> None:
    pytest.importorskip("agentware")
    try:
        __import__(MODULE)
    except ModuleNotFoundError:
        outcome = summarize_step(ctx, _stories(ctx.conn, 1))
        assert outcome.available is False
    else:  # pragma: no cover - S04 merged; covered by T14's tests
        pytest.skip("agentware.summarize is installed")


def test_import_error_inside_summarizer_is_an_error(ctx: RunContext) -> None:
    ids = _stories(ctx.conn)
    inner = ModuleNotFoundError("No module named 'google.genai'", name="google.genai")
    outcome = make_summarize_step(_importer(inner))(ctx, ids)
    assert set(outcome.pending) == set(ids)
    assert all(r == "summarizer error: ModuleNotFoundError" for r in outcome.pending.values())
    trace: FakeTrace = ctx.trace  # type: ignore[assignment]
    errors = [e for e in trace.events if e["event"] == "error"]
    assert len(errors) == 1 and errors[0]["module"] == "google.genai"
    assert not [e for e in trace.events if e.get("decision") == "summarize_unavailable"]


def test_plain_import_error_is_an_error(ctx: RunContext) -> None:
    ids = _stories(ctx.conn, 1)
    err = ImportError("cannot import name 'router' from partially initialized module")
    outcome = make_summarize_step(_importer(err))(ctx, ids)
    assert outcome.pending == {ids[0]: "summarizer error: ImportError"}
    trace: FakeTrace = ctx.trace  # type: ignore[assignment]
    assert [e["error"] for e in trace.events if e["event"] == "error"] == ["ImportError"]


def test_result_with_only_done_is_tolerated(ctx: RunContext) -> None:
    ids = _stories(ctx.conn)
    received: list[Any] = []

    def run(stories: list[Story], run_ctx: RunContext) -> Any:
        received.append((stories, run_ctx))
        return SimpleNamespace(done=[ids[0]])

    outcome = make_summarize_step(_importer(_module(run)))(ctx, ids)
    assert outcome.available is True
    assert outcome.done == [ids[0]]
    assert outcome.pending == {} and outcome.failed == {}
    assert outcome.usage == {} and outcome.new_terms == []
    stories, run_ctx = received[0]
    assert [s.id for s in stories] == ids and run_ctx is ctx


def test_run_raising_gives_reason_and_error(ctx: RunContext) -> None:
    ids = _stories(ctx.conn)

    def run(_stories: list[Story], _ctx: RunContext) -> Any:
        raise RuntimeError("quota")

    outcome = make_summarize_step(_importer(_module(run)))(ctx, ids)
    assert outcome.pending == {sid: "summarizer error: RuntimeError" for sid in ids}
    trace: FakeTrace = ctx.trace  # type: ignore[assignment]
    assert [e["error"] for e in trace.events if e["event"] == "error"] == ["RuntimeError"]


def test_kill_switch_propagates(ctx: RunContext) -> None:
    ids = _stories(ctx.conn, 1)

    def run(_stories: list[Story], run_ctx: RunContext) -> Any:
        run_ctx.killswitch.stop("test")
        run_ctx.killswitch.check()

    with pytest.raises(KillSwitchTriggered):
        make_summarize_step(_importer(_module(run)))(ctx, ids)


def test_module_without_run(ctx: RunContext) -> None:
    ids = _stories(ctx.conn, 1)
    outcome = make_summarize_step(_importer(ModuleType(MODULE)))(ctx, ids)
    assert outcome.available is False
    assert outcome.pending == {ids[0]: "summarizer error: AttributeError"}
    trace: FakeTrace = ctx.trace  # type: ignore[assignment]
    assert [e["error"] for e in trace.events if e["event"] == "error"] == ["AttributeError"]


def test_no_stories_does_not_call_run(ctx: RunContext) -> None:
    calls: list[int] = []

    def run(_stories: list[Story], _ctx: RunContext) -> Any:
        calls.append(1)

    outcome = make_summarize_step(_importer(_module(run)))(ctx, [])
    assert outcome.available is True and calls == []


@dataclass
class _Pending:
    story_id: int
    reason: str


@dataclass
class _Term:
    term: str
    explanation: str
    first_story_id: int
    fields: list[str] = field(default_factory=list)


def test_adapter_handles_rich_shapes() -> None:
    done_obj = SimpleNamespace(story_id=5)
    result = SimpleNamespace(
        done=[1, done_obj, 1, True, "x"],
        pending=[_Pending(2, "quota exhausted"), 3],
        failed={4: "invalid JSON", "bad": "skip"},
        usage={"gemini": 23, "groq": 0.0, "bad": "n/a"},
        new_terms=[
            _Term("LoRA", "Low-rank adapters.", 1, ["DL", "Bogus", "DL"]),
            NewTerm("RAG", "Retrieval.", (Field.NLP,), 2, "Story 2"),
            SimpleNamespace(term="", definition="x", story_id=1),
        ],
    )
    out = adapt_result(result)
    assert out.done == [1, 5]
    assert out.pending == {2: "quota exhausted", 3: "summary pending"}
    assert out.failed == {4: "invalid JSON"}
    assert out.usage == {"gemini": 23, "groq": 0}
    assert [t.term for t in out.new_terms] == ["LoRA", "RAG"]
    assert out.new_terms[0].fields == (Field.DL,) and out.new_terms[0].story_id == 1


def test_adapter_handles_none_and_garbage() -> None:
    for result in (None, 42, SimpleNamespace(done=None, pending="oops", usage=[1])):
        out = adapt_result(result)
        assert out.available is True and out.done == [] and out.pending == {}
        assert out.usage == {}


def test_adapter_accepts_digit_strings_and_caps_reasons() -> None:
    result = SimpleNamespace(
        done=["7", " 8 ", "x7", "-1", "\u0661"],
        pending={"9": "r" * 500},
        failed=[_Pending(10, "")],
    )
    out = adapt_result(result)
    assert out.done == [7, 8]
    assert out.pending == {9: "r" * 200}
    assert out.failed == {10: "summary pending"}


def test_adapter_drops_ids_that_were_not_requested() -> None:
    result = SimpleNamespace(done=[1, 2, 99], pending={3: "later", 98: "x"}, failed={97: "y"})
    out = adapt_result(result, requested=[1, 2, 3])
    assert out.done == [1, 2] and out.pending == {3: "later"} and out.failed == {}


def test_step_intersects_result_with_requested_ids(ctx: RunContext) -> None:
    ids = _stories(ctx.conn, 1)

    def run(_stories: list[Story], _ctx: RunContext) -> Any:
        return SimpleNamespace(done=[ids[0], 12345])

    outcome = make_summarize_step(_importer(_module(run)))(ctx, ids)
    assert outcome.done == ids
