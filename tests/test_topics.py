"""Custom topics (S06 T03)."""

from __future__ import annotations

import sqlite3
from contextlib import closing

import pytest

from agentware.store import connect
from agentware.topics import CustomTopics, TopicError, add_topic, list_topics, remove_topic


@pytest.fixture
def db() -> sqlite3.Connection:
    conn = connect()
    yield conn  # type: ignore[misc]
    conn.close()


def test_topic_needs_name_and_keywords(db: sqlite3.Connection) -> None:
    with pytest.raises(TopicError, match="keyword"):
        add_topic(db, "Empty", ["  ", ""])
    with pytest.raises(TopicError, match="name"):
        add_topic(db, "   ", ["x"])


def test_story_can_match_several_topics(db: sqlite3.Connection) -> None:
    add_topic(db, "Fast inference", ["speculative decoding", "quantization"])
    add_topic(db, "Open models", ["open weights", "GGUF"])
    topics = CustomTopics.load(db)
    text = "GGUF quantization of an open-weights model"
    assert topics.match(text) == ["Fast inference", "Open models"]
    assert topics.match("Quantizationist news") == []  # whole words only


def test_replace_and_remove(db: sqlite3.Connection) -> None:
    add_topic(db, "Agents", ["agent framework"])
    add_topic(db, "agents", ["coding agent"])  # same name: replaced, not duplicated
    [topic] = list_topics(db)
    assert topic.keywords == ("coding agent",)
    assert remove_topic(db, "AGENTS") is True and list_topics(db) == []
    assert remove_topic(db, "Agents") is False


def test_topics_persist() -> None:
    with closing(connect()) as conn:
        add_topic(conn, "Safety", ["jailbreak", "red teaming"])
    with closing(connect()) as conn:
        assert [t.name for t in list_topics(conn)] == ["Safety"]
