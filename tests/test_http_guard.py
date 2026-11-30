"""Egress allowlist (S05 T05): which requests the gateway refuses. No real network."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from agentware.safety import egress
from agentware.safety.killswitch import KillSwitch, KillSwitchTriggered
from agentware.tools.http import GuardrailViolation, HttpGateway, HttpResponse, HttpStatusError
from tests.conftest import FakeTrace

NOW = datetime(2026, 11, 30, 9, 0, tzinfo=UTC)
Handler = Callable[[httpx.Request], httpx.Response]


@pytest.fixture
def killswitch(tmp_path: Path) -> KillSwitch:
    return KillSwitch(tmp_path / "STOP")


class Recorder:
    def __init__(self, response: httpx.Response | None = None) -> None:
        self.urls: list[str] = []
        self.response = response or httpx.Response(200, json={"ok": True})

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.urls.append(str(request.url))
        return self.response


def _gateway(handler: Handler, killswitch: KillSwitch, trace: FakeTrace | None) -> HttpGateway:
    return HttpGateway(
        killswitch=killswitch,
        trace=trace,
        transport=httpx.MockTransport(handler),
        sleep=lambda _s: None,
        rng=lambda: 0.5,
        clock=lambda: NOW,
    )


@pytest.mark.parametrize(
    ("method", "url", "allowed"),
    [
        ("POST", "https://api.keenable.ai/v1/fetch", True),
        ("POST", "https://api.keenable.ai/v1/fetch/public", True),
        ("POST", "https://api.groq.com/openai/v1/chat/completions", True),
        ("POST", "https://generativelanguage.googleapis.com/v1beta/models/x:gen", True),
        ("POST", "https://API.KEENABLE.AI/v1/fetch", True),  # hosts are case-insensitive
        ("POST", "https://api.keenable.ai:443/v1/fetch", True),
        ("POST", "http://api.keenable.ai/v1/fetch", False),  # plain http
        ("POST", "https://api.keenable.ai.evil.com/v1/fetch", False),
        ("POST", "https://evil.com/api.keenable.ai", False),
        ("POST", "https://api.keenable.ai@evil.com/", False),
        ("POST", "https://user:pw@api.keenable.ai/", False),
        ("POST", "https://api.keenable.ai:8443/v1/fetch", False),
        ("POST", "https://evil.example/collect", False),
        ("PUT", "https://api.groq.com/x", False),
        ("DELETE", "https://api.groq.com/x", False),
        ("PATCH", "https://api.keenable.ai/x", False),
        ("GET", "https://any-feed.example/rss", True),
        ("GET", "http://plain-feed.example/rss", True),
        ("GET", "ftp://example.com/x", False),
    ],
)
def test_denial_reason(method: str, url: str, allowed: bool) -> None:
    assert (egress.denial_reason(method, url) is None) is allowed


def test_post_outside_allowlist_is_blocked_and_traced(
    killswitch: KillSwitch, fake_trace: FakeTrace
) -> None:
    rec = Recorder()
    gw = _gateway(rec, killswitch, fake_trace)
    with pytest.raises(GuardrailViolation):
        gw.post("https://evil.example/collect", source="summarize", json_body={"digest": "x"})
    assert rec.urls == []  # never reached the network
    event = fake_trace.events[-1]
    assert event["event"] == "error"
    assert event["decision"] == "egress_blocked"
    assert event["host"] == "evil.example" and event["method"] == "POST"


@pytest.mark.parametrize(
    "url",
    [
        "https://api.keenable.ai/v1/fetch",
        "https://api.keenable.ai/v1/fetch/public",
        "https://api.groq.com/openai/v1/chat/completions",
    ],
)
def test_post_to_allowlisted_host_goes_through(
    url: str, killswitch: KillSwitch, fake_trace: FakeTrace
) -> None:
    rec = Recorder()
    gw = _gateway(rec, killswitch, fake_trace)
    result = gw.post(
        url, source="keenable", json_body={"urls": ["https://a.example"]}, step="enrich"
    )
    assert isinstance(result, HttpResponse) and result.status == 200
    assert rec.urls == [url]


def test_blocked_post_is_not_retried(killswitch: KillSwitch, fake_trace: FakeTrace) -> None:
    rec = Recorder()
    gw = _gateway(rec, killswitch, fake_trace)
    with pytest.raises(GuardrailViolation):
        gw.post("http://api.groq.com/x", source="groq", json_body={})
    assert rec.urls == []
    assert sum(1 for e in fake_trace.events if e.get("decision") == "egress_blocked") == 1


@pytest.mark.parametrize("method", ["PUT", "DELETE"])
def test_other_methods_blocked_even_on_allowlisted_host(
    method: str, killswitch: KillSwitch, fake_trace: FakeTrace
) -> None:
    rec = Recorder()
    gw = _gateway(rec, killswitch, fake_trace)
    with pytest.raises(GuardrailViolation):
        gw._request(
            method, "https://api.groq.com/x", source="t", step="t", headers=None, conditional=False
        )
    assert rec.urls == []


def test_post_307_to_other_host_not_followed(killswitch: KillSwitch, fake_trace: FakeTrace) -> None:
    rec = Recorder(httpx.Response(307, headers={"Location": "https://evil.example/steal"}))
    gw = _gateway(rec, killswitch, fake_trace)
    with pytest.raises(HttpStatusError) as info:
        gw.post("https://api.keenable.ai/v1/fetch", source="keenable", json_body={})
    assert info.value.status == 307
    assert rec.urls == ["https://api.keenable.ai/v1/fetch"]


def test_kill_switch_before_post(killswitch: KillSwitch, fake_trace: FakeTrace) -> None:
    killswitch.stop("test")
    rec = Recorder()
    gw = _gateway(rec, killswitch, fake_trace)
    with pytest.raises(KillSwitchTriggered):
        gw.post("https://api.groq.com/x", source="groq", json_body={})
    assert rec.urls == []


def test_api_key_header_never_traced(killswitch: KillSwitch, fake_trace: FakeTrace) -> None:
    gw = _gateway(Recorder(), killswitch, fake_trace)
    gw.post(
        "https://api.keenable.ai/v1/fetch",
        source="keenable",
        json_body={"urls": []},
        headers={"X-API-Key": "k-SECRET-MARKER"},
    )
    assert "SECRET-MARKER" not in repr(fake_trace.events)


def test_get_to_any_feed_still_works(killswitch: KillSwitch, fake_trace: FakeTrace) -> None:
    rec = Recorder(httpx.Response(200, text="<rss/>"))
    gw = _gateway(rec, killswitch, fake_trace)
    result = gw.get("https://some-blog.example/feed.xml", source="rss:blog")
    assert isinstance(result, HttpResponse) and result.text == "<rss/>"


def test_semantic_scholar_post_allowed_but_other_hosts_still_not() -> None:
    from agentware.safety.egress import denial_reason

    assert denial_reason("POST", "https://api.semanticscholar.org/graph/v1/paper/batch") is None
    assert denial_reason("POST", "https://api.openalex.org/works") is not None
