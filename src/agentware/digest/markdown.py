"""Render and write the Markdown digest.

Safety rules:
- Links come only from ``DigestStory.sources``. Any URL-like text inside titles or model
  text (schemes, ``www.``, emails, bare domains) is replaced with ``[link removed]``;
  web and model text are untrusted data.
- Text is NFKC-normalised and stripped of invisible characters (zero-width, bidi, control)
  before matching, so ``h<ZWSP>ttps://`` cannot slip through.
- Markdown special characters (including list and rule markers at line start) are
  backslash-escaped; source URLs are percent-encoded so ``)``, ``(``, ``<`` and spaces
  cannot break out of a link.
"""

from __future__ import annotations

import os
import re
import tempfile
import time
import unicodedata
from collections.abc import Iterable
from pathlib import Path

from agentware.agent.contracts import DigestInput, DigestSource, DigestStory, NewTerm
from agentware.models import Field, StoryLabel

LATEST_NAME = "latest.md"
LINK_REMOVED = "[link removed]"
OTHER_GROUP = "Other"
PAPERS_HEADING = "New arXiv papers"

_TLDS = (
    "com|net|org|io|ai|dev|app|co|info|biz|xyz|me|us|uk|de|fr|ru|cn|jp|in|edu|gov|to|ly|sh|tv"
    "|cc|ws|top|site|online|tech|cloud|pro|club|link|click|page|example|test|eu|ca|au|nl|ch|se"
)
# Alternatives in order: any scheme://, dangerous scheme:, www., email, bare domain. Bare
# domains use a TLD list so "Next.js", "Llama.cpp", "e.g." and "v1.2" are left alone.
_URL_RE = re.compile(
    r"(?:[a-z][a-z0-9+.\-]*://\S*"
    r"|(?:javascript|vbscript|data|file|mailto|tel|sms):\S*"
    r"|www\.\S*"
    r"|[\w.+-]+@[\w-]+(?:\.[\w-]+)+"
    rf"|\b[\w-]+(?:\.[\w-]+)*\.(?:{_TLDS})\b(?::\d+)?(?:/\S*)?)",
    re.IGNORECASE,
)
_SENTINEL = "\x00LR\x00"
_SPECIAL_RE = re.compile(r"([\\`*_{}\[\]()#+!|<>~])")
_LINE_START_RE = re.compile(r"^(?:([-=])|(\d+)(\.))")
_WS_RE = re.compile(r"\s+")
_URL_ESCAPES = {" ": "%20", "(": "%28", ")": "%29", "<": "%3C", ">": "%3E", "\\": "%5C"}
_STRIPPED_CATEGORIES = frozenset({"Cc", "Cf", "Co"})
_REPLACE_TRIES = 3
_REPLACE_DELAY_S = 0.05


def _strip_invisible(text: str) -> str:
    """Drop control, format (zero-width, bidi) and private-use characters."""
    return "".join(ch for ch in text if unicodedata.category(ch) not in _STRIPPED_CATEGORIES)


def _clean(text: str) -> str:
    """NFKC-normalise, collapse whitespace, drop invisible characters."""
    text = _WS_RE.sub(" ", unicodedata.normalize("NFKC", text))
    return _strip_invisible(text).strip()


def _line_start(match: re.Match[str]) -> str:
    if match.group(1):
        return "\\" + match.group(1)
    return f"{match.group(2)}\\{match.group(3)}"


def _safe_text(text: str) -> str:
    """Untrusted text -> one escaped line with URL-like fragments removed."""
    text = _URL_RE.sub(_SENTINEL, _clean(text))
    escaped = _SPECIAL_RE.sub(r"\\\1", text)
    escaped = _LINE_START_RE.sub(_line_start, escaped)
    return escaped.replace(_SENTINEL, LINK_REMOVED)


def _link(source: DigestSource) -> str:
    name = _safe_text(source.name)
    if not name or LINK_REMOVED in name:
        name = "source"
    url = _strip_invisible(source.url).strip()
    if not re.match(r"https?://", url, re.IGNORECASE):
        return name  # never emit javascript:, data: and similar schemes
    encoded = "".join(_URL_ESCAPES.get(ch, ch) for ch in url)
    return f"[{name}]({encoded})"


def _label_tag(label: str) -> str:
    """``HOT`` / ``NOTABLE`` for the matching StoryLabel; no tag for NONE or unknown values."""
    try:
        value = StoryLabel(label)
    except ValueError:
        return ""
    if value is StoryLabel.HOT:
        return "HOT"
    if value is StoryLabel.NOTABLE:
        return "NOTABLE"
    return ""


