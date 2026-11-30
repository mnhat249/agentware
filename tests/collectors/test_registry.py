from __future__ import annotations

import sqlite3
from datetime import timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest

from agentware.collectors.base import CollectContext, SourceConfig
from agentware.collectors.registry import (
    FeedConfigError,
    Registry,
    breaker_pause,
    default_collectors,
    load_sources,
)
from agentware.models import RawItem, SourceState
from agentware.safety.killswitch import KillSwitch, KillSwitchTriggered
from agentware.store import repo
from agentware.tools.http import HttpGateway, HttpTimeoutError, RateLimitedError
from tests.collectors.conftest import NOW
from tests.conftest import FakeTrace


class FakeCollector:
    """Returns items, or raises, as told; records how often it ran."""

    def __init__(self, kind: str = "fake") -> None:
        self.kind = kind
        self.calls = 0
        self.error: Exception | None = None
        self.notes: list[str] = []
        self.metric: tuple[str, float] | None = None

    def fetch(self, ctx: CollectContext) -> list[RawItem]:
        self.calls += 1
        if self.error is not None:
            raise self.error
        for note in self.notes:
            ctx.note(note)
        metric_name, metric_value = self.metric or (None, None)
        return [
            RawItem(
                source_id=ctx.config.id,
                external_id=f"{ctx.config.id}-1",
                url=f"https://example.com/{ctx.config.id}",
                entity_key=f"gh:o/{ctx.config.id}",
                title="Item",
                fetched_at=ctx.now,
                metric_name=metric_name,
                metric_value=metric_value,
            )
        ]


def source(sid: str, **kw: Any) -> SourceConfig:
    return SourceConfig(id=sid, kind="fake", name=sid, **kw)


@pytest.fixture
def ks(tmp_path: Path) -> KillSwitch:
    return KillSwitch(tmp_path / "STOP")


@pytest.fixture
def gateway(ks: KillSwitch) -> HttpGateway:
    return HttpGateway(killswitch=ks, transport=httpx.MockTransport(lambda r: httpx.Response(200)))


def run(
    conn: sqlite3.Connection,
    sources: list[SourceConfig],
    collector: FakeCollector,
    gateway: HttpGateway,
    ks: KillSwitch,
    trace: FakeTrace,
    *,
    now: Any = NOW,
    force: bool = False,
) -> Any:
    registry = Registry(conn, sources, {"fake": collector})
    return registry.collect_all(http=gateway, trace=trace, killswitch=ks, now=now, force=force)


# --- config -------------------------------------------------------------------------


def test_packaged_feeds_load_and_every_kind_has_a_collector() -> None:
    sources = load_sources()
    kinds = {s.kind for s in sources}
    assert kinds <= set(default_collectors())
    assert {"github_search", "hf_papers", "hf_models", "hackernews", "rss", "bluesky"} <= kinds
    ids = [s.id for s in sources]
    assert len(ids) == len(set(ids))
    ainews = next(s for s in sources if s.id == "rss:ainews")
    assert ainews.opt("title_prefix") == "[AINews]" and ainews.opt("max_age_days") == 7
    assert next(s for s in sources if s.id == "rss:openai").interval_min == 180


def test_user_custom_feeds_are_added(tmp_path: Path) -> None:
    user = tmp_path / "feeds.toml"
    user.write_text(
        '[[custom_rss]]\nid = "mine"\nname = "My feed"\nurl = "https://e.com/f.xml"\n',
        encoding="utf-8",
    )
    custom = next(s for s in load_sources(user) if s.id == "rss:custom:mine")
    assert custom.kind == "rss" and custom.opt("url") == "https://e.com/f.xml"


def test_user_feeds_file_with_bom(tmp_path: Path) -> None:
    user = tmp_path / "feeds.toml"
    user.write_bytes(b'\xef\xbb\xbf[[custom_rss]]\nid = "bom"\nurl = "https://e.com/f.xml"\n')
    assert any(s.id == "rss:custom:bom" for s in load_sources(user))


def _custom_ids(user: Path) -> tuple[set[str], list[str]]:
    loaded = load_sources(user)
    return {s.id for s in loaded if s.id.startswith("rss:custom:")}, loaded.warnings


