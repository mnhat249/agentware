"""Which recent stories belong to a research thread (depth plan F12), locally.

A thread is a few seed papers and keywords. A story matches when it shares enough of the
thread's distinctive words (BM25 over the recent stories, keywords weighted higher). No
network and no model: the same input always gives the same order.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Iterable
from typing import Any

_WORD = re.compile(r"[a-z][a-z0-9\-]{2,}")
_STOP_TEXT = """
the and for with that this from are was were have has not but all can our their these those
which into than then also such via using use used new based approach paper propose proposed
present show shows results result method methods model models work study we its they them
been being more most other over under between both each how what when where while who will
would should could may might one two three first second large
"""
STOP = frozenset(_STOP_TEXT.split())
K1, B = 1.5, 0.75
SEED_TERMS = 25  # most frequent seed words kept
KEYWORD_WEIGHT = 3.0
MIN_SHARED = 3  # distinct query words a story must contain
MIN_SHARED_SHORT = 2  # when the query itself is short


def tokens(text: str) -> list[str]:
    return [w for w in _WORD.findall(text.lower()) if w not in STOP]


def build_query(keywords: Iterable[str], seed_texts: Iterable[str]) -> dict[str, float]:
    """Query word -> weight. Keyword words weigh :data:`KEYWORD_WEIGHT`, seed words 1."""
    query: dict[str, float] = {}
    counts = Counter(w for text in seed_texts for w in tokens(text))
    for word, _ in counts.most_common(SEED_TERMS):
        query[word] = 1.0
    for keyword in keywords:
        for word in tokens(keyword):
            query[word] = KEYWORD_WEIGHT
    return query


def rank_stories(
    query: dict[str, float], stories: list[dict[str, Any]], *, exclude: set[int] | None = None
) -> list[tuple[dict[str, Any], float]]:
    """Stories that match ``query``, best first, with their score."""
    if not query:
        return []
    docs = []
    for s in stories:
        if exclude and s["id"] in exclude:
            continue
        words = tokens(
            f"{s['title']} {s.get('title_en', '')} {s.get('text', '')} {s.get('intro', '')}"
        )
        docs.append((s, Counter(words), len(words)))
    if not docs:
        return []
    avg = sum(n for _, _, n in docs) / len(docs) or 1.0
    df = Counter(w for _, c, _ in docs for w in c if w in query)
    need = MIN_SHARED if len(query) >= 6 else MIN_SHARED_SHORT
    scored: list[tuple[dict[str, Any], float]] = []
    for story, counts, length in docs:
        shared = [w for w in query if counts[w]]
        if len(shared) < need:
            continue
        score = 0.0
        for w in shared:
            idf = math.log(1 + (len(docs) - df[w] + 0.5) / (df[w] + 0.5))
            tf = counts[w]
            score += query[w] * idf * tf * (K1 + 1) / (tf + K1 * (1 - B + B * length / avg))
        scored.append((story, score))
    scored.sort(key=lambda t: (-t[1], -int(t[0]["id"])))
    return scored
