"""HTTP gateway tests. All traffic goes to httpx.MockTransport: no real network."""

from __future__ import annotations

import gzip
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from agentware.safety.killswitch import KillSwitch, KillSwitchTriggered
from agentware.tools.cache import HttpCache
from agentware.tools.http import (
    USER_AGENT,
    HttpGateway,
    HttpResponse,
    HttpStatusError,
    HttpTimeoutError,
    NetworkError,
    NotModified,
    RateLimitedError,
    RedirectLoopError,
)
from tests.conftest import FakeTrace

NOW = datetime(2026, 11, 30, 9, 0, tzinfo=UTC)
Handler = Callable[[httpx.Request], httpx.Response]


@pytest.fixture
def killswitch(tmp_path: Path) -> KillSwitch:
    return KillSwitch(tmp_path / "STOP")


class Sleeps:
    def __init__(self) -> None:
        self.calls: list[float] = []

    def __call__(self, seconds: float) -> None:
        self.calls.append(seconds)


def _gateway(
    handler: Handler,
    killswitch: KillSwitch,
    trace: FakeTrace | None = None,
    *,
    cache: HttpCache | None = None,
    sleep: Callable[[float], None] | None = None,
    **kwargs: object,
) -> HttpGateway:
    return HttpGateway(
        killswitch=killswitch,
        trace=trace,
        cache=cache,
        transport=httpx.MockTransport(handler),
        sleep=sleep or Sleeps(),
        rng=lambda: 0.5,
        clock=lambda: NOW,
        **kwargs,  # type: ignore[arg-type]
    )


def test_get_returns_text_and_traces_call(killswitch: KillSwitch, fake_trace: FakeTrace) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, text="hello")

    gw = _gateway(handler, killswitch, fake_trace)
    result = gw.get("https://example.com/feed", source="test", params={"q": "llm"})
    assert isinstance(result, HttpResponse)
    assert result.text == "hello" and result.status == 200 and result.attempts == 1
    assert seen[0].headers["user-agent"] == USER_AGENT
    assert str(seen[0].url) == "https://example.com/feed?q=llm"
    [event] = fake_trace.events
    assert event["event"] == "tool_call" and event["tool"] == "http.get"
    assert event["source"] == "test" and event["output"]["status"] == 200


def test_gzip_body_is_decoded(killswitch: KillSwitch) -> None:
    body = gzip.compress(b"compressed feed")
    gw = _gateway(
        lambda r: httpx.Response(200, content=body, headers={"content-encoding": "gzip"}),
        killswitch,
    )
    result = gw.get("https://example.com", source="t")
    assert isinstance(result, HttpResponse) and result.text == "compressed feed"


def test_conditional_get_and_304(
    killswitch: KillSwitch, conn: sqlite3.Connection, fake_trace: FakeTrace
) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.headers.get("if-none-match") == '"v1"':
            return httpx.Response(304)
        return httpx.Response(
            200, text="feed", headers={"ETag": '"v1"', "Last-Modified": "Sun, 29 Nov 2026"}
        )

    cache = HttpCache(conn, clock=lambda: NOW)
    gw = _gateway(handler, killswitch, fake_trace, cache=cache)
    first = gw.get("https://example.com/rss", source="rss")
    second = gw.get("https://example.com/rss", source="rss")
    assert isinstance(first, HttpResponse)
    assert isinstance(second, NotModified)
    assert requests[1].headers["if-modified-since"] == "Sun, 29 Nov 2026"
    assert fake_trace.events[1]["output"] == {"status": 304, "not_modified": True}


def test_unconditional_get_sends_no_validators(
    killswitch: KillSwitch, conn: sqlite3.Connection
) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, text="x", headers={"ETag": '"v1"'})

    gw = _gateway(handler, killswitch, cache=HttpCache(conn))
    gw.get("https://example.com/a", source="t")
    gw.get("https://example.com/a", source="t", conditional=False)
    assert "if-none-match" not in requests[1].headers


def test_server_error_is_retried_then_succeeds(killswitch: KillSwitch) -> None:
    replies = iter([httpx.Response(503), httpx.Response(500), httpx.Response(200, text="ok")])
    sleeps = Sleeps()
    gw = _gateway(lambda r: next(replies), killswitch, sleep=sleeps)
    result = gw.get("https://example.com", source="t")
    assert isinstance(result, HttpResponse) and result.attempts == 3
    assert sleeps.calls == [1.0, 2.0]  # jittered backoff with rng fixed at 0.5


def test_server_error_gives_up_after_retries(killswitch: KillSwitch, fake_trace: FakeTrace) -> None:
    gw = _gateway(lambda r: httpx.Response(502), killswitch, fake_trace)
    with pytest.raises(HttpStatusError) as info:
        gw.get("https://example.com", source="t")
    assert info.value.status == 502
    assert fake_trace.events[-1]["attempts"] == 4
    assert fake_trace.events[-1]["output"]["error"] == "HttpStatusError"


def test_client_error_is_not_retried(killswitch: KillSwitch) -> None:
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(404, text="gone")

    gw = _gateway(handler, killswitch)
    with pytest.raises(HttpStatusError, match="404 - feed moved"):
        gw.get("https://example.com/old.xml", source="t")
    assert len(calls) == 1


