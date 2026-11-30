"""Load the curated glossary (``terms.toml``) into the store (S06 T02).

Idempotent. Matching is exact on the comparison key of the term and its aliases (no fuzzy
matching here, so "LoRA" never overwrites "QLoRA"):

* new term → inserted as ``curated``;
* existing ``auto`` term → upgraded to ``curated`` (definition replaced, mentions kept);
* existing ``curated`` term → refreshed from the file;
* ``approved`` or ``rejected`` terms → left alone (the user decided).
"""

from __future__ import annotations

import sqlite3
import tomllib
from dataclasses import dataclass, field
from datetime import datetime
from importlib import resources
from typing import Any

from agentware.glossary.validate import key
from agentware.models import Field, GlossaryTerm, TermStatus
from agentware.store import repo
from agentware.timeutil import utcnow


@dataclass(frozen=True)
class SeedTerm:
    term: str
    explanation: str
    expansion: str | None
    aliases: tuple[str, ...]
    fields: tuple[Field, ...]


@dataclass
class SeedResult:
    inserted: list[str] = field(default_factory=list)
    upgraded: list[str] = field(default_factory=list)
    refreshed: list[str] = field(default_factory=list)
    kept: list[str] = field(default_factory=list)


def load_seed_terms() -> list[SeedTerm]:
    text = resources.files("agentware.glossary").joinpath("terms.toml").read_text("utf-8")
    data: dict[str, Any] = tomllib.loads(text)
    out = []
    for raw in data.get("terms", []):
        out.append(
            SeedTerm(
                term=str(raw["term"]),
                explanation=str(raw["explanation"]),
                expansion=str(raw["expansion"]) if raw.get("expansion") else None,
                aliases=tuple(str(a) for a in raw.get("aliases", [])),
                fields=tuple(Field(f) for f in raw.get("fields", [])),
            )
        )
    return out


def _index(conn: sqlite3.Connection) -> dict[str, GlossaryTerm]:
    by_key: dict[str, GlossaryTerm] = {}
    for term in repo.list_terms(conn):
        by_key.setdefault(key(term.term), term)
    for term in repo.list_terms(conn):
        for alias in term.aliases:
            by_key.setdefault(key(alias), term)
    return by_key


def seed(conn: sqlite3.Connection, *, now: datetime | None = None) -> SeedResult:
    now = now or utcnow()
    result = SeedResult()
    for item in load_seed_terms():
        index = _index(conn)
        existing = index.get(key(item.term)) or next(
            (index[key(a)] for a in item.aliases if key(a) in index), None
        )
        if existing is None:
            repo.insert_term(
                conn,
                GlossaryTerm(
                    term=item.term,
                    expansion=item.expansion,
                    explanation=item.explanation,
                    aliases=list(item.aliases),
                    fields=list(item.fields)[:3],
                    status=TermStatus.CURATED,
                    created_at=now,
                    updated_at=now,
                ),
            )
            result.inserted.append(item.term)
            continue
        if existing.status in (TermStatus.APPROVED, TermStatus.REJECTED):
            result.kept.append(item.term)
            continue
        was_auto = existing.status is TermStatus.AUTO
        merged_aliases = list(dict.fromkeys([*item.aliases, *existing.aliases]))
        if key(existing.term) != key(item.term):
            merged_aliases = list(dict.fromkeys([existing.term, *merged_aliases]))
        updated = existing.model_copy(
            update={
                "term": item.term,
                "expansion": item.expansion or existing.expansion,
                "explanation": item.explanation,
                "aliases": [a for a in merged_aliases if key(a) != key(item.term)],
                "fields": list(item.fields)[:3] or existing.fields,
                "status": TermStatus.CURATED,
                "updated_at": now,
            }
        )
        repo.update_term(conn, GlossaryTerm.model_validate(updated.model_dump()))
        (result.upgraded if was_auto else result.refreshed).append(item.term)
    return result


def ensure_seeded(conn: sqlite3.Connection) -> SeedResult | None:
    """Seed once: only when there is no curated term yet."""
    if repo.list_terms(conn, status=TermStatus.CURATED):
        return None
    return seed(conn)
