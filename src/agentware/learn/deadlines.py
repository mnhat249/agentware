"""Download and locally cache public AI conference submission dates."""

from __future__ import annotations

import re
import sqlite3
from datetime import UTC, date, datetime, timedelta, timezone
from hashlib import sha256
from typing import Any
from urllib.parse import urlsplit

from icalendar import Calendar

from agentware.learn.state import ReaderError, local_day
from agentware.store import repo, retention
from agentware.store.db import transaction
from agentware.timeutil import to_iso
from agentware.tools.http import HttpGateway, NotModified

FEED = "https://ccfddl.com/conference/deadlines/deadlines_en.ics"
SOURCE = "conference_deadlines"
ATTEMPT = "reader.deadlines_attempt"
SUCCESS = "reader.deadlines_checked"
UPDATED = "reader.deadlines_updated"
FAILURE = "reader.deadlines_failed"
CATEGORIES = {"AI", "CG", "HI", "DB", "MX"}
_CATEGORY = re.compile(r"^Category: .*?\(([A-Z]+)\)", re.M)
_OFFSET = re.compile(r"^(?:UTC|GMT)([+-])(\d{1,2})(?::(\d{2}))?$", re.I)


def conference_url(raw: object) -> str | None:
    value = str(raw or "")
    if any(char.isspace() for char in value):
        return None
    try:
        parts = urlsplit(value)
        if parts.scheme == "https" and parts.hostname and not parts.username:
            return value
    except ValueError:
        pass
    return None


def parse(raw: bytes, now: datetime) -> list[tuple[Any, ...]]:
    calendar = Calendar.from_ical(raw)
    events = calendar.walk("VEVENT")
    if not events or len(events) > 10_000:
        raise ReaderError("The calendar response has an unexpected number of events.")
    result: dict[str, tuple[Any, ...]] = {}
    for event in events:
        cat = _CATEGORY.search(str(event.get("DESCRIPTION", "")))
        category = str(event.get("X-CCFDDL-CATEGORY") or (cat[1] if cat else ""))
        if category and category not in CATEGORIES:
            continue
        name = " ".join(str(event.get("SUMMARY", "")).split())[:240]
        edition = str(event.get("X-CCFDDL-ID") or "")[:100]
        uid = str(event.get("UID") or "")[:240]
        if not name or not (edition or uid):
            continue
        lowered = name.casefold()
        if "abstract" in lowered and "deadline" in lowered:
            kind = "abstract"
        elif "deadline" in lowered and (
            any(word in lowered for word in ("submission", "paper", "full"))
            or not any(
                word in lowered
                for word in (
                    "notification",
                    "registration",
                    "rebuttal",
                    "camera-ready",
                    "review",
                )
            )
        ):
            kind = "submission"
        else:
            continue
        start = event.get("DTSTART")
        due = getattr(start, "dt", None)
        zone = str(getattr(start, "params", {}).get("TZID", ""))
        all_day = isinstance(due, date) and not isinstance(due, datetime)
        stamp = ""
        if isinstance(due, datetime):
            if due.tzinfo is None:
                offset = _OFFSET.fullmatch(zone)
                if zone.casefold() == "aoe":
                    due = due.replace(tzinfo=timezone(timedelta(hours=-12)))
                elif offset:
                    sign = -1 if offset[1] == "-" else 1
                    delta = timedelta(hours=int(offset[2]), minutes=int(offset[3] or 0)) * sign
                    if abs(delta) < timedelta(days=1):
                        due = due.replace(tzinfo=timezone(delta))
            if due.tzinfo is not None:
                stamp = to_iso(due)
                zone = zone or str(due.tzinfo)
        elif isinstance(due, date):
            stamp = due.isoformat()
        identity = f"{edition}|{kind}|{lowered}" if edition else uid
        key = sha256(identity.encode()).hexdigest()[:28]
        row = (
            key,
            name,
            stamp,
            conference_url(event.get("URL")),
            to_iso(now),
            category,
            edition,
            kind,
            zone,
            int(all_day),
        )
        # A duplicate whose DTSTART is unavailable cannot displace a timed event.
        if key not in result or stamp > result[key][2]:
            result[key] = row
    if not result:
        raise ReaderError("The calendar has no recognized conference deadlines.")
    return list(result.values())