def _write(user: Path, *tables: list[str]) -> None:
    """Write a feeds file: each table is a list of lines (the first is the header)."""
    user.write_text("\n".join("\n".join(t) for t in tables) + "\n", encoding="utf-8")


def test_bad_custom_entry_is_skipped_others_load(tmp_path: Path) -> None:
    user = tmp_path / "feeds.toml"
    _write(
        user,
        ["[[custom_rss]]", "name = 'no id'", "url = 'https://e.com/a.xml'"],
        ["[[custom_rss]]", "id = 'good'", "url = 'https://e.com/g.xml'"],
        ["[[custom_rss]]", "id = 'badscheme'", "url = 'ftp://e.com/x'"],
        ["[[custom_rss]]", "id = 'nourl'", "url = 'not a url'"],
    )
    ids, warnings = _custom_ids(user)
    assert ids == {"rss:custom:good"}
    assert len(warnings) == 3 and "missing 'id'" in warnings[0]
    assert str(tmp_path) not in " ".join(warnings)


@pytest.mark.parametrize("interval", ["0", "-5", "'abc'", "1.5", "true"])
def test_bad_custom_interval_is_skipped(tmp_path: Path, interval: str) -> None:
    user = tmp_path / "feeds.toml"
    _write(
        user,
        [
            "[[custom_rss]]",
            "id = 'bad'",
            "url = 'https://e.com/b.xml'",
            f"interval_min = {interval}",
        ],
        ["[[custom_rss]]", "id = 'ok'", "url = 'https://e.com/o.xml'", "interval_min = 15"],
    )
    ids, warnings = _custom_ids(user)
    assert ids == {"rss:custom:ok"} and "interval_min" in warnings[0]
    assert next(s for s in load_sources(user) if s.id == "rss:custom:ok").interval_min == 15


def test_duplicate_custom_id_keeps_first(tmp_path: Path) -> None:
    user = tmp_path / "feeds.toml"
    _write(
        user,
        ["[[custom_rss]]", "id = 'a'", "url = 'https://e.com/1.xml'"],
        ["[[custom_rss]]", "id = 'a'", "url = 'https://e.com/2.xml'"],
    )
    loaded = load_sources(user)
    mine = [s for s in loaded if s.id == "rss:custom:a"]
    assert len(mine) == 1 and mine[0].opt("url") == "https://e.com/1.xml"
    assert "duplicate id" in loaded.warnings[0]


def test_bad_custom_defaults_interval_ignored(tmp_path: Path) -> None:
    user = tmp_path / "feeds.toml"
    _write(
        user,
        ["[defaults]", "interval_min = 'abc'"],
        ["[[custom_rss]]", "id = 'a'", "url = 'https://e.com/1.xml'"],
    )
    ids, warnings = _custom_ids(user)
    assert ids == {"rss:custom:a"} and "defaults.interval_min" in warnings[0]


def test_user_toml_syntax_error_falls_back_to_packaged_sources(tmp_path: Path) -> None:
    user = tmp_path / "feeds.toml"
    user.write_text("[[custom_rss", encoding="utf-8")
    loaded = load_sources(user)
    assert {s.id for s in loaded} == {s.id for s in load_sources()}
    assert len(loaded.warnings) == 1 and "feeds.toml" in loaded.warnings[0]
    assert str(tmp_path) not in loaded.warnings[0]


def test_user_toml_syntax_error_is_traced_by_registry(
    conn: sqlite3.Connection, gateway: HttpGateway, ks: KillSwitch, tmp_path: Path
) -> None:
    user = tmp_path / "feeds.toml"
    user.write_text("not = [valid", encoding="utf-8")
    trace = FakeTrace()
    registry = Registry(conn, load_sources(user), default_collectors())
    registry.collect_all(http=gateway, trace=trace, killswitch=ks, now=NOW, only=set())
    assert [e for e in trace.events if e["event"] == "warning" and "feeds.toml" in e["message"]]


