"""Profile-specific ranking from locally stored story text and explicit feedback."""

from __future__ import annotations

import json
import random
import sqlite3
from bisect import bisect_left, bisect_right
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from typing import Any

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

from agentware.app import feedback
from agentware.app.profiles import profile_id
from agentware.learn.state import ReaderError
from agentware.store.db import transaction


@dataclass(frozen=True)
class Document:
    story_id: int
    title: str
    text: str
    label: str | None
    read: bool


@dataclass(frozen=True)
class Relevance:
    value: float
    why: str | None = None


def _documents(conn: sqlite3.Connection, pid: int, ids: list[int]) -> tuple[Document, ...]:
    corpus = dict.fromkeys(ids)
    for row in conn.execute(
        "SELECT story_id FROM feedback WHERE profile_id=? ORDER BY created_at DESC LIMIT 400",
        (pid,),
    ):
        corpus[row[0]] = None
    seeds = {
        row[0]
        for row in conn.execute(
            """
            SELECT DISTINCT si.story_id FROM profile_seeds p
            JOIN raw_items r ON r.entity_key='arxiv:' || p.arxiv_id
            JOIN story_items si ON si.raw_item_id=r.id WHERE p.profile_id=?
            """,
            (pid,),
        )
    }
    corpus.update(dict.fromkeys(sorted(seeds)))
    if not corpus:
        return ()
    labels = feedback.votes(conn, pid)
    marks = ",".join("?" for _ in corpus)
    rows = conn.execute(
        f"""
        SELECT s.id, coalesce(nullif(m.title_en, ''), s.title), s.title, u.read_at,
               (SELECT substr(r.text, 1, 8000)
                FROM story_items si JOIN raw_items r ON r.id=si.raw_item_id
                WHERE si.story_id=s.id ORDER BY length(r.text) DESC, r.id LIMIT 1)
        FROM stories s LEFT JOIN summaries m ON m.story_id=s.id
        LEFT JOIN user_state u ON u.story_id=s.id WHERE s.id IN ({marks}) ORDER BY s.id
        """,
        tuple(corpus),
    )
    return tuple(
        Document(
            row[0],
            row[1],
            f"{row[2]}\n{row[4] or ''}",
            labels.get(row[0], "seed" if row[0] in seeds else None),
            row[3] is not None,
        )
        for row in rows
    )


@lru_cache(maxsize=4)
def _estimate(
    documents: tuple[Document, ...],
    description: str,
    name: str,
    revision: int,
) -> dict[int, Relevance]:
    positives = [i for i, d in enumerate(documents) if d.label in {"like", "seed"}]
    negatives = [i for i, d in enumerate(documents) if d.label == "dislike"]
    if not documents or not (positives or negatives or description):
        return {}
    weak_pool = [i for i, d in enumerate(documents) if not d.label and not d.read]
    weak = random.Random(19).sample(weak_pool, min(len(weak_pool), 2 * len(positives), 60))
    vectorizer = TfidfVectorizer(ngram_range=(1, 2), max_features=20_000, sublinear_tf=True)
    try:
        matrix = vectorizer.fit_transform([d.text for d in documents])
    except ValueError:  # Nothing to tokenize.
        return {}
    description_vector = vectorizer.transform([description])
    matches = (matrix @ description_vector.T).toarray().ravel()
    similarities = (matrix @ matrix[positives].T).toarray() if positives else None
    fit = positives + negatives + weak
    probabilities = None
    if positives and (negatives or weak):
        model = LogisticRegression(max_iter=200, random_state=19)
        try:
            model.fit(
                matrix[fit],
                [1] * len(positives) + [0] * (len(negatives) + len(weak)),
                sample_weight=[1.0] * len(positives) + [1.2] * len(negatives) + [0.3] * len(weak),
            )
            probabilities = model.predict_proba(matrix)[:, 1]
        except ValueError:
            pass
    against = (matrix @ matrix[negatives].T).toarray() if negatives else None
    features = vectorizer.get_feature_names_out()
    output = {}
    for i, document in enumerate(documents):
        similarity = 0.0
        why = None
        if similarities is not None:
            peers = [
                (float(s), j) for s, j in zip(similarities[i], positives, strict=True) if j != i
            ]
            similarity, peer = max(peers, default=(0.0, -1))
            if similarity >= 0.15:
                evidence = "you liked" if documents[peer].label == "like" else "from your seeds"
                why = f"Similar to {documents[peer].title[:100]} {evidence}"
        match = float(matches[i])
        if why is None and match > 0:
            shared = matrix[i].multiply(description_vector).tocoo()
            terms = [
                str(features[j])
                for _, j in sorted(zip(shared.data, shared.col, strict=True), reverse=True)[:3]
            ]
            if terms:
                why = f"Matches {name}: {', '.join(terms)}"
        if probabilities is not None:
            value = float(probabilities[i])
        else:
            negative = float(against[i].max()) if against is not None else 0.0
            value = 0.5 + 0.35 * (max(match, similarity) - negative)
        if document.label == "like":
            value, why = 1.0, "You liked this in this profile"
        elif document.label == "dislike":
            value, why = 0.0, None
        output[document.story_id] = Relevance(value, why)
    return output


