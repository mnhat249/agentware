"""AppService (S06 T01) on a seeded store."""

from __future__ import annotations

import sqlite3
from datetime import timedelta

from agentware.agent.contracts import KEY_PAUSED, KEY_RUN_NOW
from agentware.app.service import AppService, StoryFilter
from agentware.models import Field, GlossaryTerm, StoryLabel, TermStatus
from agentware.safety.killswitch import KillSwitch
from agentware.store import repo
from agentware.topics import add_topic
from tests.app.conftest import NOW, add_story, clock, write_status


def service(keys: dict[str, bool] | None = None) -> AppService:
    return AppService(clock=clock, key_lookup=lambda: keys or {})


def test_pages_of_six_and_page_beyond_end(db: sqlite3.Connection) -> None:
    for n in range(14):
        add_story(db, n)
    page = service().list_stories(StoryFilter(), page=1)
    assert len(page.items) == 6 and page.pages == 3 and page.total == 14
    assert [c.title for c in page.items][:2] == [
        "Story 0 title",
        "Story 1 title",
    ]  # best score first
    last = service().list_stories(StoryFilter(), page=9)
    assert last.page == 3 and len(last.items) == 2


def test_card_shows_pending_reason_or_summary(db: sqlite3.Connection) -> None:
    pending = add_story(db, 1)
    done = add_story(db, 2, summary="A short intro.", label=StoryLabel.HOT, extra_sources=["gh"])
    cards = {c.id: c for c in service().list_stories(StoryFilter()).items}
    assert cards[pending].pending_reason == "no API key set" and cards[pending].intro is None
    assert cards[pending].title == "Story 1 title"
    assert cards[done].title == "English title 2" and cards[done].intro == "A short intro."
    assert (
        cards[done].label == "hot"
        and cards[done].n_sources == 2
        and cards[done].summary_status == "done"
    )


def test_filters_combine(db: sqlite3.Connection) -> None:
    a = add_story(db, 1, fields=[Field.CV], topics=["Research"])
    b = add_story(db, 2, fields=[Field.NLP], source="gh")
    c = add_story(db, 3, fields=[Field.CV])
    repo.mark_read(db, c, at=NOW)
    svc = service()
    assert [x.id for x in svc.list_stories(StoryFilter(field=Field.CV)).items] == [a, c]
    assert [x.id for x in svc.list_stories(StoryFilter(read="unread", field=Field.CV)).items] == [a]
    assert [x.id for x in svc.list_stories(StoryFilter(source="gh")).items] == [b]
    assert [x.id for x in svc.list_stories(StoryFilter(topic="research")).items] == [a]
    assert svc.list_stories(StoryFilter(read="unread", source="gh", field=Field.CV)).total == 0


def test_custom_topic_filter(db: sqlite3.Connection) -> None:
    hit = add_story(db, 1, summary="Speculative decoding makes inference faster.")
    add_story(db, 2, summary="A robot arm learns to fold towels.")
    add_topic(db, "Fast inference", ["speculative decoding", "quantization"])
    page = service().list_stories(StoryFilter(topic="Fast inference"))
    assert [c.id for c in page.items] == [hit] and "Fast inference" in page.items[0].topics


def test_saved_includes_older_stories(db: sqlite3.Connection) -> None:
    old = add_story(db, 1, hours_ago=24 * 20)
    repo.toggle_saved(db, old, at=NOW)
    assert service().list_stories(StoryFilter()).total == 0  # outside the 7-day window
    assert [c.id for c in service().list_stories(StoryFilter(read="saved")).items] == [old]


def test_filter_survives_restart(db: sqlite3.Connection) -> None:
    add_story(db, 1, fields=[Field.CV])
    add_story(db, 2)
    service().save_filter(StoryFilter(field=Field.CV))
    page = AppService(clock=clock).list_stories()
    assert page.filter.field is Field.CV and page.total == 1