def test_registry_traces_load_warnings(
    conn: sqlite3.Connection, gateway: HttpGateway, ks: KillSwitch, tmp_path: Path
) -> None:
    user = tmp_path / "feeds.toml"
    _write(user, ["[[custom_rss]]", "id = 'x'", "url = 'ftp://e.com'"])
    trace = FakeTrace()
    registry = Registry(conn, load_sources(user), default_collectors())
    registry.collect_all(http=gateway, trace=trace, killswitch=ks, now=NOW, only=set())
    assert [e for e in trace.events if e["event"] == "warning" and "skipped" in e["message"]]


def test_unknown_kind_rejected(conn: sqlite3.Connection) -> None:
    with pytest.raises(FeedConfigError, match="no collector"):
        Registry(conn, [SourceConfig(id="x", kind="nope", name="x")], {})


def test_breaker_schedule() -> None:
    assert breaker_pause(1) is None and breaker_pause(2) is None
    assert breaker_pause(3) == timedelta(minutes=30)
    assert breaker_pause(4) == timedelta(hours=1)
    assert breaker_pause(20) == timedelta(hours=12)


# --- collection ---------------------------------------------------------------------


def test_items_are_stored_and_status_ok(
    conn: sqlite3.Connection, gateway: HttpGateway, ks: KillSwitch, fake_trace: FakeTrace
) -> None:
    collector = FakeCollector()
    result = run(conn, [source("a"), source("b")], collector, gateway, ks, fake_trace)
    assert result.count("ok") == 2 and len(result.items) == 2
    assert all(i.id is not None for i in result.items)
    status = repo.get_source_status(conn, "a")
    assert status is not None and status.state is SourceState.OK and status.last_item_count == 1
    counts = [e for e in fake_trace.events if e.get("decision") == "source_ok"]
    assert [e["items"] for e in counts] == [1, 1]


def test_failing_source_does_not_stop_others(
    conn: sqlite3.Connection, gateway: HttpGateway, ks: KillSwitch, fake_trace: FakeTrace
) -> None:
    good, bad = FakeCollector("good"), FakeCollector("bad")
    bad.error = HttpTimeoutError("Timed out after 20 s", url="https://e.com")
    registry = Registry(
        conn,
        [
            SourceConfig(id="bad", kind="bad", name="bad"),
            SourceConfig(id="good", kind="good", name="g"),
        ],
        {"good": good, "bad": bad},
    )
    result = registry.collect_all(http=gateway, trace=fake_trace, killswitch=ks, now=NOW)
    assert [r.outcome for r in result.runs] == ["error", "ok"]
    status = repo.get_source_status(conn, "bad")
    assert status is not None and status.last_error == "Timed out after 20 s"
    errors = [e for e in fake_trace.events if e["event"] == "error"]
    assert errors[0]["source"] == "bad" and errors[0]["fail_count"] == 1


def test_three_failures_pause_only_that_source(
    conn: sqlite3.Connection, gateway: HttpGateway, ks: KillSwitch, fake_trace: FakeTrace
) -> None:
    collector = FakeCollector()
    collector.error = HttpTimeoutError("Timed out after 20 s", url="u")
    sources = [source("feed")]
    for i in range(3):
        run(conn, sources, collector, gateway, ks, fake_trace, now=NOW + timedelta(minutes=i))
    status = repo.get_source_status(conn, "feed")
    assert status is not None and status.state is SourceState.PAUSED and status.fail_count == 3
    assert status.paused_until == NOW + timedelta(minutes=2) + timedelta(minutes=30)
    # While paused it is skipped, even with force (Run now).
    result = run(
        conn,
        sources,
        collector,
        gateway,
        ks,
        fake_trace,
        now=NOW + timedelta(minutes=10),
        force=True,
    )
    assert result.runs[0].outcome == "skipped" and collector.calls == 3
    # After the pause it is tried again; a success resets it.
    collector.error = None
    result = run(conn, sources, collector, gateway, ks, fake_trace, now=NOW + timedelta(hours=1))
    assert result.runs[0].outcome == "ok"
    status = repo.get_source_status(conn, "feed")
    assert status is not None and status.state is SourceState.OK and status.fail_count == 0


