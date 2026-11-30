"""Ranking and Hot / Notable labels (S03 T04).

    hot      = percentile_within_source(log1p(metric))      # 0..1, best item of the story
    boost    = 1 + 0.25 * ln(n_sources)
    quality  = 0.7 * hot + 0.3 * (importance / 5)            # importance from S04, default 3
    score    = quality * boost / (age_hours + 2) ** 1.5
    label    = hot: top 5 % of the last 7 days · notable: top 20 % · else none

Stories known only from arXiv are not labelled and are not counted for those shares:
a hundred papers a fetch would otherwise multiply the Hot news (and the toasts).

``age_hours`` counts from the newest mention of the story (its latest published item), so a
week-old repo that is on Hacker News today counts as fresh news. The model's importance is
only 30 % of quality, so a story cannot push itself to the top by claiming to be important.
"""

from __future__ import annotations

import bisect
import math
import sqlite3
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from agentware.config import RankSettings
from agentware.models import StoryLabel
from agentware.store import repo
from agentware.store.repo import RankingRow

WINDOW = timedelta(days=7)
PAPER_KIND = "arxiv"
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def score(
    *,
    hot: float,
    n_sources: int,
    importance: float,
    age_hours: float,
    weights: RankSettings,
    decay: bool = True,
) -> float:
    boost = 1 + weights.source_boost * math.log(max(1, n_sources))
    quality = weights.hot_weight * hot + weights.importance_weight * (importance / 5)
    if not decay:
        return quality * boost
    decay_factor = float((max(0.0, age_hours) + weights.age_offset_hours) ** weights.decay_exponent)
    return quality * boost / decay_factor


@dataclass(frozen=True)
class Ranked:
    story_id: int
    score: float
    score_no_decay: float
    hot: float
    n_sources: int
    age_hours: float
    label: StoryLabel
    paper_only: bool = False


def _percentiles(rows: list[RankingRow]) -> dict[str, list[float]]:
    values: dict[str, list[float]] = defaultdict(list)
    for row in rows:
        if row.metric_value is not None:
            values[row.kind].append(math.log1p(max(0.0, row.metric_value)))
    return {kind: sorted(v) for kind, v in values.items()}


def percentile(sorted_values: list[float], value: float) -> float:
    """Share of values ≤ ``value`` (0..1)."""
    if not sorted_values:
        return 0.0
    return bisect.bisect_right(sorted_values, value) / len(sorted_values)


def compute(rows: list[RankingRow], *, now: datetime, weights: RankSettings) -> list[Ranked]:
    dist = _percentiles(rows)
    by_story: dict[int, list[RankingRow]] = defaultdict(list)
    for row in rows:
        by_story[row.story_id].append(row)
    scored: list[tuple[int, float, float, float, int, float]] = []
    for story_id, items in by_story.items():
        hot = 0.0
        for row in items:
            if row.metric_value is None:
                item_hot = weights.no_metric_hot
            else:
                item_hot = percentile(
                    dist.get(row.kind, []), math.log1p(max(0.0, row.metric_value))
                )
            hot = max(hot, item_hot)
        n_sources = len({row.source_id for row in items})
        dates = [row.published_at for row in items if row.published_at is not None]
        newest = max(dates) if dates else items[0].first_seen_at
        newest = min(newest, now)
        age_hours = (now - newest).total_seconds() / 3600
        importance = float(items[0].importance or weights.default_importance)
        s = score(
            hot=hot,
            n_sources=n_sources,
            importance=importance,
            age_hours=age_hours,
            weights=weights,
        )
        s_flat = score(
            hot=hot,
            n_sources=n_sources,
            importance=importance,
            age_hours=age_hours,
            weights=weights,
            decay=False,
        )
        scored.append((story_id, s, s_flat, hot, n_sources, age_hours))

    scored.sort(key=lambda t: (-t[1], t[0]))
    papers = {
        story_id
        for story_id, items in by_story.items()
        if all(row.kind == PAPER_KIND for row in items)
    }
    n = len(scored) - len(papers)
    n_hot = math.ceil(n * weights.hot_top_fraction) if n else 0
    n_notable = math.ceil(n * weights.notable_top_fraction) if n else 0
    out: list[Ranked] = []
    position = 0  # among the stories that can be labelled
    for sid, s, s_flat, hot, n_src, age in scored:
        paper_only = sid in papers
        label = StoryLabel.NONE
        if not paper_only:
            if s > 0 and position < n_hot:
                label = StoryLabel.HOT
            elif s > 0 and position < n_notable:
                label = StoryLabel.NOTABLE
            position += 1
        out.append(Ranked(sid, s, s_flat, hot, n_src, age, label, paper_only))
    return out


def rank_stories(conn: sqlite3.Connection, *, now: datetime, weights: RankSettings) -> list[Ranked]:
    """Score and label every story seen in the last 7 days, and store score + label."""
    since = now - WINDOW
    ranked = compute(repo.ranking_rows(conn, since=since), now=now, weights=weights)
    ranked_ids = {r.story_id for r in ranked}
    # Stories that left the 7-day window keep their score but lose a stale Hot/Notable.
    stale = [
        (s.id, s.score, StoryLabel.NONE)
        for s in repo.stories_seen_since(conn, since=_EPOCH)
        if s.id is not None
        and s.id not in ranked_ids
        and s.last_seen_at < since
        and s.label is not StoryLabel.NONE
    ]
    repo.update_story_rank(conn, [(r.story_id, r.score, r.label) for r in ranked] + stale)
    return ranked
