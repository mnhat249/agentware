"""End to end through the runner with S04's real summarizer and a mocked LLM (T14)."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import httpx
import pytest

from agentware.agent.runner import RunOutcome, run_once
from agentware.agent.summarize_seam import make_summarize_step
from agentware.collectors.base import CollectContext
from agentware.config import Settings
from agentware.digest import write as write_digest
from agentware.models import RawItem, RunStatus, SummaryStatus
from agentware.safety.killswitch import KillSwitch
from agentware.store import connect, repo
from agentware.tools.http import HttpGateway
from agentware.trace.writer import TraceSink
from tests.agent.test_runner import FakeCollector, Recorder, events_of, make_deps
from tests.summarize.conftest import FakeServers, answer_for, gemini_ok, keenable_none, sent_ids

TERM = {
    "term": "speculative decoding",
    "fields": ["NLP"],
    "expansion": None,
    "definition": "A way to speed up text generation by drafting tokens with a small model.",
}


class TermCollector(FakeCollector):
    """Like FakeCollector, but the text mentions a glossary term."""

    def fetch(self, ctx: CollectContext) -> list[RawItem]:
        items = super().fetch(ctx)
        return [
            item.model_copy(
                update={"text": "A new language model uses speculative decoding to run faster."}
            )
            for item in items
        ]


def _settings() -> Settings:
    settings = Settings()
    settings.summarize.pace_s = 0
    return settings


def _gateway_factory(
    servers: FakeServers,
) -> Callable[[sqlite3.Connection, TraceSink, KillSwitch, Settings], HttpGateway]:
    def factory(
        _conn: sqlite3.Connection, trace: TraceSink, killswitch: KillSwitch, _s: Settings
    ) -> HttpGateway:
        return HttpGateway(
            killswitch=killswitch,
            trace=trace,
            transport=httpx.MockTransport(servers),
            retries=0,
            sleep=lambda _x: None,
        )

    return factory


def _servers(gemini: Callable[[httpx.Request], httpx.Response] | None = None) -> FakeServers:
    return FakeServers(
        gemini=gemini or (lambda r: gemini_ok(answer_for(sent_ids(r)))),
        keenable=keenable_none,
        pages=lambda r: httpx.Response(404),
    )


def _run(
    servers: FakeServers,
    keys: Mapping[str, str],
    *,
    collector: FakeCollector | None = None,
    recorder: Recorder | None = None,
    killswitch: KillSwitch | None = None,
) -> tuple[RunOutcome, Recorder]:
    recorder = recorder or Recorder()
    deps = make_deps(
        recorder,
        collector or TermCollector(),
        killswitch=killswitch,
        summarizer=make_summarize_step(keys=lambda: keys),
        digest_writer=write_digest,
        settings_loader=lambda: (_settings(), []),
        gateway_factory=_gateway_factory(servers),
    )
    return run_once(trigger="test", deps=deps), recorder


def test_no_keys_keeps_stories_pending_and_writes_digest() -> None:
    servers = _servers()
    outcome, _ = _run(servers, {})
    assert outcome.status is RunStatus.OK
    assert outcome.summary is not None and outcome.summary.available is True
    assert outcome.counts["summarized"] == 0 and outcome.counts["pending"] == 3
    assert outcome.digest_path is not None
    text = outcome.digest_path.read_text(encoding="utf-8")
    assert "no API key set" in text
    assert servers.to("generativelanguage.googleapis.com") == []


def test_gemini_summaries_reach_the_digest_with_new_terms() -> None:
    servers = _servers(
        lambda r: gemini_ok(
            answer_for(sent_ids(r), **{sid: {"terms": [TERM]} for sid in sent_ids(r)})
        )
    )
    outcome, _ = _run(servers, {"GEMINI_API_KEY": "test-key"})
    assert outcome.status is RunStatus.OK
    summary = outcome.summary
    assert summary is not None
    assert len(summary.done) == 3 and outcome.counts["summarized"] == 3
    assert summary.usage == {"gemini": 1}
    assert summary.usage_line.startswith("Gemini 1/")
    assert [t.term for t in summary.new_terms] == ["speculative decoding"]
    assert summary.new_terms[0].definition.startswith("A way to speed up")
    assert outcome.digest_path is not None
    text = outcome.digest_path.read_text(encoding="utf-8")
    assert "explained" in text  # title_en from the model
    assert "New terms this run" in text and "speculative decoding" in text
    # The key never reaches the trace.
    assert "test-key" not in json.dumps(events_of(outcome))
    with connect() as conn:
        for sid in summary.done:
            row = repo.get_summary(conn, sid)
            assert row is not None and row.status is SummaryStatus.DONE


def test_summarizer_crash_gives_unsummarized_digest(monkeypatch: pytest.MonkeyPatch) -> None:
    from agentware.summarize import router

    def boom(self: Any, *_a: Any, **_k: Any) -> Any:
        raise RuntimeError("provider exploded")

    monkeypatch.setattr(router.Summarizer, "run", boom)
    outcome, _ = _run(_servers(), {"GEMINI_API_KEY": "test-key"})
    assert outcome.status is RunStatus.OK
    assert outcome.summary is not None
    assert set(outcome.summary.pending.values()) == {"summarizer error: RuntimeError"}
    assert outcome.digest_path is not None and outcome.digest_path.is_file()
    errors = [e for e in events_of(outcome) if e["event"] == "error" and e["step"] == "summarize"]
    assert errors and errors[0]["error"] == "RuntimeError"


def test_kill_switch_during_summarize_kills_the_run(tmp_path: Path) -> None:
    killswitch = KillSwitch(tmp_path / "STOP")

    def gemini(request: httpx.Request) -> httpx.Response:
        killswitch.stop("test: stop during summarize")
        return gemini_ok(answer_for(sent_ids(request)))

    outcome, recorder = _run(_servers(gemini), {"GEMINI_API_KEY": "k"}, killswitch=killswitch)
    assert outcome.status is RunStatus.KILLED
    assert outcome.digest_path is None and recorder.notified == []
    assert events_of(outcome)[-1]["event"] == "run_end"
