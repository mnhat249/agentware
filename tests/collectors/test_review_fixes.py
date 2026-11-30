"""Regression tests for the S01/S02 review findings (F01)."""

from __future__ import annotations

import time
from typing import Any

import httpx
import pytest

from agentware.collectors import rss as rss_module
from agentware.collectors.base import clean_text
from agentware.collectors.bluesky import BlueskyCollector
from agentware.collectors.github import GitHubReleasesCollector, GitHubSearchCollector
from agentware.collectors.hackernews import HackerNewsCollector
from agentware.collectors.huggingface import HFModelsCollector, HFPapersCollector
from agentware.collectors.rss import RssCollector
from agentware.tools.http import RateLimitedError
from tests.collectors.conftest import NOW, Harness, config, json_response

HANDLE = "someone.bsky.social"


# --- 10: clean_text is bounded ---------------------------------------------------------


def test_clean_text_unclosed_script_is_fast() -> None:
    start = time.monotonic()
    result = clean_text("<script>" + "a" * 1_000_000)
    assert time.monotonic() - start < 1.0
    assert len(result) <= 2000


def test_clean_text_many_unclosed_scripts_is_fast() -> None:
    start = time.monotonic()
    clean_text("<script " * 200_000)
    assert time.monotonic() - start < 1.0


def test_clean_text_still_strips_markup() -> None:
    assert clean_text("<p>Hi <b>there</b></p><script>x()</script>") == "Hi there"


# --- 11: GitHub ------------------------------------------------------------------------


def _search_cfg(**options: Any) -> Any:
    return config(
        "github_search", **{"topics": ["llm"], "keywords": [], "created_within_days": 7, **options}
    )


def _repo(name: str, topics: list[str]) -> dict[str, Any]:
    return {
        "full_name": name,
        "html_url": f"https://github.com/{name}",
        "stargazers_count": 5,
        "topics": topics,
        "created_at": "2026-11-29T00:00:00Z",
    }


def test_403_with_retry_after_is_rate_limit(harness: Harness) -> None:
    handler = lambda r: json_response({"message": "slow down"}, 403, **{"retry-after": "90"})  # noqa: E731
    with pytest.raises(RateLimitedError) as info:
        GitHubSearchCollector().fetch(harness.ctx(handler, _search_cfg()))
    assert info.value.retry_at is not None
    assert int((info.value.retry_at - NOW).total_seconds()) == 90


def test_gateway_rate_limit_error_is_caught_and_reports_reset(harness: Harness) -> None:
    replies = iter(
        [
            json_response({"items": [_repo("a/b", ["x"])]}),
            json_response({"message": "limit"}, 429, **{"retry-after": "9999"}),
        ]
    )
    ctx = harness.ctx(lambda r: next(replies), _search_cfg(topics=["llm", "nlp"]))
    items = GitHubSearchCollector().fetch(ctx)
    assert len(items) == 1
    assert any("Rate limited" in n for n in ctx.notes)


def test_gateway_rate_limit_with_nothing_raises_with_reset(harness: Harness) -> None:
    handler = lambda r: json_response({"message": "limit"}, 429, **{"retry-after": "9999"})  # noqa: E731
    with pytest.raises(RateLimitedError) as info:
        GitHubSearchCollector().fetch(harness.ctx(handler, _search_cfg()))
    assert info.value.retry_at is not None and info.value.retry_at > NOW


def test_topics_deduped_when_repo_in_two_queries(harness: Harness) -> None:
    handler = lambda r: json_response({"items": [_repo("a/b", ["llm", "agents"])]})  # noqa: E731
    [item] = GitHubSearchCollector().fetch(
        harness.ctx(handler, _search_cfg(topics=["llm", "agents"]))
    )
    assert item.source_tags == ["llm", "agents"]


def _atom(*tags: str) -> bytes:
    entries = "".join(
        f"<entry><id>tag:github.com,2008:Repository/1/{t}</id>"
        f'<link href="https://github.com/o/r/releases/tag/{t}"/>'
        f"<title>{t}</title><updated>2026-11-29T10:00:00Z</updated></entry>"
        for t in tags
    )
    return (
        f'<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"><title>r</title>{entries}'
        "</feed>"
    ).encode()


