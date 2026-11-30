"""Glossary growth: dedup, insert or mention, caps (S04 T06).

A candidate matches an existing term by normalized form, by alias, by plural/singular and
hyphen/space variants, then by RapidFuzz ≥ 92. A match only adds a mention (and never
overwrites a ``curated`` or ``approved`` definition); a rejected term is never re-added.
New terms are stored as ``auto``, at most ``max_new`` per run.
"""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime

from rapidfuzz import fuzz

from agentware.glossary.validate import key, reject_reason
from agentware.models import Field, GlossaryTerm, TermStatus
from agentware.store import repo
from agentware.trace.writer import TraceSink

FUZZY_THRESHOLD = 92.0
_NUMBERS = re.compile(r"\d+")


@dataclass(frozen=True)
class Candidate:
    term: str
    definition: str
    fields: list[Field]
    expansion: str | None = None


@dataclass
class GrowthResult:
    added: list[str] = field(default_factory=list)
    mentioned: list[str] = field(default_factory=list)
    rejected: dict[str, str] = field(default_factory=dict)


def find_existing(conn: sqlite3.Connection, term: str) -> GlossaryTerm | None:
    wanted = key(term)
    best: tuple[float, GlossaryTerm] | None = None
    for existing in repo.list_terms(conn):
        keys = {key(existing.term), *(key(a) for a in existing.aliases)}
        if existing.expansion:
            keys.add(key(existing.expansion))
        if wanted in keys:
            return existing
        # Fuzzy only between terms with the same numbers ("GPT-4" is not "GPT-5").
        comparable = [k for k in keys if _NUMBERS.findall(k) == _NUMBERS.findall(wanted)]
        if not comparable:
            continue
        score = max(fuzz.ratio(wanted, k) for k in comparable)
        if score >= FUZZY_THRESHOLD and (best is None or score > best[0]):
            best = (score, existing)
    return best[1] if best else None


class GlossaryGrower:
    """Collects terms during one run, enforcing the per-run cap."""

    def __init__(
        self,
        conn: sqlite3.Connection,
        *,
        trace: TraceSink,
        now: datetime,
        max_new: int = 10,
    ) -> None:
        self._conn = conn
        self._trace = trace
        self._now = now
        self._max_new = max_new
        self.result = GrowthResult()

    def add_terms(self, story_id: int, candidates: list[Candidate], *, story_text: str) -> None:
        for cand in candidates:
            self._add_one(story_id, cand, story_text)

    def _decide(self, term: str, decision: str, story_id: int, **fields: object) -> None:
        self._trace.emit(
            "glossary", "decision", decision=decision, term=term, story=story_id, **fields
        )

    def _add_one(self, story_id: int, cand: Candidate, story_text: str) -> None:
        existing = find_existing(self._conn, cand.term)
        if existing is not None:
            if existing.status is TermStatus.REJECTED:
                self._decide(cand.term, "term_rejected", story_id, reason="rejected before")
                self.result.rejected[cand.term] = "rejected before"
                return
            assert existing.id is not None
            if repo.add_mention(self._conn, existing.id, story_id, at=self._now):
                self.result.mentioned.append(existing.term)
                self._decide(existing.term, "term_mention", story_id)
            return
        reason = reject_reason(cand.term, cand.definition, story_text=story_text)
        if reason is None and len(self.result.added) >= self._max_new:
            reason = f"run limit of {self._max_new} new terms reached"
        if reason is not None:
            self.result.rejected[cand.term] = reason
            self._decide(cand.term, "term_rejected", story_id, reason=reason)
            return
        term = GlossaryTerm(
            term=cand.term,
            expansion=cand.expansion,
            explanation=cand.definition,
            fields=cand.fields[:2],
            status=TermStatus.AUTO,
            first_story_id=story_id,
            created_at=self._now,
            updated_at=self._now,
        )
        try:
            term_id = repo.insert_term(self._conn, term)
        except sqlite3.IntegrityError:  # same normalized term added a moment ago
            return
        repo.add_mention(self._conn, term_id, story_id, at=self._now)
        self.result.added.append(cand.term)
        self._decide(cand.term, "term_added", story_id, definition=cand.definition)
