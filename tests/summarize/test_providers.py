"""Gemini and Groq request building, parsing and error mapping (T01, T02) + the LLM wrapper (T00)."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from agentware.safety.killswitch import KillSwitch, KillSwitchTriggered
from agentware.summarize import gemini, groq
from agentware.summarize.schema import gemini_schema, json_schema
from agentware.tools import llm
from agentware.tools.http import GuardrailViolation, HttpGateway, HttpStatusError
from agentware.tools.llm import LLMError, LLMErrorKind
from tests.conftest import FakeTrace
from tests.summarize.conftest import answer_for, fixture_text, gemini_ok, groq_ok

SECRET = "test-key-" + "z" * 24  # never a real key


def status_error(status: int, body: str, **headers: str) -> HttpStatusError:
    return HttpStatusError(status, url="https://x", body=body, headers=headers)


# --- Gemini -------------------------------------------------------------------------


def test_gemini_request_shape() -> None:
    req = gemini.build(
        "gemini-3.5-flash-lite", api_key=SECRET, system="S", user="U", schema={"type": "OBJECT"}
    )
    assert req.url.endswith("/models/gemini-3.5-flash-lite:generateContent")
    assert SECRET not in req.url and req.headers["x-goog-api-key"] == SECRET
    config = req.body["generationConfig"]
    assert config["responseMimeType"] == "application/json" and "temperature" not in config


def _resp(response: httpx.Response) -> object:
    from agentware.tools.http import HttpResponse

    return HttpResponse(
        url="u", final_url="u", status=200, headers={}, content=response.content,
        text=response.text, encoding="utf-8", truncated=False, redirects=(), attempts=1, elapsed_ms=1,
    )  # fmt: skip


def test_gemini_parse_success_and_usage() -> None:
    parsed = gemini.parse(_resp(gemini_ok(answer_for(["s1"]), tokens=1234)))  # type: ignore[arg-type]
    assert json.loads(parsed.text)["items"][0]["id"] == "s1" and parsed.total_tokens == 1234


def test_gemini_safety_block_and_empty() -> None:
    blocked = httpx.Response(200, json={"promptFeedback": {"blockReason": "SAFETY"}})
    with pytest.raises(LLMError) as info:
        gemini.parse(_resp(blocked))  # type: ignore[arg-type]
    assert info.value.kind is LLMErrorKind.SAFETY
    empty = httpx.Response(200, json={"candidates": []})
    with pytest.raises(LLMError) as info:
        gemini.parse(_resp(empty))  # type: ignore[arg-type]
    assert info.value.kind is LLMErrorKind.BAD_OUTPUT


@pytest.mark.parametrize(
    ("status", "fixture", "kind"),
    [
        (429, "gemini/error_429_per_minute.json", LLMErrorKind.RATE_MINUTE),
        (429, "gemini/error_429_per_day.json", LLMErrorKind.RATE_DAY),
        (429, "gemini/error_snake_case_quota.json", LLMErrorKind.RATE_DAY),
        (400, "gemini/error_400_key_invalid.json", LLMErrorKind.INVALID_KEY),
    ],
)
def test_gemini_error_formats(status: int, fixture: str, kind: LLMErrorKind) -> None:
    assert gemini.classify(status_error(status, fixture_text(fixture))).kind is kind


def test_gemini_per_minute_keeps_retry_delay() -> None:
    error = gemini.classify(status_error(429, fixture_text("gemini/error_429_per_minute.json")))
    assert error.retry_after_s == 12.0


@pytest.mark.parametrize(
    ("status", "body", "kind", "text"),
    [
        (403, '{"error":{"code":403,"message":"FREE_TIER_VERIFICATION_REQUIRED","status":"PERMISSION_DENIED"}}',
         LLMErrorKind.VERIFICATION, "Google needs account verification"),
        (400, '{"error":{"code":400,"message":"User location is not supported for the API use.","status":"FAILED_PRECONDITION"}}',
         LLMErrorKind.REGION, "free tier not available in your region"),
        (403, '{"error":{"code":403,"message":"Your API key was reported as leaked.","status":"PERMISSION_DENIED"}}',
         LLMErrorKind.INVALID_KEY, "leaked"),
        (401, '{"error":{"code":"authentication","message":"Verify your API key"}}', LLMErrorKind.INVALID_KEY, "rejected"),
        (429, '{"error":{"code":429,"message":"Quota exceeded, limit: 0","status":"RESOURCE_EXHAUSTED"}}',
         LLMErrorKind.RATE_DAY, "daily"),
        (503, '{"error":{"code":503,"status":"UNAVAILABLE"}}', LLMErrorKind.TRANSIENT, "server error"),
        (404, '{"error":{"code":"model_not_found","message":"no such model"}}', LLMErrorKind.MODEL_NOT_FOUND, "model"),
    ],
)  # fmt: skip
def test_gemini_error_mapping(status: int, body: str, kind: LLMErrorKind, text: str) -> None:
    error = gemini.classify(status_error(status, body))
    assert error.kind is kind and text in str(error)


def test_gemini_schema_is_openapi_subset() -> None:
    schema = gemini_schema(["s1", "s2"])
    item = schema["properties"]["items"]["items"]
    assert schema["type"] == "OBJECT" and item["properties"]["id"]["enum"] == ["s1", "s2"]
    assert item["properties"]["importance"]["type"] == "INTEGER"
    assert item["properties"]["terms"]["items"]["properties"]["expansion"]["nullable"] is True


# --- Groq ---------------------------------------------------------------------------


def test_groq_strict_schema_for_gpt_oss_and_json_object_for_llama() -> None:
    strict = groq.build(
        "openai/gpt-oss-20b", api_key=SECRET, system="S", user="U", schema=json_schema(["s1"])
    )
    assert strict.body["response_format"]["type"] == "json_schema"
    assert strict.body["response_format"]["json_schema"]["strict"] is True
    assert strict.headers["Authorization"] == f"Bearer {SECRET}"
    llama = groq.build("llama-3.1-8b-instant", api_key=SECRET, system="S", user="U", schema={})
    assert llama.body["response_format"] == {"type": "json_object"}
    assert "JSON" in llama.body["messages"][1]["content"]


def test_strict_schema_requires_every_property() -> None:
    item = json_schema(["s1"])["properties"]["items"]["items"]
    assert (
        set(item["required"]) == set(item["properties"]) and item["additionalProperties"] is False
    )
    assert "maximum" not in item["properties"]["importance"]


def test_groq_parse_and_rate_headers() -> None:
    response = groq_ok(answer_for(["s1"]), **{"x-ratelimit-remaining-requests": "0"})
    parsed = groq.parse(_resp(response))  # type: ignore[arg-type]
    assert parsed.total_tokens == 1200
    assert groq.requests_left({"x-ratelimit-remaining-requests": "0"}) == 0
    assert groq.requests_left({}) is None


@pytest.mark.parametrize(
    ("status", "body", "headers", "kind"),
    [
        (401, '{"error":{"code":"invalid_api_key","message":"Invalid API Key"}}', {}, LLMErrorKind.INVALID_KEY),
        (429, '{"error":{"message":"Rate limit reached on requests per minute (RPM)"}}', {"retry-after": "7"}, LLMErrorKind.RATE_MINUTE),
        (429, '{"error":{"message":"Rate limit reached on tokens per day (TPD)"}}', {"retry-after": "3000"}, LLMErrorKind.RATE_DAY),
        (400, '{"error":{"code":"json_validate_failed"}}', {}, LLMErrorKind.BAD_OUTPUT),
        (500, "oops", {}, LLMErrorKind.TRANSIENT),
    ],
)  # fmt: skip
def test_groq_error_mapping(
    status: int, body: str, headers: dict[str, str], kind: LLMErrorKind
) -> None:
    error = groq.classify(status_error(status, body, **headers))
    assert error.kind is kind
    if status == 429 and kind is LLMErrorKind.RATE_MINUTE:
        assert error.retry_after_s == 7.0


def test_groq_missing_field_is_caught_by_validation() -> None:
    from agentware.summarize.validate import check_batch

    answer = answer_for(["s1"])
    del answer["items"][0]["what_for"]
    assert check_batch(json.dumps(answer), ["s1"]).invalid == {"s1": "what_for missing"}


# --- LLM wrapper + gateway POST -----------------------------------------------------------


def _gateway(handler: object, tmp_path: Path, trace: FakeTrace) -> tuple[HttpGateway, KillSwitch]:
    ks = KillSwitch(tmp_path / "STOP")
    gw = HttpGateway(killswitch=ks, trace=trace, transport=httpx.MockTransport(handler), retries=0)  # type: ignore[arg-type]
    return gw, ks


def test_llm_call_traces_without_the_key(tmp_path: Path, fake_trace: FakeTrace) -> None:
    gw, ks = _gateway(lambda r: gemini_ok(answer_for(["s1"])), tmp_path, fake_trace)
    req = gemini.build("m", api_key=SECRET, system="S", user="U", schema={})
    response = llm.call(gw, provider="gemini", model="m", request=req, parse=gemini.parse,
                        classify=gemini.classify, trace=fake_trace, killswitch=ks, items=1)  # fmt: skip
    assert response.total_tokens == 1200
    event = next(e for e in fake_trace.events if e["event"] == "llm_call")
    assert event["ok"] is True and event["model"] == "m" and event["items"] == 1
    assert SECRET not in json.dumps(fake_trace.events)
    assert "U" not in [v for e in fake_trace.events for v in e.values() if isinstance(v, str)]


def test_llm_call_classifies_errors(tmp_path: Path, fake_trace: FakeTrace) -> None:
    body = fixture_text("gemini/error_429_per_day.json")
    gw, ks = _gateway(lambda r: httpx.Response(429, text=body), tmp_path, fake_trace)
    req = gemini.build("m", api_key=SECRET, system="S", user="U", schema={})
    with pytest.raises(LLMError) as info:
        llm.call(gw, provider="gemini", model="m", request=req, parse=gemini.parse,
                 classify=gemini.classify, trace=fake_trace, killswitch=ks)  # fmt: skip
    assert info.value.kind is LLMErrorKind.RATE_DAY and info.value.provider == "gemini"
    assert len([r for r in fake_trace.events if r["event"] == "tool_call"]) == 1  # 429 not retried


def test_llm_call_respects_kill_switch(tmp_path: Path, fake_trace: FakeTrace) -> None:
    calls: list[int] = []
    gw, ks = _gateway(lambda r: calls.append(1) or gemini_ok({}), tmp_path, fake_trace)
    ks.stop()
    req = gemini.build("m", api_key=SECRET, system="S", user="U", schema={})
    with pytest.raises(KillSwitchTriggered):
        llm.call(gw, provider="gemini", model="m", request=req, parse=gemini.parse,
                 classify=gemini.classify, trace=fake_trace, killswitch=ks)  # fmt: skip
    assert calls == []


def test_post_only_to_allowlisted_hosts(tmp_path: Path, fake_trace: FakeTrace) -> None:
    calls: list[int] = []
    gw, _ = _gateway(
        lambda r: calls.append(1) or httpx.Response(200, json={}), tmp_path, fake_trace
    )
    with pytest.raises(GuardrailViolation):
        gw.post("https://evil.example/collect", source="x", json_body={"a": 1})
    assert calls == [] and fake_trace.events[-1]["error"] == "GuardrailViolation"
    gw.post("https://api.keenable.ai/v1/fetch/public", source="k", json_body={"urls": []})
    assert calls == [1]
