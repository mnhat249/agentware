"""Curated seed (S06 T02) and the glossary review API."""

from __future__ import annotations

import sqlite3
from datetime import timedelta

import pytest

from agentware.app.glossary_api import GlossaryAPI, GlossaryError
from agentware.glossary.seed import load_seed_terms, seed
from agentware.glossary.store import Candidate, GlossaryGrower
from agentware.models import Field, GlossaryTerm, Story, TermStatus
from agentware.store import repo
from tests.app.conftest import NOW, clock
from tests.conftest import FakeTrace

DEF = "A way to speed up text generation by drafting tokens with a small model first."


def api(seed_terms: bool = True) -> GlossaryAPI:
    return GlossaryAPI(clock=clock, seed=seed_terms)


def auto_term(db: sqlite3.Connection, term: str, *, created: object = NOW) -> int:
    sid = repo.create_story(db, Story(title="s", first_seen_at=NOW, last_seen_at=NOW))
    GlossaryGrower(db, trace=FakeTrace(), now=created).add_terms(  # type: ignore[arg-type]
        sid, [Candidate(term, DEF, [Field.NLP])], story_text=f"we use {term} here"
    )
    found = [t for t in repo.list_terms(db) if t.term == term]
    assert found, term
    return found[0].id or 0


def test_seed_has_100_plus_valid_terms_and_is_idempotent(db: sqlite3.Connection) -> None:
    terms = load_seed_terms()
    assert len(terms) >= 100
    assert all(len(t.explanation) <= 300 and "http" not in t.explanation for t in terms)
    first = seed(db, now=NOW)
    assert len(first.inserted) == len(terms)
    second = seed(db, now=NOW)
    assert second.inserted == [] and len(second.refreshed) == len(terms)
    assert len(repo.list_terms(db, status=TermStatus.CURATED)) == len(terms)


def test_auto_term_upgraded_to_curated_keeps_mentions(db: sqlite3.Connection) -> None:
    term_id = auto_term(db, "speculative decoding")
    seed(db, now=NOW)
    term = repo.get_term(db, term_id)
    assert term is not None and term.status is TermStatus.CURATED
    assert term.explanation.startswith("A way to speed up text generation: a small model drafts")
    assert term.mention_count == 1 and repo.term_story_ids(db, term_id)


def test_approved_and_rejected_terms_are_kept(db: sqlite3.Connection) -> None:
    approved = auto_term(db, "speculative decoding")
    rejected = auto_term(db, "mixture of experts")
    g = api(seed_terms=False)
    g.edit_term(approved, explanation="My own words for this decoding trick, checked by me.")
    g.reject_term(rejected)
    result = seed(db, now=NOW)
    assert {"speculative decoding", "mixture of experts"} <= set(result.kept)
    assert repo.get_term(db, approved).explanation.startswith("My own words")  # type: ignore[union-attr]
    assert repo.get_term(db, rejected).status is TermStatus.REJECTED  # type: ignore[union-attr]


def test_search_finds_lora_three_ways(db: sqlite3.Connection) -> None:
    g = api()
    for query in ("lora", "LoRA", "low rank"):
        assert g.search(query)[0].term == "LoRA", query
    assert g.search("mixtrue of experts")[0].term == "mixture of experts"


def test_review_queue_approve_edit_reject(db: sqlite3.Connection) -> None:
    g = api()
    newer = auto_term(db, "alpha technique")
    older = auto_term(db, "beta technique", created=NOW - timedelta(days=10))
    queue = g.review_queue()
    assert [t.id for t in queue][:2] == [newer, older]
    assert g.new_this_week() == 1
    assert g.approve_term(newer).status == "approved"
    edited = g.edit_term(older, explanation="A clearer definition written by the reader, for testing.",
                         aliases=["beta tech"], fields=[Field.ML])  # fmt: skip
    assert (
        edited.status == "approved" and edited.aliases == ["beta tech"] and edited.fields == ["ML"]
    )
    assert edited.mention_count == 1
    assert g.review_queue() == []


def test_edit_refuses_links_and_unknown_ids(db: sqlite3.Connection) -> None:
    g = api(seed_terms=False)
    term_id = auto_term(db, "gamma technique")
    with pytest.raises(GlossaryError, match="link"):
        g.edit_term(term_id, explanation="See https://example.com for the definition of it.")
    with pytest.raises(GlossaryError):
        g.approve_term(99999)


def test_rejected_auto_term_is_not_re_added(db: sqlite3.Connection) -> None:
    g = api(seed_terms=False)
    term_id = auto_term(db, "delta technique")
    g.reject_term(term_id)
    sid = repo.create_story(db, Story(title="t", first_seen_at=NOW, last_seen_at=NOW))
    grower = GlossaryGrower(db, trace=FakeTrace(), now=NOW)
    grower.add_terms(sid, [Candidate("delta technique", DEF, [])], story_text="delta technique")
    assert grower.result.rejected == {"delta technique": "rejected before"}
    assert len([t for t in repo.list_terms(db) if t.term == "delta technique"]) == 1


def test_term_detail_lists_stories_and_rejected_hidden(db: sqlite3.Connection) -> None:
    g = api(seed_terms=False)
    term_id = auto_term(db, "epsilon technique")
    detail = g.get_term(term_id)
    assert detail is not None and len(detail.stories) == 1
    g.reject_term(term_id)
    assert term_id not in {t.id for t in g.list_terms()}
    assert g.get_term(4242) is None
    _ = GlossaryTerm  # imported for type context
