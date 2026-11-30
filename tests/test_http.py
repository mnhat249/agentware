"""HTTP gateway tests. All traffic goes to httpx.MockTransport: no real network."""

from __future__ import annotations

import gzip
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from agentware.safety.killswitch import KillSwitch, KillSwitchTriggered
from agentware.tools.cache import HttpCache
from agentware.tools.http import (
    USER_AGENT,
    BlockedUrlError,
    HttpGateway,
    HttpResponse,
    HttpStatusError,
    HttpTimeoutError,
    InvalidUrlError,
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
    assert isinstance(first, HttpResponse)
    gw.commit_validators("rss")  # the caller stored the items
    second = gw.get("https://example.com/rss", source="rss")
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


# --- F01 review fixes --------------------------------------------------------------------


def test_existing_query_is_merged_with_params(killswitch: KillSwitch) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, text="ok")

    gw = _gateway(handler, killswitch)
    gw.get("https://example.com/f?a=1", source="t", params={"b": 2})
    assert seen[0].url.params["a"] == "1" and seen[0].url.params["b"] == "2"


def test_validators_not_stored_until_commit(
    killswitch: KillSwitch, conn: sqlite3.Connection
) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, text="x", headers={"ETag": '"v1"'})

    gw = _gateway(handler, killswitch, cache=HttpCache(conn))
    gw.get("https://example.com/a", source="s")
    gw.discard_validators("s")  # ingest failed
    gw.get("https://example.com/a", source="s")
    assert "if-none-match" not in requests[1].headers
    gw.commit_validators("s")
    gw.get("https://example.com/a", source="s")
    assert requests[2].headers["if-none-match"] == '"v1"'


def test_truncated_body_validators_never_stored(
    killswitch: KillSwitch, conn: sqlite3.Connection
) -> None:
    gw = _gateway(
        lambda r: httpx.Response(200, content=b"x" * 5000, headers={"ETag": '"big"'}),
        killswitch,
        cache=HttpCache(conn),
        max_body_bytes=1024,
    )
    result = gw.get("https://example.com/big", source="s")
    assert isinstance(result, HttpResponse) and result.truncated
    gw.commit_validators("s")
    assert HttpCache(conn).validators("https://example.com/big") == {}


def test_200_without_validators_deletes_cached_row(
    killswitch: KillSwitch, conn: sqlite3.Connection
) -> None:
    cache = HttpCache(conn, clock=lambda: NOW)
    url = "https://example.com/a"
    with_validators = httpx.Response(200, text="x", headers={"ETag": '"v1"'})
    replies = iter([with_validators, httpx.Response(200, text="y")])
    gw = _gateway(lambda r: next(replies), killswitch, cache=cache)
    gw.get(url, source="s")
    gw.commit_validators("s")
    assert cache.validators(url) == {"If-None-Match": '"v1"'}
    gw.get(url, source="s")
    gw.commit_validators("s")
    assert cache.validators(url) == {}


def test_invalid_url_is_an_http_error_and_traced(
    killswitch: KillSwitch, fake_trace: FakeTrace
) -> None:
    gw = _gateway(lambda r: httpx.Response(200), killswitch, fake_trace)
    with pytest.raises(InvalidUrlError):
        gw.get("https://exa\x00mple.com/", source="t")
    [event] = fake_trace.events
    assert event["output"]["error"] == "InvalidUrlError"


def test_non_http_scheme_refused(killswitch: KillSwitch, fake_trace: FakeTrace) -> None:
    gw = _gateway(lambda r: httpx.Response(200), killswitch, fake_trace)
    with pytest.raises(BlockedUrlError):
        gw.get("ftp://example.com/x", source="t")
    assert fake_trace.events[0]["output"]["error"] == "BlockedUrlError"


@pytest.mark.parametrize(
    "target",
    [
        "http://127.0.0.1/admin",
        "http://169.254.169.254/latest",
        "http://[::1]/",
        "http://10.0.0.5/",
    ],
)
def test_direct_private_hosts_refused(killswitch: KillSwitch, target: str) -> None:
    gw = _gateway(lambda r: httpx.Response(200), killswitch)
    with pytest.raises(BlockedUrlError):
        gw.get(target, source="t")