def test_404_message_is_readable(
    conn: sqlite3.Connection, ks: KillSwitch, fake_trace: FakeTrace
) -> None:
    gateway = HttpGateway(
        killswitch=ks, transport=httpx.MockTransport(lambda r: httpx.Response(404))
    )
    from agentware.collectors.rss import RssCollector

    registry = Registry(
        conn,
        [SourceConfig(id="rss:gone", kind="rss", name="gone", options={"url": "https://e.com/x"})],
        {"rss": RssCollector()},
    )
    result = registry.collect_all(http=gateway, trace=fake_trace, killswitch=ks, now=NOW)
    assert result.runs[0].message == "HTTP 404 - feed moved?"


def test_rate_limit_pauses_until_retry_time(
    conn: sqlite3.Connection, gateway: HttpGateway, ks: KillSwitch, fake_trace: FakeTrace
) -> None:
    collector = FakeCollector()
    retry_at = NOW + timedelta(minutes=45)
    collector.error = RateLimitedError(url="u", retry_at=retry_at)
    run(conn, [source("gh")], collector, gateway, ks, fake_trace)
    status = repo.get_source_status(conn, "gh")
    assert status is not None and status.state is SourceState.PAUSED
    assert status.paused_until == retry_at


def test_interval_respected_unless_forced(
    conn: sqlite3.Connection, gateway: HttpGateway, ks: KillSwitch, fake_trace: FakeTrace
) -> None:
    collector = FakeCollector()
    sources = [source("hn", interval_min=30)]
    run(conn, sources, collector, gateway, ks, fake_trace)
    later = NOW + timedelta(minutes=10)
    assert (
        run(conn, sources, collector, gateway, ks, fake_trace, now=later).runs[0].outcome
        == "skipped"
    )
    assert (
        run(conn, sources, collector, gateway, ks, fake_trace, now=later, force=True)
        .runs[0]
        .outcome
        == "ok"
    )
    much_later = NOW + timedelta(minutes=45)
    assert (
        run(conn, sources, collector, gateway, ks, fake_trace, now=much_later).runs[0].outcome
        == "ok"
    )


def test_disabled_source_skipped(
    conn: sqlite3.Connection, gateway: HttpGateway, ks: KillSwitch, fake_trace: FakeTrace
) -> None:
    collector = FakeCollector()
    result = run(
        conn, [source("off", enabled=False)], collector, gateway, ks, fake_trace, force=True
    )
    assert result.runs[0].message == "disabled" and collector.calls == 0


def test_kill_switch_stops_collection(
    conn: sqlite3.Connection, gateway: HttpGateway, ks: KillSwitch, fake_trace: FakeTrace
) -> None:
    collector = FakeCollector()
    ks.stop()
    with pytest.raises(KillSwitchTriggered):
        run(conn, [source("a")], collector, gateway, ks, fake_trace)
    assert collector.calls == 0


def test_notes_are_shown_and_snapshots_recorded(
    conn: sqlite3.Connection, gateway: HttpGateway, ks: KillSwitch, fake_trace: FakeTrace
) -> None:
    collector = FakeCollector()
    collector.notes = ["moved to https://e.com/new"]
    collector.metric = ("stars", 100.0)
    run(conn, [source("repo")], collector, gateway, ks, fake_trace)
    collector.metric = ("stars", 160.0)
    run(
        conn,
        [source("repo")],
        collector,
        gateway,
        ks,
        fake_trace,
        now=NOW + timedelta(hours=24),
        force=True,
    )
    status = repo.get_source_status(conn, "repo")
    assert status is not None and status.last_error == "moved to https://e.com/new"
    velocity = repo.star_velocity(conn, "gh:o/repo", now=NOW + timedelta(hours=24))
    assert velocity is not None and velocity.gained == 60 and velocity.span_hours == 24


def test_velocity_unknown_with_one_snapshot(conn: sqlite3.Connection) -> None:
    repo.add_star_snapshot(conn, "gh:o/r", 10, at=NOW)
    assert repo.star_velocity(conn, "gh:o/r", now=NOW) is None
    assert repo.star_velocity(conn, "gh:never/seen", now=NOW) is None


# --- conditional-GET validators are committed only after ingest ------------------------

_FEED = (
    b'<?xml version="1.0"?><rss version="2.0"><channel><title>t</title>'
    b"<item><title>Hello</title><link>https://e.com/1</link>"
    b"<pubDate>Mon, 30 Nov 2026 01:00:00 GMT</pubDate></item></channel></rss>"
)


