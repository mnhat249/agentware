"""Glossary search (S04 T06): FTS5 first, RapidFuzz for typos; clickable terms in text."""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass

from rapidfuzz import fuzz

from agentware.glossary.validate import key
from agentware.models import GlossaryTerm, TermStatus
from agentware.store import repo

FUZZY_MIN = 80.0


def search(conn: sqlite3.Connection, query: str, *, limit: int = 10) -> list[GlossaryTerm]:
    """Terms matching ``query`` (rejected terms excluded), best first."""
    terms = [t for t in repo.list_terms(conn) if t.status is not TermStatus.REJECTED]
    by_id = {t.id: t for t in terms}
    found: list[GlossaryTerm] = [by_id[i] for i in repo.fts_term_ids(conn, query) if i in by_id]
    if len(found) >= limit:
        return found[:limit]
    wanted = key(query)
    scored: list[tuple[float, GlossaryTerm]] = []
    for term in terms:
        if term in found:
            continue
        names = [term.term, *term.aliases] + ([term.expansion] if term.expansion else [])
        score = max(fuzz.WRatio(wanted, key(n)) for n in names)
        if score >= FUZZY_MIN:
            scored.append((score, term))
    scored.sort(key=lambda s: -s[0])
    return (found + [t for _, t in scored])[:limit]


@dataclass(frozen=True)
class Span:
    start: int
    end: int
    term_id: int
    text: str


def find_terms_in_text(conn: sqlite3.Connection, text: str) -> list[Span]:
    """Where known terms occur in ``text`` (whole words only, longest first, no overlaps)."""
    names: list[tuple[str, int]] = []
    for term in repo.list_terms(conn):
        if term.status is TermStatus.REJECTED or term.id is None:
            continue
        for name in {term.term, *term.aliases}:
            if name.strip():
                names.append((name, term.id))
    names.sort(key=lambda n: -len(n[0]))
    taken: list[tuple[int, int]] = []
    spans: list[Span] = []
    for name, term_id in names:
        parts = [re.escape(p) for p in re.split(r"[\s\-]+", name.strip()) if p]
        pattern = re.compile(r"(?<!\w)" + r"[\s\-]+".join(parts) + r"(?!\w)", re.IGNORECASE)
        for match in pattern.finditer(text):
            if any(match.start() < e and s < match.end() for s, e in taken):
                continue
            taken.append((match.start(), match.end()))
            spans.append(Span(match.start(), match.end(), term_id, match.group(0)))
    return sorted(spans, key=lambda s: s.start)
