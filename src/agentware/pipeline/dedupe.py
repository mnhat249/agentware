"""Incremental clustering (S03 T02). Stops at the first matching layer:

1. canonical URL (any time)
2. entity key (any time)
3. title similarity: RapidFuzz ``token_set_ratio`` ≥ 90 against stories first seen in the
   last 72 h — never when the two carry conflicting entity keys (two different repos), never
   for short titles, never when they mention different numbers ("GPT-5" vs "GPT-4")
4. embedding cosine ≥ 0.82 to the story's centroid, last 72 h (only if fastembed is there)
"""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from rapidfuzz import fuzz, utils

from agentware.models import RawItem
from agentware.pipeline.embed import Embedder, cosine, mean
from agentware.store import repo
from agentware.store.repo import StoryCandidate

WINDOW = timedelta(hours=72)
TITLE_THRESHOLD = 90.0
EMBED_THRESHOLD = 0.82
MIN_TITLE_TOKENS = 4

_PREFIX = re.compile(r"^\s*(show hn|ask hn|launch hn|tell hn)\s*:\s*|^\s*\[ainews\]\s*", re.I)
_NUMBER = re.compile(r"\b\w*\d[\w.]*\b")
_KEY_KIND = re.compile(r"^(gh|arxiv|hf:model|hn):")


@dataclass(frozen=True)
class Match:
    story_id: int
    layer: str  # canonical_url | entity_key | title | embedding
    score: float | None = None


def normalize_title(title: str) -> str:
    return utils.default_process(_PREFIX.sub("", title))


def _numbers(title: str) -> set[str]:
    return {n.lower() for n in _NUMBER.findall(title)}


def _key_kind(key: str) -> str | None:
    match = _KEY_KIND.match(key)
    return match.group(1) if match else None


def conflicting_keys(key: str | None, others: frozenset[str] | set[str]) -> bool:
    """True when both sides name an entity of the same kind and they differ."""
    if not key:
        return False
    kind = _key_kind(key)
    return any(other != key and _key_kind(other) == kind for other in others)


def title_score(a: str, b: str) -> float:
    """Similarity of two titles, or 0 when the guards say they cannot be the same story."""
    na, nb = normalize_title(a), normalize_title(b)
    if min(len(na.split()), len(nb.split())) < MIN_TITLE_TOKENS:
        return 0.0
    nums_a, nums_b = _numbers(na), _numbers(nb)
    if nums_a and nums_b and nums_a != nums_b:
        return 0.0
    return float(fuzz.token_set_ratio(na, nb))


@dataclass
class _Candidate:
    story_id: int
    first_seen_at: datetime
    entity_keys: set[str]
    titles: list[str]
    centroid: list[float] | None = None
    vectors: list[list[float]] = field(default_factory=list)


class Deduper:
    def __init__(
        self,
        conn: sqlite3.Connection,
        *,
        now: datetime,
        window: timedelta = WINDOW,
        title_threshold: float = TITLE_THRESHOLD,
        embed_threshold: float = EMBED_THRESHOLD,
        embedder: Embedder | None = None,
    ) -> None:
        self._conn = conn
        self._now = now
        self._window = window
        self._title_threshold = title_threshold
        self._embed_threshold = embed_threshold
        self._embedder = embedder
        self._candidates: dict[int, _Candidate] = {
            c.story_id: _from_repo(c)
            for c in repo.recent_story_candidates(conn, since=now - window)
        }
        self._embedded = False

    def find_exact(self, item: RawItem) -> Match | None:
        """Layers 1–2 only: the same link or the same entity as a story we already have."""
        if item.canonical_url:
            sid = repo.find_story_by_url(self._conn, item.canonical_url)
            if sid is not None:
                return Match(sid, "canonical_url")
        if item.entity_key:
            sid = repo.find_story_by_entity_key(self._conn, item.entity_key)
            if sid is not None:
                return Match(sid, "entity_key")
        return None

    def find(self, item: RawItem) -> Match | None:
        exact = self.find_exact(item)
        if exact is not None:
            return exact
        active = [
            c for c in self._candidates.values() if c.first_seen_at >= self._now - self._window
        ]
        best: Match | None = None
        for cand in active:
            if conflicting_keys(item.entity_key, cand.entity_keys):
                continue
            score = max((title_score(item.title, t) for t in cand.titles), default=0.0)
            if score >= self._title_threshold and (best is None or score > (best.score or 0)):
                best = Match(cand.story_id, "title", score)
        if best is not None:
            return best
        return self._embedding_match(item, active)

    def register(self, story_id: int, item: RawItem, *, first_seen_at: datetime) -> None:
        """Make a story (new, or just extended) visible to later items in this run.

        A story not yet among the candidates (an exact match against an older story) keeps
        its stored ``first_seen_at``, so it does not join the 72 h title window by accident;
        ``first_seen_at`` is only used when the story is not stored."""
        cand = self._candidates.get(story_id)
        if cand is None:
            story = repo.get_story(self._conn, story_id)
            first = story.first_seen_at if story is not None else first_seen_at
            cand = _Candidate(story_id, first, set(), [])
            self._candidates[story_id] = cand
        if item.entity_key:
            cand.entity_keys.add(item.entity_key)
        cand.titles.append(item.title)
        if self._embedder is not None and self._embedded:
            cand.vectors.extend(self._embedder.embed([item.title]))
            cand.centroid = mean(cand.vectors)

    # --- layer 4 --------------------------------------------------------------------

    def _embedding_match(self, item: RawItem, active: list[_Candidate]) -> Match | None:
        if self._embedder is None or not active:
            return None
        if not self._embedded:
            for cand in self._candidates.values():
                cand.vectors = self._embedder.embed(cand.titles) if cand.titles else []
                cand.centroid = mean(cand.vectors) if cand.vectors else None
            self._embedded = True
        [vector] = self._embedder.embed([item.title])
        best: Match | None = None
        for cand in active:
            if cand.centroid is None or conflicting_keys(item.entity_key, cand.entity_keys):
                continue
            score = cosine(vector, cand.centroid)
            if score >= self._embed_threshold and (best is None or score > (best.score or 0)):
                best = Match(cand.story_id, "embedding", round(score, 4))
        return best


def _from_repo(c: StoryCandidate) -> _Candidate:
    return _Candidate(c.story_id, c.first_seen_at, set(c.entity_keys), list(c.titles))