def _rss_registry(conn: sqlite3.Connection) -> Registry:
    from agentware.collectors.rss import RssCollector

    cfg = SourceConfig(
        id="rss:t", kind="rss", name="t", options={"url": "https://e.com/feed", "max_age_days": 7}
    )
    return Registry(conn, [cfg], {"rss": RssCollector()})


def _cached_gateway(
    conn: sqlite3.Connection, ks: KillSwitch, seen: list[httpx.Request]
) -> HttpGateway:
    from agentware.tools.cache import HttpCache

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.headers.get("if-none-match") == '"v1"':
            return httpx.Response(304)
        return httpx.Response(200, content=_FEED, headers={"ETag": '"v1"'})

    return HttpGateway(
        killswitch=ks, cache=HttpCache(conn), transport=httpx.MockTransport(handler), retries=0
    )


def test_validators_stored_after_successful_ingest(
    conn: sqlite3.Connection, ks: KillSwitch, fake_trace: FakeTrace
) -> None:
    seen: list[httpx.Request] = []
    gw = _cached_gateway(conn, ks, seen)
    registry = _rss_registry(conn)
    registry.collect_all(http=gw, trace=fake_trace, killswitch=ks, now=NOW, force=True)
    entry = repo.get_http_cache(conn, "https://e.com/feed")
    assert entry is not None and entry.etag == '"v1"'
    registry.collect_all(http=gw, trace=fake_trace, killswitch=ks, now=NOW, force=True)
    assert seen[1].headers["if-none-match"] == '"v1"'


def test_upsert_failure_leaves_next_request_unconditional(
    conn: sqlite3.Connection,
    ks: KillSwitch,
    fake_trace: FakeTrace,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[httpx.Request] = []
    gw = _cached_gateway(conn, ks, seen)
    registry = _rss_registry(conn)

    def boom(*_a: Any, **_k: Any) -> int:
        raise sqlite3.OperationalError("disk full")

    monkeypatch.setattr(repo, "upsert_raw_item", boom)
    result = registry.collect_all(http=gw, trace=fake_trace, killswitch=ks, now=NOW, force=True)
    assert result.runs[0].outcome == "error"
    assert repo.get_http_cache(conn, "https://e.com/feed") is None
    registry.collect_all(http=gw, trace=fake_trace, killswitch=ks, now=NOW, force=True)
    assert "if-none-match" not in seen[1].headers


def test_parse_failure_does_not_store_validators(
    conn: sqlite3.Connection, ks: KillSwitch, fake_trace: FakeTrace
) -> None:
    from agentware.collectors.base import CollectorError
    from agentware.tools.cache import HttpCache

    class Failing:
        kind = "fake"

        def fetch(self, ctx: CollectContext) -> list[RawItem]:
            ctx.http.get("https://e.com/feed", source=ctx.config.id)
            raise CollectorError("cannot parse")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"x", headers={"ETag": '"v9"'})

    gw = HttpGateway(
        killswitch=ks, cache=HttpCache(conn), transport=httpx.MockTransport(handler), retries=0
    )
    registry = Registry(conn, [source("s")], {"fake": Failing()})
    result = registry.collect_all(http=gw, trace=fake_trace, killswitch=ks, now=NOW, force=True)
    assert result.runs[0].outcome == "error"
    assert repo.get_http_cache(conn, "https://e.com/feed") is None


def test_304_keeps_previous_note(
    conn: sqlite3.Connection, ks: KillSwitch, fake_trace: FakeTrace
) -> None:
    seen: list[httpx.Request] = []
    gw = _cached_gateway(conn, ks, seen)
    registry = _rss_registry(conn)
    registry.collect_all(http=gw, trace=fake_trace, killswitch=ks, now=NOW, force=True)
    with conn:
        conn.execute("UPDATE sources SET last_error = 'moved to https://e.com/new'")
    registry.collect_all(http=gw, trace=fake_trace, killswitch=ks, now=NOW, force=True)
    assert len(seen) == 2 and seen[1].headers["if-none-match"] == '"v1"'
    status = repo.get_source_status(conn, "rss:t")
    assert status is not None and status.last_error == "moved to https://e.com/new"
