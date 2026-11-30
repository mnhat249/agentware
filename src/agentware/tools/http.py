"""The only way Agentware reaches the network.

One shared ``httpx.Client`` per gateway: 20 s timeout, gzip, redirects followed, a project
User-Agent. Every call checks the kill switch first, retries transient failures with
jittered backoff (honouring ``Retry-After``), and writes one ``tool_call`` trace event.
No module outside ``agentware.tools`` imports httpx.
"""

from __future__ import annotations

import codecs
import ipaddress
import json
import random
import socket
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from typing import Any

import httpx

from agentware import __version__
from agentware.safety import egress
from agentware.safety.killswitch import KillSwitch, KillSwitchTriggered
from agentware.timeutil import utcnow
from agentware.tools.cache import HttpCache
from agentware.trace.writer import TraceSink

USER_AGENT = f"Agentware/{__version__} (+https://github.com/mnhat249/agentware)"
PERMANENT_REDIRECTS = frozenset({301, 308})
ERROR_BODY_SNIPPET = 500
ALLOWED_SCHEMES = frozenset({"http", "https"})
DEFAULT_MAX_RETRY_AFTER_S = 30.0
POST_ERROR_BODY = 16_384  # LLM error bodies carry quota details we need to classify
# Guardrail: the agent may only POST to these APIs (summaries and article text).
POST_ALLOWED_HOSTS = egress.POST_ALLOWED_HOSTS


# --- results and errors -------------------------------------------------------------


@dataclass(frozen=True)
class Redirect:
    from_url: str
    to_url: str
    status: int


@dataclass(frozen=True)
class HttpResponse:
    url: str
    final_url: str
    status: int
    headers: Mapping[str, str]
    content: bytes
    text: str
    encoding: str
    truncated: bool
    redirects: tuple[Redirect, ...]
    attempts: int
    elapsed_ms: int

    @property
    def moved_to(self) -> str | None:
        """Final URL when any hop was a permanent redirect (the feed has moved)."""
        if any(r.status in PERMANENT_REDIRECTS for r in self.redirects):
            return self.final_url
        return None

    def json(self) -> Any:
        return json.loads(self.text)


@dataclass(frozen=True)
class NotModified:
    url: str
    attempts: int
    elapsed_ms: int


class HttpError(Exception):
    def __init__(self, message: str, *, url: str) -> None:
        super().__init__(message)
        self.url = url


class HttpStatusError(HttpError):
    def __init__(
        self,
        status: int,
        *,
        url: str,
        body: str = "",
        headers: Mapping[str, str] | None = None,
    ) -> None:
        hint = " - feed moved?" if status in (404, 410) else ""
        super().__init__(f"HTTP {status}{hint}", url=url)
        self.status = status
        self.body = body
        # Lower-cased response headers, e.g. GitHub's x-ratelimit-remaining / -reset.
        self.headers: Mapping[str, str] = dict(headers or {})


