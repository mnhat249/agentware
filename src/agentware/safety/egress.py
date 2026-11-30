"""Egress guardrail: which HTTP requests the agent may make at all.

- GET to any ``http``/``https`` URL (sources are public feeds and pages).
- POST only over ``https``, on the default port, without user info in the URL, and only to
  hosts that exactly equal one of :data:`POST_ALLOWED_HOSTS` (the two LLM APIs and
  Keenable and Semantic Scholar's POST endpoints). Hosts are compared case-insensitively.
- Every other method is refused everywhere.

The allowlist is a frozen constant in code, not a setting: a prompt injection or a bad
config file cannot widen it. ``tools/http.py`` calls :func:`denial_reason` on its single
request path before the kill switch and the network.
"""

from __future__ import annotations

from urllib.parse import urlsplit

POST_ALLOWED_HOSTS: frozenset[str] = frozenset(
    {
        "generativelanguage.googleapis.com",
        "api.groq.com",
        "api.keenable.ai",
        "api.semanticscholar.org",  # batch + recommendations endpoints are POST
    }
)
GET_SCHEMES: frozenset[str] = frozenset({"http", "https"})


def denial_reason(method: str, url: str) -> str | None:
    """None when ``method url`` is allowed, else a short reason (for the trace)."""
    verb = method.upper()
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
        port = parts.port
    except ValueError:
        return "malformed URL"
    scheme = parts.scheme.lower()
    if verb == "GET":
        if scheme not in GET_SCHEMES:
            return f"scheme {scheme or '(none)'} is not allowed"
        return None
    if verb != "POST":
        return f"method {verb} is never allowed"
    if scheme != "https":
        return "POST must use https"
    if parts.username is not None or parts.password is not None:
        return "POST URL must not carry user info"
    if host not in POST_ALLOWED_HOSTS:
        return f"POST to {host or '(no host)'} is not on the allowlist"
    if port not in (None, 443):
        return f"POST to port {port} is not allowed"
    return None


def host_of(url: str) -> str:
    """The lower-cased host of ``url`` ('' when it has none or is malformed)."""
    try:
        return (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""