def refresh(conn: sqlite3.Connection, http: HttpGateway, now: datetime) -> bool:
    with transaction(conn):
        if not retention.due(conn, ATTEMPT, now=now, every=timedelta(days=1)):
            return False
        retention.mark_done(conn, ATTEMPT, now=now)
    try:
        response = http.get(
            FEED,
            source=SOURCE,
            retry_on_429=False,
            step="deadlines",
            follow_redirects=False,
            retry=False,
        )
        if not isinstance(response, NotModified):
            if response.truncated:
                raise ReaderError("The conference calendar exceeded the download limit.")
            rows = parse(response.content, now)
            with transaction(conn):
                conn.execute("DELETE FROM deadlines")
                conn.executemany(
                    """
                    INSERT INTO deadlines(id,name,due_at,url,fetched_at,category,edition,kind,
                                          timezone,all_day) VALUES (?,?,?,?,?,?,?,?,?,?)
                    """,
                    rows,
                )
                retention.mark_done(conn, UPDATED, now=now)
                _confirmed(conn, http, now)
        else:
            with transaction(conn):
                _confirmed(conn, http, now)
    except Exception:
        http.discard_validators(SOURCE)
        repo.set_setting(conn, FAILURE, "1")
        raise
    return True


def _confirmed(conn: sqlite3.Connection, http: HttpGateway, now: datetime) -> None:
    http.commit_validators(SOURCE)
    retention.mark_done(conn, SUCCESS, now=now)
    repo.set_setting(conn, FAILURE, "0")


def list_deadlines(
    conn: sqlite3.Connection,
    now: datetime,
    category: str = "",
    kind: str = "",
    window: str = "upcoming",
    query: str = "",
) -> dict[str, Any]:
    clauses, args = [], []
    if category:
        clauses.append("category=?")
        args.append(category)
    if kind:
        clauses.append("kind=?")
        args.append(kind)
    if window == "upcoming":
        clauses.append("(due_at='' OR (all_day=1 AND due_at>=?) OR (all_day=0 AND due_at>=?))")
        args.extend([local_day(now).isoformat(), to_iso(now)])
    if window == "past":
        clauses.append("due_at!='' AND ((all_day=1 AND due_at<?) OR (all_day=0 AND due_at<?))")
        args.extend([local_day(now).isoformat(), to_iso(now)])
    if query:
        clauses.append("instr(lower(name),lower(?))>0")
        args.append(query[:200])
    query_sql = "SELECT * FROM deadlines" + (" WHERE " + " AND ".join(clauses) if clauses else "")
    order = " DESC" if window == "past" else " ASC"
    rows = conn.execute(query_sql + f" ORDER BY due_at='', due_at{order}, id LIMIT 250", args)
    return {
        "items": [dict(row) for row in rows],
        "last_updated": repo.get_setting(conn, UPDATED),
        "last_checked": repo.get_setting(conn, SUCCESS),
        "stale": repo.get_setting(conn, FAILURE) == "1",
    }


def calendar_bytes(conn: sqlite3.Connection, ids: list[str], now: datetime) -> bytes:
    from icalendar import Event

    if not ids or len(ids) > 250:
        raise ReaderError("Choose up to 250 deadlines to export.")
    calendar = Calendar()
    calendar.add("prodid", "-//Agentware//Conference Deadlines//EN")
    calendar.add("version", "2.0")
    count = 0
    for key in dict.fromkeys(ids):
        row = conn.execute("SELECT * FROM deadlines WHERE id=? AND due_at!=''", (key,)).fetchone()
        if row is None:
            continue
        event = Event()
        event.add("uid", f"{row['id']}@agentware.local")
        event.add("dtstamp", now.astimezone(UTC))
        if row["all_day"]:
            event.add("dtstart", date.fromisoformat(row["due_at"]))
        else:
            event.add("dtstart", datetime.fromisoformat(row["due_at"]).astimezone(UTC))
        event.add("summary", row["name"])
        if row["url"]:
            event.add("url", row["url"])
        calendar.add_component(event)
        count += 1
    if not count:
        raise ReaderError("The selected deadlines do not have a published date.")
    return bytes(calendar.to_ical())
