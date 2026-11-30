from __future__ import annotations

import copy
from typing import Any

import httpx
import pytest

from agentware.collectors.base import CollectorError
from agentware.collectors.hackernews import HackerNewsCollector
from agentware.tools.http import HttpTimeoutError
from tests.collectors.conftest import NOW, Harness, config, fixture_json, json_response

HN = fixture_json("hackernews/search_llm.json")


def hn_cfg(**options: Any) -> Any:
    return config(
        "hackernews",
        **{"terms": ["LLM"], "min_points": 20, "window_hours": 48, "hits_per_page": 50, **options},
    )


def test_maps_hits(harness: Harness) -> None:
    items = HackerNewsCollector().fetch(harness.ctx(lambda r: json_response(HN), hn_cfg()))
    hit = HN["hits"][0]
    assert len(items) == len(HN["hits"])
    item = items[0]
    assert item.external_id == hit["objectID"]
    assert item.metric_name == "points" and item.metric_value == hit["points"]
    assert (
        item.published_at is not None and int(item.published_at.timestamp()) == hit["created_at_i"]
    )


def test_request_parameters(harness: Harness) -> None:
    HackerNewsCollector().fetch(harness.ctx(lambda r: json_response(HN), hn_cfg()))
    params = harness.requests[0].url.params
    assert params["tags"] == "story"
    assert params["restrictSearchableAttributes"] == "title"
    after = int(NOW.timestamp()) - 48 * 3600
    assert params["numericFilters"] == f"points>20,created_at_i>{after}"


def test_linked_story_keeps_link_and_hn_thread(harness: Harness) -> None:
    data = {
        "hits": [
            {
                "objectID": "1",
                "title": "Show HN: my LLM repo",
                "url": "https://github.com/o/r",
                "points": 50,
                "created_at_i": int(NOW.timestamp()),
                "_tags": ["story", "show_hn", "author_x"],
            }
        ]
    }
    [item] = HackerNewsCollector().fetch(harness.ctx(lambda r: json_response(data), hn_cfg()))
    assert item.url == "https://github.com/o/r"
    assert item.discussion_url == "https://news.ycombinator.com/item?id=1"
    assert item.source_tags == ["show_hn"]


def test_ask_hn_links_to_thread(harness: Harness) -> None:
    data = {"hits": [{"objectID": "2", "title": "Ask HN: best LLM?", "url": None, "points": 30}]}
    [item] = HackerNewsCollector().fetch(harness.ctx(lambda r: json_response(data), hn_cfg()))
    assert item.url == "https://news.ycombinator.com/item?id=2" and item.discussion_url is None


def test_dedupe_across_terms(harness: Harness) -> None:
    items = HackerNewsCollector().fetch(
        harness.ctx(lambda r: json_response(HN), hn_cfg(terms=["LLM", "GPT"]))
    )
    assert len(harness.requests) == 2 and len(items) == len(HN["hits"])


def test_malformed_hit_skipped(harness: Harness) -> None:
    data = copy.deepcopy(HN)
    data["hits"].append({"title": "no id"})
    items = HackerNewsCollector().fetch(harness.ctx(lambda r: json_response(data), hn_cfg()))
    assert len(items) == len(HN["hits"]) and harness.skips("malformed hit")


def test_bad_json_raises(harness: Harness) -> None:
    with pytest.raises(CollectorError):
        HackerNewsCollector().fetch(
            harness.ctx(lambda r: httpx.Response(200, text="<html>"), hn_cfg())
        )


def test_timeout_raises(harness: Harness) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(HttpTimeoutError):
        HackerNewsCollector().fetch(harness.ctx(handler, hn_cfg()))
