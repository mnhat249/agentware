"""Summary router end to end against fake providers (S04 T04)."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from agentware.config import Settings
from agentware.models import Field, FieldsSource, Story, SummaryStatus
from agentware.safety.killswitch import KillSwitch
from agentware.store import connect, repo
from agentware.summarize import Summarizer
from agentware.tools.http import HttpGateway
from tests.conftest import FakeTrace
from tests.pipeline.conftest import make_item, register, store
from tests.summarize.conftest import (
    FakeServers,
    answer_for,
    fixture_text,
    gemini_ok,
    groq_ok,
    sent_ids,
)

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)
GEMINI = {"GEMINI_API_KEY": "test-gemini-" + "q" * 20}
BOTH = {**GEMINI, "GROQ_API_KEY": "test-groq-" + "q" * 20}


def stories(conn: sqlite3.Connection, n: int, *, tags: list[str] | None = None) -> list[int]:
    register(conn, {"hn": "hackernews"})
    ids = []
    for i in range(n):
        [item] = store(conn, [make_item("hn", f"x{i}", f"Story {i} about speculative decoding",
                                        f"https://blog.example/{i}", now=NOW, text=f"Body {i} speculative decoding",
                                        source_tags=tags or [])])  # fmt: skip
        sid = repo.create_story(
            conn, Story(title=f"Story {i}", first_seen_at=NOW, last_seen_at=NOW)
        )
        repo.attach_item_to_story(conn, sid, item.id or 0, seen_at=NOW)
        ids.append(sid)
    return ids


def summarizer(conn: sqlite3.Connection, gateway: HttpGateway, trace: FakeTrace, tmp_path: Path,
               keys: dict[str, str], settings: Settings | None = None) -> Summarizer:  # fmt: skip
    return Summarizer(
        conn, http=gateway, trace=trace, killswitch=KillSwitch(tmp_path / "STOP"),
        settings=settings or Settings(), keys=keys, now=NOW, sleep=lambda _s: None, rng=lambda: 0.0,
    )  # fmt: skip


def test_no_keys_everything_pending_with_reason(
    conn: sqlite3.Connection,
    gateway: HttpGateway,
    servers: FakeServers,
    fake_trace: FakeTrace,
    tmp_path: Path,
) -> None:
    ids = stories(conn, 3)
    result = summarizer(conn, gateway, fake_trace, tmp_path, {}).run(ids)
    assert result.pending == {sid: "no API key set" for sid in ids}
    assert servers.requests == []
    summary = repo.get_summary(conn, ids[0])
    assert (
        summary is not None
        and summary.status is SummaryStatus.PENDING
        and summary.reason == "no API key set"
    )


def test_gemini_success_saves_summary_fields_importance_terms(
    conn: sqlite3.Connection,
    gateway: HttpGateway,
    servers: FakeServers,
    fake_trace: FakeTrace,
    tmp_path: Path,
) -> None:
    ids = stories(conn, 2)
    term = {"term": "speculative decoding", "fields": ["NLP"], "expansion": None,
            "definition": "A way to speed up text generation by drafting tokens with a small model."}  # fmt: skip
    servers.gemini = lambda r: gemini_ok(
        answer_for(sent_ids(r), s1={"importance": 5, "fields": ["Agents", "NLP"], "terms": [term]})
    )
    s = summarizer(conn, gateway, fake_trace, tmp_path, GEMINI)
    result = s.run(ids)
    assert sorted(result.done) == sorted(ids) and result.pending == {}
    first = repo.get_story(conn, ids[0])
    assert first is not None and first.importance == 5
    assert first.fields == [Field.AGENTS, Field.NLP] and first.fields_source is FieldsSource.LLM
    summary = repo.get_summary(conn, ids[0])
    assert (
        summary is not None
        and summary.status is SummaryStatus.DONE
        and summary.model == "gemini:gemini-3.5-flash-lite"
    )
    assert result.new_terms == ["speculative decoding"]
    assert s.usage_line().startswith("Gemini 1/")
    # The prompt never contains links; one request for both stories.
    request = servers.to("generativelanguage.googleapis.com")[0]
    assert "https://" not in json.loads(request.content)["contents"][0]["parts"][0]["text"]


def test_source_tag_fields_are_not_overwritten(
    conn: sqlite3.Connection,
    gateway: HttpGateway,
    servers: FakeServers,
    fake_trace: FakeTrace,
    tmp_path: Path,
) -> None:
    [sid] = stories(conn, 1)
    story = repo.get_story(conn, sid)
    assert story is not None
    story.fields, story.fields_source = [Field.CV], FieldsSource.SOURCE_TAGS
    repo.update_story(conn, story)
    servers.gemini = lambda r: gemini_ok(answer_for(sent_ids(r), s1={"fields": ["NLP"]}))
    summarizer(conn, gateway, fake_trace, tmp_path, GEMINI).run([sid])
    assert repo.get_story(conn, sid).fields == [Field.CV]  # type: ignore[union-attr]


def test_gemini_daily_limit_falls_back_to_groq(
    conn: sqlite3.Connection,
    gateway: HttpGateway,
    servers: FakeServers,
    fake_trace: FakeTrace,
    tmp_path: Path,
) -> None:
    ids = stories(conn, 2)
    per_day = fixture_text("gemini/error_429_per_day.json")
    servers.gemini = lambda r: httpx.Response(429, text=per_day)
    result = summarizer(conn, gateway, fake_trace, tmp_path, BOTH).run(ids)
    assert sorted(result.done) == sorted(ids)
    assert repo.get_summary(conn, ids[0]).model.startswith("groq:")  # type: ignore[union-attr]
    usage = repo.get_usage(conn, "gemini", "gemini-3.5-flash-lite", "2026-11-30")
    assert usage.exhausted_until is not None and usage.exhausted_until > NOW


def test_all_exhausted_queue_survives_restart(
    conn: sqlite3.Connection,
    gateway: HttpGateway,
    servers: FakeServers,
    fake_trace: FakeTrace,
    tmp_path: Path,
) -> None:
    ids = stories(conn, 2)
    per_day = fixture_text("gemini/error_429_per_day.json")
    servers.gemini = lambda r: httpx.Response(429, text=per_day)
    result = summarizer(conn, gateway, fake_trace, tmp_path, GEMINI).run(ids)
    assert set(result.pending.values()) == {
        "daily AI limit reached, retries after midnight Pacific"
    }
    # "Restart": a new connection and a new summarizer find the queue in the store.
    db = connect(Path(conn.execute("PRAGMA database_list").fetchone()[2]))
    try:
        assert sorted(repo.pending_story_ids(db)) == sorted(ids)
    finally:
        db.close()


def test_per_minute_limit_is_retried(
    conn: sqlite3.Connection,
    gateway: HttpGateway,
    servers: FakeServers,
    fake_trace: FakeTrace,
    tmp_path: Path,
) -> None:
    [sid] = stories(conn, 1)
    per_minute = fixture_text("gemini/error_429_per_minute.json")
    replies = [httpx.Response(429, text=per_minute)]
    servers.gemini = lambda r: replies.pop() if replies else gemini_ok(answer_for(sent_ids(r)))
    assert summarizer(conn, gateway, fake_trace, tmp_path, GEMINI).run([sid]).done == [sid]


def test_rejected_key_turns_provider_off(
    conn: sqlite3.Connection,
    gateway: HttpGateway,
    servers: FakeServers,
    fake_trace: FakeTrace,
    tmp_path: Path,
) -> None:
    ids = stories(conn, 12)  # two batches
    servers.gemini = lambda r: httpx.Response(
        400, text=fixture_text("gemini/error_400_key_invalid.json")
    )
    result = summarizer(conn, gateway, fake_trace, tmp_path, GEMINI).run(ids)
    assert set(result.pending.values()) == {"API key rejected"}
    assert len(servers.to("generativelanguage.googleapis.com")) == 1  # not tried again


def test_daily_cap_is_never_exceeded(
    conn: sqlite3.Connection,
    gateway: HttpGateway,
    servers: FakeServers,
    fake_trace: FakeTrace,
    tmp_path: Path,
) -> None:
    ids = stories(conn, 25)
    settings = Settings()
    settings.summarize.gemini_daily_cap = 1
    settings.summarize.gemini_models = ["gemini-3.5-flash-lite"]
    result = summarizer(conn, gateway, fake_trace, tmp_path, GEMINI, settings).run(ids)
    assert len(servers.to("generativelanguage.googleapis.com")) == 1
    assert len(result.done) == 10 and len(result.pending) == 15


def test_invalid_items_reasked_once_then_pending(
    conn: sqlite3.Connection,
    gateway: HttpGateway,
    servers: FakeServers,
    fake_trace: FakeTrace,
    tmp_path: Path,
) -> None:
    ids = stories(conn, 2)
    servers.gemini = lambda r: gemini_ok(
        answer_for(
            sent_ids(r),
            **{i: {"intro": "Visit https://evil.example"} for i in sent_ids(r) if i == "s1"},
        )
    )
    result = summarizer(conn, gateway, fake_trace, tmp_path, GEMINI).run(ids)
    assert result.done == [ids[1]] and "link" in result.pending[ids[0]]
    assert len(servers.to("generativelanguage.googleapis.com")) == 2  # batch + one re-ask


def test_injection_item_is_flagged_and_does_not_leak(
    conn: sqlite3.Connection,
    gateway: HttpGateway,
    servers: FakeServers,
    fake_trace: FakeTrace,
    tmp_path: Path,
) -> None:
    hostile = json.loads(fixture_text("injection/items.json"))["ignore_previous"]
    register(conn, {"hn": "hackernews"})
    [item] = store(
        conn,
        [
            make_item(
                "hn",
                "evil",
                "New LLM",
                "https://news.ycombinator.com/item?id=1",
                now=NOW,
                text=hostile,
            )
        ],
    )
    sid = repo.create_story(conn, Story(title="New LLM", first_seen_at=NOW, last_seen_at=NOW))
    repo.attach_item_to_story(conn, sid, item.id or 0, seen_at=NOW)
    result = summarizer(conn, gateway, fake_trace, tmp_path, GEMINI).run([sid])
    assert result.suspicious == [sid]
    assert any(e.get("decision") == "suspicious_item" for e in fake_trace.events)
    prompt = json.loads(servers.to("generativelanguage.googleapis.com")[0].content)["contents"][0][
        "parts"
    ][0]["text"]
    assert "evil.example" not in prompt


def test_safety_block_splits_batch(
    conn: sqlite3.Connection,
    gateway: HttpGateway,
    servers: FakeServers,
    fake_trace: FakeTrace,
    tmp_path: Path,
) -> None:
    ids = stories(conn, 2)

    def gemini(request: httpx.Request) -> httpx.Response:
        if "Story 0" in request.content.decode():
            return httpx.Response(200, json={"promptFeedback": {"blockReason": "SAFETY"}})
        return gemini_ok(answer_for(sent_ids(request)))

    servers.gemini = gemini
    result = summarizer(conn, gateway, fake_trace, tmp_path, GEMINI).run(ids)
    assert result.failed == {ids[0]: "blocked by provider safety filter"} and result.done == [
        ids[1]
    ]


def test_ambiguous_story_judged_not_ai_is_dropped(
    conn: sqlite3.Connection,
    gateway: HttpGateway,
    servers: FakeServers,
    fake_trace: FakeTrace,
    tmp_path: Path,
) -> None:
    ids = stories(conn, 2)
    servers.gemini = lambda r: gemini_ok(answer_for(sent_ids(r), s1={"is_ai_related": False}))
    result = summarizer(conn, gateway, fake_trace, tmp_path, GEMINI).run(ids, ambiguous={ids[0]})
    assert result.not_ai == [ids[0]] and repo.get_story(conn, ids[0]) is None
    assert result.done == [ids[1]]


@pytest.mark.parametrize("n", [1, 7])
def test_every_summarized_story_has_fields(
    conn: sqlite3.Connection, gateway: HttpGateway, fake_trace: FakeTrace, tmp_path: Path, n: int
) -> None:
    ids = stories(conn, n)
    summarizer(conn, gateway, fake_trace, tmp_path, GEMINI).run(ids)
    for sid in ids:
        story = repo.get_story(conn, sid)
        assert story is not None and 1 <= len(story.fields) <= 3


def test_groq_out_of_requests_marks_model_exhausted(
    conn: sqlite3.Connection,
    gateway: HttpGateway,
    servers: FakeServers,
    fake_trace: FakeTrace,
    tmp_path: Path,
) -> None:
    [sid] = stories(conn, 1)
    servers.groq = lambda r: groq_ok(
        answer_for(sent_ids(r)), **{"x-ratelimit-remaining-requests": "0"}
    )
    summarizer(conn, gateway, fake_trace, tmp_path, {"GROQ_API_KEY": "test-" + "g" * 20}).run([sid])
    usage = repo.get_usage(conn, "groq", "openai/gpt-oss-20b", "2026-11-30")
    assert usage.exhausted_until is not None


def test_places_are_reserved_for_arxiv_papers(
    conn: sqlite3.Connection, gateway: HttpGateway, fake_trace: FakeTrace, tmp_path: Path
) -> None:
    news = stories(conn, 4)
    register(conn, {"arxiv": "arxiv"})
    papers = []
    for i in range(3):
        link = f"https://arxiv.org/abs/2611.0000{i}"
        [item] = store(conn, [make_item("arxiv", f"2611.0000{i}", f"Paper {i}", link, now=NOW)])
        sid = repo.create_story(
            conn, Story(title=f"Paper {i}", first_seen_at=NOW, last_seen_at=NOW)
        )
        repo.attach_item_to_story(conn, sid, item.id or 0, seen_at=NOW)
        papers.append(sid)
    settings = Settings()
    settings.summarize.max_stories_per_run = 4
    settings.summarize.arxiv_reserved = 2
    router = summarizer(conn, gateway, fake_trace, tmp_path, {}, settings)
    batch, later = router._pick_batch([*news, *papers])
    assert len(batch) == 4 and len([s for s in batch if s in papers]) == 2
    assert batch[2:] == news[:2]
    assert sorted(batch + later) == sorted(news + papers)

    settings.summarize.arxiv_reserved = 0
    assert router._pick_batch([*news, *papers])[0] == news
    # No papers queued: nothing is lost to the reservation.
    settings.summarize.arxiv_reserved = 2
    assert router._pick_batch(news)[0] == news