def test_detail_links_terms_and_read(db: sqlite3.Connection) -> None:
    sid = add_story(
        db, 1, summary="Uses speculative decoding to go fast.", extra_sources=["rss:deepmind"]
    )
    repo.insert_term(db, GlossaryTerm(term="speculative decoding", explanation="Draft then verify tokens.",
                                      status=TermStatus.CURATED, created_at=NOW, updated_at=NOW))  # fmt: skip
    detail = service().open_story(sid)
    assert detail is not None and detail.card.read
    assert {link.source_id for link in detail.links} == {"hn", "rss:deepmind"}
    assert all(link.url.startswith("https://") for link in detail.links)
    assert [s.text for s in detail.intro_terms] == ["speculative decoding"]
    assert detail.whats_new == "New things." and detail.model == "gemini:test"
    service().mark_unread(sid)
    assert service().get_story(sid).card.read is False  # type: ignore[union-attr]
    assert service().toggle_saved(sid) is True
    assert service().get_story(999) is None


def test_pending_detail_shows_feed_text(db: sqlite3.Connection) -> None:
    sid = add_story(db, 1)
    detail = service().get_story(sid)
    assert detail is not None and detail.whats_new is None and detail.feed_text == "Feed text 1"


def test_run_now_states(db: sqlite3.Connection) -> None:
    svc = service()
    assert svc.run_now() == "requested" and repo.get_setting(db, KEY_RUN_NOW) == "1"
    write_status("running", run_id="r_1")
    assert svc.run_now() == "already_running"
    write_status("running", updated=NOW - timedelta(minutes=5))  # stale: allowed again
    assert svc.run_now() == "requested"
    KillSwitch().stop()
    assert svc.run_now() == "killed"


def test_pause_and_resume_schedule(db: sqlite3.Connection) -> None:
    svc = service()
    svc.pause()
    assert repo.get_setting(db, KEY_PAUSED) == "1" and "paused" in svc.app_state().states
    svc.resume_schedule()
    assert repo.get_setting(db, KEY_PAUSED) == "0"


def test_update_settings_validates(db: sqlite3.Connection) -> None:
    svc = service()
    bad = svc.update_settings({"interval_min": 1})
    assert not bad.ok and any("interval_min" in e for e in bad.errors)
    good = svc.update_settings({"interval_min": 30, "notify": {"max_per_hour": 2}})
    assert good.ok and svc.get_settings()["interval_min"] == 30
    assert svc.get_settings()["notify"]["max_per_hour"] == 2
    assert svc.get_settings()["notify"]["max_per_day"] == 15  # untouched keys kept


def test_app_state_priorities(db: sqlite3.Connection) -> None:
    state = service().app_state()
    assert (
        state.primary == "first_run" and "no_ai_key" in state.states and state.action == "run_now"
    )
    repo.start_run(db, "r_1", started_at=NOW, trace_file=None)
    add_story(db, 1)
    assert service().app_state().primary == "no_ai_key"
    assert service({"GEMINI_API_KEY": True}).app_state().primary == "ok"
    write_status("running", run_id="r_2")
    assert service({"GEMINI_API_KEY": True}).app_state().primary == "running"
    write_status("running", updated=NOW - timedelta(minutes=3))
    assert service({"GEMINI_API_KEY": True}).app_state().primary == "stale"
    KillSwitch().stop()
    killed = service({"GEMINI_API_KEY": True}).app_state()
    assert killed.primary == "killed" and killed.action == "resume"
    assert killed.message == "Stopped. No runs will start until you resume."


def test_quota_used_and_usage(db: sqlite3.Connection) -> None:
    repo.start_run(db, "r_1", started_at=NOW, trace_file=None)
    add_story(db, 1)
    repo.add_usage(db, "gemini", "m", "2026-11-30", requests=23, tokens=999)
    repo.set_exhausted(db, "gemini", "m", "2026-11-30", until=NOW + timedelta(hours=8))
    svc = service({"GEMINI_API_KEY": True})
    usage = {u.provider: u for u in svc.usage_today()}
    assert (
        usage["gemini"].requests == 23 and usage["gemini"].exhausted and usage["groq"].requests == 0
    )
    assert svc.app_state().primary == "quota_used"


def test_offline_state(db: sqlite3.Connection) -> None:
    repo.start_run(db, "r_1", started_at=NOW, trace_file=None)
    from agentware.models import RunStatus

    repo.finish_run(
        db, "r_1", status=RunStatus.OK, finished_at=NOW, counts={"sources": 0, "sources_failed": 20}
    )
    assert "offline" in service({"GEMINI_API_KEY": True}).app_state().states


def test_onboarding_flag(db: sqlite3.Connection) -> None:
    svc = service()
    assert not svc.onboarded()
    svc.set_onboarded()
    assert svc.onboarded()
