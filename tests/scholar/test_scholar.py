"""Scholar layer: limiter on a fake clock, S2 / HF parsing, cache rules. No real network."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from agentware.safety.killswitch import KillSwitch
from agentware.scholar.limiter import RateLimiter
from agentware.scholar.models import normalize_arxiv_id, safe_https_url
from agentware.scholar.service import ScholarService
from agentware.store import papers
from agentware.tools.http import HttpGateway
from tests.conftest import FakeTrace

NOW = datetime(2026, 11, 30, 9, 0, tzinfo=UTC)

S2_ROWS = {
    "2611.00001": {
        "title": "Offline RL <b>at scale</b>",
        "abstract": "We study  offline RL.",
        "year": 2026,
        "venue": "NeurIPS",
        "tldr": {"model": "tldr@v2", "text": "Scales offline RL."},
        "citationCount": 12,
        "influentialCitationCount": 3,
        "citationStyles": {"bibtex": "@article{x,\n title={Offline RL}}"},
        "authors": [{"authorId": "1", "name": "Ada L."}, {"authorId": None, "name": "Bo K."}],
    },
    "2611.00002": None,  # S2 does not know it yet
}


class Fakes:
    """MockTransport handler that records calls and answers like S2 and Hugging Face."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []
        self.headers: list[dict[str, str]] = []
        self.s2_status = 200

    def __call__(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        self.calls.append((request.method, url))
        self.headers.append(dict(request.headers))
        if request.url.host == "api.semanticscholar.org":
            if self.s2_status != 200:
                return httpx.Response(self.s2_status, json={"message": "slow down"})
            ids = json.loads(request.content)["ids"]
            return httpx.Response(200, json=[S2_ROWS.get(i.removeprefix("arXiv:")) for i in ids])
        if "/api/papers/2611.00001" in url:
            return httpx.Response(200, json={"githubRepo": "https://github.com/ada/offline-rl"})
        if "/api/models" in url:
            return httpx.Response(200, json=[{"id": "ada/orl-7b"}, {"id": "../evil"}])
        if "/api/datasets" in url:
            return httpx.Response(200, json=[{"id": "ada/orl-data"}])
        return httpx.Response(404, json={"error": "not found"})


@pytest.fixture
def fakes() -> Fakes:
    return Fakes()


def service(db: sqlite3.Connection, fakes: Fakes, tmp_path: Path, **kw: object) -> ScholarService:
    http = HttpGateway(
        killswitch=KillSwitch(tmp_path / "STOP"),
        trace=FakeTrace(),
        transport=httpx.MockTransport(fakes),
        sleep=lambda _s: None,
        rng=lambda: 0.5,
        clock=lambda: NOW,
    )
    return ScholarService(
        http,
        api_key="k-test",
        clock=lambda: NOW,
        sleep=lambda _s: None,
        **kw,  # type: ignore[arg-type]
    )


def add_arxiv_items(db: sqlite3.Connection) -> None:
    from agentware.models import Story
    from agentware.store import repo
    from tests.pipeline.conftest import make_item, register, store

    register(db, {"arxiv": "arxiv"})
    for n, arxiv_id in enumerate(("2611.00001", "2611.00002"), start=1):
        [item] = store(
            db,
            [
                make_item(
                    "arxiv", arxiv_id, f"Paper {n}", f"https://arxiv.org/abs/{arxiv_id}", now=NOW
                )
            ],
        )
        db.execute(
            "UPDATE raw_items SET entity_key = ? WHERE id = ?", (f"arxiv:{arxiv_id}", item.id)
        )
        sid = repo.create_story(db, Story(title=f"Paper {n}", first_seen_at=NOW, last_seen_at=NOW))
        repo.attach_item_to_story(db, sid, item.id or 0, seen_at=NOW)
    db.commit()


def test_limiter_waits_the_gap_on_a_fake_clock() -> None:
    now = [100.0]
    slept: list[float] = []

    def sleep(s: float) -> None:
        slept.append(s)
        now[0] += s

    limiter = RateLimiter(1.0, clock=lambda: now[0], sleep=sleep)
    assert limiter.wait() == 0  # first request goes at once
    now[0] += 0.25
    assert limiter.wait() == pytest.approx(0.75)
    now[0] += 5
    assert limiter.wait() == 0  # a long pause needs no wait
    assert slept == [pytest.approx(0.75)]


def test_ids_and_urls_are_checked() -> None:
    assert normalize_arxiv_id("arXiv:2401.01234v3") == "2401.01234"
    assert normalize_arxiv_id("https://evil.example") is None
    assert safe_https_url("javascript:alert(1)") is None
    assert safe_https_url("http://x.example") is None
    assert safe_https_url("https://github.com/a/b") == "https://github.com/a/b"


def test_sync_stores_metadata_links_and_caches_misses(
    db: sqlite3.Connection, fakes: Fakes, tmp_path: Path
) -> None:
    add_arxiv_items(db)
    result = service(db, fakes, tmp_path).sync()
    assert (result.found, result.missing, result.hf_linked, result.problems) == (1, 1, 1, [])

    meta = papers.get_paper(db, "2611.00001")
    assert meta is not None and meta.story_id is not None
    assert meta.title == "Offline RL <b>at scale</b>"  # stored as text, the UI renders it as text
    assert meta.authors == ["Ada L.", "Bo K."] and meta.tldr == "Scales offline RL."
    assert meta.citation_count == 12 and meta.influential_count == 3 and meta.year == 2026
    assert meta.bibtex and meta.bibtex.startswith("@article")
    assert meta.code_url == "https://github.com/ada/offline-rl"
    assert [m.url for m in meta.models] == [
        "https://huggingface.co/ada/orl-7b"
    ]  # "../evil" dropped
    assert [d.url for d in meta.datasets] == ["https://huggingface.co/datasets/ada/orl-data"]
    miss = papers.get_paper(db, "2611.00002")
    assert miss is not None and miss.title == "" and miss.not_found_until == NOW + papers.MISS_TTL
    assert papers.count_papers(db) == 1
    assert db.execute("SELECT COUNT(*) FROM paper_authors").fetchone()[0] == 2

    # The API key travels in a header only; nothing else is sent to S2 besides the ids.
    s2 = [h for (m, u), h in zip(fakes.calls, fakes.headers, strict=True) if m == "POST"]
    assert s2 and s2[0]["x-api-key"] == "k-test"

    # Second run right away: fresh data and a cached miss -> no API call at all.
    fakes.calls.clear()
    again = service(db, fakes, tmp_path).sync()
    assert (again.found, again.missing) == (0, 0) and fakes.calls == []


def test_counts_refresh_after_three_days_but_static_fields_stay(
    db: sqlite3.Connection, fakes: Fakes, tmp_path: Path
) -> None:
    add_arxiv_items(db)
    service(db, fakes, tmp_path).sync()
    S2_ROWS["2611.00001"]["citationCount"] = 40  # type: ignore[index]
    S2_ROWS["2611.00001"]["tldr"] = None  # type: ignore[index]
    try:
        later = NOW + timedelta(days=4)
        fakes.calls.clear()
        svc = service(db, fakes, tmp_path)
        svc._clock = lambda: later
        result = svc.sync()
    finally:
        S2_ROWS["2611.00001"]["citationCount"] = 12  # type: ignore[index]
        S2_ROWS["2611.00001"]["tldr"] = {"model": "tldr@v2", "text": "Scales offline RL."}  # type: ignore[index]
    assert result.found == 1 and result.missing == 1  # the cached miss expired too
    meta = papers.get_paper(db, "2611.00001")
    assert meta is not None and meta.citation_count == 40 and meta.refreshed_at == later
    assert meta.tldr == "Scales offline RL."  # a missing new value never erases an old one
    # Links are fetched once per paper: the refresh made no Hugging Face call for it.
    assert not [u for m, u in fakes.calls if "huggingface" in u and "2611.00001" in u]


def test_rate_limited_s2_is_reported_not_raised_and_retried_later(
    db: sqlite3.Connection, fakes: Fakes, tmp_path: Path
) -> None:
    add_arxiv_items(db)
    fakes.s2_status = 429
    result = service(db, fakes, tmp_path).sync()
    assert result.found == 0 and result.problems == ["Semantic Scholar answered 429"]
    assert papers.count_papers(db) == 0
    fakes.s2_status = 200
    assert service(db, fakes, tmp_path).sync().found == 1  # same papers, next run


def test_limiter_spaces_the_s2_batches(
    db: sqlite3.Connection, fakes: Fakes, tmp_path: Path
) -> None:
    now = [0.0]
    sleeps: list[float] = []

    def sleep(s: float) -> None:
        sleeps.append(s)
        now[0] += s

    limiter = RateLimiter(1.0, clock=lambda: now[0], sleep=sleep)
    add_arxiv_items(db)
    service(
        db,
        fakes,
        tmp_path,
        s2_limiter=limiter,
        hf_limiter=RateLimiter(0, clock=lambda: now[0], sleep=sleep),
    ).sync()
    assert sleeps == []  # one batch -> no waiting; the gap only applies between requests
    limiter.wait()
    assert sleeps and sleeps[0] == pytest.approx(1.0)
