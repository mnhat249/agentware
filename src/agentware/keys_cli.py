"""``agentware keys set|test|clear|status``: manage API keys in Windows Credential Manager.

A key value is never printed, traced or put in an error message. ``keys test`` makes one
small real request through the HTTP gateway (so it is traced and obeys the kill switch).
"""

from __future__ import annotations

import argparse
import getpass
import secrets
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx

from agentware import keys, paths
from agentware.config import load_settings
from agentware.safety.killswitch import KillSwitch, KillSwitchTriggered
from agentware.summarize import gemini, groq
from agentware.timeutil import compact, utcnow
from agentware.tools.http import (
    HttpError,
    HttpGateway,
    HttpStatusError,
    HttpTimeoutError,
    NetworkError,
    RateLimitedError,
)
from agentware.tools.llm import LLMError, LLMErrorKind
from agentware.trace.writer import RunTrace

EXIT_FAILED = 1
EXIT_USAGE = 2
EXIT_INTERRUPTED = 130
UNAVAILABLE_MESSAGE = (
    "Windows Credential Manager is not available; put the key in .env instead (see .env.example)."
)
KEENABLE_FETCH_URL = "https://api.keenable.ai/v1/fetch"
GITHUB_USER_URL = "https://api.github.com/user"
HF_WHOAMI_URL = "https://huggingface.co/api/whoami-v2"
_FALLBACK_MODELS = {"gemini": "gemini-3.5-flash-lite", "groq": "llama-3.1-8b-instant"}
TEST_TIMEOUT_S = 20.0

# provider name -> environment variable / keyring user name
PROVIDERS: dict[str, str] = {
    "gemini": "GEMINI_API_KEY",
    "groq": "GROQ_API_KEY",
    "keenable": "KEENABLE_API_KEY",
    "github": "GITHUB_TOKEN",
    "hf": "HF_TOKEN",
}

Transport = httpx.BaseTransport


def register(subparsers: Any) -> None:
    """Add the ``keys`` command to the CLI's subparsers."""
    parser = subparsers.add_parser(
        "keys", help="manage API keys in Windows Credential Manager (set|test|clear|status)"
    )
    actions = parser.add_subparsers(dest="keys_action", required=True, metavar="<action>")
    actions.add_parser("status", help="which keys are set, and where (never the values)")
    for name, text in (
        ("set", "store a key (hidden prompt, or --stdin)"),
        ("test", "check a stored key with one small request"),
        ("clear", "delete a key from Credential Manager"),
    ):
        action = actions.add_parser(name, help=text)
        action.add_argument("provider", help="one of: " + ", ".join(PROVIDERS))
        if name == "set":
            action.add_argument(
                "--stdin", action="store_true", help="read the key from one line of stdin"
            )


def handle(args: argparse.Namespace, *, transport: Transport | None = None) -> int:
    """Run ``keys <action>``. ``transport`` lets tests replace the network."""
    action: str = args.keys_action
    if action == "status":
        return _status()
    provider = str(args.provider).lower()
    if provider not in PROVIDERS:
        print(f"Unknown provider '{args.provider}'. Valid: {', '.join(PROVIDERS)}", file=sys.stderr)
        return EXIT_USAGE
    if action == "set":
        return _set(provider, from_stdin=bool(args.stdin))
    if action == "clear":
        return _clear(provider)
    return _test(provider, transport)


# --- status / set / clear -----------------------------------------------------------


def _status() -> int:
    keys.reset_keyring_warning()
    for provider, name in PROVIDERS.items():
        source = keys.key_source(name)
        text = f"set ({source})" if source else "missing"
        print(f"{provider:<9} {text}")
    warning = keys.keyring_warning()
    if warning:
        print(f"warning: {warning}")
    return 0


def _read_new_key(from_stdin: bool) -> str:
    if from_stdin:
        return sys.stdin.readline()
    first = getpass.getpass("Paste the key (hidden): ").strip()
    if not first:
        return ""
    second = getpass.getpass("Paste it again: ").strip()
    if first != second:
        raise ValueError("the two entries do not match")
    return first


def _set(provider: str, *, from_stdin: bool) -> int:
    name = PROVIDERS[provider]
    try:
        value = _read_new_key(from_stdin)
    except ValueError as exc:
        print(f"Not saved: {exc}.", file=sys.stderr)
        return EXIT_USAGE
    except EOFError:
        print("Not saved: no input.", file=sys.stderr)
        return EXIT_USAGE
    except KeyboardInterrupt:
        print("Not saved: cancelled.", file=sys.stderr)
        return EXIT_INTERRUPTED
    try:
        keys.set_key(name, value)
    except ValueError as exc:
        print(f"Not saved: {exc}.", file=sys.stderr)
        return EXIT_USAGE
    except keys.KeyStoreUnavailable:
        print(UNAVAILABLE_MESSAGE, file=sys.stderr)
        return EXIT_FAILED
    print(f"Saved {provider} key in Windows Credential Manager.")
    if keys.key_source(name) == "environment":
        print(f"note: the environment variable {name} is set and takes priority over it.")
    return 0


def _clear(provider: str) -> int:
    try:
        removed = keys.delete_key(PROVIDERS[provider])
    except keys.KeyStoreUnavailable:
        print(UNAVAILABLE_MESSAGE, file=sys.stderr)
        return EXIT_FAILED
    print(f"{provider} key removed." if removed else f"{provider} key was not set.")
    return 0


