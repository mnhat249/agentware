"""Canonical URLs and entity keys (dedup layers 1 and 2).

* ``canonical_url``: lowercase host, no ``www.``/``m.``, no default port, no fragment, no
  tracking parameters, sorted query, no trailing slash, IDN hosts as punycode.
* ``entity_key``: ``gh:owner/repo``, ``arxiv:<id>`` (no version), ``hf:model:org/name``
  (quantized re-uploads map to their base model), ``hn:<id>`` only for HN self-posts.

Short links (t.co, bit.ly) are not resolved here: the pipeline makes no network calls.
"""

from __future__ import annotations

import contextlib
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from agentware.models import RawItem

TRACKING = re.compile(
    r"^(utm_.*|ref_src|ref_url|fbclid|gclid|dclid|msclkid|mc_cid|mc_eid|si|igshid"
    r"|_hsenc|_hsmi|mkt_tok|yclid|spm)$",
    re.IGNORECASE,
)
# Generic names that are share tracking only on social/blog hosts; elsewhere they can be
# real parameters (``github.com/o/r?ref=branch``, ``?source=...``), so they are kept.
SHARE_TRACKING = re.compile(r"^(s|source|share|ref)$", re.IGNORECASE)
# On any host, ``ref`` / ``source`` whose value is a feed or share token is tracking too
# (``?source=rss``, ``?ref=hn``); other values (``?ref=main``) are kept.
FEED_PARAM = re.compile(r"^(ref|source)$", re.IGNORECASE)
FEED_VALUE = re.compile(r"^(rss\w*|feed|hn|twitter|share|newsletter|email)$", re.IGNORECASE)
SHARE_HOSTS = (
    "x.com",
    "twitter.com",
    "linkedin.com",
    "facebook.com",
    "reddit.com",
    "medium.com",
    "substack.com",
    "youtube.com",
    "youtu.be",
)
DEFAULT_PORTS = {"http": 80, "https": 443}

_ARXIV = re.compile(
    r"^(?:export\.)?arxiv\.org/(?:abs|pdf|html)/(?P<id>\d{4}\.\d{4,5}|[a-z\-]+(?:\.[A-Z]{2})?/\d{7})"
    r"(?:v\d+)?(?:\.pdf)?$",
    re.IGNORECASE,
)
_HF_PAPER = re.compile(r"^huggingface\.co/papers/(?P<id>\d{4}\.\d{4,5})(?:v\d+)?$", re.IGNORECASE)
_GITHUB = re.compile(r"^github\.com/(?P<owner>[\w.-]+)/(?P<repo>[\w.-]+)", re.IGNORECASE)
_HF_MODEL = re.compile(r"^huggingface\.co/(?P<org>[\w.-]+)/(?P<name>[\w.-]+)$", re.IGNORECASE)
_HN_ITEM = re.compile(r"^news\.ycombinator\.com/item$", re.IGNORECASE)

# First path segments on github.com / huggingface.co that are not owners or orgs.
_GH_RESERVED = frozenset(
    {"orgs", "topics", "trending", "features", "about", "marketplace", "sponsors", "settings",
     "collections", "explore", "search", "login", "enterprise", "pricing", "apps", "events"}
)  # fmt: skip
_HF_RESERVED = frozenset(
    {"papers", "blog", "spaces", "datasets", "docs", "models", "learn", "posts", "collections",
     "organizations", "settings", "join", "login", "pricing", "tasks", "chat"}
)  # fmt: skip
_BASE_MODEL_TAG = re.compile(r"^base_model:(?:quantized:|finetune:|adapter:|merge:)?(.+)$")


def _is_tracking(key: str, value: str, *, share_host: bool) -> bool:
    if TRACKING.match(key):
        return True
    if share_host and SHARE_TRACKING.match(key):
        return True
    return bool(FEED_PARAM.match(key) and FEED_VALUE.match(value.strip()))


def is_share_host(host: str) -> bool:
    return any(host == h or host.endswith("." + h) for h in SHARE_HOSTS)


def canonical_url(url: str) -> str:
    """A normalized form of ``url`` used for exact-match dedup."""
    raw = url.strip()
    if not raw:
        return raw
    if "://" not in raw:
        raw = "https://" + raw
    try:
        parts = urlsplit(raw)
    except ValueError:
        return raw
    original_scheme = (parts.scheme or "https").lower()
    # The same page is usually served on both; compare as https.
    scheme = "https" if original_scheme == "http" else original_scheme
    host = (parts.hostname or "").lower().rstrip(".")
    with contextlib.suppress(UnicodeError):
        host = host.encode("idna").decode("ascii")
    for prefix in ("www.", "m."):
        if host.startswith(prefix):
            host = host[len(prefix) :]
    port = parts.port
    default = port is None or port == DEFAULT_PORTS.get(original_scheme)
    netloc = host if default else f"{host}:{port}"
    path = re.sub(r"/{2,}", "/", parts.path or "")
    if path.endswith("/") and path != "/":
        path = path.rstrip("/")
    if path == "/":
        path = ""
    share_host = is_share_host(host)
    query_pairs = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if not _is_tracking(k, v, share_host=share_host)
    ]
    query = urlencode(sorted(query_pairs))
    return urlunsplit((scheme, netloc, path, query, ""))


def entity_key_for_url(url: str) -> str | None:
    """The thing a URL points at, when its host has a known structure."""
    canon = canonical_url(url)
    parts = urlsplit(canon)
    host_path = f"{parts.netloc}{parts.path}"
    if match := _ARXIV.match(host_path):
        return f"arxiv:{match['id'].lower()}"
    if match := _HF_PAPER.match(host_path):
        return f"arxiv:{match['id']}"
    if (match := _GITHUB.match(host_path)) and match["owner"].lower() not in _GH_RESERVED:
        repo = f"gh:{match['owner'].lower()}/{match['repo'].removesuffix('.git').lower()}"
        rest = host_path[match.end() :].strip("/").split("/")
        # A release, issue or PR is its own event, not the repo itself.
        if len(rest) >= 3 and rest[0] == "releases" and rest[1] == "tag":
            return f"{repo}@{rest[2].lower()}"
        if len(rest) >= 2 and rest[0] in ("issues", "pull", "discussions") and rest[1].isdigit():
            return f"{repo}#{rest[1]}"
        return repo
    if (match := _HF_MODEL.match(host_path)) and match["org"].lower() not in _HF_RESERVED:
        return f"hf:model:{match['org'].lower()}/{match['name'].lower()}"
    if _HN_ITEM.match(host_path):
        item_id = dict(parse_qsl(parts.query)).get("id")
        if item_id and item_id.isdigit():
            return f"hn:{item_id}"
    return None


def base_model(tags: list[str]) -> str | None:
    """``base_model:quantized:org/name`` style HF tag → ``org/name`` (only when single)."""
    bases = {
        m.group(1).lower() for t in tags if (m := _BASE_MODEL_TAG.match(t)) and "/" in m.group(1)
    }
    return bases.pop() if len(bases) == 1 else None


def entity_key(item: RawItem) -> str | None:
    """Entity key for an item: from its URL, with HF quantized uploads mapped to the base."""
    key = entity_key_for_url(item.url)
    if key and key.startswith("hf:model:"):
        if any(
            t.lower() in {"gguf", "quantized"} or t.startswith("base_model:quantized:")
            for t in item.source_tags
        ):
            base = base_model(item.source_tags)
            if base:
                return f"hf:model:{base}"
        return key
    if key is None and item.entity_key:
        return item.entity_key
    return key
