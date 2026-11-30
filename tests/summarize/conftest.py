"""Fake Gemini / Groq / Keenable servers behind httpx.MockTransport (no network)."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
import pytest

from agentware.safety.killswitch import KillSwitch
from agentware.tools.http import HttpGateway
from tests.conftest import FakeTrace

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "llm"
_ID = re.compile(r'<item id="(s\d+)">')


def fixture_text(rel: str) -> str:
    return (FIXTURES / rel).read_text(encoding="utf-8")


def answer_for(ids: list[str], **overrides: Any) -> dict[str, Any]:
    items = []
    for item_id in ids:
        item = {
            "id": item_id,
            "is_ai_related": True,
            "title_en": f"Story {item_id} explained",
            "intro": "A new open model for code completion was released.",
            "whats_new": "It is smaller and faster than the previous version.",
            "what_for": "Developers who want local code completion.",
            "importance": 3,
            "topics": ["New models"],
            "fields": ["NLP"],
            "terms": [],
        }
        item.update(overrides.get(item_id, {}))
        items.append(item)
    return {"items": items}


def gemini_ok(payload: dict[str, Any], tokens: int = 1200) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "candidates": [
                {"content": {"parts": [{"text": json.dumps(payload)}]}, "finishReason": "STOP"}
            ],
            "usageMetadata": {
                "promptTokenCount": 1000,
                "candidatesTokenCount": 200,
                "totalTokenCount": tokens,
            },
        },
    )


def groq_ok(payload: dict[str, Any], **headers: str) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "model": "openai/gpt-oss-20b",
            "choices": [{"message": {"content": json.dumps(payload)}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 900, "completion_tokens": 300, "total_tokens": 1200},
        },
        headers=headers,
    )


def sent_ids(request: httpx.Request) -> list[str]:
    body = json.loads(request.content)
    if "contents" in body:
        text = body["contents"][0]["parts"][0]["text"]
    else:
        text = body["messages"][1]["content"]
    return _ID.findall(text)


Responder = Callable[[httpx.Request], httpx.Response]


@dataclass
class FakeServers:
    """Route requests by host; each route can be swapped per test."""

    gemini: Responder | None = None
    groq: Responder | None = None
    keenable: Responder | None = None
    pages: Responder | None = None
    requests: list[httpx.Request] = field(default_factory=list)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        host = request.url.host
        route = {
            "generativelanguage.googleapis.com": self.gemini,
            "api.groq.com": self.groq,
            "api.keenable.ai": self.keenable,
        }.get(host, self.pages)
        if route is None:
            return httpx.Response(404, text="no route")
        return route(request)

    def to(self, host: str) -> list[httpx.Request]:
        return [r for r in self.requests if r.url.host == host]


def default_gemini(request: httpx.Request) -> httpx.Response:
    return gemini_ok(answer_for(sent_ids(request)))


def default_groq(request: httpx.Request) -> httpx.Response:
    return groq_ok(answer_for(sent_ids(request)))


def keenable_none(request: httpx.Request) -> httpx.Response:
    urls = json.loads(request.content)["urls"]
    return httpx.Response(
        200,
        json={
            "results": [
                {"url": u, "error": {"code": "page_not_found", "status": 404}} for u in urls
            ]
        },
    )


@pytest.fixture
def servers() -> FakeServers:
    return FakeServers(
        gemini=default_gemini,
        groq=default_groq,
        keenable=keenable_none,
        pages=lambda r: httpx.Response(404),
    )


@pytest.fixture
def gateway(servers: FakeServers, tmp_path: Path, fake_trace: FakeTrace) -> HttpGateway:
    return HttpGateway(
        killswitch=KillSwitch(tmp_path / "STOP"),
        trace=fake_trace,
        transport=httpx.MockTransport(servers),
        retries=0,
        sleep=lambda _s: None,
    )
