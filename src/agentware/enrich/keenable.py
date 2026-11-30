"""Keenable fetch client (S04 T05): keyed ``/v1/fetch`` or keyless ``/v1/fetch/public``.

Contract (docs.keenable.ai, read 2026-11-30):
* request ``{"urls": [...], "content": {"max_chars": N}, "retrieval": {"max_age_hours": H}}``;
  up to 20 URLs keyed, 10 keyless; keyless needs the ``X-Keenable-Title`` header;
* response ``{"results": [...]}`` aligned with ``urls``; a page that failed is
  ``{"url": ..., "error": {"code": ..., "retryable": ...}}`` and does not fail the call;
* whole-call errors: 401 ``missing_api_key`` / ``invalid_api_key``, 402
  ``insufficient_credits``, 403 ``credentials_forbidden``, 400 ``missing_app_title``,
  429 with ``Retry-After``.

Spend guard: keyed calls stop at ``monthly_cap`` URLs per month (default 90,000, below the
free 100,000); after that, or when the key is rejected, the client switches to keyless.
Links shown to the user never come from here — Keenable's final URL is metadata only.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from agentware.store import repo
from agentware.tools.http import HttpError, HttpStatusError
from agentware.tools.llm import Poster
from agentware.trace.writer import TraceSink

KEYED_URL = "https://api.keenable.ai/v1/fetch"
PUBLIC_URL = "https://api.keenable.ai/v1/fetch/public"
APP_TITLE = "Agentware"
KEYED_BATCH = 20
PUBLIC_BATCH = 10
USAGE_PROVIDER = "keenable"
USAGE_MODEL = "keyed_fetch"
MAX_WAIT_S = 30.0


@dataclass(frozen=True)
class Page:
    url: str  # the URL we asked for
    text: str | None
    source: str  # keenable | keenable_public
    error: str | None = None  # per-URL error code, e.g. target_paywalled
    final_url: str | None = None


class KeenableClient:
    def __init__(
        self,
        http: Poster,
        conn: sqlite3.Connection,
        *,
        trace: TraceSink,
        now: datetime,
        api_key: str | None,
        monthly_cap: int = 90_000,
        max_chars: int = 4_000,
        sleep: Callable[[float], None],
    ) -> None:
        self._http = http
        self._conn = conn
        self._trace = trace
        self._now = now
        self._key = api_key
        self._monthly_cap = monthly_cap
        self._max_chars = max_chars
        self._sleep = sleep
        self.notes: list[str] = []
        self.disabled = False  # whole service unusable for this run (e.g. rate limited)

    @property
    def month(self) -> str:
        return self._now.strftime("%Y-%m")

    def keyed_used(self) -> int:
        return repo.get_usage(self._conn, USAGE_PROVIDER, USAGE_MODEL, self.month).requests

    def fetch(self, urls: list[str]) -> dict[str, Page]:
        pages: dict[str, Page] = {}
        pending = list(dict.fromkeys(urls))
        while pending and not self.disabled:
            keyed = self._can_use_key(min(len(pending), KEYED_BATCH))
            size = KEYED_BATCH if keyed else PUBLIC_BATCH
            batch, pending = pending[:size], pending[size:]
            result = self._call(batch, keyed=keyed)
            if result is None:  # the key just failed: retry this batch keyless
                if keyed:
                    pending = batch + pending
                    continue
                break
            pages.update(result)
        return pages

    # --- internals ------------------------------------------------------------------

    def _can_use_key(self, n: int) -> bool:
        if not self._key:
            return False
        if self.keyed_used() + n > self._monthly_cap:
            note = f"Keenable monthly cap ({self._monthly_cap}) reached; using keyless mode"
            if note not in self.notes:
                self.notes.append(note)
            return False
        return True

    def _call(
        self, urls: list[str], *, keyed: bool, retried: bool = False
    ) -> dict[str, Page] | None:
        headers = {"Content-Type": "application/json", "X-Keenable-Title": APP_TITLE}
        if keyed and self._key:
            headers["X-API-Key"] = self._key
        body = {
            "urls": urls,
            "content": {"max_chars": self._max_chars},
            "retrieval": {"max_age_hours": 24},
        }
        source = "keenable" if keyed else "keenable_public"
        try:
            response = self._http.post(
                KEYED_URL if keyed else PUBLIC_URL,
                source=source,
                json_body=body,
                headers=headers,
                step="enrich",
                timeout_s=60,
            )
        except HttpStatusError as exc:
            return self._handle_error(exc, urls, keyed=keyed, retried=retried)
        except HttpError as exc:  # network down, timeouts after retries
            self._note(f"Keenable unreachable ({exc}); using local extraction")
            self.disabled = True
            return {}
        try:
            results = response.json()["results"]
        except (ValueError, KeyError, TypeError):
            self._note("Keenable returned an unexpected answer; using local extraction")
            return {}
        pages: dict[str, Page] = {}
        ok = 0
        for asked, entry in zip(urls, results, strict=False):
            if not isinstance(entry, dict):
                continue
            error = entry.get("error")
            if isinstance(error, dict):
                pages[asked] = Page(asked, None, source, error=str(error.get("code") or "error"))
                continue
            text = entry.get("content")
            if isinstance(text, str) and text.strip():
                ok += 1
                pages[asked] = Page(asked, text, source, final_url=entry.get("url"))
            else:
                pages[asked] = Page(asked, None, source, error="empty_content")
        if keyed:
            # Billing is per page read; failed pages are not billed. Count successes.
            repo.add_usage(
                self._conn, USAGE_PROVIDER, USAGE_MODEL, self.month, requests=ok, tokens=0
            )
        return pages

    def _handle_error(
        self, exc: HttpStatusError, urls: list[str], *, keyed: bool, retried: bool
    ) -> dict[str, Page] | None:
        try:
            body = json.loads(exc.body)
        except ValueError:
            body = {}
        code = str(body.get("code") or "") if isinstance(body, dict) else ""
        if exc.status in (401, 403) and keyed and code != "private_url_not_allowed":
            self._note("Keenable key rejected; using keyless mode")
            self._key = None
            return None
        if exc.status == 402 and keyed:
            self._note("Keenable credits used up; using keyless mode")
            self._key = None
            return None
        if exc.status == 429:
            wait = _retry_after(exc, body)
            if not retried and wait is not None and wait <= MAX_WAIT_S:
                self._sleep(wait)
                return self._call(urls, keyed=keyed, retried=True)
            self._note("Keenable rate limit reached; using local extraction")
            self.disabled = True
            return {}
        if exc.status == 400 and code == "missing_app_title":
            self._note("Keenable rejected the request (missing app title) - this is a bug")
            self.disabled = True
            return {}
        # Any other whole-call error (bad URL in the batch...): fall back for these URLs.
        self._note(f"Keenable error {exc.status} {code}".strip())
        return {}

    def _note(self, message: str) -> None:
        if message not in self.notes:
            self.notes.append(message)
            self._trace.emit("enrich", "decision", decision="keenable", note=message)


def _retry_after(exc: HttpStatusError, body: object) -> float | None:
    raw = str(exc.headers.get("retry-after", "")).strip()
    if raw.replace(".", "", 1).isdigit():
        return float(raw)
    if isinstance(body, dict):
        value = body.get("retry_after_seconds") or body.get("retryAfter")
        if isinstance(value, int | float):
            return float(value)
    return None
