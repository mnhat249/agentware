from __future__ import annotations

import sqlite3
from datetime import timedelta

from agentware.models import Story
from agentware.pipeline.canonical import canonical_url, entity_key
from agentware.pipeline.dedupe import Deduper, conflicting_keys, title_score
from agentware.store import repo
from tests.pipeline.conftest import NOW, make_item, register, store


def _prepare(conn: sqlite3.Connection, *items):  # type: ignore[no-untyped-def]
    register(
        conn, {"hn": "hackernews", "gh": "github_search", "bsky": "bluesky", "hfp": "hf_papers"}
    )
    stored = store(conn, list(items))
    for item in stored:
        item.canonical_url = canonical_url(item.url)
        item.entity_key = entity_key(item)
        repo.set_item_keys(
            conn, item.id, canonical_url=item.canonical_url, entity_key=item.entity_key
        )
    return stored


def _new_story(conn: sqlite3.Connection, item, at=NOW) -> int:  # type: ignore[no-untyped-def]
    sid = repo.create_story(conn, Story(title=item.title, first_seen_at=at, last_seen_at=at))
    repo.attach_item_to_story(conn, sid, item.id, seen_at=at)
    return sid


def test_canonical_url_match(conn: sqlite3.Connection) -> None:
    a, b = _prepare(
        conn,
        make_item("gh", "1", "acme/x: tool", "https://github.com/acme/x"),
        make_item("bsky", "2", "look at this", "https://github.com/acme/x?utm_source=bsky"),
    )
    sid = _new_story(conn, a)
    match = Deduper(conn, now=NOW).find(b)
    assert match is not None and match.story_id == sid and match.layer == "canonical_url"


def test_entity_key_match(conn: sqlite3.Connection) -> None:
    paper, hn = _prepare(
        conn,
        make_item("hfp", "2601.1", "Paper", "https://huggingface.co/papers/2601.01234"),
        make_item("hn", "2", "Paper on HN", "https://arxiv.org/pdf/2601.01234v2"),
    )
    sid = _new_story(conn, paper)
    match = Deduper(conn, now=NOW).find(hn)
    assert match is not None and match.story_id == sid and match.layer == "entity_key"


def test_title_match_within_window(conn: sqlite3.Connection) -> None:
    a, b = _prepare(
        conn,
        make_item("hn", "1", "Introducing Gemini 4 Ultra with native audio understanding"),
        make_item("bsky", "2", "Introducing Gemini 4 Ultra with native audio understanding!"),
    )
    sid = _new_story(conn, a)
    match = Deduper(conn, now=NOW).find(b)
    assert match is not None and match.story_id == sid and match.layer == "title"
    assert match.score is not None and match.score >= 90


def test_same_story_four_days_apart_stays_separate(conn: sqlite3.Connection) -> None:
    a, b = _prepare(
        conn,
        make_item("hn", "1", "Introducing Gemini 4 Ultra with native audio understanding"),
        make_item("bsky", "2", "Introducing Gemini 4 Ultra with native audio understanding"),
    )
    _new_story(conn, a, at=NOW - timedelta(days=4))
    assert Deduper(conn, now=NOW).find(b) is None


def test_key_beats_title_for_two_repos(conn: sqlite3.Connection) -> None:
    alice, bob = _prepare(
        conn,
        make_item("gh", "a", "alice/awesome-llm: A curated list of awesome LLM resources", "https://github.com/alice/awesome-llm"),
        make_item("gh", "b", "bob/awesome-llm: A curated list of awesome LLM resources", "https://github.com/bob/awesome-llm"),
    )  # fmt: skip
    _new_story(conn, alice)
    assert Deduper(conn, now=NOW).find(bob) is None


def test_title_guards() -> None:
    assert title_score("GPT-5 is out today for everyone", "GPT-4 is out today for everyone") == 0
    assert title_score("v1.2", "v1.2") == 0  # too short to trust
    assert title_score("Show HN: a new local LLM runner", "A new local LLM runner") >= 90
    assert conflicting_keys("gh:a/x", {"gh:b/x"}) and not conflicting_keys("gh:a/x", {"arxiv:1"})
    assert not conflicting_keys(None, {"gh:b/x"})


def test_registered_story_is_seen_by_later_items(conn: sqlite3.Connection) -> None:
    a, b = _prepare(
        conn,
        make_item("hn", "1", "OpenAI releases a new open weights reasoning model"),
        make_item("bsky", "2", "OpenAI releases a new open weights reasoning model today"),
    )
    deduper = Deduper(conn, now=NOW)
    sid = _new_story(conn, a)
    deduper.register(sid, a, first_seen_at=NOW)
    match = deduper.find(b)
    assert match is not None and match.story_id == sid


class FakeEmbedder:
    """Maps texts to vectors by keyword so the test controls similarity."""

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0] if "robot" in t.lower() else [0.0, 1.0] for t in texts]


def test_embedding_layer(conn: sqlite3.Connection) -> None:
    a, b = _prepare(
        conn,
        make_item("hn", "1", "Humanoid robot folds laundry at home"),
        make_item("bsky", "2", "Watch this robot do chores"),
    )
    sid = _new_story(conn, a)
    match = Deduper(conn, now=NOW, embedder=FakeEmbedder()).find(b)
    assert match is not None and match.story_id == sid and match.layer == "embedding"
    assert Deduper(conn, now=NOW).find(b) is None  # without an embedder: no layer 4
