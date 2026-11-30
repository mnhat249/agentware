from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest

from agentware.collectors.arxiv import ArxivCollector
from agentware.collectors.base import CollectorError
from agentware.collectors.registry import default_collectors, load_sources
from agentware.config import RankSettings
from agentware.enrich import SKIP_HOSTS
from agentware.models import Field, RawItem, StoryLabel
from agentware.pipeline.canonical import entity_key_for_url
from agentware.pipeline.fields import from_tags
from agentware.pipeline.filter import JunkFilter, Verdict, is_ai_only
from agentware.pipeline.rank import compute
from agentware.safety.killswitch import KillSwitch
from agentware.store.repo import RankingRow
from agentware.tools.http import HttpGateway, RateLimitedError
from tests.collectors.conftest import Harness, config, fixture_bytes
from tests.conftest import FakeTrace

# The fixture was recorded from the real API on 2026-11-30 (first 3 entries kept).
NOW = datetime(2026, 11, 30, 14, 0, tzinfo=UTC)
HEAD = '<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"><title>q</title>'


def arxiv_cfg(**options: Any) -> Any:
    return config("arxiv", **options)


def serve(body: bytes | str) -> Any:
    content = body.encode("utf-8") if isinstance(body, str) else body
    return lambda r: httpx.Response(200, content=content)


def entry(ident: str, title: str, published: str = "2026-11-27T18:00:00Z") -> str:
    return (
        f"<entry><id>{ident}</id><title>{title}</title><summary>An abstract.</summary>"
        f"<published>{published}</published></entry>"
    )


def test_recorded_fixture(harness: Harness) -> None:
    items = ArxivCollector().fetch(
        harness.ctx(serve(fixture_bytes("arxiv/query.xml")), arxiv_cfg(), now=NOW)
    )
    assert len(items) == 3
    first = items[0]
    assert first.external_id == "2611.37957"
    assert first.url == "https://arxiv.org/abs/2611.37957"
    assert first.entity_key == "arxiv:2611.37957"
    assert first.title.startswith("MultiVerse:")
    assert first.text.startswith("As agents improve")
    assert first.author is not None and first.author.endswith("et al.")
    assert first.published_at == datetime(2026, 11, 27, 18, 59, 57, tzinfo=UTC)
    assert not first.date_is_estimated and first.metric_value is None
    assert {"cs.AI", "cs.CL"} <= set(first.source_tags)
    assert {Field.ML, Field.NLP} <= from_tags(first.source_tags)


def test_one_request_with_categories_and_limit(harness: Harness) -> None:
    ctx = harness.ctx(
        serve(fixture_bytes("arxiv/query.xml")),
        arxiv_cfg(categories=["cs.LG", "stat.ML"], max_results=25),
        now=NOW,
    )
    ArxivCollector().fetch(ctx)
    [request] = harness.requests
    assert request.url.host == "export.arxiv.org" and request.url.scheme == "https"
    assert request.url.params["search_query"] == "cat:cs.LG OR cat:stat.ML"
    assert request.url.params["sortBy"] == "submittedDate"
    assert request.url.params["max_results"] == "25"


def test_max_results_is_capped_and_bad_values_ignored(harness: Harness) -> None:
    for value, sent in ((5000, "200"), ("lots", "100"), (0, "100")):
        harness.requests.clear()
        ctx = harness.ctx(serve(fixture_bytes("arxiv/query.xml")), arxiv_cfg(max_results=value))
        ArxivCollector().fetch(ctx)
        assert harness.requests[0].url.params["max_results"] == sent


def test_invalid_categories_cannot_reach_the_query(harness: Harness) -> None:
    ctx = harness.ctx(
        serve(fixture_bytes("arxiv/query.xml")),
        arxiv_cfg(categories=["cs.AI", "cs.AI OR all:x", 7]),
        now=NOW,
    )
    ArxivCollector().fetch(ctx)
    assert harness.requests[0].url.params["search_query"] == "cat:cs.AI"
    assert any("invalid arXiv category" in n for n in ctx.notes)
    with pytest.raises(CollectorError):
        ArxivCollector().fetch(harness.ctx(serve(b""), arxiv_cfg(categories=["??"])))


def test_old_version_and_bad_entries(harness: Harness) -> None:
    body = (
        HEAD
        + entry("http://arxiv.org/abs/2611.00001v3", "Revised paper")
        + entry("http://arxiv.org/abs/cs/0112017v1", "Old style id")
        + entry("http://example.com/not-arxiv", "No id")
        + entry("http://arxiv.org/abs/2610.00002v1", "Too old", "2026-10-01T00:00:00Z")
        + "</feed>"
    )
    items = ArxivCollector().fetch(harness.ctx(serve(body), arxiv_cfg(), now=NOW))
    assert [i.external_id for i in items] == ["2611.00001", "cs/0112017"]
    assert items[0].url == "https://arxiv.org/abs/2611.00001"
    assert harness.skips("entry without arXiv id or title")