def test_429_honours_retry_after(killswitch: KillSwitch) -> None:
    replies = iter([httpx.Response(429, headers={"Retry-After": "3"}), httpx.Response(200)])
    sleeps = Sleeps()
    gw = _gateway(lambda r: next(replies), killswitch, sleep=sleeps)
    assert isinstance(gw.get("https://example.com", source="t"), HttpResponse)
    assert sleeps.calls == [3.0]


def test_429_with_long_retry_after_gives_up_with_time(killswitch: KillSwitch) -> None:
    gw = _gateway(
        lambda r: httpx.Response(429, headers={"Retry-After": "3600"}),
        killswitch,
        max_retry_after_s=120,
    )
    with pytest.raises(RateLimitedError) as info:
        gw.get("https://example.com", source="t")
    assert info.value.retry_at is not None
    assert (info.value.retry_at - NOW).total_seconds() == 3600
    assert "Rate limited, retry at" in str(info.value)


def test_timeout_is_retried_then_reported(killswitch: KillSwitch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    gw = _gateway(handler, killswitch, retries=1)
    with pytest.raises(HttpTimeoutError, match="Timed out after 20 s"):
        gw.get("https://example.com", source="t")


def test_connection_error_is_network_error(killswitch: KillSwitch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route", request=request)

    gw = _gateway(handler, killswitch, retries=0)
    with pytest.raises(NetworkError):
        gw.get("https://example.com", source="t")


def test_permanent_redirect_is_logged(killswitch: KillSwitch, fake_trace: FakeTrace) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/old":
            return httpx.Response(301, headers={"Location": "https://example.com/new"})
        return httpx.Response(200, text="moved here")

    gw = _gateway(handler, killswitch, fake_trace)
    result = gw.get("https://example.com/old", source="t")
    assert isinstance(result, HttpResponse)
    assert result.moved_to == "https://example.com/new"
    output = fake_trace.events[0]["output"]
    assert output["moved_to"] == "https://example.com/new"
    assert output["redirects"][0]["status"] == 301


def test_redirect_loop(killswitch: KillSwitch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        target = "/b" if request.url.path == "/a" else "/a"
        return httpx.Response(302, headers={"Location": f"https://example.com{target}"})

    gw = _gateway(handler, killswitch)
    with pytest.raises(RedirectLoopError):
        gw.get("https://example.com/a", source="t")


def test_non_utf8_bodies(killswitch: KillSwitch) -> None:
    latin = "café".encode("latin-1")
    gw = _gateway(
        lambda r: httpx.Response(
            200, content=latin, headers={"content-type": "text/html; charset=iso-8859-1"}
        ),
        killswitch,
    )
    result = gw.get("https://example.com", source="t")
    assert isinstance(result, HttpResponse) and result.text == "café"

    broken = _gateway(lambda r: httpx.Response(200, content=b"ok \xff\xfe bytes"), killswitch)
    result = broken.get("https://example.com", source="t")
    assert isinstance(result, HttpResponse) and "�" in result.text


def test_huge_body_is_truncated(killswitch: KillSwitch, fake_trace: FakeTrace) -> None:
    gw = _gateway(
        lambda r: httpx.Response(200, content=b"a" * 10_000),
        killswitch,
        fake_trace,
        max_body_bytes=1024,
    )
    result = gw.get("https://example.com", source="t")
    assert isinstance(result, HttpResponse)
    assert result.truncated and len(result.content) == 1024
    assert fake_trace.events[0]["output"]["truncated"] is True


def test_kill_switch_blocks_before_any_request(
    killswitch: KillSwitch, fake_trace: FakeTrace
) -> None:
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(200)

    killswitch.stop("test")
    gw = _gateway(handler, killswitch, fake_trace)
    with pytest.raises(KillSwitchTriggered):
        gw.get("https://example.com", source="t")
    assert calls == []
    assert fake_trace.events[0]["output"]["error"] == "KillSwitchTriggered"


def test_stop_file_appearing_mid_retry(killswitch: KillSwitch) -> None:
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(503)

    def sleep_then_stop(seconds: float) -> None:
        killswitch.stop_file.write_text("stop", encoding="utf-8")  # as another process would
        killswitch.check()

    gw = _gateway(handler, killswitch, sleep=sleep_then_stop)
    with pytest.raises(KillSwitchTriggered):
        gw.get("https://example.com", source="t")
    assert len(calls) == 1


def test_stop_during_request_cancels_and_closes_client(killswitch: KillSwitch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        killswitch.stop("mid-request")  # closes the gateway's client via on_stop
        raise httpx.ReadError("connection closed", request=request)

    gw = _gateway(handler, killswitch)
    with pytest.raises(KillSwitchTriggered):
        gw.get("https://example.com", source="t")
    killswitch.resume()
    with pytest.raises(NetworkError, match="closed"):
        gw.get("https://example.com", source="t")


def test_secrets_never_reach_the_trace(killswitch: KillSwitch, fake_trace: FakeTrace) -> None:
    gw = _gateway(lambda r: httpx.Response(200), killswitch, fake_trace)
    gw.get(
        "https://example.com",
        source="t",
        headers={"Authorization": "Bearer " + "ghp" + "_" + "x" * 30},  # built at runtime
    )
    assert "xxxxxxxxxx" not in repr(fake_trace.events)