@pytest.mark.parametrize("target", ["http://127.0.0.1/secret", "http://169.254.169.254/meta"])
def test_redirect_to_private_host_refused_and_traced(
    killswitch: KillSwitch, fake_trace: FakeTrace, target: str
) -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        if request.url.host == "example.com":
            return httpx.Response(302, headers={"Location": target})
        return httpx.Response(200, text="secret")

    gw = _gateway(handler, killswitch, fake_trace)
    with pytest.raises(BlockedUrlError):
        gw.get("https://example.com/r", source="t")
    assert seen == ["https://example.com/r"]  # the private hop was never requested
    assert fake_trace.events[0]["output"]["error"] == "BlockedUrlError"


def test_hostname_resolving_to_private_address_refused(
    killswitch: KillSwitch, monkeypatch: pytest.MonkeyPatch
) -> None:
    import socket

    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("10.1.2.3", 0))])
    gw = _gateway(lambda r: httpx.Response(200), killswitch, resolve_hosts=True)
    with pytest.raises(BlockedUrlError):
        gw.get("https://sneaky.example.com/", source="t")


def test_private_hosts_can_be_allowed_for_local_tests(killswitch: KillSwitch) -> None:
    gw = _gateway(lambda r: httpx.Response(200, text="ok"), killswitch, allow_private_hosts=True)
    assert isinstance(gw.get("http://127.0.0.1/x", source="t"), HttpResponse)


def test_long_retry_after_is_not_waited_out(killswitch: KillSwitch) -> None:
    sleeps = Sleeps()
    gw = _gateway(
        lambda r: httpx.Response(429, headers={"Retry-After": "3600", "X-Test": "1"}),
        killswitch,
        sleep=sleeps,
    )
    with pytest.raises(RateLimitedError) as info:
        gw.get("https://example.com", source="t")
    assert sleeps.calls == []
    assert info.value.retry_at == NOW + timedelta(hours=1)
    assert info.value.headers["x-test"] == "1"


def test_default_retry_after_cap_is_30_seconds(killswitch: KillSwitch) -> None:
    sleeps = Sleeps()
    replies = iter([httpx.Response(429, headers={"Retry-After": "20"}), httpx.Response(200)])
    gw = _gateway(lambda r: next(replies), killswitch, sleep=sleeps)
    gw.get("https://example.com", source="t")
    assert sleeps.calls == [20.0]
    gw2 = _gateway(lambda r: httpx.Response(429, headers={"Retry-After": "45"}), killswitch)
    with pytest.raises(RateLimitedError):
        gw2.get("https://example.com", source="t")