class RateLimitedError(HttpError):
    def __init__(
        self,
        *,
        url: str,
        retry_at: datetime | None,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        when = f", retry at {retry_at.astimezone().strftime('%H:%M')}" if retry_at else ""
        super().__init__(f"Rate limited{when}", url=url)
        self.retry_at = retry_at
        # Lower-cased response headers (e.g. x-ratelimit-reset) so callers can defer.
        self.headers: Mapping[str, str] = dict(headers or {})


class InvalidUrlError(HttpError):
    pass


class BlockedUrlError(HttpError):
    """Scheme other than http(s), or a loopback / private / link-local destination."""


class HttpTimeoutError(HttpError):
    pass


class RedirectLoopError(HttpError):
    pass


class NetworkError(HttpError):
    pass


class GuardrailViolation(HttpError):
    """A request the agent is not allowed to make (e.g. POST to an unknown host)."""


@dataclass
class _Attempt:
    """Outcome of one try: a result, or an error plus whether to try again."""

    result: HttpResponse | NotModified | None = None
    error: HttpError | None = None
    retry: bool = False
    retry_after_s: float | None = None
    status: int | None = None
    redirects: list[Redirect] = field(default_factory=list)


# --- gateway ------------------------------------------------------------------------

# Hosts whose terms set a minimum time between requests (arXiv: one every 3 s).
MIN_RETRY_INTERVAL_S: Mapping[str, float] = {"export.arxiv.org": 3.0}


def _min_retry_interval(url: str) -> float:
    return MIN_RETRY_INTERVAL_S.get(httpx.URL(url).host, 0.0)


class HttpGateway:
    def __init__(
        self,
        *,
        killswitch: KillSwitch,
        trace: TraceSink | None = None,
        cache: HttpCache | None = None,
        timeout_s: float = 20.0,
        retries: int = 3,
        backoff_base_s: float = 1.0,
        max_retry_after_s: float = DEFAULT_MAX_RETRY_AFTER_S,
        max_body_bytes: int = 5 * 1024 * 1024,
        transport: httpx.BaseTransport | None = None,
        allow_private_hosts: bool = False,
        resolve_hosts: bool | None = None,
        sleep: Callable[[float], None] | None = None,
        rng: Callable[[], float] = random.random,
        clock: Callable[[], datetime] = utcnow,
    ) -> None:
        self._killswitch = killswitch
        self._trace = trace
        self._cache = cache
        self._timeout_s = timeout_s
        self._retries = max(0, retries)
        self._backoff_base_s = backoff_base_s
        self._max_retry_after_s = max_retry_after_s
        self._max_body_bytes = max_body_bytes
        self._sleep = sleep if sleep is not None else killswitch.sleep
        self._rng = rng
        self._clock = clock
        self._closed = False
        self._allow_private = allow_private_hosts
        # Hostnames are resolved to catch names pointing at private ranges. With an injected
        # (mock) transport there is no real network, so resolution is off unless asked for.
        self._resolve_hosts = (transport is None) if resolve_hosts is None else resolve_hosts
        self._pending: dict[str, list[tuple[str, HttpResponse]]] = {}
        self._dns_cache: dict[str, list[str]] = {}
        self._dns_timeout_s = timeout_s
        self._client = httpx.Client(
            timeout=httpx.Timeout(timeout_s),
            follow_redirects=True,
            max_redirects=10,
            headers={"User-Agent": USER_AGENT, "Accept-Encoding": "gzip, deflate"},
            transport=transport,
            event_hooks={"request": [self._check_request]},
        )
        # Tripping the kill switch closes the client, which cancels in-flight requests.
        killswitch.on_stop(self.close)

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            self._client.close()
        self._killswitch.remove_on_stop(self.close)

    def __enter__(self) -> HttpGateway:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def get(
        self,
        url: str,
        *,
        source: str,
        conditional: bool = True,
        params: Mapping[str, str | int] | None = None,
        headers: Mapping[str, str] | None = None,
        step: str = "collect",
        retry_on_429: bool = True,
        retry: bool = True,
        follow_redirects: bool = True,
    ) -> HttpResponse | NotModified:
        """GET ``url``. Returns the response, or :class:`NotModified` for a 304.

        ``retry_on_429=False`` raises :class:`RateLimitedError` at once, so a collector with
        its own rate-limit handling (GitHub search) is not delayed by the gateway.

        Raises :class:`KillSwitchTriggered` or a subclass of :class:`HttpError`.
        """
        started = time.monotonic()
        try:
            full_url = _build_url(url, params)
        except InvalidUrlError as exc:
            self._emit(source, step, url, conditional, 0, started, error=exc)
            raise
        return self._request(
            "GET",
            full_url,
            source=source,
            step=step,
            headers=headers,
            conditional=conditional,
            retry_on_429=retry_on_429,
            retry=retry,
            follow_redirects=follow_redirects,
            started=started,
        )

    def post(
        self,
        url: str,
        *,
        source: str,
        json_body: Any,
        headers: Mapping[str, str] | None = None,
        step: str = "summarize",
        timeout_s: float | None = None,
    ) -> HttpResponse:
        """POST JSON to an allowlisted API host (Gemini, Groq, Keenable only).

        Goes through the same request path as :meth:`get` (kill switch, private-host hook,
        tracing, error classification) but never follows redirects: a 3xx is an error.
        Retries 5xx/408/timeouts; a 429 or 4xx is raised at once as :class:`HttpStatusError`
        with the full error body, so the caller (LLM router, Keenable client) decides.
        Request bodies and headers are never written to the trace.
        """
        started = time.monotonic()
        try:
            full_url = _build_url(url, None)
        except InvalidUrlError as exc:
            self._emit(source, step, url, False, 0, started, error=exc, tool="http.post")
            raise
        result = self._request(
            "POST",
            full_url,
            source=source,
            step=step,
            headers=headers,
            conditional=False,
            json_body=json_body,
            raw_429=True,
            body_limit=POST_ERROR_BODY,
            timeout_s=timeout_s,
            follow_redirects=False,
            started=started,
        )
        if not isinstance(result, HttpResponse):  # a 304 is no answer to a POST
            raise HttpStatusError(304, url=full_url)
        return result

    def _request(
        self,
        method: str,
        full_url: str,
        *,
        source: str,
        step: str,
        headers: Mapping[str, str] | None,
        conditional: bool,
        json_body: Any = None,
        raw_429: bool = False,
        retry_on_429: bool = True,
        retry: bool = True,
        body_limit: int = ERROR_BODY_SNIPPET,
        timeout_s: float | None = None,
        follow_redirects: bool = True,
        started: float | None = None,
    ) -> HttpResponse | NotModified:
        """The single request path: kill switch, retries, validators, one trace event."""
        if started is None:
            started = time.monotonic()
        tool = f"http.{method.lower()}"
        self._guard(method, full_url, source=source, step=step)
        request_headers = dict(headers or {})
        if conditional and self._cache is not None:
            request_headers.update(self._cache.validators(full_url))

        attempts = 0
        outcome = _Attempt()
        retries = self._retries if retry else 0
        try:
            for attempt in range(retries + 1):
                self._killswitch.check()
                attempts = attempt + 1
                outcome = self._attempt(
                    full_url,
                    request_headers,
                    method=method,
                    json_body=json_body,
                    raw_429=raw_429,
                    retry_on_429=retry_on_429,
                    body_limit=body_limit,
                    timeout_s=timeout_s,
                    follow_redirects=follow_redirects,
                )
                if outcome.result is not None or not outcome.retry:
                    break
                if attempt == retries:
                    break
                delay = self._delay(attempt, outcome.retry_after_s)
                self._sleep(max(delay, _min_retry_interval(full_url)))
        except KillSwitchTriggered as exc:
            self._emit(source, step, full_url, conditional, attempts, started, error=exc, tool=tool)
            raise

        if outcome.result is not None:
            result = outcome.result
            ms = _ms_since(started)
            if isinstance(result, NotModified):
                result = NotModified(url=full_url, attempts=attempts, elapsed_ms=ms)
                if self._cache is not None:
                    self._cache.touch(full_url)
            else:
                result = HttpResponse(
                    url=full_url,
                    final_url=result.final_url,
                    status=result.status,
                    headers=result.headers,
                    content=result.content,
                    text=result.text,
                    encoding=result.encoding,
                    truncated=result.truncated,
                    redirects=result.redirects,
                    attempts=attempts,
                    elapsed_ms=ms,
                )
                if conditional and self._cache is not None:
                    # Validators are stored only when the caller commits (after ingest).
                    self._pending.setdefault(source, []).append((full_url, result))
            self._emit(
                source, step, full_url, conditional, attempts, started, result=result, tool=tool
            )
            return result

        failure = outcome.error or NetworkError("request failed", url=full_url)
        self._emit(
            source,
            step,
            full_url,
            conditional,
            attempts,
            started,
            error=failure,
            status=outcome.status,
            redirects=outcome.redirects,
            tool=tool,
        )
        raise failure

    def _guard(self, method: str, url: str, *, source: str, step: str) -> None:
        """Egress allowlist (``safety.egress``): refused requests are traced, never retried."""
        if method.upper() == "GET":
            return  # any host; the scheme is checked on every hop by _check_request
        reason = egress.denial_reason(method, url)
        if reason is None:
            return
        host = egress.host_of(url)
        violation = GuardrailViolation(
            f"{method.upper()} to {host or url} refused: {reason}", url=url
        )
        if self._trace is not None:
            self._trace.emit(
                step,
                "error",
                error="GuardrailViolation",
                decision="egress_blocked",
                method=method.upper(),
                host=host,
                source=source,
                message=str(violation),
            )
        raise violation

    def commit_validators(self, source: str) -> None:
        """Remember ETag / Last-Modified of this source's responses (call after ingest)."""
        pending = self._pending.pop(source, [])
        if self._cache is None:
            return
        for url, response in pending:
            self._cache.commit(url, response)

    def discard_validators(self, source: str) -> None:
        """Forget this source's pending validators (ingest failed)."""
        self._pending.pop(source, None)

    # --- internals ------------------------------------------------------------------

    def _attempt(
        self,
        url: str,
        headers: Mapping[str, str],
        *,
        method: str = "GET",
        json_body: Any = None,
        raw_429: bool = False,
        retry_on_429: bool = True,
        body_limit: int = ERROR_BODY_SNIPPET,
        timeout_s: float | None = None,
        follow_redirects: bool = True,
    ) -> _Attempt:
        if self._closed:
            self._killswitch.check()
            return _Attempt(error=NetworkError("HTTP client is closed", url=url))
        extra: dict[str, Any] = {}
        if json_body is not None:
            extra["json"] = json_body
        if timeout_s is not None:
            extra["timeout"] = httpx.Timeout(timeout_s)
        try:
            with self._client.stream(
                method, url, headers=headers, follow_redirects=follow_redirects, **extra
            ) as resp:
                redirects = _redirects(resp)
                status = resp.status_code
                if status == 304:
                    return _Attempt(result=NotModified(url=url, attempts=0, elapsed_ms=0))
                if 200 <= status < 300:
                    return _Attempt(result=self._read(url, resp, redirects), status=status)
                body = _read_limited(resp, body_limit)
                return self._classify_status(
                    url,
                    status,
                    resp.headers,
                    body,
                    redirects,
                    raw_429=raw_429,
                    retry_on_429=retry_on_429,
                )
        except KillSwitchTriggered:
            raise
        except HttpError as exc:  # raised by the request hook (blocked scheme / host / DNS)
            return _Attempt(error=exc, retry=isinstance(exc, NetworkError))
        except httpx.InvalidURL as exc:
            return _Attempt(error=InvalidUrlError(f"Invalid URL: {exc}", url=url))
        except httpx.TooManyRedirects:
            return _Attempt(error=RedirectLoopError("Redirect loop (more than 10 hops)", url=url))
        except httpx.TimeoutException:
            self._raise_if_killed()
            return _Attempt(
                error=HttpTimeoutError(
                    f"Timed out after {timeout_s or self._timeout_s:g} s", url=url
                ),
                retry=True,
            )
        except (httpx.HTTPError, RuntimeError, OSError) as exc:
            self._raise_if_killed()
            return _Attempt(
                error=NetworkError(f"Network error: {type(exc).__name__}: {exc}", url=url),
                retry=True,
            )

    def _check_request(self, request: httpx.Request) -> None:
        """Runs for the first request and for every redirect hop."""
        url = request.url
        if url.scheme not in ALLOWED_SCHEMES:
            raise BlockedUrlError(f"Blocked scheme: {url.scheme or '(none)'}", url=str(url))
        if self._allow_private:
            return
        host = url.host
        if not host:
            raise BlockedUrlError("Blocked URL without host", url=str(url))
        for address in self._addresses(host):
            if _is_private(address):
                raise BlockedUrlError(
                    f"Blocked private or local address: {host} "
                    "(set http.allow_private_hosts = true in settings.toml to allow, "
                    "e.g. VPNs with fake-IP 198.18.0.0/15)",
                    url=str(url),
                )

    def _addresses(self, host: str) -> list[str]:
        name = host.lower().rstrip(".")
        if name == "localhost" or name.endswith(".localhost"):
            return ["127.0.0.1"]
        try:
            ipaddress.ip_address(host.strip("[]"))
            return [host.strip("[]")]
        except ValueError:
            pass
        if not self._resolve_hosts:
            return []
        cached = self._dns_cache.get(host)
        if cached is not None:
            return cached
        addresses = self._resolve(host)
        self._dns_cache[host] = addresses
        return addresses

    def _resolve(self, host: str) -> list[str]:
        """``getaddrinfo`` bounded by ``timeout_s``: a stuck resolver never hangs a run."""
        result: list[list[str]] = []

        def lookup() -> None:
            try:
                result.append([str(i[4][0]) for i in socket.getaddrinfo(host, None)])
            except Exception:
                result.append([])  # unresolvable: the request itself fails with a network error

        worker = threading.Thread(target=lookup, name="agentware-dns", daemon=True)
        worker.start()
        worker.join(self._dns_timeout_s)
        if not result:
            raise NetworkError(
                f"DNS lookup for {host} timed out after {self._dns_timeout_s:g} s",
                url=host,
            )
        return result[0]

    def _raise_if_killed(self) -> None:
        if self._killswitch.is_stopped():
            raise KillSwitchTriggered("stopped by kill switch (request cancelled)")

    def _classify_status(
        self,
        url: str,
        status: int,
        headers: httpx.Headers,
        body: str,
        redirects: list[Redirect],
        *,
        raw_429: bool = False,
        retry_on_429: bool = True,
    ) -> _Attempt:
        lowered_headers = {k.lower(): v for k, v in headers.items()}
        if status == 429 and raw_429:
            return _Attempt(
                error=HttpStatusError(status, url=url, body=body, headers=lowered_headers),
                status=status,
                redirects=redirects,
            )
        if status == 429:
            retry_after = _parse_retry_after(headers.get("retry-after"), self._clock())
            if retry_after is not None and retry_after > self._max_retry_after_s:
                return _Attempt(
                    error=RateLimitedError(
                        url=url,
                        retry_at=self._clock() + timedelta(seconds=retry_after),
                        headers=lowered_headers,
                    ),
                    status=status,
                    redirects=redirects,
                )
            retry_at = (
                self._clock() + timedelta(seconds=retry_after) if retry_after is not None else None
            )
            return _Attempt(
                error=RateLimitedError(url=url, retry_at=retry_at, headers=lowered_headers),
                retry=retry_on_429,
                retry_after_s=retry_after,
                status=status,
                redirects=redirects,
            )
        if status == 408 or 500 <= status < 600:
            retry_after = _parse_retry_after(headers.get("retry-after"), self._clock())
            if retry_after is not None:
                retry_after = min(retry_after, self._max_retry_after_s)
            return _Attempt(
                error=HttpStatusError(
                    status, url=url, body=body, headers={k.lower(): v for k, v in headers.items()}
                ),
                retry=True,
                retry_after_s=retry_after,
                status=status,
                redirects=redirects,
            )
        lowered = {k.lower(): v for k, v in headers.items()}
        return _Attempt(
            error=HttpStatusError(status, url=url, body=body, headers=lowered),
            status=status,
            redirects=redirects,
        )

    def _read(self, url: str, resp: httpx.Response, redirects: list[Redirect]) -> HttpResponse:
        chunks: list[bytes] = []
        size = 0
        truncated = False
        for chunk in resp.iter_bytes():
            remaining = self._max_body_bytes - size
            if len(chunk) > remaining:
                chunks.append(chunk[:remaining])
                truncated = True
                break
            chunks.append(chunk)
            size += len(chunk)
        content = b"".join(chunks)
        encoding = _encoding(resp.charset_encoding)
        return HttpResponse(
            url=url,
            final_url=str(resp.url),
            status=resp.status_code,
            headers={k.lower(): v for k, v in resp.headers.items()},
            content=content,
            text=content.decode(encoding, errors="replace"),
            encoding=encoding,
            truncated=truncated,
            redirects=tuple(redirects),
            attempts=0,
            elapsed_ms=0,
        )

    def _delay(self, attempt: int, retry_after_s: float | None) -> float:
        if retry_after_s is not None:
            return max(0.0, retry_after_s)
        backoff: float = self._backoff_base_s * (2.0**attempt) * (0.5 + self._rng())
        return min(30.0, backoff)

    def _emit(
        self,
        source: str,
        step: str,
        url: str,
        conditional: bool,
        attempts: int,
        started: float,
        *,
        result: HttpResponse | NotModified | None = None,
        error: BaseException | None = None,
        status: int | None = None,
        redirects: list[Redirect] | None = None,
        tool: str = "http.get",
    ) -> None:
        if self._trace is None:
            return
        output: dict[str, Any]
        if isinstance(result, NotModified):
            output = {"status": 304, "not_modified": True}
        elif isinstance(result, HttpResponse):
            output = {
                "status": result.status,
                "bytes": len(result.content),
                "truncated": result.truncated,
                "final_url": result.final_url,
                "redirects": [_redirect_dict(r) for r in result.redirects],
                "moved_to": result.moved_to,
            }
        else:
            output = {
                "status": status,
                "error": type(error).__name__ if error else "unknown",
                "message": str(error) if error else "",
                "redirects": [_redirect_dict(r) for r in redirects or []],
            }
        self._trace.emit(
            step,
            "tool_call",
            tool=tool,
            source=source,
            input={"url": url, "conditional": conditional},
            output=output,
            attempts=attempts,
            ms=_ms_since(started),
        )


# --- helpers ------------------------------------------------------------------------


def _build_url(url: str, params: Mapping[str, str | int] | None) -> str:
    """Parse ``url`` and merge ``params`` into any query it already has."""
    try:
        parsed = httpx.URL(url)
        if params:
            parsed = parsed.copy_merge_params(dict(params))
        return str(parsed)
    except (httpx.InvalidURL, ValueError, TypeError) as exc:
        raise InvalidUrlError(f"Invalid URL: {exc}", url=url) from exc


def _is_private(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address.split("%", 1)[0])
    except ValueError:
        return True
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


def _ms_since(started: float) -> int:
    return int((time.monotonic() - started) * 1000)


def _redirects(resp: httpx.Response) -> list[Redirect]:
    urls = [str(h.url) for h in resp.history] + [str(resp.url)]
    return [
        Redirect(from_url=urls[i], to_url=urls[i + 1], status=hop.status_code)
        for i, hop in enumerate(resp.history)
    ]


def _redirect_dict(redirect: Redirect) -> dict[str, Any]:
    return {"from": redirect.from_url, "to": redirect.to_url, "status": redirect.status}


def _read_limited(resp: httpx.Response, limit: int) -> str:
    data = b""
    try:
        for chunk in resp.iter_bytes():
            data += chunk
            if len(data) >= limit:
                break
    except httpx.HTTPError:
        pass
    return data[:limit].decode(_encoding(resp.charset_encoding), errors="replace")


def _encoding(declared: str | None) -> str:
    if declared:
        try:
            return str(codecs.lookup(declared).name)
        except LookupError:
            pass
    return "utf-8"


def _parse_retry_after(value: str | None, now: datetime) -> float | None:
    """Seconds to wait from a Retry-After header (delta-seconds or HTTP date)."""
    if not value:
        return None
    value = value.strip()
    try:
        return max(0.0, float(value))
    except ValueError:
        pass
    try:
        when = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    return max(0.0, (when - now).total_seconds())
