"""Groq (OpenAI-compatible) fallback over REST, through the HTTP gateway (S04 T02).

``openai/gpt-oss-*`` gets strict ``json_schema``; other models get ``json_object`` plus the
same local validation. ``x-ratelimit-remaining-requests`` is the daily (RPD) counter: when it
reaches 0 the router marks the model exhausted for the day.
"""

from __future__ import annotations

import json
from typing import Any

from agentware.tools.http import HttpResponse, HttpStatusError
from agentware.tools.llm import LLMError, LLMErrorKind, LLMRequest, LLMResponse

PROVIDER = "groq"
URL = "https://api.groq.com/openai/v1/chat/completions"
STRICT_MODELS_PREFIX = ("openai/gpt-oss", "qwen/qwen3")


def build(
    model: str, *, api_key: str, system: str, user: str, schema: dict[str, Any]
) -> LLMRequest:
    body: dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "max_completion_tokens": 6000,
    }
    if model.startswith(STRICT_MODELS_PREFIX):
        body["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": "digest_batch", "schema": schema, "strict": True},
        }
        if model.startswith("openai/gpt-oss"):
            body["reasoning_effort"] = "low"
    else:
        body["response_format"] = {"type": "json_object"}
        body["messages"][1]["content"] = (
            user + '\n\nAnswer with one JSON object of the form {"items": [...]} following '
            "the rules above. JSON only."
        )
    return LLMRequest(
        url=URL,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        body=body,
    )


def parse(response: HttpResponse) -> LLMResponse:
    try:
        data = response.json()
        choice = data["choices"][0]
        text = choice["message"].get("content") or ""
    except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
        raise LLMError(LLMErrorKind.BAD_OUTPUT, "Groq returned an unexpected answer") from exc
    finish = choice.get("finish_reason")
    if not text:
        raise LLMError(LLMErrorKind.BAD_OUTPUT, f"empty answer (finish {finish})")
    usage = data.get("usage") or {}
    return LLMResponse(
        text=text,
        provider=PROVIDER,
        model=str(data.get("model") or ""),
        input_tokens=int(usage.get("prompt_tokens") or 0),
        output_tokens=int(usage.get("completion_tokens") or 0),
        total_tokens=int(usage.get("total_tokens") or 0),
        finish_reason=finish,
    )


def requests_left(headers: dict[str, str] | Any) -> int | None:
    value = str(headers.get("x-ratelimit-remaining-requests", "")).strip()
    return int(value) if value.isdigit() else None


def classify(exc: HttpStatusError) -> LLMError:
    try:
        error = json.loads(exc.body).get("error") or {}
    except (ValueError, AttributeError):
        error = {}
    if not isinstance(error, dict):
        error = {}
    code = str(error.get("code") or "")
    message = str(error.get("message") or exc.body[:300])
    retry_raw = str(exc.headers.get("retry-after", "")).strip()
    retry = float(retry_raw) if retry_raw.replace(".", "", 1).isdigit() else None

    if exc.status == 401 or code == "invalid_api_key":
        return LLMError(LLMErrorKind.INVALID_KEY, "API key rejected")
    if exc.status == 403:
        lowered = message.lower()
        if "country" in lowered or "region" in lowered or "location" in lowered:
            return LLMError(LLMErrorKind.REGION, "free tier not available in your region")
        return LLMError(LLMErrorKind.INVALID_KEY, "API key rejected")
    if exc.status == 404 or code == "model_not_found":
        return LLMError(LLMErrorKind.MODEL_NOT_FOUND, f"model not found: {message[:120]}")
    if exc.status == 429:
        lowered = message.lower()
        daily = "per day" in lowered or "(rpd)" in lowered or "(tpd)" in lowered
        if daily or (retry is not None and retry > 300):
            return LLMError(LLMErrorKind.RATE_DAY, "daily AI limit reached")
        return LLMError(LLMErrorKind.RATE_MINUTE, "per-minute limit reached", retry_after_s=retry)
    if exc.status in (400, 413, 422):
        return LLMError(LLMErrorKind.BAD_OUTPUT, f"request rejected: {message[:160]}")
    if exc.status >= 500 or exc.status == 408:
        return LLMError(LLMErrorKind.TRANSIENT, f"Groq server error {exc.status}")
    return LLMError(LLMErrorKind.TRANSIENT, f"Groq error {exc.status}: {message[:120]}")