def _title_line(story: DigestStory) -> str:
    label = _label_tag(story.label)
    summarized = story.pending_reason is None and bool(story.title_en)
    title = story.title_en if summarized and story.title_en else story.title
    prefix = f"[{label}] " if label else ""
    return f"### {prefix}{_safe_text(title)}"


def _render_story(story: DigestStory) -> list[str]:
    lines = [_title_line(story), ""]
    has_summary = bool(story.intro or story.whats_new or story.what_for)
    if story.pending_reason is not None or not has_summary:
        reason = story.pending_reason or "no summary available"
        lines += [f"_Summary pending: {_safe_text(reason)}_", ""]
    if story.pending_reason is None:
        if story.intro:
            lines += [_safe_text(story.intro), ""]
        if story.whats_new:
            lines += [f"**What's new:** {_safe_text(story.whats_new)}", ""]
        if story.what_for:
            lines += [f"**What it's for:** {_safe_text(story.what_for)}", ""]
    if story.fields:
        lines += ["Fields: " + " · ".join(_safe_text(f.value) for f in story.fields), ""]
    if story.sources:
        lines += ["Seen in: " + " · ".join(_link(s) for s in story.sources), ""]
    return lines


def _group_name(story: DigestStory) -> str:
    return story.fields[0].value if story.fields else OTHER_GROUP


def _groups(stories: Iterable[DigestStory]) -> list[tuple[str, list[DigestStory]]]:
    buckets: dict[str, list[DigestStory]] = {}
    for story in stories:
        buckets.setdefault(_group_name(story), []).append(story)
    order = [f.value for f in Field] + [OTHER_GROUP]
    return [(name, buckets[name]) for name in order if name in buckets]


def _render_terms(terms: Iterable[NewTerm]) -> list[str]:
    lines = ["## New terms this run", ""]
    for t in terms:
        lines.append(
            f"- **{_safe_text(t.term)}**: {_safe_text(t.definition)}"
            f" (from: {_safe_text(t.story_title)})"
        )
    return [*lines, ""]


def render(inp: DigestInput) -> str:
    """Render the digest as Markdown text."""
    stamp = inp.generated_at.strftime("%Y-%m-%d %H:%M %Z").strip()
    lines = [f"# AI News Digest, {stamp}", ""]
    if not inp.stories and not inp.papers:
        lines += ["No new stories", ""]
    elif inp.group_by_field:
        for name, stories in _groups(inp.stories):
            lines += [f"## {_safe_text(name)}", ""]
            for story in stories:
                lines += _render_story(story)
    else:
        for story in inp.stories:
            lines += _render_story(story)
    if inp.papers:
        lines += [f"## {PAPERS_HEADING}", ""]
        for story in inp.papers:
            lines += _render_story(story)
    if inp.new_terms:
        lines += _render_terms(inp.new_terms)
    return "\n".join(lines).rstrip("\n") + "\n"


def _replace_with_retry(src: Path, dst: Path) -> None:
    """``os.replace`` retried on PermissionError: Windows viewers and AV briefly lock files."""
    for attempt in range(_REPLACE_TRIES):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if attempt == _REPLACE_TRIES - 1:
                raise
            time.sleep(_REPLACE_DELAY_S)


def _atomic_write(path: Path, text: str) -> None:
    fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        _replace_with_retry(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def _reserve_dated_path(out_dir: Path, inp: DigestInput) -> Path:
    """Create an empty dated file with O_EXCL (retrying -2, -3, ...) to claim its name."""
    base = f"digest-{inp.generated_at.strftime('%Y%m%d-%H%M')}"
    n = 1
    while True:
        path = out_dir / (f"{base}.md" if n == 1 else f"{base}-{n}.md")
        try:
            os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
        except FileExistsError:
            n += 1
            continue
        return path


def write(inp: DigestInput, out_dir: Path) -> Path:
    """Write the dated copy, then ``latest.md`` (last), atomically; return the dated path.

    Raises ``OSError`` when the directory cannot be created or written.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    text = render(inp)
    dated = _reserve_dated_path(out_dir, inp)
    try:
        _atomic_write(dated, text)
        _atomic_write(out_dir / LATEST_NAME, text)
    except BaseException:
        if dated.exists() and dated.stat().st_size == 0:
            dated.unlink(missing_ok=True)
        raise
    return dated
