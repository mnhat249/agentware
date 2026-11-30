"""Glossary screen API (S06 T02): search, term detail, review queue for auto terms."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta

from agentware.glossary.search import search
from agentware.glossary.seed import ensure_seeded
from agentware.glossary.validate import reject_reason
from agentware.models import Field, GlossaryTerm, TermStatus
from agentware.store import connect, repo
from agentware.timeutil import utcnow


class GlossaryError(ValueError):
    pass


@dataclass(frozen=True)
class TermView:
    id: int
    term: str
    expansion: str | None
    explanation: str
    aliases: list[str]
    fields: list[str]
    status: str
    mention_count: int
    created_at: datetime


@dataclass(frozen=True)
class StoryRef:
    id: int
    title: str


@dataclass(frozen=True)
class TermDetail:
    term: TermView
    stories: list[StoryRef]


def _view(t: GlossaryTerm) -> TermView:
    assert t.id is not None
    return TermView(
        id=t.id,
        term=t.term,
        expansion=t.expansion,
        explanation=t.explanation,
        aliases=list(t.aliases),
        fields=[f.value for f in t.fields],
        status=t.status.value,
        mention_count=t.mention_count,
        created_at=t.created_at,
    )


class GlossaryAPI:
    def __init__(
        self,
        *,
        conn_factory: Callable[[], sqlite3.Connection] = connect,
        clock: Callable[[], datetime] = utcnow,
        seed: bool = True,
    ) -> None:
        self._connect = conn_factory
        self._clock = clock
        if seed:
            with closing(self._connect()) as conn:
                ensure_seeded(conn)

    def list_terms(
        self, *, status: TermStatus | None = None, field: Field | None = None
    ) -> list[TermView]:
        with closing(self._connect()) as conn:
            terms = repo.list_terms(conn, status=status, field=field)
        if status is None:
            terms = [t for t in terms if t.status is not TermStatus.REJECTED]
        return [_view(t) for t in terms]

    def search(self, query: str, *, field: Field | None = None, limit: int = 20) -> list[TermView]:
        with closing(self._connect()) as conn:
            found = search(conn, query, limit=limit)
        return [_view(t) for t in found if field is None or field in t.fields]

    def get_term(self, term_id: int) -> TermDetail | None:
        with closing(self._connect()) as conn:
            term = repo.get_term(conn, term_id)
            if term is None:
                return None
            stories = []
            for sid in repo.term_story_ids(conn, term_id):
                story = repo.get_story(conn, sid)
                if story is not None:
                    summary = repo.get_summary(conn, sid)
                    title = summary.title_en if summary and summary.title_en else story.title
                    stories.append(StoryRef(sid, title))
            return TermDetail(_view(term), stories)

    def review_queue(self) -> list[TermView]:
        """New auto-collected terms, newest first."""
        terms = self.list_terms(status=TermStatus.AUTO)
        return sorted(terms, key=lambda t: t.created_at, reverse=True)

    def new_this_week(self) -> int:
        since = self._clock() - timedelta(days=7)
        return sum(1 for t in self.list_terms(status=TermStatus.AUTO) if t.created_at >= since)

    def approve_term(self, term_id: int) -> TermView:
        return self._set_status(term_id, TermStatus.APPROVED)

    def reject_term(self, term_id: int) -> TermView:
        """Rejected terms stay in the table so the summarizer never re-adds them."""
        return self._set_status(term_id, TermStatus.REJECTED)

    def edit_term(
        self,
        term_id: int,
        *,
        explanation: str | None = None,
        expansion: str | None = None,
        aliases: list[str] | None = None,
        fields: list[Field] | None = None,
    ) -> TermView:
        """Edit a term's text; it becomes ``approved`` (a person checked it). Mentions stay."""
        with closing(self._connect()) as conn:
            term = repo.get_term(conn, term_id)
            if term is None:
                raise GlossaryError(f"Unknown term: {term_id}")
            new_text = " ".join(
                (explanation if explanation is not None else term.explanation).split()
            )
            # Same checks as auto terms, except "appears in the story" (a person wrote it).
            reason = reject_reason(term.term, new_text, story_text=term.term)
            if reason in (
                "definition contains a link",
                "definition not in English",
                "no definition",
            ):
                raise GlossaryError(f"Definition refused: {reason}.")
            if len(new_text) > 600:
                raise GlossaryError("Keep the definition under 600 characters.")
            updated = term.model_copy(
                update={
                    "explanation": new_text,
                    "expansion": expansion if expansion is not None else term.expansion,
                    "aliases": [a.strip() for a in aliases if a.strip()]
                    if aliases is not None
                    else term.aliases,
                    "fields": list(fields)[:3] if fields is not None else term.fields,
                    "status": TermStatus.APPROVED,
                    "updated_at": self._clock(),
                }
            )
            repo.update_term(conn, GlossaryTerm.model_validate(updated.model_dump()))
            fresh = repo.get_term(conn, term_id)
            assert fresh is not None
            return _view(fresh)

    def _set_status(self, term_id: int, status: TermStatus) -> TermView:
        with closing(self._connect()) as conn:
            term = repo.get_term(conn, term_id)
            if term is None:
                raise GlossaryError(f"Unknown term: {term_id}")
            updated = term.model_copy(update={"status": status, "updated_at": self._clock()})
            repo.update_term(conn, GlossaryTerm.model_validate(updated.model_dump()))
            fresh = repo.get_term(conn, term_id)
            assert fresh is not None
            return _view(fresh)
