from __future__ import annotations

from datetime import timedelta

import pytest

from agentware.models import DropReason, RawItem
from agentware.pipeline.filter import JunkFilter, Relevance, Verdict, is_ai_only
from tests.pipeline.conftest import NOW, make_item

F = JunkFilter()


def no_velocity(_item: RawItem) -> float | None:
    return None


def check(item: RawItem, kind: str, velocity=no_velocity, now=NOW):  # type: ignore[no-untyped-def]
    return F.check(item, kind=kind, now=now, velocity=velocity)


@pytest.mark.parametrize(
    ("title", "reason"),
    [
        ("Free course on LLMs", DropReason.COURSE),
        ("We're hiring ML engineers", DropReason.HIRING),
        ("Join our webinar on RAG", DropReason.WEBINAR),
        ("Giveaway: win a free GPU", DropReason.GIVEAWAY),
        ("Black Friday: 40% off LLM tools", DropReason.AD),
        ("tool-x64: Standalone Windows 11 x64 portable build of ComfyUI", DropReason.SPAM),
    ],
)
def test_junk_rules(title: str, reason: DropReason) -> None:
    result = check(make_item("hn", "1", title, metric_value=999), "hackernews")
    assert result.verdict is Verdict.DROP and result.reason is reason and result.rule


def test_course_rule_respects_word_boundaries() -> None:
    result = check(
        make_item("hn", "1", "A course of training for LLMs", metric_value=99), "hackernews"
    )
    assert result.verdict is Verdict.KEEP


def test_off_topic_and_ambiguous_on_general_sources() -> None:
    off = check(make_item("hn", "1", "The best pizza in Naples", metric_value=500), "hackernews")
    assert off.verdict is Verdict.DROP and off.reason is DropReason.OFF_TOPIC
    amb = check(
        make_item("hn", "2", "Nvidia cuts gaming GPU supply", metric_value=99), "hackernews"
    )
    assert amb.verdict is Verdict.KEEP and amb.relevance is Relevance.AMBIGUOUS


def test_ai_only_sources_skip_the_allowlist() -> None:
    assert is_ai_only("rss:deepmind", "rss") and is_ai_only("hfp", "hf_papers")
    assert not is_ai_only("rss:custom:x", "rss") and not is_ai_only("hn", "hackernews")
    result = check(make_item("rss:deepmind", "1", "Spring update from our team"), "rss")
    assert result.verdict is Verdict.KEEP


@pytest.mark.parametrize(
    ("kind", "metric", "passes"),
    [
        ("hackernews", 20, True),
        ("hackernews", 19, False),
        ("hf_papers", 5, True),
        ("hf_papers", 4, False),
        ("hf_models", 20, True),
        ("hf_models", 19, False),
        ("bluesky", 30, True),
        ("bluesky", 29, False),
        ("github_search", 50, True),
        ("github_search", 49, False),
        ("rss", None, True),
        ("github_releases", None, True),
    ],
)
def test_popularity_gates(kind: str, metric: float | None, passes: bool) -> None:
    result = check(make_item("s", "1", "New LLM thing", metric_value=metric), kind)
    assert (result.verdict is Verdict.KEEP) is passes
    if not passes:
        assert result.verdict is Verdict.PROBATION
        assert result.probation_until == NOW + timedelta(hours=72)


def test_github_star_velocity_passes_the_gate() -> None:
    item = make_item("gh", "1", "o/r: an LLM tool", metric_value=30)
    assert check(item, "github_search", velocity=lambda _i: 25).verdict is Verdict.KEEP
    assert check(item, "github_search", velocity=lambda _i: 24).verdict is Verdict.PROBATION


def test_promoted_while_on_probation() -> None:
    item = make_item(
        "hn",
        "1",
        "An LLM story",
        metric_value=50,
        drop_reason=DropReason.LOW_POPULARITY,
        probation_until=NOW + timedelta(hours=10),
    )
    assert check(item, "hackernews").verdict is Verdict.PROMOTED


def test_probation_over_means_dropped() -> None:
    expired = NOW - timedelta(hours=1)
    still_low = make_item(
        "hn", "1", "An LLM story", metric_value=5,
        drop_reason=DropReason.LOW_POPULARITY, probation_until=expired,
    )  # fmt: skip
    result = check(still_low, "hackernews")
    assert result.verdict is Verdict.DROP and result.reason is DropReason.LOW_POPULARITY
    late = make_item(
        "hn", "1", "An LLM story", metric_value=500,
        drop_reason=DropReason.LOW_POPULARITY, probation_until=expired,
    )  # fmt: skip
    assert check(late, "hackernews").verdict is Verdict.DROP


def test_corroborating_item_skips_allowlist_and_gate_but_not_junk() -> None:
    plain = make_item("hn", "1", "Sparse Mixture of Vision Experts (paper)", metric_value=3)
    assert F.check(plain, kind="hackernews", now=NOW, velocity=no_velocity).verdict is Verdict.DROP
    known = F.check(plain, kind="hackernews", now=NOW, velocity=no_velocity, corroborates=True)
    assert known.verdict is Verdict.KEEP
    junky = make_item("hn", "2", "Free course on this paper", metric_value=300)
    result = F.check(junky, kind="hackernews", now=NOW, velocity=no_velocity, corroborates=True)
    assert result.verdict is Verdict.DROP and result.reason is DropReason.COURSE


def test_junk_never_goes_on_probation() -> None:
    result = check(make_item("hn", "1", "Free course on LLMs", metric_value=1), "hackernews")
    assert result.verdict is Verdict.DROP and result.reason is DropReason.COURSE
