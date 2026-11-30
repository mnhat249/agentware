"""Shared LLM call wrapper (S04 T00).

Every model request goes through :func:`call`: kill-switch check, POST through the HTTP
gateway (timeout, retries on 5xx, host allowlist), and one ``llm_call`` trace event with
provider, model, tokens and latency — never the key, the prompt or the answer text.
Provider clients supply ``build`` (URL, headers, body), ``parse`` and ``classify``.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Protocol

from agentware.safety.killswitch import KillSwitch, KillSwitchTriggered
from agentware.tools.http import HttpError, HttpResponse, HttpStatusError
from agentware.trace.writer import TraceSink


class LLMErrorKind(StrEnum):
    NO_KEY = "no_key"
    INVALID_KEY = "invalid_key"
    VERIFICATION = "verification"
    REGION = "region"
    RATE_MINUTE = "rate_minute"
    RATE_DAY = "rate_day"
    MODEL_NOT_FOUND = "model_not_found"
    SAFETY = "safety"
    BAD_OUTPUT = "bad_output"
    TRANSIENT = "transient"


class LLMError(Exception):
    def __init__(
        self,
        kind: LLMErrorKind,
        message: str,
        *,
        provider: str = "",
        model: str = "",
        retry_after_s: float | None = None,
    ) -> None:
        super().__init__(message)
        self.kind = kind
        self.provider = provider
        self.model = model
        self.retry_after_s = retry_after_s


@dataclass(frozen=True)
class LLMResponse:
    text: str
    provider: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    finish_reason: str | None = None
    latency_ms: int = 0
    headers: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class LLMRequest:
    url: str
    headers: Mapping[str, str]
    body: Any


class Poster(Protocol):
    def post(
        self,
        url: str,
        *,
        source: str,
        json_body: Any,
        headers: Mapping[str, str] | None = None,
        step: str = "summarize",
        timeout_s: float | None = None,
    ) -> HttpResponse: ...


def call(
    http: Poster,
    *,
    provider: str,
    model: str,
    request: LLMRequest,
    parse: Callable[[HttpResponse], LLMResponse],
    classify: Callable[[HttpStatusError], LLMError],
    trace: TraceSink,
    killswitch: KillSwitch,
    timeout_s: float = 60.0,
    items: int = 0,
) -> LLMResponse:
    killswitch.check()
    started = time.monotonic()
    try:
        response = http.post(
            request.url,
            source=provider,
            json_body=request.body,
            headers=request.headers,
            timeout_s=timeout_s,
        )
        result = parse(response)
    except KillSwitchTriggered:
        raise
    except HttpStatusError as exc:
        error = classify(exc)
        error.provider, error.model = provider, model
        _emit(trace, provider, model, started, items=items, error=error, status=exc.status)
        raise error from exc
    except LLMError as exc:  # raised by parse (safety block, empty answer...)
        exc.provider, exc.model = provider, model
        _emit(trace, provider, model, started, items=items, error=exc)
        raise
    except HttpError as exc:  # timeouts and network errors after the gateway's retries
        error = LLMError(LLMErrorKind.TRANSIENT, str(exc), provider=provider, model=model)
        _emit(trace, provider, model, started, items=items, error=error)
        raise error from exc
    latency = int((time.monotonic() - started) * 1000)
    result = LLMResponse(
        text=result.text,
        provider=provider,
        model=model,
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        total_tokens=result.total_tokens,
        finish_reason=result.finish_reason,
        latency_ms=latency,
        headers=response.headers,
    )
    _emit(trace, provider, model, started, items=items, result=result)
    return result


def _emit(
    trace: TraceSink,
    provider: str,
    model: str,
    started: float,
    *,
    items: int,
    result: LLMResponse | None = None,
    error: LLMError | None = None,
    status: int | None = None,
) -> None:
    fields: dict[str, Any] = {
        "provider": provider,
        "model": model,
        "items": items,
        "ms": int((time.monotonic() - started) * 1000),
    }
    if result is not None:
        fields.update(
            ok=True,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            total_tokens=result.total_tokens,
            finish_reason=result.finish_reason,
        )
    if error is not None:
        fields.update(ok=False, error=error.kind.value, message=str(error), status=status)
    trace.emit("summarize", "llm_call", **fields)
