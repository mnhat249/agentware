"""Keenable client and the article-text chain (S04 T05). No network."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from agentware import enrich
from agentware.enrich.keenable import PUBLIC_URL, KeenableClient
from agentware.models import Story
from agentware.safety.killswitch import KillSwitch
from agentware.store import repo
from agentware.tools.http import HttpGateway
from tests.conftest import FakeTrace

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)
KEY = "keen_" + "t" * 20  # fake


class Server:
    def __init__(self, *replies: httpx.Response | None) -> None:
        self.replies = list(replies)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        reply = self.replies.pop(0) if self.replies else None
        if reply is not None:
            return reply
        urls = json.loads(request.content)["urls"]
        return httpx.Response(
            200, json={"results": [{"url": u, "content": f"Text of {u}"} for u in urls]}
        )


def make(server: Server, conn: sqlite3.Connection, tmp_path: Path, trace: FakeTrace, *, key: str | None = None,
         cap: int = 90_000, sleeps: list[float] | None = None) -> KeenableClient:  # fmt: skip
    gateway = HttpGateway(
        killswitch=KillSwitch(tmp_path / "STOP"),
        trace=trace,
        transport=httpx.MockTransport(server),
        retries=0,
    )
    return KeenableClient(
        gateway, conn, trace=trace, now=NOW, api_key=key, monthly_cap=cap, max_chars=4000,
        sleep=(sleeps.append if sleeps is not None else lambda _s: None),
    )  # fmt: skip


def test_keyless_sends_title_and_no_key(
    conn: sqlite3.Connection, tmp_path: Path, fake_trace: FakeTrace
) -> None:
    server = Server()
    pages = make(server, conn, tmp_path, fake_trace).fetch(["https://a.com/1"])
    request = server.requests[0]
    assert str(request.url) == PUBLIC_URL
    assert request.headers["x-keenable-title"] == "Agentware" and "x-api-key" not in request.headers
    body = json.loads(request.content)
    assert body["content"] == {"max_chars": 4000} and body["retrieval"] == {"max_age_hours": 24}
    assert pages["https://a.com/1"].source == "keenable_public" and pages["https://a.com/1"].text


def test_keyless_batches_of_ten(
    conn: sqlite3.Connection, tmp_path: Path, fake_trace: FakeTrace
) -> None:
    server = Server()
    urls = [f"https://a.com/{i}" for i in range(23)]
    assert len(make(server, conn, tmp_path, fake_trace).fetch(urls)) == 23
    assert [len(json.loads(r.content)["urls"]) for r in server.requests] == [10, 10, 3]


def test_mixed_response_per_url(
    conn: sqlite3.Connection, tmp_path: Path, fake_trace: FakeTrace
) -> None:
    mixed = httpx.Response(200, json={"results": [
        {"url": "https://a.com/1", "content": "One"},
        {"url": "https://a.com/2", "error": {"code": "target_paywalled", "status": 422}},
        {"url": "https://a.com/3-final", "content": "Three"},
    ]})  # fmt: skip
    pages = make(Server(mixed), conn, tmp_path, fake_trace, key=KEY).fetch(
        ["https://a.com/1", "https://a.com/2", "https://a.com/3"]
    )
    assert pages["https://a.com/1"].text == "One"
    assert (
        pages["https://a.com/2"].text is None
        and pages["https://a.com/2"].error == "target_paywalled"
    )
    assert pages["https://a.com/3"].final_url == "https://a.com/3-final"  # metadata only
    assert (
        repo.get_usage(conn, "keenable", "keyed_fetch", "2026-11").requests == 2
    )  # failed not billed


def test_rejected_key_falls_back_to_keyless(
    conn: sqlite3.Connection, tmp_path: Path, fake_trace: FakeTrace
) -> None:
    server = Server(
        httpx.Response(401, json={"code": "invalid_api_key", "type": "authentication_error"})
    )
    client = make(server, conn, tmp_path, fake_trace, key=KEY)
    pages = client.fetch(["https://a.com/1"])
    assert pages["https://a.com/1"].source == "keenable_public"
    assert (
        "x-api-key" in server.requests[0].headers and "x-api-key" not in server.requests[1].headers
    )
    assert any("key rejected" in n for n in client.notes)


def test_no_credits_goes_keyless_without_retry(
    conn: sqlite3.Connection, tmp_path: Path, fake_trace: FakeTrace
) -> None:
    server = Server(httpx.Response(402, json={"code": "insufficient_credits"}))
    pages = make(server, conn, tmp_path, fake_trace, key=KEY).fetch(["https://a.com/1"])
    assert len(server.requests) == 2 and pages["https://a.com/1"].source == "keenable_public"


def test_rate_limit_waits_then_falls_back(
    conn: sqlite3.Connection, tmp_path: Path, fake_trace: FakeTrace
) -> None:
    limited = httpx.Response(
        429, json={"code": "public_rate_limit_per_second"}, headers={"Retry-After": "3"}
    )
    sleeps: list[float] = []
    server = Server(limited, httpx.Response(429, json={}, headers={"Retry-After": "3"}))
    client = make(server, conn, tmp_path, fake_trace, sleeps=sleeps)
    assert client.fetch(["https://a.com/1"]) == {}
    assert sleeps == [3.0] and client.disabled and len(server.requests) == 2


def test_monthly_cap_means_no_keyed_call(
    conn: sqlite3.Connection, tmp_path: Path, fake_trace: FakeTrace
) -> None:
    repo.add_usage(conn, "keenable", "keyed_fetch", "2026-11", requests=90_000, tokens=0)
    server = Server()
    make(server, conn, tmp_path, fake_trace, key=KEY).fetch(["https://a.com/1"])
    assert [str(r.url) for r in server.requests] == [PUBLIC_URL]


def test_key_never_in_trace(
    conn: sqlite3.Connection, tmp_path: Path, fake_trace: FakeTrace
) -> None:
    server = Server(httpx.Response(401, json={"code": "invalid_api_key"}))
    make(server, conn, tmp_path, fake_trace, key=KEY).fetch(["https://a.com/1"])
    assert KEY not in json.dumps(fake_trace.events)


# --- the whole chain: cache → Keenable → local → feed ---------------------------------


def _story(conn: sqlite3.Connection, url: str, text: str = "feed summary text") -> int:
    from tests.pipeline.conftest import make_item, register, store

    register(conn, {"hn": "hackernews"})
    [item] = store(conn, [make_item("hn", url, "A story", url, now=NOW, text=text)])
    sid = repo.create_story(conn, Story(title="A story", first_seen_at=NOW, last_seen_at=NOW))
    repo.attach_item_to_story(conn, sid, item.id or 0, seen_at=NOW)
    return sid


@pytest.mark.parametrize("keenable_ok", [True, False])
def test_chain_sources(
    conn: sqlite3.Connection, tmp_path: Path, fake_trace: FakeTrace, keenable_ok: bool
) -> None:
    sid = _story(conn, "https://blog.example/post")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.keenable.ai":
            if keenable_ok:
                return httpx.Response(
                    200, json={"results": [{"url": "x", "content": "From Keenable"}]}
                )
            raise httpx.ConnectError("dns failure", request=request)
        html = (
            "<html><body><article><p>"
            + "Local article text about a new model. " * 20
            + "</p></article></body></html>"
        )
        return httpx.Response(200, text=html, headers={"content-type": "text/html"})

    gateway = HttpGateway(killswitch=KillSwitch(tmp_path / "STOP"), trace=fake_trace,
                          transport=httpx.MockTransport(handler), retries=0)  # fmt: skip
    texts = enrich.fetch_texts(
        conn, [sid], http=gateway, trace=fake_trace, now=NOW, keenable_key=None,
        monthly_cap=90_000, max_chars=4000, max_urls=40, sleep=lambda _s: None,
    )  # fmt: skip
    assert texts[sid].source == ("keenable_public" if keenable_ok else "local")
    event = next(e for e in fake_trace.events if e.get("decision") == "article_text")
    assert event["source"] == texts[sid].source
    again = enrich.fetch_texts(
        conn, [sid], http=gateway, trace=fake_trace, now=NOW, keenable_key=None,
        monthly_cap=90_000, max_chars=4000, max_urls=40, sleep=lambda _s: None,
    )  # fmt: skip
    assert again[sid].source.startswith("cache:")


def test_feed_text_is_the_last_resort(
    conn: sqlite3.Connection, tmp_path: Path, fake_trace: FakeTrace
) -> None:
    sid = _story(conn, "https://news.ycombinator.com/item?id=5", text="Only the feed text")
    gateway = HttpGateway(killswitch=KillSwitch(tmp_path / "STOP"), trace=fake_trace,
                          transport=httpx.MockTransport(lambda r: httpx.Response(500)), retries=0)  # fmt: skip
    texts = enrich.fetch_texts(
        conn, [sid], http=gateway, trace=fake_trace, now=NOW, keenable_key=None,
        monthly_cap=90_000, max_chars=4000, max_urls=40, sleep=lambda _s: None,
    )  # fmt: skip
    assert texts[sid].source == "feed" and texts[sid].text == "Only the feed text"
