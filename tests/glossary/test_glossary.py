"""Self-growing glossary (S04 T06)."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from agentware.glossary import Candidate, GlossaryGrower, find_terms_in_text, search
from agentware.glossary.validate import reject_reason
from agentware.models import Field, GlossaryTerm, Story, TermStatus
from agentware.store import repo
from tests.conftest import FakeTrace

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)
TEXT = "The team uses speculative decoding and a mixture of experts layer; RAG helps too."
DEF = "A way to speed up text generation by drafting tokens with a small model first."


def story(conn: sqlite3.Connection, title: str = "s") -> int:
    return repo.create_story(conn, Story(title=title, first_seen_at=NOW, last_seen_at=NOW))


def grower(
    conn: sqlite3.Connection, trace: FakeTrace, *, max_new: int = 10, now: datetime = NOW
) -> GlossaryGrower:
    return GlossaryGrower(conn, trace=trace, now=now, max_new=max_new)


def test_new_term_stored_as_auto(conn: sqlite3.Connection, fake_trace: FakeTrace) -> None:
    sid = story(conn)
    g = grower(conn, fake_trace)
    g.add_terms(sid, [Candidate("speculative decoding", DEF, [Field.NLP])], story_text=TEXT)
    [term] = repo.list_terms(conn, status=TermStatus.AUTO)
    assert (
        term.term == "speculative decoding"
        and term.first_story_id == sid
        and term.mention_count == 1
    )
    assert g.result.added == ["speculative decoding"]
    assert any(e.get("decision") == "term_added" for e in fake_trace.events)


def test_same_term_next_day_adds_a_mention(conn: sqlite3.Connection, fake_trace: FakeTrace) -> None:
    first, second = story(conn), story(conn)
    grower(conn, fake_trace).add_terms(
        first, [Candidate("speculative decoding", DEF, [])], story_text=TEXT
    )
    later = grower(conn, fake_trace, now=NOW + timedelta(days=1))
    later.add_terms(second, [Candidate("Speculative-Decoding", DEF, [])], story_text=TEXT)
    later.add_terms(second, [Candidate("speculative decodings", DEF, [])], story_text=TEXT)
    [term] = repo.list_terms(conn)
    assert term.mention_count == 2 and repo.term_story_ids(conn, term.id or 0) == [first, second]


@pytest.mark.parametrize(
    ("term", "definition", "reason"),
    [
        ("quantum annealing", DEF, "not in the story text"),
        ("Claude", DEF, "a name, not a term"),
        ("Llama 4", DEF, "a name, not a term"),
        (
            "speculative decoding",
            "See https://example.com for details about it.",
            "definition contains a link",
        ),
        ("speculative decoding", "x" * 201, "definition too long"),
        ("model", DEF, "too generic"),
        ("speculative decoding", "Speculative decoding.", "definition only repeats the term"),
    ],
)
def test_rejections(term: str, definition: str, reason: str) -> None:
    text = TEXT + " Claude and Llama 4 and the model."
    assert reject_reason(term, definition, story_text=text) == reason


def test_capitalized_common_word_is_not_a_name() -> None:
    assert reject_reason("Distillation", DEF, story_text="knowledge distillation works") is None


def test_run_cap_of_ten(conn: sqlite3.Connection, fake_trace: FakeTrace) -> None:
    sid = story(conn)
    words = [f"alpha{i} technique" for i in range(15)]
    text = " ".join(words)
    g = grower(conn, fake_trace, max_new=10)
    g.add_terms(sid, [Candidate(w, DEF, []) for w in words], story_text=text)
    assert len(repo.list_terms(conn)) == 10 and len(g.result.rejected) == 5


def _curated(conn: sqlite3.Connection, term: str, explanation: str, aliases: list[str] | None = None,
             expansion: str | None = None, status: TermStatus = TermStatus.CURATED) -> int:  # fmt: skip
    return repo.insert_term(
        conn,
        GlossaryTerm(term=term, explanation=explanation, aliases=aliases or [], expansion=expansion,
                     status=status, created_at=NOW, updated_at=NOW),
    )  # fmt: skip


def test_curated_definition_never_overwritten(
    conn: sqlite3.Connection, fake_trace: FakeTrace
) -> None:
    _curated(conn, "mixture of experts", "Curated explanation that must stay.", aliases=["MoE"])
    grower(conn, fake_trace).add_terms(
        story(conn),
        [Candidate("MoE", "Something else entirely here.", [])],
        story_text="an MoE model",
    )
    [term] = repo.list_terms(conn)
    assert term.explanation == "Curated explanation that must stay." and term.mention_count == 1


def test_rejected_term_is_not_re_added(conn: sqlite3.Connection, fake_trace: FakeTrace) -> None:
    _curated(conn, "speculative decoding", "x x x x", status=TermStatus.REJECTED)
    g = grower(conn, fake_trace)
    g.add_terms(story(conn), [Candidate("speculative decoding", DEF, [])], story_text=TEXT)
    assert g.result.rejected == {"speculative decoding": "rejected before"}


def test_search_fts_and_typos(conn: sqlite3.Connection) -> None:
    _curated(conn, "mixture of experts", "Many small expert networks.", aliases=["MoE"])
    _curated(
        conn, "LoRA", "Cheap fine-tuning with low-rank matrices.", expansion="low-rank adaptation"
    )
    assert search(conn, "experts")[0].term == "mixture of experts"
    assert search(conn, "mixtrue of experts")[0].term == "mixture of experts"
    for query in ("lora", "LoRA", "low rank"):
        assert search(conn, query)[0].term == "LoRA", query


def test_find_terms_in_text_whole_words(conn: sqlite3.Connection) -> None:
    _curated(conn, "RAG", "Retrieval-augmented generation.")
    _curated(conn, "mixture of experts", "Many experts.")
    spans = find_terms_in_text(conn, "A fragment about RAG and a Mixture-of-Experts model.")
    assert [s.text for s in spans] == ["RAG", "Mixture-of-Experts"]


def test_glossary_cli_lists_auto_terms(
    conn: sqlite3.Connection, fake_trace: FakeTrace, capsys: pytest.CaptureFixture[str]
) -> None:
    from agentware.glossary.__main__ import main
    from agentware.store import connect

    db = connect()
    try:
        grower(db, fake_trace).add_terms(
            story(db), [Candidate("speculative decoding", DEF, [])], story_text=TEXT
        )
    finally:
        db.close()
    assert main(["list", "--status", "auto"]) == 0
    assert "speculative decoding" in capsys.readouterr().out