# --- test ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _Probe:
    """One request and how to read its error answers."""

    method: str  # GET | POST
    url: str
    headers: dict[str, str]
    body: Any = None
    classify: Callable[[HttpStatusError], str] | None = None


def _generic_verdict(exc: HttpStatusError) -> str:
    if exc.status in (401, 403):
        if exc.status == 403 and exc.headers.get("x-ratelimit-remaining") == "0":
            return "rate limited, try later"
        return "invalid key"
    if exc.status == 402:
        return "quota used up"
    if exc.status == 429:
        return "rate limited, try later"
    return f"unexpected answer (HTTP {exc.status})"


def _llm_verdict(
    classify: Callable[[HttpStatusError], LLMError], *, accept_400: str = ""
) -> Callable[[HttpStatusError], str]:
    def verdict(exc: HttpStatusError) -> str:
        if accept_400 and exc.status == 400 and accept_400 in exc.body:
            return "ok"  # the key was accepted; only our tiny JSON answer was cut off
        error = classify(exc)
        if error.kind is LLMErrorKind.INVALID_KEY:
            return "invalid key"
        if error.kind is LLMErrorKind.RATE_DAY:
            return "quota used up"
        if error.kind is LLMErrorKind.RATE_MINUTE:
            return "rate limited, try later"
        return f"unexpected answer (HTTP {exc.status})"

    return verdict


def _test_model(provider: str) -> str:
    """Model for the probe: the first Gemini / last Groq model of the settings."""
    try:
        summarize = load_settings()[0].summarize
        models = summarize.gemini_models if provider == "gemini" else summarize.groq_models
        index = 0 if provider == "gemini" else -1
        return models[index] if models else _FALLBACK_MODELS[provider]
    except Exception:
        return _FALLBACK_MODELS[provider]


def _probe(provider: str, key: str) -> _Probe:
    schema = {"type": "object", "properties": {"ok": {"type": "boolean"}}}
    if provider == "gemini":
        gem = gemini.build(
            _test_model("gemini"), api_key=key, system="Reply with JSON.", user="ok?", schema=schema
        )
        body = gem.body
        body["generationConfig"]["maxOutputTokens"] = 16
        return _Probe("POST", gem.url, dict(gem.headers), body, _llm_verdict(gemini.classify))
    if provider == "groq":
        grq = groq.build(
            _test_model("groq"), api_key=key, system="Reply with JSON.", user="ok?", schema=schema
        )
        grq.body["max_completion_tokens"] = 64
        return _Probe(
            "POST",
            grq.url,
            dict(grq.headers),
            grq.body,
            _llm_verdict(groq.classify, accept_400="json_validate_failed"),
        )
    if provider == "keenable":
        return _Probe(
            "POST",
            KEENABLE_FETCH_URL,
            {
                "Content-Type": "application/json",
                "X-Keenable-Title": "Agentware",
                "X-API-Key": key,
            },
            {
                "urls": ["https://example.com"],
                "content": {"max_chars": 200},
                "retrieval": {"max_age_hours": 24},
            },
        )
    if provider == "github":
        return _Probe(
            "GET",
            GITHUB_USER_URL,
            {"Authorization": f"Bearer {key}", "Accept": "application/vnd.github+json"},
        )
    return _Probe("GET", HF_WHOAMI_URL, {"Authorization": f"Bearer {key}"})


def _run_probe(gateway: HttpGateway, provider: str, probe: _Probe) -> str:
    try:
        if probe.method == "POST":
            gateway.post(
                probe.url,
                source=provider,
                json_body=probe.body,
                headers=probe.headers,
                step="keys_test",
                timeout_s=TEST_TIMEOUT_S,
            )
        else:
            gateway.get(
                probe.url,
                source=provider,
                conditional=False,
                headers=probe.headers,
                step="keys_test",
                retry_on_429=False,
            )
    except HttpStatusError as exc:
        return (probe.classify or _generic_verdict)(exc)
    except RateLimitedError:
        return "rate limited, try later"
    except (NetworkError, HttpTimeoutError):
        return "no network"
    except HttpError:
        return "unexpected answer (HTTP 0)"
    return "ok"


def _test(provider: str, transport: Transport | None) -> int:
    key = keys.get_key(PROVIDERS[provider])
    if not key:
        print("missing")
        return EXIT_FAILED
    run_id = f"k_{compact(utcnow())}_{secrets.token_hex(2)}"
    trace = RunTrace.open(
        paths.traces_dir(), run_id=run_id, fallback_dir=paths.fallback_traces_dir()
    )
    started = time.monotonic()
    verdict = "unexpected answer (HTTP 0)"
    try:
        trace.emit("keys_test", "run_start", provider=provider)
        killswitch = KillSwitch()
        gateway = HttpGateway(
            killswitch=killswitch,
            trace=trace,
            timeout_s=TEST_TIMEOUT_S,
            retries=0,
            transport=transport,
        )
        try:
            verdict = _run_probe(gateway, provider, _probe(provider, key))
        except KillSwitchTriggered:
            verdict = "stopped by the kill switch (run `agentware resume`)"
        except ValueError:  # e.g. a key that cannot be sent in an HTTP header
            verdict = "unexpected answer (HTTP 0)"
        finally:
            gateway.close()
        trace.emit(
            "keys_test", "decision", decision="keys_test", provider=provider, verdict=verdict
        )
    finally:
        trace.emit(
            "keys_test",
            "run_end",
            status="ok" if verdict == "ok" else "failed",
            ms=int((time.monotonic() - started) * 1000),
        )
        trace.close()
    print(verdict)
    return 0 if verdict == "ok" else EXIT_FAILED
