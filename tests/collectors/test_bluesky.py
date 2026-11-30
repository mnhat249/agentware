from __future__ import annotations

import copy
from typing import Any

import pytest

from agentware.collectors.bluesky import BlueskyCollector, post_url
from agentware.tools.http import HttpStatusError
from tests.collectors.conftest import NOW, Harness, config, fixture_json, json_response

FEED = fixture_json("bluesky/simonwillison.json")
HANDLE = "simonwillison.net"


def bs_cfg(**options: Any) -> Any:
    return config("bluesky", f"bluesky:{HANDLE}", handle=HANDLE, limit=30, **options)


def post(rkey: str, text: str, **extra: Any) -> dict[str, Any]:
    return {
        "post": {
            "uri": f"at://did:plc:abc/app.bsky.feed.post/{rkey}",
            "author": {"handle": HANDLE},
            "record": {"text": text, "createdAt": NOW.isoformat()},
            "likeCount": 10,
            "repostCount": 5,
            **extra,
        }
    }


def test_fixture_posts(harness: Harness) -> None:
    items = BlueskyCollector().fetch(
        harness.ctx(lambda r: json_response(FEED), bs_cfg(max_age_days=None))
    )
    assert items
    first = FEED["feed"][0]["post"]
    item = items[0]
    assert item.external_id == first["uri"]
    assert item.metric_name == "likes_reposts"
    assert item.metric_value == first["likeCount"] + first["repostCount"]
    params = harness.requests[0].url.params
    assert params["actor"] == HANDLE and params["filter"] == "posts_no_replies"


def test_link_embed_becomes_url_and_post_is_second_link(harness: Harness) -> None:
    feed = {
        "feed": [
            post(
                "k1",
                "New model out\nmore text",
                embed={
                    "$type": "app.bsky.embed.external#view",
                    "external": {"uri": "https://example.com/model", "title": "Model card"},
                },
            )
        ]
    }
    [item] = BlueskyCollector().fetch(harness.ctx(lambda r: json_response(feed), bs_cfg()))
    assert item.url == "https://example.com/model"
    assert item.discussion_url == f"https://bsky.app/profile/{HANDLE}/post/k1"
    assert item.title == "New model out" and "Model card" in item.text


def test_plain_post_links_to_itself(harness: Harness) -> None:
    [item] = BlueskyCollector().fetch(
        harness.ctx(lambda r: json_response({"feed": [post("k2", "Thoughts on RLHF")]}), bs_cfg())
    )
    assert item.url == post_url(HANDLE, "at://did:plc:abc/app.bsky.feed.post/k2")
    assert item.discussion_url is None and item.metric_value == 15


def test_reposts_skipped(harness: Harness) -> None:
    repost = post("k3", "someone else's post")
    repost["reason"] = {"$type": "app.bsky.feed.defs#reasonRepost"}
    items = BlueskyCollector().fetch(
        harness.ctx(lambda r: json_response({"feed": [repost]}), bs_cfg())
    )
    assert items == [] and harness.skips("repost")


def test_hashtags_become_tags(harness: Harness) -> None:
    tagged = post("k4", "Agents! #agents")
    tagged["post"]["record"]["facets"] = [
        {"features": [{"$type": "app.bsky.richtext.facet#tag", "tag": "agents"}]}
    ]
    [item] = BlueskyCollector().fetch(
        harness.ctx(lambda r: json_response({"feed": [tagged]}), bs_cfg())
    )
    assert item.source_tags == ["agents"]


def test_old_posts_ignored(harness: Harness) -> None:
    old = copy.deepcopy(post("k5", "ancient"))
    old["post"]["record"]["createdAt"] = "2023-05-27T00:00:00Z"
    assert (
        BlueskyCollector().fetch(harness.ctx(lambda r: json_response({"feed": [old]}), bs_cfg()))
        == []
    )


def test_unknown_handle_errors(harness: Harness) -> None:
    handler = lambda r: json_response(  # noqa: E731
        {"error": "InvalidRequest", "message": "Profile not found"}, 400
    )
    with pytest.raises(HttpStatusError) as info:
        BlueskyCollector().fetch(harness.ctx(handler, bs_cfg()))
    assert info.value.status == 400
