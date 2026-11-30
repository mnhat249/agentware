"""Interest profiles and arXiv seed references kept on the device."""

from __future__ import annotations

import re
import sqlite3
import unicodedata
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit

from agentware.learn.state import ReaderError, clean_text
from agentware.store import repo
from agentware.store.db import transaction
from agentware.timeutil import to_iso

ACTIVE_KEY = "reader.active_profile"
_ARXIV = re.compile(r"(\d{4}\.\d{4,5}|[a-z][a-z.\-]+/\d{7})(?:v[1-9]\d*)?", re.I)


def seed_id(value: str) -> str:
    value = clean_text(value, 250, "an arXiv ID", required=True)
    if "://" in value:
        try:
            url = urlsplit(value)
        except ValueError as exc:
            raise ReaderError(f"Invalid arXiv link: {value[:80]}") from exc
        if url.scheme not in {"http", "https"} or url.netloc.casefold() not in {
            "arxiv.org",
            "export.arxiv.org",
        }:
            raise ReaderError(f"Use an arXiv ID or link: {value[:80]}")
        prefix, _, identifier = url.path.lstrip("/").partition("/")
        value = identifier.removesuffix(".pdf") if prefix in {"abs", "pdf", "html"} else ""
    match = _ARXIV.fullmatch(value.lower().removeprefix("arxiv:"))
    if match is None:
        raise ReaderError(f"Invalid arXiv ID: {value[:80]}")
    return match[1]


def _name_key(value: str) -> str:
    return unicodedata.normalize("NFKC", value).casefold()


def default_id(conn: sqlite3.Connection) -> int:
    return int(conn.execute("SELECT min(id) FROM profiles WHERE name_key='default'").fetchone()[0])


def profile_id(conn: sqlite3.Connection, requested: int | None = None) -> int:
    if requested is not None:
        if conn.execute("SELECT 1 FROM profiles WHERE id=?", (requested,)).fetchone() is None:
            raise ReaderError("This profile is no longer available.")
        return requested
    active = repo.get_setting(conn, ACTIVE_KEY)
    if active and active.isdecimal():
        row = conn.execute("SELECT id FROM profiles WHERE id=?", (int(active),)).fetchone()
        if row is not None:
            return int(row[0])
    return default_id(conn)


def list_profiles(conn: sqlite3.Connection) -> dict[str, Any]:
    seeds: dict[int, list[dict[str, Any]]] = {}
    for row in conn.execute(
        """
        SELECT p.profile_id, p.arxiv_id, EXISTS(
            SELECT 1 FROM raw_items r JOIN story_items si ON si.raw_item_id=r.id
            WHERE r.entity_key='arxiv:' || p.arxiv_id
        ) AS matched FROM profile_seeds p ORDER BY p.arxiv_id
        """
    ):
        seeds.setdefault(row[0], []).append({"id": row[1], "matched": bool(row[2])})
    return {
        "active": profile_id(conn),
        "default": default_id(conn),
        "profiles": [
            {"id": row[0], "name": row[1], "description": row[2], "seeds": seeds.get(row[0], [])}
            for row in conn.execute("SELECT id, name, description FROM profiles ORDER BY id")
        ],
    }


def save_profile(
    conn: sqlite3.Connection,
    pid: int | None,
    name: str,
    description: str,
    values: list[str],
    now: datetime,
) -> dict[str, Any]:
    name = clean_text(name, 60, "a profile name", required=True)
    description = clean_text(description, 400, "a description")
    if not isinstance(values, list) or len(values) > 30:
        raise ReaderError("Paste up to 10 different arXiv IDs.")
    if any(not isinstance(value, str) for value in values):
        raise ReaderError("Enter each arXiv ID as text.")
    seeds = sorted({seed_id(v) for v in values if v.strip()})
    if seeds and not 3 <= len(seeds) <= 10:
        raise ReaderError("Enter 3–10 different arXiv IDs or leave the seed list empty.")
    key = _name_key(name)
    with transaction(conn):
        if pid == default_id(conn) and key != "default":
            raise ReaderError("The Default profile keeps its name.")
        if any(
            _name_key(str(row[1])) == key and row[0] != pid
            for row in conn.execute("SELECT id, name FROM profiles")
        ):
            raise ReaderError("A profile with that name already exists.")
        if pid is None:
            row = conn.execute(
                "INSERT INTO profiles(name, description, created_at, name_key) "
                "VALUES (?, ?, ?, ?) RETURNING id",
                (name, description, to_iso(now), key),
            ).fetchone()
            pid = int(row[0])
            repo.set_setting(conn, ACTIVE_KEY, str(pid))
        else:
            profile_id(conn, pid)
            conn.execute(
                "UPDATE profiles SET name=?, description=?, name_key=?, revision=revision+1 "
                "WHERE id=?",
                (name, description, key, pid),
            )
        conn.execute("DELETE FROM profile_seeds WHERE profile_id=?", (pid,))
        conn.executemany("INSERT INTO profile_seeds VALUES (?, ?)", [(pid, s) for s in seeds])
        conn.execute("DELETE FROM rating_sessions WHERE profile_id=?", (pid,))
    return list_profiles(conn)


def select_profile(conn: sqlite3.Connection, pid: int) -> dict[str, Any]:
    with transaction(conn):
        repo.set_setting(conn, ACTIVE_KEY, str(profile_id(conn, pid)))
    return list_profiles(conn)


def delete_profile(conn: sqlite3.Connection, pid: int) -> dict[str, Any]:
    with transaction(conn):
        if profile_id(conn, pid) == default_id(conn):
            raise ReaderError("Keep the Default profile available.")
        if profile_id(conn) == pid:
            repo.set_setting(conn, ACTIVE_KEY, str(default_id(conn)))
        conn.execute("DELETE FROM profiles WHERE id=?", (pid,))
    return list_profiles(conn)
