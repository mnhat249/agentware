"""Write managed Markdown blocks while preserving the reader's own note text."""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from agentware.export.files import atomic_write
from agentware.learn.ideas import get
from agentware.learn.state import ReaderError
from agentware.store.db import transaction


def _path(vault: Path, name: str) -> Path:
    if Path(name).name != name or not name.endswith(".md"):
        raise ReaderError("The export file name is invalid.")
    path = vault / name
    if path.resolve() != path:
        raise ReaderError("The export path points outside the selected vault or through a link.")
    return path


def _markers(identity: str) -> tuple[bytes, bytes]:
    start = f"<!-- agentware:{identity}:start -->".encode()
    end = f"<!-- agentware:{identity}:end -->".encode()
    return start, end


def _bounds(path: Path, old: bytes, start: bytes, end: bytes) -> tuple[int, int]:
    if old.count(start) != 1 or old.count(end) != 1:
        raise ReaderError(f"{path.name} has missing or repeated Agentware block markers.")
    left = old.index(start) + len(start)
    right = old.index(end)
    if (
        right <= left
        or old[left : left + 1] not in {b"\n", b"\r"}
        or old[right - 1 : right] != b"\n"
    ):
        raise ReaderError(f"{path.name} has an invalid Agentware block.")
    return left, right


def _write_block(path: Path, identity: str, body: str, old: bytes | None = None) -> None:
    start, end = _markers(identity)
    if old is None and not path.exists():
        atomic_write(path, start + b"\n" + body.encode() + b"\n" + end + b"\n", exclusive=True)
        return
    old = path.read_bytes() if old is None else old
    left, right = _bounds(path, old, start, end)
    sep = b"\r\n" if old[left : left + 2] == b"\r\n" else b"\n"
    block = sep + body.encode().replace(b"\n", sep) + sep
    new = old[:left] + block + old[right:]
    if old != new:
        if path.read_bytes() != old:
            raise ReaderError(f"{path.name} changed during export. Try again.")
        atomic_write(path, new)


def _text(s: str) -> str:
    return s.replace("<!-- agentware:", "&lt;!-- agentware:").replace("\r\n", "\n")


def _title(s: str) -> str:
    return " ".join(_text(s).split())


def _wiki(name: str, label: str) -> str:
    return "[[" + name.removesuffix(".md") + "|" + re.sub(r"[\[\]|]", "", _title(label)) + "]]"


def _source(url: str | None) -> str:
    if url and not any(c.isspace() for c in url) and "<" not in url and ">" not in url:
        parts = urlsplit(url)
        if parts.scheme in {"http", "https"} and parts.hostname and not parts.username:
            return f"\n\n[Original source](<{url}>)"
    return ""


def _filename(conn: sqlite3.Connection, vault: Path, idea: dict[str, Any]) -> str:
    row = conn.execute(
        "SELECT filename FROM idea_exports WHERE vault=? AND idea_id=?",
        (str(vault), idea["id"]),
    ).fetchone()
    if row:
        return str(row[0])
    slug = re.sub(r"[^a-z0-9]+", "-", idea["title"].casefold()).strip("-")[:42]
    return f"agentware-idea-{idea['id']}{'-' + slug if slug else ''}.md"


def _backlinks(conn: sqlite3.Connection, vault: Path, sid: int, current: int) -> str:
    links = []
    for row in conn.execute(
        "SELECT i.* FROM ideas i JOIN idea_links l ON l.idea_id=i.id "
        "WHERE l.story_key=? ORDER BY i.id",
        (sid,),
    ):
        idea = dict(row)
        name = _filename(conn, vault, idea)
        if idea["id"] == current or _path(vault, name).is_file():
            links.append(f"- {_wiki(name, str(idea['title']))}")
    return "\n".join(links)


def _update_removed_backlinks(
    conn: sqlite3.Connection,
    vault: Path,
    idea_id: int,
    linked: set[int],
) -> None:
    row = conn.execute(
        "SELECT story_keys FROM idea_exports WHERE vault=? AND idea_id=?",
        (str(vault), idea_id),
    ).fetchone()
    previous = set(json.loads(row[0])) if row else set()
    for sid in sorted(previous - linked):
        path = _path(vault, f"agentware-story-{sid}.md")
        if not path.is_file():
            continue
        old = path.read_bytes()
        identity = f"story-{sid}"
        left, right = _bounds(path, old, *_markers(identity))
        body = old[left:right].decode().replace("\r\n", "\n").strip("\n")
        header, separator, _ = body.partition("\n\n## Ideas")
        if not separator:
            raise ReaderError(f"{path.name} has an invalid Agentware story block.")
        updated = header + separator + "\n\n" + _backlinks(conn, vault, sid, idea_id)
        _write_block(path, identity, updated, old)


def export(conn: sqlite3.Connection, ids: list[int], folder: Path) -> dict[str, Any]:
    vault = folder.resolve(strict=True)
    if not vault.is_dir():
        raise ReaderError("Choose an Obsidian vault folder.")
    if not ids or len(ids) > 50:
        raise ReaderError("Choose up to 50 ideas to export.")
    exported, failures = [], []
    for iid in dict.fromkeys(ids):
        try:
            idea = get(conn, iid)
            name = _filename(conn, vault, idea)
            path = _path(vault, name)
            if path.exists():
                _bounds(path, path.read_bytes(), *_markers(f"idea-{iid}"))
            links = []
            linked: set[int] = set()
            for link in idea["links"]:
                sid = link["story_key"]
                linked.add(sid)
                sn = f"agentware-story-{sid}.md"
                detail = f"# {_title(link['title'])}{_source(link['url'])}\n\n## Ideas"
                backlinks = _backlinks(conn, vault, sid, iid)
                _write_block(_path(vault, sn), f"story-{sid}", detail + "\n\n" + backlinks)
                links.append(f"- {_wiki(sn, link['title'])}")
            body = f"# {_title(idea['title'])}\n\n{_text(idea['text'])}"
            if links:
                body += "\n\n## Stories\n\n" + "\n".join(links)
            _write_block(path, f"idea-{iid}", body)
            _update_removed_backlinks(conn, vault, iid, linked)
            with transaction(conn):
                conn.execute(
                    """
                    INSERT INTO idea_exports(vault, idea_id, filename, story_keys) VALUES (?,?,?,?)
                    ON CONFLICT(vault, idea_id) DO UPDATE SET story_keys=excluded.story_keys
                    """,
                    (str(vault), iid, name, json.dumps(sorted(linked))),
                )
            exported.append(name)
        except (OSError, UnicodeError, ReaderError) as exc:
            failures.append(
                {
                    "id": iid,
                    "error": str(exc)
                    if isinstance(exc, ReaderError)
                    else "Could not write to the chosen vault.",
                }
            )
    return {"files": exported, "failures": failures}
