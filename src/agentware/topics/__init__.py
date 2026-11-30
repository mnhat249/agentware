"""Custom topics (S06 T03): user-defined topics as keyword rules.

Stored in the settings table (``topics.custom``, a JSON list of ``{"name", "keywords"}``)
and applied when stories are listed, so a new topic also covers stories collected before it
existed. Keywords match whole words, case-insensitive, on the title and summary intro.
"""

from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass

from agentware.store import repo

KEY_CUSTOM_TOPICS = "topics.custom"
MAX_TOPICS = 30
MAX_KEYWORDS = 20


class TopicError(ValueError):
    pass


@dataclass(frozen=True)
class Topic:
    name: str
    keywords: tuple[str, ...]

    def pattern(self) -> re.Pattern[str]:
        alternatives = "|".join(re.escape(k) for k in sorted(self.keywords, key=len, reverse=True))
        return re.compile(rf"(?<![\w-])(?:{alternatives})(?![\w-])", re.IGNORECASE)


class CustomTopics:
    def __init__(self, topics: list[Topic]) -> None:
        self.topics = topics
        self._patterns = [(t.name, t.pattern()) for t in topics]

    @classmethod
    def load(cls, conn: sqlite3.Connection) -> CustomTopics:
        raw = repo.get_setting(conn, KEY_CUSTOM_TOPICS)
        try:
            data = json.loads(raw) if raw else []
        except ValueError:
            data = []
        topics = []
        for entry in data if isinstance(data, list) else []:
            if isinstance(entry, dict) and entry.get("name") and entry.get("keywords"):
                topics.append(Topic(str(entry["name"]), tuple(str(k) for k in entry["keywords"])))
        return cls(topics)

    def match(self, text: str) -> list[str]:
        return [name for name, pattern in self._patterns if pattern.search(text)]

    def save(self, conn: sqlite3.Connection) -> None:
        repo.set_setting(
            conn,
            KEY_CUSTOM_TOPICS,
            json.dumps([{"name": t.name, "keywords": list(t.keywords)} for t in self.topics]),
        )


def add_topic(conn: sqlite3.Connection, name: str, keywords: list[str]) -> Topic:
    clean_name = " ".join(name.split())
    words = list(dict.fromkeys(" ".join(k.split()) for k in keywords if k.strip()))
    if not clean_name:
        raise TopicError("A topic needs a name.")
    if not words:
        raise TopicError("A topic needs at least one keyword.")
    if len(words) > MAX_KEYWORDS:
        raise TopicError(f"Use at most {MAX_KEYWORDS} keywords.")
    current = CustomTopics.load(conn)
    others = [t for t in current.topics if t.name.lower() != clean_name.lower()]
    if len(others) >= MAX_TOPICS:
        raise TopicError(f"Use at most {MAX_TOPICS} topics.")
    topic = Topic(clean_name, tuple(words))
    CustomTopics([*others, topic]).save(conn)
    return topic


def remove_topic(conn: sqlite3.Connection, name: str) -> bool:
    current = CustomTopics.load(conn)
    left = [t for t in current.topics if t.name.lower() != name.strip().lower()]
    if len(left) == len(current.topics):
        return False
    CustomTopics(left).save(conn)
    return True


def list_topics(conn: sqlite3.Connection) -> list[Topic]:
    return CustomTopics.load(conn).topics
