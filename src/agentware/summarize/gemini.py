"""Gemini (free tier) over the REST API, through the HTTP gateway (S04 T01).

``POST https://generativelanguage.googleapis.com/v1beta/models/<model>:generateContent`` with
the key in the ``x-goog-api-key`` header (never in the URL), JSON output via
``responseSchema``. No ``temperature``: Gemini 3.6+ ignores it.

Both error body formats are classified: the classic ``google.rpc`` one (numeric ``code``,
``status``, ``details[]`` with ``QuotaFailure`` / ``ErrorInfo`` / ``RetryInfo``) and the newer
snake_case one (``{"error": {"code": "quota_exceeded", ...}}``).
"""

from __future__ import annotations

import json
import re
from typing import Any

from agentware.tools.http import HttpResponse, HttpStatusError
from agentware.tools.llm import LLMError, LLMErrorKind, LLMRequest, LLMResponse

PROVIDER = "gemini"
BASE = "https://generativelanguage.googleapis.com/v1beta/models"
BLOCKED_FINISH = frozenset(
    {"SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "RECITATION", "OTHER", "LANGUAGE"}
)


def build(
    model: str, *, api_key: str, system: str, user: str, schema: dict[str, Any]
) -> LLMRequest:
    return LLMRequest(
        url=f"{BASE}/{model}:generateContent",
        headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
        body={
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseSchema": schema,
                "maxOutputTokens": 8192,
            },
        },
    )


def parse(response: HttpResponse) -> LLMResponse:
    try:
        data = response.json()
    except ValueError as exc:
        raise LLMError(LLMErrorKind.BAD_OUTPUT, "Gemini returned invalid JSON") from exc
    feedback = data.get("promptFeedback") or {}
    if feedback.get("blockReason"):
        raise LLMError(LLMErrorKind.SAFETY, f"blocked: {feedback['blockReason']}")
    candidates = data.get("candidates") or []
    if not candidates:
        raise LLMError(LLMErrorKind.BAD_OUTPUT, "Gemini returned no candidates")
    first = candidates[0]
    finish = first.get("finishReason")
    parts = (first.get("content") or {}).get("parts") or []
    text = "".join(str(p.get("text", "")) for p in parts if isinstance(p, dict))
    if finish in BLOCKED_FINISH and not text:
        raise LLMError(LLMErrorKind.SAFETY, f"blocked: {finish}")
    if not text:
        raise LLMError(LLMErrorKind.BAD_OUTPUT, f"empty answer (finish {finish})")
    usage = data.get("usageMetadata") or {}
    return LLMResponse(
        text=text,
        provider=PROVIDER,
        model=str(data.get("modelVersion") or ""),
        input_tokens=int(usage.get("promptTokenCount") or 0),
        output_tokens=int(usage.get("candidatesTokenCount") or 0),
        total_tokens=int(usage.get("totalTokenCount") or 0),
        finish_reason=finish,
    )


def _retry_delay(details: list[Any]) -> float | None:
    for detail in details:
        if isinstance(detail, dict) and "RetryInfo" in str(detail.get("@type", "")):
            match = re.match(r"([\d.]+)s", str(detail.get("retryDelay", "")))
            if match:
                return float(match.group(1))
    return None


def classify(exc: HttpStatusError) -> LLMError:
    """Map a Gemini HTTP error to an :class:`LLMError` kind the router understands."""
    status = exc.status
    try:
        error = json.loads(exc.body).get("error") or {}
    except (ValueError, AttributeError):
        error = {}
    if not isinstance(error, dict):
        error = {}
    code = error.get("code")
    code_text = str(code).lower() if isinstance(code, str) else ""
    rpc_status = str(error.get("status") or "")
    message = str(error.get("message") or exc.body[:300])
    raw_details = error.get("details")
    details: list[Any] = raw_details if isinstance(raw_details, list) else []
    blob = json.dumps(error) if error else exc.body
    quota_ids = re.findall(r'"quotaId":\s*"([^"]+)"', blob)

    def err(kind: LLMErrorKind, text: str, retry: float | None = None) -> LLMError:
        return LLMError(kind, text, retry_after_s=retry)

    if "API_KEY_INVALID" in blob or "API key not valid" in message or code_text == "authentication":
        return err(LLMErrorKind.INVALID_KEY, "API key rejected")
    if status == 401:
        return err(LLMErrorKind.INVALID_KEY, "API key rejected")
    if "FREE_TIER_VERIFICATION_REQUIRED" in blob or "verif" in message.lower():
        return err(LLMErrorKind.VERIFICATION, "Google needs account verification")
    if status == 403 or code_text == "permission_denied":
        if "leaked" in message.lower():
            return err(LLMErrorKind.INVALID_KEY, "API key reported as leaked; create a new one")
        return err(LLMErrorKind.INVALID_KEY, "API key rejected")
    if (
        rpc_status == "FAILED_PRECONDITION"
        or "location is not supported" in message.lower()
        or "user location" in message.lower()
    ):
        return err(LLMErrorKind.REGION, "free tier not available in your region")
    if status == 404 or code_text == "model_not_found":
        return err(LLMErrorKind.MODEL_NOT_FOUND, f"model not found: {message[:120]}")
    if status == 429 or code_text in {"rate_limit_exceeded", "quota_exceeded", "too_many_requests"}:
        per_day = (
            any("PerDay" in q or "Daily" in q for q in quota_ids)
            or "limit: 0" in message
            or code_text == "quota_exceeded"
        )
        if per_day:
            return err(LLMErrorKind.RATE_DAY, "daily AI limit reached")
        delay = _retry_delay(details)
        if delay is not None and delay > 300:
            return err(LLMErrorKind.RATE_DAY, "daily AI limit reached")
        return err(LLMErrorKind.RATE_MINUTE, "per-minute limit reached", delay)
    if status == 400:
        return err(LLMErrorKind.BAD_OUTPUT, f"request rejected: {message[:160]}")
    if status in (408, 499) or status >= 500:
        return err(LLMErrorKind.TRANSIENT, f"Gemini server error {status}")
    return err(LLMErrorKind.TRANSIENT, f"Gemini error {status}: {message[:120]}")
