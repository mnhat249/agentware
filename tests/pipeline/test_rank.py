from __future__ import annotations

import math
from datetime import timedelta

from agentware.config import RankSettings
from agentware.models import StoryLabel
from agentware.pipeline.rank import compute, percentile, score
from agentware.store.repo import RankingRow
from tests.pipeline.conftest import NOW

W = RankSettings()


def row(story: int, source: str, kind: str, metric: float | None, hours_ago: float) -> RankingRow:
    return RankingRow(
        story_id=story,
        source_id=source,
        kind=kind,
        metric_value=metric,
        published_at=NOW - timedelta(hours=hours_ago),
        first_seen_at=NOW - timedelta(hours=hours_ago),
        importance=None,
    )


def test_score_formula() -> None:
    s = score(hot=1.0, n_sources=1, importance=3, age_hours=0, weights=W)
    assert math.isclose(s, (0.7 + 0.3 * 0.6) / 2**1.5)
    boosted = score(hot=1.0, n_sources=4, importance=3, age_hours=0, weights=W)
    assert math.isclose(boosted, s * (1 + 0.25 * math.log(4)))
    flat = score(hot=1.0, n_sources=1, importance=3, age_hours=100, weights=W, decay=False)
    assert math.isclose(flat, 0.88)


def test_new_single_source_vs_day_old_four_sources() -> None:
    new_one = score(hot=0.8, n_sources=1, importance=3, age_hours=1, weights=W)
    day_old = score(hot=0.8, n_sources=4, importance=3, age_hours=24, weights=W)
    assert new_one > day_old  # decay dominates within a day at gravity 1.5


def test_importance_is_only_thirty_percent() -> None:
    low = score(hot=0.2, n_sources=1, importance=5, age_hours=1, weights=W)
    high = score(hot=1.0, n_sources=1, importance=1, age_hours=1, weights=W)
    assert high > low


def test_percentile() -> None:
    assert percentile([1, 2, 3, 4], 4) == 1.0
    assert percentile([1, 2, 3, 4], 2) == 0.5
    assert percentile([], 3) == 0.0


def test_compute_uses_percentile_within_source_and_newest_mention() -> None:
    rows = [
        row(1, "hn", "hackernews", 500, 2),  # top of HN
        row(2, "hn", "hackernews", 50, 2),
        row(3, "gh", "github_search", 60, 2),  # top of GitHub despite fewer points than HN
        row(4, "blog", "rss", None, 2),  # no metric → no_metric_hot
        row(5, "gh", "github_search", 30, 300),  # old: newest mention 300 h ago
        row(5, "hn", "hackernews", 40, 1),  # ...but fresh on HN today
    ]
    ranked = {r.story_id: r for r in compute(rows, now=NOW, weights=W)}
    assert ranked[1].hot == 1.0 and ranked[3].hot == 1.0
    assert ranked[4].hot == W.no_metric_hot
    assert ranked[5].n_sources == 2 and ranked[5].age_hours == 1


def test_labels_top_five_and_twenty_percent() -> None:
    rows = [row(i, "hn", "hackernews", float(i), 2) for i in range(1, 41)]
    ranked = compute(rows, now=NOW, weights=W)
    labels = [r.label for r in ranked]
    assert labels[:2] == [StoryLabel.HOT, StoryLabel.HOT]
    assert labels[2:8] == [StoryLabel.NOTABLE] * 6
    assert set(labels[8:]) == {StoryLabel.NONE}
    assert ranked[0].story_id == 40
