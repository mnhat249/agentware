"""Research threads, followed authors, citation links, scoop watch. No network."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest

from agentware.models import Story
from agentware.safety.killswitch import KillSwitch
from agentware.scholar.graph import GraphClient
from agentware.scholar.limiter import RateLimiter
from agentware.scholar.models import PaperMeta
from agentware.store import papers, repo
from agentware.store import threads as store
from agentware.threads.match import build_query, rank_stories
from agentware.threads.service import (
    ThreadError,
    ThreadService,
    parse_paper_ref,
    refresh_links,
)
from agentware.tools.http import HttpGateway
from tests.conftest import FakeTrace

NOW = datetime(2026, 11, 30, 9, 0, tzinfo=UTC)

SEED_A = "Offline reinforcement learning with conservative value functions at scale"
SEED_B = "Conservative Q-learning for offline reinforcement learning benchmarks"


def story(db: sqlite3.Connection, title: str, *, days_ago: float = 1, text: str = "") -> int:
    seen = NOW - timedelta(days=days_ago)
    sid = repo.create_story(db, Story(title=title, first_seen_at=seen, last_seen_at=seen))
    if text:
        from tests.pipeline.conftest import make_item, register
        from tests.pipeline.conftest import store as store_items

        register(db, {"hn": "hackernews"})
        [item] = store_items(db, [make_item("hn", f"x{sid}", title, now=seen, text=text)])
        repo.attach_item_to_story(db, sid, item.id or 0, seen_at=seen)
    return sid


def paper(db: sqlite3.Connection, arxiv_id: str, title: str, **kw: Any) -> None:
    papers.upsert_paper(
        db, PaperMeta(arxiv_id=arxiv_id, title=title, abstract=title + ". " + title, **kw), NOW
    )


def svc(db: sqlite3.Connection, now: datetime = NOW) -> ThreadService:
    return ThreadService(db, lambda: now)


# --- references and matching --------------------------------------------------------------


def test_paper_refs_accept_ids_and_links_only() -> None:
    assert parse_paper_ref("2401.01234v2") == "2401.01234"
    assert parse_paper_ref("https://arxiv.org/abs/2401.01234v3") == "2401.01234"
    assert parse_paper_ref("https://arxiv.org/pdf/2401.01234") == "2401.01234"
    assert parse_paper_ref("https://evil.example/2401.01234") is None
    assert parse_paper_ref("hello") is None


def test_matching_is_local_deterministic_and_ranks_the_relevant_story_first() -> None:
    query = build_query(["offline RL"], [SEED_A, SEED_B])
    stories = [
        {"id": 1, "title": "Pizza ovens compared", "text": "", "intro": ""},
        {
            "id": 2,
            "title": "A new offline reinforcement learning benchmark",
            "text": "conservative value",
            "intro": "",
        },
        {
            "id": 3,
            "title": "Offline RL tricks",
            "text": "reinforcement learning offline",
            "intro": "",
        },
        {"id": 4, "title": "Reinforcement of concrete", "text": "", "intro": ""},
    ]
    ranked = [s["id"] for s, _ in rank_stories(query, stories)]
    assert ranked[0] in (2, 3) and set(ranked) == {2, 3}  # one shared word is not a match
    assert ranked == [s["id"] for s, _ in rank_stories(query, stories)]
    assert rank_stories({}, stories) == [] and rank_stories(query, [], exclude=None) == []


def test_thread_timeline_and_new_since_last_look(db: sqlite3.Connection) -> None:
    paper(db, "2611.00001", SEED_A)
    paper(db, "2611.00002", SEED_B)
    old = story(db, "Offline reinforcement learning with conservative critics", days_ago=3)
    before = story(db, "Scaling offline reinforcement learning value functions", days_ago=0.1)
    story(db, "Gardening tips for spring", days_ago=0.1)
    tid = svc(db).create(
        "Efficient RL", ["offline RL"], ["2611.00001", "arxiv.org/abs/2611.00002v2"]
    )

    [row] = svc(db).summary()
    assert row["name"] == "Efficient RL" and row["papers"] == 2 and row["total"] == 2
    assert row["new"] == 0  # a fresh thread starts with what already exists marked as seen

    # A matching story arrives after the thread was made, and an unrelated one too.
    later = story(db, "Another offline reinforcement learning value function study", days_ago=-0.05)
    story(db, "Pizza ovens compared", days_ago=-0.05)
    soon = NOW + timedelta(hours=2)
    assert svc(db, soon).summary()[0]["new"] == 1
    view = svc(db, soon).open(tid)
    assert view is not None
    assert {t["id"]: t["is_new"] for t in view["timeline"]} == {
        old: False,
        before: False,
        later: True,
    }
    assert svc(db, soon + timedelta(hours=1)).summary()[0]["new"] == 0  # looked at it


def test_new_since_survives_a_restart(db: sqlite3.Connection, tmp_path: Path) -> None:
    paper(db, "2611.00001", SEED_A)
    tid = svc(db).create("T", ["offline RL"], ["2611.00001"])
    story(db, "Offline reinforcement learning value functions", days_ago=-0.1)
    assert svc(db, NOW + timedelta(hours=3)).summary()[0]["new"] == 1
    svc(db, NOW + timedelta(hours=3)).open(tid)
    from agentware.store import connect

    reopened = connect()  # a new connection to the same file, like a restart
    try:
        assert ThreadService(reopened, lambda: NOW + timedelta(hours=4)).summary()[0]["new"] == 0
    finally:
        reopened.close()


def test_thread_input_is_checked(db: sqlite3.Connection) -> None:
    with pytest.raises(ThreadError):
        svc(db).create("  ", [], [])
    with pytest.raises(ThreadError):
        svc(db).create("T", [], ["not-a-paper"])
    tid = svc(db).create("T" * 200, ["a" * 100] * 20, [])
    t = svc(db).open(tid)
    assert t is not None and len(t["name"]) == 80 and len(t["keywords"]) == 8
    with pytest.raises(ThreadError):
        svc(db).add_paper(9999, "2611.00001")
    svc(db).delete(tid)
    assert svc(db).open(tid) is None


def test_thread_papers_are_looked_up_even_if_never_collected(db: sqlite3.Connection) -> None:
    tid = svc(db).create("T", [], ["2611.00077"])
    assert ("2611.00077", None) in papers.papers_to_sync(db, NOW)
    paper(db, "2611.00077", "Now known")
    assert ("2611.00077", None) not in papers.papers_to_sync(db, NOW)
    assert store.thread_papers(db, tid)[0]["title"] == "Now known"


# --- followed authors -------------------------------------------------------------------------


def test_followed_authors_see_only_papers_found_after_following(db: sqlite3.Connection) -> None:
    paper(db, "2611.00001", "Before following", authors=["Ada L."], author_ids=["A1"])
    s = svc(db, NOW + timedelta(days=1))
    s.set_following("A1", "Ada L.", True)
    papers.upsert_paper(
        db,
        PaperMeta(
            arxiv_id="2611.00002",
            title="After following",
            authors=["Ada L.", "Bo K."],
            author_ids=["A1", "B2"],
        ),
        NOW + timedelta(days=2),
    )
    got = s.followed()
    assert [a["name"] for a in got["authors"]] == ["Ada L."]
    assert [p["title"] for p in got["papers"]] == ["After following"]
    assert got["papers"][0]["who"] == ["Ada L."]
    assert [(a["id"], a["followed"]) for a in s.neighbors("2611.00002")["authors"]] == [
        ("A1", True),
        ("B2", False),
    ]
    s.set_following("A1", "Ada L.", False)
    assert s.followed() == {"authors": [], "papers": []}


# --- citation graph -------------------------------------------------------------------------------


def edges(node: str, rows: list[tuple[str | None, str, int, bool]]) -> dict[str, Any]:
    return {
        "data": [
            {
                "isInfluential": inf,
                node: {"title": t, "year": y, "externalIds": {"ArXiv": a} if a else {}},
            }
            for a, t, y, inf in rows
        ]
    }


class Graph:
    def __init__(self) -> None:
        self.calls: list[str] = []
        self.status = 200

    def __call__(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        self.calls.append(url)
        if self.status != 200:
            return httpx.Response(self.status, json={})
        paper_id = url.split("arXiv:")[1].split("/")[0]
        if "/references" in url:
            return httpx.Response(
                200,
                json=edges(
                    "citedPaper",
                    [("2501.00001", "Old base", 2025, True), (None, "No arXiv id", 2024, False)],
                ),
            )
        # Both seeds are cited by 2611.50000; only one by 2611.60000.
        rows = [("2611.50000", "Cites both", 2026, True)]
        if paper_id == "2611.00001":
            rows.append(("2611.60000", "Cites one", 2026, False))
        return httpx.Response(200, json=edges("citingPaper", rows))


def graph_client(handler: Graph, tmp_path: Path) -> GraphClient:
    http = HttpGateway(
        killswitch=KillSwitch(tmp_path / "STOP"),
        trace=FakeTrace(),
        transport=httpx.MockTransport(handler),
        sleep=lambda _s: None,
        rng=lambda: 0.5,
        clock=lambda: NOW,
    )
    return GraphClient(http, RateLimiter(0, sleep=lambda _s: None), api_key="k")


def test_links_are_fetched_cached_and_feed_neighbours_and_scoops(
    db: sqlite3.Connection, tmp_path: Path
) -> None:
    paper(db, "2611.00001", SEED_A)
    paper(db, "2611.00002", SEED_B)
    tid = svc(db).create("T", [], ["2611.00001", "2611.00002"])
    handler = Graph()
    result = refresh_links(db, graph_client(handler, tmp_path), NOW)
    assert result.papers == 2 and result.problems == []

    nb = svc(db).neighbors("2611.00001")
    assert [(n["arxiv_id"], n["influential"]) for n in nb["earlier"]] == [
        ("2501.00001", True)
    ]  # no-id paper skipped
    assert {n["arxiv_id"] for n in nb["later"]} == {"2611.50000", "2611.60000"}
    view = svc(db).open(tid, mark_seen=False)
    assert view is not None
    assert [(s["arxiv_id"], s["cites"]) for s in view["scoops"]] == [
        ("2611.50000", 2)
    ]  # cites >= 2 seeds

    # Cached for a week: no calls the second time; after a week they are fetched again.
    handler.calls.clear()
    assert refresh_links(db, graph_client(handler, tmp_path), NOW + timedelta(days=1)).papers == 0
    assert handler.calls == []
    assert refresh_links(db, graph_client(handler, tmp_path), NOW + timedelta(days=8)).papers == 2


def test_graph_problems_stop_the_step_without_raising(
    db: sqlite3.Connection, tmp_path: Path
) -> None:
    svc(db).create("T", [], ["2611.00001", "2611.00002"])
    handler = Graph()
    handler.status = 429
    result = refresh_links(db, graph_client(handler, tmp_path), NOW)
    assert result.papers == 0 and result.problems == ["Semantic Scholar answered 429"]
    assert len(handler.calls) <= 2  # stopped at the first problem
    handler.status = 404  # S2 does not know the paper: an empty answer, not an error
    assert refresh_links(db, graph_client(handler, tmp_path), NOW).papers == 2


def test_egress_for_graph_is_get_only() -> None:
    from agentware.safety.egress import denial_reason

    url = "https://api.semanticscholar.org/graph/v1/paper/arXiv:2611.00001/citations"
    assert denial_reason("GET", url) is None
    assert json.dumps(denial_reason("DELETE", url))