def relevance(conn: sqlite3.Connection, pid: int, ids: list[int]) -> dict[int, Relevance]:
    row = conn.execute(
        "SELECT description, name, revision FROM profiles WHERE id=?", (pid,)
    ).fetchone()
    if row is None:
        return {}
    docs = _documents(conn, pid, ids)
    return _estimate(docs, str(row[0]), str(row[1]), int(row[2]))


def order(
    ids: list[int],
    estimates: dict[int, Relevance],
    global_scores: Mapping[int, float],
) -> list[int]:
    if not estimates or not ids:
        return ids
    raw = sorted(estimates.get(sid, Relevance(0.5)).value for sid in ids)
    if raw[0] == raw[-1]:
        return ids
    n = len(ids)
    baseline = sorted(global_scores.get(sid, 0.0) for sid in ids)
    values = {}
    for sid in ids:
        relevance = estimates.get(sid, Relevance(0.5)).value
        percentile = (bisect_left(raw, relevance) + bisect_right(raw, relevance)) / (2 * n)
        base = global_scores.get(sid, 0.0)
        global_percentile = (bisect_left(baseline, base) + bisect_right(baseline, base)) / (2 * n)
        values[sid] = 0.8 * global_percentile + 0.2 * percentile
    return sorted(ids, key=values.__getitem__, reverse=True)


def session(conn: sqlite3.Connection, pid: int) -> dict[str, Any]:
    profile_id(conn, pid)
    ids = []
    if not conn.execute("SELECT 1 FROM rating_sessions WHERE profile_id=?", (pid,)).fetchone():
        voted = feedback.votes(conn, pid)
        candidates = [
            r[0]
            for r in conn.execute(
                "SELECT id FROM stories ORDER BY last_seen_at DESC, score DESC, id LIMIT 400"
            )
            if r[0] not in voted
        ]
        estimates = relevance(conn, pid, candidates)
        if estimates:
            candidates.sort(key=lambda sid: abs(estimates.get(sid, Relevance(0.5)).value - 0.5))
        else:
            random.Random(pid).shuffle(candidates)
        ids = candidates[:10]
    with transaction(conn):
        if ids:
            profile_id(conn, pid)
            conn.execute(
                "INSERT OR IGNORE INTO rating_sessions VALUES (?, ?, 0)",
                (pid, json.dumps(ids)),
            )
        return _rating_view(conn, pid)


def _rating_view(conn: sqlite3.Connection, pid: int) -> dict[str, Any]:
    row = conn.execute(
        "SELECT story_ids, position FROM rating_sessions WHERE profile_id=?",
        (pid,),
    ).fetchone()
    if row is None:
        return {"story": None, "position": 0, "total": 0}
    ids, position = json.loads(row[0]), int(row[1])
    for index in range(position, len(ids)):
        story = conn.execute(
            """
                SELECT s.id, coalesce(nullif(m.title_en, ''), s.title), m.intro
                FROM stories s LEFT JOIN summaries m ON m.story_id=s.id WHERE s.id=?
                """,
            (ids[index],),
        ).fetchone()
        if story is not None:
            conn.execute("UPDATE rating_sessions SET position=? WHERE profile_id=?", (index, pid))
            return {
                "story": {"id": story[0], "title": story[1], "intro": story[2]},
                "position": index + 1,
                "total": len(ids),
            }
    return {"story": None, "position": len(ids), "total": len(ids)}


def submit(
    conn: sqlite3.Connection,
    pid: int,
    story_id: int,
    choice: str,
    now: datetime,
) -> dict[str, Any]:
    if choice not in {"like", "dislike", "skip"}:
        raise ReaderError("Choose Like, Dislike or Skip.")
    with transaction(conn):
        profile_id(conn, pid)
        state = _rating_view(conn, pid)
        if state["story"] is None or state["story"]["id"] != story_id:
            return state
        if choice != "skip":
            feedback.set_feedback(conn, pid, story_id, choice, now)
        conn.execute(
            "UPDATE rating_sessions SET position=position+1 WHERE profile_id=?",
            (pid,),
        )
        return _rating_view(conn, pid)
