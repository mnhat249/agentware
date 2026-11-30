from __future__ import annotations

from typing import Any

import httpx
import pytest

from agentware.collectors.base import CollectorError
from agentware.collectors.rss import RssCollector
from tests.collectors.conftest import NOW, Harness, config, fixture_bytes

RSS_HEAD = '<?xml version="1.0"?><rss version="2.0"><channel><title>T</title>'


def rss_cfg(url: str = "https://example.com/feed.xml", **options: Any) -> Any:
    return config("rss", "rss:test", url=url, **options)


def serve(body: bytes | str, **headers: str) -> Any:
    content = body.encode("utf-8") if isinstance(body, str) else body
    return lambda r: httpx.Response(200, content=content, headers=headers)


def item(title: str, link: str, date: str | None = "Sun, 29 Nov 2026 10:00:00 GMT") -> str:
    pub = f"<pubDate>{date}</pubDate>" if date else ""
    return (
        f"<item><title>{title}</title><link>{link}</link>{pub}"
        "<description>&lt;p&gt;Hello &amp;amp; welcome&lt;/p&gt;</description></item>"
    )


def test_lab_blog_fixture(harness: Harness) -> None:
    items = RssCollector().fetch(
        harness.ctx(serve(fixture_bytes("rss/hf_blog.xml")), rss_cfg(max_age_days=None))
    )
    assert len(items) == 3
    assert items[0].url == "https://huggingface.co/blog/video-trainium3"
    assert items[0].title.startswith("Taking Trainium3")
    assert items[0].published_at is not None and not items[0].date_is_estimated


def test_html_is_stripped(harness: Harness) -> None:
    body = RSS_HEAD + item("A", "https://e.com/a") + "</channel></rss>"
    [entry] = RssCollector().fetch(harness.ctx(serve(body), rss_cfg()))
    assert entry.text == "Hello & welcome"


def test_ainews_prefix_filter(harness: Harness) -> None:
    items = RssCollector().fetch(
        harness.ctx(
            serve(fixture_bytes("rss/latent_space.xml")),
            rss_cfg(title_prefix="[AINews]", max_age_days=None),
        )
    )
    assert items and all(i.title.startswith("[AINews]") for i in items)
    assert harness.skips("title does not start with prefix")


def test_not_modified_is_success_with_no_items(harness: Harness) -> None:
    assert RssCollector().fetch(harness.ctx(lambda r: httpx.Response(304), rss_cfg())) == []


def test_entry_without_date_uses_fetch_time(harness: Harness) -> None:
    body = RSS_HEAD + item("Undated", "https://e.com/u", date=None) + "</channel></rss>"
    [entry] = RssCollector().fetch(harness.ctx(serve(body), rss_cfg()))
    assert entry.published_at == NOW and entry.date_is_estimated


def test_broken_xml_still_yields_entries(harness: Harness) -> None:
    body = RSS_HEAD + item("Good", "https://e.com/g") + "<item><title>Broken &bad; </channel>"
    ctx = harness.ctx(serve(body), rss_cfg())
    items = RssCollector().fetch(ctx)
    assert [i.title for i in items][:1] == ["Good"]
    assert any("XML errors" in n for n in ctx.notes)


def test_wrong_content_type_is_not_an_xml_error(harness: Harness) -> None:
    body = RSS_HEAD + item("A", "https://e.com/a") + "</channel></rss>"
    ctx = harness.ctx(serve(body, **{"content-type": "text/plain; charset=UTF-8"}), rss_cfg())
    assert len(RssCollector().fetch(ctx)) == 1 and ctx.notes == []


def test_not_a_feed_raises(harness: Harness) -> None:
    with pytest.raises(CollectorError, match="Not a valid RSS/Atom feed"):
        RssCollector().fetch(harness.ctx(serve("<html><body>nope"), rss_cfg()))


def test_old_entries_are_skipped_and_stale_feed_flagged(harness: Harness) -> None:
    body = (
        RSS_HEAD
        + item("Old", "https://e.com/o", "Mon, 05 Oct 2026 10:00:00 GMT")
        + "</channel></rss>"
    )
    ctx = harness.ctx(serve(body), rss_cfg())
    assert RssCollector().fetch(ctx) == []
    assert "Feed has not changed in 30 days (stale)" in ctx.notes


def test_moved_feed_is_noted(harness: Harness) -> None:
    body = RSS_HEAD + item("A", "https://e.com/a") + "</channel></rss>"

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/old.xml":
            return httpx.Response(301, headers={"Location": "https://example.com/new.xml"})
        return httpx.Response(200, content=body.encode())

    ctx = harness.ctx(handler, rss_cfg("https://example.com/old.xml"))
    RssCollector().fetch(ctx)
    assert ctx.notes == ["moved to https://example.com/new.xml"]


def test_entry_without_link_skipped(harness: Harness) -> None:
    body = (
        RSS_HEAD
        + "<item><title>No link</title></item>"
        + item("A", "https://e.com/a")
        + "</channel></rss>"
    )
    items = RssCollector().fetch(harness.ctx(serve(body), rss_cfg()))
    assert len(items) == 1 and harness.skips("entry without title or link")
