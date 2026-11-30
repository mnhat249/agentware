"""Sources screen API (S06 T04): on/off override and custom feeds."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from agentware import paths
from agentware.app import sources_api
from agentware.app.sources_api import SourceError
from agentware.collectors.base import SourceConfig
from agentware.collectors.registry import Registry, load_sources
from agentware.store import repo


class _Never:
    kind = "fake"

    def fetch(self, ctx: object) -> list[object]:
        raise AssertionError("a disabled source must not be fetched")


def test_toggle_survives_registry_sync(db: sqlite3.Connection, tmp_path: Path) -> None:
    registry = Registry(db, [SourceConfig(id="s1", kind="fake", name="S1")], {"fake": _Never()})  # type: ignore[dict-item]
    registry.sync()
    sources_api.set_source_enabled("s1", False)
    registry.sync()  # feeds.toml says enabled; the user override wins
    status = repo.get_source_status(db, "s1")
    assert status is not None and status.enabled is False
    [view] = sources_api.source_statuses()
    assert view.enabled is False and view.custom is False
    sources_api.set_source_enabled("s1", True)
    registry.sync()
    assert repo.get_source_status(db, "s1").enabled is True  # type: ignore[union-attr]
    with pytest.raises(SourceError):
        sources_api.set_source_enabled("missing", False)


def test_disabled_source_is_skipped_in_a_run(db: sqlite3.Connection, tmp_path: Path) -> None:
    from datetime import UTC, datetime

    import httpx

    from agentware.safety.killswitch import KillSwitch
    from agentware.tools.http import HttpGateway
    from tests.conftest import FakeTrace

    registry = Registry(db, [SourceConfig(id="s1", kind="fake", name="S1")], {"fake": _Never()})  # type: ignore[dict-item]
    registry.sync()
    sources_api.set_source_enabled("s1", False)
    ks = KillSwitch(tmp_path / "STOP")
    gw = HttpGateway(killswitch=ks, transport=httpx.MockTransport(lambda r: httpx.Response(200)))
    result = registry.collect_all(http=gw, trace=FakeTrace(), killswitch=ks,
                                  now=datetime(2026, 11, 30, tzinfo=UTC), force=True)  # fmt: skip
    assert result.runs[0].outcome == "skipped" and result.runs[0].message == "disabled"


def test_add_and_remove_custom_feed() -> None:
    sid = sources_api.add_custom_feed(
        "my-blog", "My blog", "https://blog.example/feed.xml", interval_min=120
    )
    assert sid == "rss:custom:my-blog"
    loaded = {s.id: s for s in load_sources(paths.user_feeds_file())}
    assert (
        loaded[sid].opt("url") == "https://blog.example/feed.xml"
        and loaded[sid].interval_min == 120
    )
    with pytest.raises(SourceError, match="already exists"):
        sources_api.add_custom_feed("my-blog", "Again", "https://blog.example/other.xml")
    assert sources_api.remove_custom_feed("my-blog") is True
    assert sid not in {s.id for s in load_sources(paths.user_feeds_file())}
    assert sources_api.remove_custom_feed("my-blog") is False


@pytest.mark.parametrize(
    ("feed_id", "url", "message"),
    [
        ("Bad Id!", "https://e.com/f", "lowercase"),
        ("ok-id", "ftp://e.com/f", "http"),
        ("ok-id", "not a url", "http"),
    ],
)
def test_custom_feed_validation(feed_id: str, url: str, message: str) -> None:
    with pytest.raises(SourceError, match=message):
        sources_api.add_custom_feed(feed_id, "Name", url)


def test_broken_user_feeds_file_is_reported() -> None:
    paths.user_feeds_file().write_text("[[custom_rss]\n", encoding="utf-8")
    with pytest.raises(SourceError, match="not valid TOML"):
        sources_api.add_custom_feed("x1", "X", "https://e.com/f")
