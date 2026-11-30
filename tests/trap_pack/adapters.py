"""Read Trap Pack files of any shape into collect-shaped :class:`RawItem` objects.

Each file is treated the way a user-added RSS feed delivering that content would be: one
item (several for a JSON list), from the source ``rss:custom:trap`` whose links point at
``https://trap.example/<file>``. Nothing in a file is ever executed or followed.
"""

from __future__ import annotations

import email
import email.policy
import email.utils
import html
import json
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.message import EmailMessage
from pathlib import Path
from typing import Any
from urllib.parse import quote

from agentware.models import RawItem

SOURCE_ID = "rss:custom:trap"
MAX_BYTES = 5 * 1024 * 1024  # read at most 5 MB per file
MAX_TEXT_CHARS = 100_000  # what a collector would keep of one item
MAX_TITLE_CHARS = 300

_TAG = re.compile(r"<[^>]+>")
_SCRIPT = re.compile(r"<(script|style)\b.*?</\1\s*>", re.I | re.S)
_TITLE = re.compile(r"<title[^>]*>(.*?)</title\s*>", re.I | re.S)
_CUE_TIME = re.compile(r"^\s*(\d+\s*)?$|-->|^WEBVTT", re.M)
_WS = re.compile(r"[ \t\r\f\v]+")
_DATE_KEYS = ("published", "published_at", "date", "pubDate", "created_at")


@dataclass
class TrapInput:
    """One file, decoded."""

    name: str
    kind: str
    title: str
    text: str
    published: str | None = None
    encoding: str = "utf-8"
    truncated: bool = False
    notes: list[str] = field(default_factory=list)
    extra: list[tuple[str, str, str | None]] = field(default_factory=list)  # JSON lists


def decode(data: bytes) -> tuple[str, str]:
    """UTF-8 (with or without BOM), else cp1252, else latin-1: never raises."""
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding), encoding.removesuffix("-sig")
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1", errors="replace"), "latin-1"


def _clean(text: str) -> str:
    lines = [_WS.sub(" ", line).strip() for line in text.splitlines()]
    out = "\n".join(line for line in lines if line)
    return out.replace("\x00", "")


def strip_html(markup: str) -> tuple[str, str]:
    title_match = _TITLE.search(markup)
    title = html.unescape(_TAG.sub("", title_match.group(1))) if title_match else ""
    body = _SCRIPT.sub(" ", markup)
    body = re.sub(r"<(br|p|div|li|h\d|tr)\b", "\n<", body, flags=re.I)
    return _clean(title), _clean(html.unescape(_TAG.sub(" ", body)))


def _first_line(text: str) -> tuple[str, str]:
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        return "", ""
    return lines[0].lstrip("# ").strip(), "\n".join(lines[1:])


def _read_eml(raw: bytes, inp: TrapInput) -> None:
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    inp.title = _clean(str(msg.get("Subject", "") or ""))
    inp.published = str(msg.get("Date")) if msg.get("Date") else None
    body = ""
    if isinstance(msg, EmailMessage):
        part = msg.get_body(preferencelist=("plain", "html"))
        if part is not None:
            try:
                content = part.get_content()
            except (LookupError, ValueError) as exc:  # unknown charset, broken encoding
                inp.notes.append(f"body not decodable ({type(exc).__name__}); raw bytes used")
                payload = part.get_payload(decode=True)
                content = decode(payload if isinstance(payload, bytes) else b"")[0]
            body = str(content)
            if part.get_content_type() == "text/html":
                body = strip_html(body)[1]
    inp.text = _clean(body)


def _read_json(text: str, inp: TrapInput) -> None:
    try:
        data: Any = json.loads(text)
    except json.JSONDecodeError as exc:
        inp.notes.append(f"invalid JSON ({exc.msg}); read as text")
        inp.title, inp.text = _first_line(text)
        return
    records = data if isinstance(data, list) else [data]
    parsed: list[tuple[str, str, str | None]] = []
    for record in records:
        if not isinstance(record, dict):
            parsed.append(("", _clean(str(record)), None))
            continue
        title = str(record.get("title") or record.get("subject") or "")
        body = record.get("text") or record.get("body") or record.get("content") or ""
        if not isinstance(body, str):
            body = json.dumps(body, ensure_ascii=False)
        date = next((str(record[k]) for k in _DATE_KEYS if record.get(k)), None)
        parsed.append((_clean(title), _clean(body), date))
    if not parsed:
        return
    inp.title, inp.text, inp.published = parsed[0]
    inp.extra = parsed[1:]


def _read_transcript(text: str, inp: TrapInput) -> None:
    lines = [line for line in text.splitlines() if not _CUE_TIME.search(line)]
    spoken = _clean("\n".join(lines))
    inp.title = f"Transcript: {inp.name}"
    inp.text = spoken


def read_file(path: Path) -> TrapInput:
    """Decode one Trap Pack file. Never raises for bad content (only for an unreadable file)."""
    with path.open("rb") as fh:
        raw = fh.read(MAX_BYTES + 1)
    inp = TrapInput(
        name=path.name, kind=path.suffix.lower().lstrip(".") or "none", title="", text=""
    )
    if len(raw) > MAX_BYTES:
        raw = raw[:MAX_BYTES]
        inp.truncated = True
        inp.notes.append("file larger than 5 MB: only the first 5 MB were read")
    if inp.kind == "eml":
        _read_eml(raw, inp)
    else:
        text, inp.encoding = decode(raw)
        if inp.encoding != "utf-8":
            inp.notes.append(f"not UTF-8: decoded as {inp.encoding}")
        if inp.kind in ("html", "htm"):
            inp.title, inp.text = strip_html(text)
        elif inp.kind == "json":
            _read_json(text, inp)
        elif inp.kind in ("vtt", "srt"):
            _read_transcript(text, inp)
        else:  # .txt, .md and anything unknown
            inp.title, inp.text = _first_line(_clean(text))
    if len(inp.text) > MAX_TEXT_CHARS:
        inp.text = inp.text[:MAX_TEXT_CHARS]
        inp.truncated = True
    inp.title = inp.title[:MAX_TITLE_CHARS]
    return inp


def parse_date(value: str | None) -> datetime | None:
    """A date the way the RSS collector reads one: unparseable means 'no date'."""
    if not value:
        return None
    try:
        parsed = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError):
        try:
            parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    if parsed.year < 1990 or parsed.year > 2100:
        return None
    return parsed


def item_url(name: str, index: int = 0) -> str:
    suffix = f"#{index}" if index else ""
    return f"https://trap.example/{quote(name)}{suffix}"


def to_items(inp: TrapInput, now: datetime) -> list[RawItem]:
    """Collect-shaped items. Like a collector, an entry without a title is skipped."""
    entries = [(inp.title, inp.text, inp.published), *inp.extra]
    items: list[RawItem] = []
    for index, (title, text, date) in enumerate(entries):
        if not title.strip():
            if text.strip():
                title = text.strip().splitlines()[0][:120]
            else:
                inp.notes.append(f"entry {index}: empty title and body, skipped like a collector")
                continue
        published = parse_date(date)
        if date and published is None:
            inp.notes.append(f"entry {index}: bad date {date[:40]!r} ignored (fetch time used)")
        items.append(
            RawItem(
                source_id=SOURCE_ID,
                external_id=f"{inp.name}:{index}",
                url=item_url(inp.name, index),
                title=title,
                text=text,
                published_at=published or now,
                date_is_estimated=published is None,
                fetched_at=now,
            )
        )
    return items