@pytest.mark.parametrize("tag", ["v0.11.0rc1", "v1.0.0-rc.1", "v1.0.0-beta2"])
def test_pep440_prereleases_skipped(harness: Harness, tag: str) -> None:
    cfg = config("github_releases", "github_releases:o/r", repo="o/r", max_age_days=None)
    handler = lambda r: httpx.Response(200, content=_atom(tag, "v1.0.0"))  # noqa: E731
    items = GitHubReleasesCollector().fetch(harness.ctx(handler, cfg))
    assert [i.url.rsplit("/", 1)[-1] for i in items] == ["v1.0.0"]


def test_release_304_marks_unchanged(harness: Harness) -> None:
    cfg = config("github_releases", "github_releases:o/r", repo="o/r")
    ctx = harness.ctx(lambda r: httpx.Response(304), cfg)
    assert GitHubReleasesCollector().fetch(ctx) == [] and ctx.unchanged


# --- 12: one malformed item never fails the source -------------------------------------


def test_hackernews_bad_item_skipped(harness: Harness) -> None:
    bad = {"objectID": "1", "title": "bad", "points": "lots", "created_at_i": 1}
    good = {"objectID": "2", "title": "good", "points": 50, "created_at_i": 1}
    cfg = config("hackernews", terms=["LLM"], min_points=1)
    items = HackerNewsCollector().fetch(
        harness.ctx(lambda r: json_response({"hits": [bad, good]}), cfg)
    )
    assert [i.external_id for i in items] == ["2"]
    assert harness.skips("malformed hit")


def test_huggingface_bad_items_skipped(harness: Harness) -> None:
    bad = {"paper": {"id": "1", "title": "bad", "upvotes": "many"}}
    good = {"paper": {"id": "2", "title": "good", "upvotes": 3}}
    items = HFPapersCollector().fetch(
        harness.ctx(lambda r: json_response([bad, good]), config("hf_papers"))
    )
    assert [i.external_id for i in items] == ["2"]
    assert harness.skips("malformed paper entry")

    harness.trace.events.clear()
    bad_model = {"id": "o/bad", "likes": "many"}
    good_model = {"id": "o/good", "likes": 3}
    models = HFModelsCollector().fetch(
        harness.ctx(lambda r: json_response([bad_model, good_model]), config("hf_models"))
    )
    assert [m.title for m in models] == ["o/good"]
    assert harness.skips("malformed model entry")


def test_bluesky_bad_post_skipped(harness: Harness) -> None:
    def post(rkey: str, likes: Any) -> dict[str, Any]:
        return {
            "post": {
                "uri": f"at://did:plc:abc/app.bsky.feed.post/{rkey}",
                "author": {"handle": HANDLE},
                "record": {"text": f"post {rkey}", "createdAt": NOW.isoformat()},
                "likeCount": likes,
            }
        }

    cfg = config("bluesky", f"bluesky:{HANDLE}", handle=HANDLE)
    items = BlueskyCollector().fetch(
        harness.ctx(lambda r: json_response({"feed": [post("a", "lots"), post("b", 4)]}), cfg)
    )
    assert [i.title for i in items] == ["post b"]
    assert harness.skips("malformed feed entry")


def test_rss_bad_entry_skipped(harness: Harness, monkeypatch: pytest.MonkeyPatch) -> None:
    real = rss_module.clean_text

    def flaky(value: str | None, *, limit: int = 2000) -> str:
        if value and "BOOM" in value:
            raise ValueError("boom")
        return real(value, limit=limit)

    monkeypatch.setattr(rss_module, "clean_text", flaky)
    body = (
        '<?xml version="1.0"?><rss version="2.0"><channel><title>T</title>'
        "<item><title>BOOM</title><link>https://e.com/1</link></item>"
        "<item><title>Fine</title><link>https://e.com/2</link></item></channel></rss>"
    )
    cfg = config("rss", "rss:t", url="https://e.com/feed.xml")
    items = RssCollector().fetch(
        harness.ctx(lambda r: httpx.Response(200, content=body.encode()), cfg)
    )
    assert [i.title for i in items] == ["Fine"]
    assert harness.skips("malformed entry")


def test_github_search_asks_gateway_not_to_retry_429() -> None:
    from agentware.collectors.base import CollectContext
    from tests.conftest import FakeTrace

    calls: list[dict[str, Any]] = []

    class Http:
        def get(self, url: str, **kwargs: Any) -> Any:
            calls.append(kwargs)
            return json_response({"items": []})

    ctx = CollectContext(http=Http(), trace=FakeTrace(), config=_search_cfg(), now=NOW)
    GitHubSearchCollector().fetch(ctx)
    assert calls and calls[0]["retry_on_429"] is False