def test_entity_key_matches_the_pipeline_for_paper_links(harness: Harness) -> None:
    [paper, *_] = ArxivCollector().fetch(
        harness.ctx(serve(fixture_bytes("arxiv/query.xml")), arxiv_cfg(), now=NOW)
    )
    for url in (
        paper.url,
        "https://arxiv.org/pdf/2611.37957v2",
        "https://huggingface.co/papers/2611.37957",
    ):
        assert entity_key_for_url(url) == paper.entity_key


def test_error_feed_and_non_feed_fail_the_source(harness: Harness) -> None:
    error = HEAD + entry("http://arxiv.org/api/errors#bad_query", "Error") + "</feed>"
    with pytest.raises(CollectorError, match="arXiv API error"):
        ArxivCollector().fetch(harness.ctx(serve(error), arxiv_cfg()))
    with pytest.raises(CollectorError, match="Atom"):
        ArxivCollector().fetch(harness.ctx(serve(b"<html>busy</html"), arxiv_cfg()))


def test_empty_result_is_success(harness: Harness) -> None:
    assert ArxivCollector().fetch(harness.ctx(serve(HEAD + "</feed>"), arxiv_cfg())) == []


def test_rate_limit_is_raised_at_once(harness: Harness) -> None:
    ctx = harness.ctx(lambda r: httpx.Response(429, headers={"retry-after": "60"}), arxiv_cfg())
    with pytest.raises(RateLimitedError):
        ArxivCollector().fetch(ctx)
    assert len(harness.requests) == 1


def test_retries_are_at_least_three_seconds_apart(tmp_path: Path) -> None:
    waits: list[float] = []
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.host)
        return httpx.Response(503)

    for host, floor in (("export.arxiv.org", 3.0), ("example.com", 0.0)):
        waits.clear()
        with (
            HttpGateway(
                killswitch=KillSwitch(tmp_path / "STOP"),
                trace=FakeTrace(),
                transport=httpx.MockTransport(handler),
                retries=2,
                backoff_base_s=0.1,
                sleep=waits.append,
            ) as gateway,
            pytest.raises(Exception, match="503"),
        ):
            gateway.get(f"https://{host}/api/query", source="arxiv")
        assert len(waits) == 2
        assert all(w >= floor for w in waits)
        if not floor:
            assert all(w < 1 for w in waits)


def test_papers_skip_the_junk_word_rules() -> None:
    paper = RawItem(
        source_id="arxiv",
        external_id="2611.00009",
        url="https://arxiv.org/abs/2611.00009",
        title="Sponsored search auctions and bias when firms are hiring",
        published_at=NOW,
        fetched_at=NOW,
    )
    verdict = JunkFilter().check(paper, kind="arxiv", now=NOW, velocity=lambda _i: None)
    assert verdict.verdict is Verdict.KEEP
    assert is_ai_only("arxiv", "arxiv")
    other = JunkFilter().check(paper, kind="rss", now=NOW, velocity=lambda _i: None)
    assert other.verdict is Verdict.DROP


def test_arxiv_is_a_packaged_source() -> None:
    source = next(s for s in load_sources() if s.id == "arxiv")
    assert source.kind == "arxiv" and source.enabled and source.interval_min == 360
    assert source.opt("categories") == ["cs.AI", "cs.CL", "cs.CV", "cs.LG"]
    assert "arxiv" in default_collectors()


def test_paper_only_stories_do_not_take_or_inflate_labels() -> None:
    def row(story_id: int, kind: str, metric: float | None) -> RankingRow:
        return RankingRow(
            story_id=story_id,
            source_id=kind,
            kind=kind,
            metric_value=metric,
            published_at=NOW,
            first_seen_at=NOW,
            importance=None,
        )

    news = [row(i, "hackernews", float(i)) for i in range(1, 21)]
    papers = [row(i, "arxiv", None) for i in range(100, 300)]
    both = [row(500, "arxiv", None), row(500, "hf_papers", 900.0)]
    alone = compute(news, now=NOW, weights=RankSettings())
    mixed = compute(news + papers + both, now=NOW, weights=RankSettings())
    by_id = {r.story_id: r for r in mixed}
    assert all(by_id[i].paper_only and by_id[i].label is StoryLabel.NONE for i in range(100, 300))
    assert not by_id[500].paper_only  # also seen elsewhere: ranked like any story
    hot = [r for r in mixed if r.label is StoryLabel.HOT]
    assert len(hot) == 2 and len([r for r in alone if r.label is StoryLabel.HOT]) == 1
    labelled = [r for r in mixed if r.label is not StoryLabel.NONE]
    assert len(labelled) == 5  # 20 % of the 21 non-paper stories, not of 221


def test_arxiv_pages_are_never_fetched_for_article_text() -> None:
    assert {"arxiv.org", "export.arxiv.org"} <= SKIP_HOSTS
