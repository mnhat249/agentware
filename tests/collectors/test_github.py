from __future__ import annotations

import copy
from typing import Any

import httpx
import pytest

from agentware.collectors.github import GitHubReleasesCollector, GitHubSearchCollector
from agentware.tools.http import HttpStatusError, RateLimitedError
from tests.collectors.conftest import (
    NOW,
    Harness,
    config,
    fixture_bytes,
    fixture_json,
    json_response,
)

SEARCH = fixture_json("github/search_llm.json")


def search_cfg(**options: Any) -> Any:
    return config(
        "github_search",
        **{"topics": ["llm"], "keywords": [], "created_within_days": 7, "per_page": 50, **options},
    )


def test_search_maps_repos(harness: Harness) -> None:
    items = GitHubSearchCollector().fetch(
        harness.ctx(lambda r: json_response(SEARCH), search_cfg())
    )
    first = SEARCH["items"][0]
    assert len(items) == len(SEARCH["items"])
    item = items[0]
    assert item.url == first["html_url"]
    assert item.entity_key == f"gh:{first['full_name'].lower()}"
    assert item.metric_name == "stars" and item.metric_value == first["stargazers_count"]
    assert item.source_tags == first["topics"]
    assert item.published_at is not None and item.title.startswith(first["full_name"])


def test_search_query_and_headers(harness: Harness) -> None:
    ctx = harness.ctx(
        lambda r: json_response(SEARCH),
        search_cfg(keywords=["large language model"]),
        secrets={"GITHUB_TOKEN": "test-token"},
    )
    GitHubSearchCollector().fetch(ctx)
    queries = [r.url.params["q"] for r in harness.requests]
    assert queries == [
        "topic:llm created:>2026-11-23",
        '"large language model" created:>2026-11-23',
    ]
    assert harness.requests[0].url.params["sort"] == "stars"
    assert harness.requests[0].headers["authorization"] == "Bearer test-token"


def test_no_token_sends_no_authorization(harness: Harness) -> None:
    GitHubSearchCollector().fetch(harness.ctx(lambda r: json_response(SEARCH), search_cfg()))
    assert "authorization" not in harness.requests[0].headers


def test_forks_and_archived_are_skipped_zero_stars_kept(harness: Harness) -> None:
    data = copy.deepcopy(SEARCH)
    data["items"][0]["fork"] = True
    data["items"][1]["archived"] = True
    data["items"][2]["stargazers_count"] = 0
    items = GitHubSearchCollector().fetch(harness.ctx(lambda r: json_response(data), search_cfg()))
    assert len(items) == len(SEARCH["items"]) - 2
    assert {e["reason"] for e in harness.skips()} == {"fork", "archived"}
    assert any(i.metric_value == 0 for i in items)


def test_same_repo_from_two_queries_is_one_item(harness: Harness) -> None:
    items = GitHubSearchCollector().fetch(
        harness.ctx(lambda r: json_response(SEARCH), search_cfg(topics=["llm", "ai-agents"]))
    )
    assert len(items) == len(SEARCH["items"])


def test_rate_limit_with_partial_results_keeps_items(harness: Harness) -> None:
    replies = iter(
        [
            json_response(SEARCH),
            json_response(
                {"message": "API rate limit exceeded"},
                403,
                **{
                    "x-ratelimit-remaining": "0",
                    "x-ratelimit-reset": str(int(NOW.timestamp()) + 60),
                },
            ),
        ]
    )
    ctx = harness.ctx(lambda r: next(replies), search_cfg(topics=["llm", "ai-agents", "nlp"]))
    items = GitHubSearchCollector().fetch(ctx)
    assert len(items) == len(SEARCH["items"])
    assert len(harness.requests) == 2  # stopped this run's GitHub calls
    assert any("Rate limited" in n for n in ctx.notes)


def test_rate_limit_with_nothing_raises_with_reset(harness: Harness) -> None:
    reset = int(NOW.timestamp()) + 600
    handler = lambda r: json_response(  # noqa: E731
        {"message": "rate limit"},
        403,
        **{"x-ratelimit-remaining": "0", "x-ratelimit-reset": str(reset)},
    )
    with pytest.raises(RateLimitedError) as info:
        GitHubSearchCollector().fetch(harness.ctx(handler, search_cfg()))
    assert info.value.retry_at is not None and int(info.value.retry_at.timestamp()) == reset


def test_other_403_is_an_error(harness: Harness) -> None:
    with pytest.raises(HttpStatusError):
        GitHubSearchCollector().fetch(
            harness.ctx(lambda r: json_response({"message": "forbidden"}, 403), search_cfg())
        )


def releases_cfg(**options: Any) -> Any:
    return config(
        "github_releases", "github_releases:ollama/ollama", repo="ollama/ollama", **options
    )


def test_releases_skip_prereleases(harness: Harness) -> None:
    body = fixture_bytes("github/releases_ollama.atom")
    items = GitHubReleasesCollector().fetch(
        harness.ctx(lambda r: httpx.Response(200, content=body), releases_cfg(max_age_days=None))
    )
    assert [i.title for i in items] == ["ollama/ollama v0.40.19"]
    assert items[0].url.endswith("/releases/tag/v0.40.19")
    assert items[0].source_tags == ["release"]
    assert len(harness.skips("pre-release")) == 2
    assert str(harness.requests[0].url) == "https://github.com/ollama/ollama/releases.atom"


def test_releases_not_modified(harness: Harness) -> None:
    items = GitHubReleasesCollector().fetch(
        harness.ctx(lambda r: httpx.Response(304), releases_cfg())
    )
    assert items == []


def test_releases_old_entries_filtered(harness: Harness) -> None:
    body = fixture_bytes("github/releases_ollama.atom")
    later = NOW.replace(year=2027)
    items = GitHubReleasesCollector().fetch(
        harness.ctx(lambda r: httpx.Response(200, content=body), releases_cfg(), now=later)
    )
    ctx_skips = [e for e in harness.trace.events if e.get("reason") == "older than max_age_days"]
    assert items == [] and ctx_skips == []  # quiet skips are flushed by the registry