def test_dns_results_are_cached_per_host(
    killswitch: KillSwitch, monkeypatch: pytest.MonkeyPatch
) -> None:
    import socket

    calls: list[str] = []

    def fake_getaddrinfo(
        host: str, *_a: object, **_k: object
    ) -> list[tuple[int, int, int, str, tuple[str, int]]]:
        calls.append(host)
        return [(2, 1, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    gw = _gateway(lambda r: httpx.Response(200, text="ok"), killswitch, resolve_hosts=True)
    gw.get("https://example.com/a", source="t")
    gw.get("https://example.com/b", source="t")
    gw.get("https://other.example.org/", source="t")
    assert calls == ["example.com", "other.example.org"]


def test_dns_timeout_is_a_retryable_network_error_not_a_hang(
    killswitch: KillSwitch, fake_trace: FakeTrace, monkeypatch: pytest.MonkeyPatch
) -> None:
    import socket
    import threading
    import time

    release = threading.Event()
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: (release.wait(10), [])[1])
    sleeps = Sleeps()
    gw = _gateway(
        lambda r: httpx.Response(200),
        killswitch,
        fake_trace,
        sleep=sleeps,
        resolve_hosts=True,
        timeout_s=0.1,
        retries=1,
    )
    started = time.monotonic()
    try:
        with pytest.raises(NetworkError, match="DNS lookup"):
            gw.get("https://stuck.example.com/", source="t")
    finally:
        release.set()
    assert time.monotonic() - started < 3
    assert len(sleeps.calls) == 1  # it was retried once
    assert fake_trace.events[0]["output"]["error"] == "NetworkError"
    assert fake_trace.events[0]["attempts"] == 2


def test_blocked_message_names_the_setting(killswitch: KillSwitch) -> None:
    gw = _gateway(lambda r: httpx.Response(200), killswitch)
    with pytest.raises(BlockedUrlError, match=r"http\.allow_private_hosts"):
        gw.get("http://198.18.0.5/", source="t")


def test_retry_on_429_can_be_turned_off(killswitch: KillSwitch) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(429, headers={"Retry-After": "5"})

    sleeps = Sleeps()
    gw = _gateway(handler, killswitch, sleep=sleeps)
    with pytest.raises(RateLimitedError) as info:
        gw.get("https://example.com", source="t", retry_on_429=False)
    assert len(seen) == 1 and sleeps.calls == []
    assert info.value.retry_at == NOW + timedelta(seconds=5)
    with pytest.raises(RateLimitedError):
        gw.get("https://example.com", source="t")
    assert len(seen) == 5  # default: retried (1 + 3 retries) after the first call


# --- POST (S04) goes through the same guarded request path (M01 merge) -----------------

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/m:generateContent"


def test_post_never_follows_redirects(killswitch: KillSwitch, fake_trace: FakeTrace) -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(302, headers={"Location": "https://example.com/elsewhere"})

    gw = _gateway(handler, killswitch, fake_trace)
    with pytest.raises(HttpStatusError) as info:
        gw.post(GEMINI_URL, source="gemini", json_body={"a": 1})
    assert info.value.status == 302
    assert seen == [GEMINI_URL]  # the redirect target was never requested


def test_post_hostname_resolving_to_private_address_refused(
    killswitch: KillSwitch, fake_trace: FakeTrace, monkeypatch: pytest.MonkeyPatch
) -> None:
    import socket

    calls: list[int] = []
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("10.1.2.3", 0))])

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(200, json={})

    gw = _gateway(handler, killswitch, fake_trace, resolve_hosts=True)
    with pytest.raises(BlockedUrlError):
        gw.post(GEMINI_URL, source="gemini", json_body={"a": 1})
    assert calls == []
    event = fake_trace.events[-1]
    assert event["tool"] == "http.post" and event["output"]["error"] == "BlockedUrlError"


def test_post_trace_has_no_body_or_headers(killswitch: KillSwitch, fake_trace: FakeTrace) -> None:
    gw = _gateway(lambda r: httpx.Response(200, json={"ok": True}), killswitch, fake_trace)
    result = gw.post(
        GEMINI_URL,
        source="gemini",
        json_body={"prompt": "BODY-MARKER"},
        headers={"x-goog-api-key": "HEADER-MARKER"},
    )
    assert result.json() == {"ok": True}
    event = fake_trace.events[-1]
    assert event["tool"] == "http.post" and event["output"]["status"] == 200
    dumped = repr(fake_trace.events)
    assert "BODY-MARKER" not in dumped and "HEADER-MARKER" not in dumped


def test_post_respects_kill_switch(killswitch: KillSwitch, fake_trace: FakeTrace) -> None:
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(200)

    gw = _gateway(handler, killswitch, fake_trace)
    killswitch.stop()
    with pytest.raises(KillSwitchTriggered):
        gw.post(GEMINI_URL, source="gemini", json_body={})
    assert calls == []


def test_post_429_raised_at_once_with_body(killswitch: KillSwitch) -> None:
    calls: list[int] = []
    sleeps = Sleeps()

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(429, text='{"quota": "day"}')

    gw = _gateway(handler, killswitch, sleep=sleeps)
    with pytest.raises(HttpStatusError) as info:
        gw.post(GEMINI_URL, source="gemini", json_body={})
    assert info.value.status == 429 and "quota" in info.value.body
    assert calls == [1] and sleeps.calls == []


def test_post_5xx_is_retried(killswitch: KillSwitch) -> None:
    replies = iter([httpx.Response(503), httpx.Response(200, json={"ok": 1})])
    gw = _gateway(lambda r: next(replies), killswitch)
    result = gw.post(GEMINI_URL, source="gemini", json_body={})
    assert result.attempts == 2


def test_post_invalid_url_is_invalid_url_error(killswitch: KillSwitch) -> None:
    gw = _gateway(lambda r: httpx.Response(200), killswitch)
    with pytest.raises(InvalidUrlError):
        gw.post("https://exa\x00mple.com/", source="gemini", json_body={})
