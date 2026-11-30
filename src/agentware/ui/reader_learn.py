"""Reader & memory bridge methods (Track 2 of the depth plan): feedback, ranking, queue,
review, ideas, deadlines. Add methods here only; ``ReaderBridge`` inherits this mixin."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from contextlib import closing
from datetime import datetime
from pathlib import Path

from agentware.app import feedback, profiles
from agentware.export import obsidian
from agentware.export.files import atomic_write
from agentware.learn import deadlines, ideas, queue, reflection, review
from agentware.learn.state import ReaderError, story_info
from agentware.pipeline import importance, personal
from agentware.store import StoreLockedError, repo
from agentware.ui.bridge import Bridge, JsonDict


class LearnBridgeMixin(Bridge):
    """JSON boundary for interactive reader operations."""

    _pick_export: Callable[[str], Path | None] | None = None

    def _learn(self, run: Callable[[sqlite3.Connection, datetime], JsonDict]) -> JsonDict:
        try:
            with closing(self._connect()) as conn:
                return {"ok": True, **run(conn, self._service._clock())}
        except ReaderError as exc:
            return {"ok": False, "error": str(exc), "code": "invalid"}
        except StoreLockedError:
            return {"ok": False, "error": "Agentware is busy. Try again.", "code": "busy"}

    def list_profiles(self) -> JsonDict:
        return self._learn(lambda c, _: profiles.list_profiles(c))

    def save_profile(
        self,
        profile_id: int | None,
        name: str,
        description: str,
        seeds: list[str],
    ) -> JsonDict:
        return self._learn(
            lambda c, n: profiles.save_profile(c, profile_id, name, description, seeds, n)
        )

    def select_profile(self, profile_id: int) -> JsonDict:
        return self._learn(lambda c, _: profiles.select_profile(c, profile_id))

    def delete_profile(self, profile_id: int) -> JsonDict:
        return self._learn(lambda c, _: profiles.delete_profile(c, profile_id))

    def story_preferences(self, story_id: int) -> JsonDict:
        def view(conn: sqlite3.Connection, now: datetime) -> JsonDict:
            story_info(conn, story_id)
            pid = profiles.profile_id(conn)
            recent = [story_id]
            estimate = personal.relevance(conn, pid, recent).get(story_id)
            signal = importance.important(conn, now).get(story_id)
            return {
                "profile_id": pid,
                "vote": feedback.votes(conn, pid).get(story_id),
                "why": (estimate.why if estimate else None)
                or (f"Trending: {signal}" if signal else None),
            }

        return self._learn(view)

    def set_story_feedback(self, profile_id: int, story_id: int, value: str | None) -> JsonDict:
        return self._learn(
            lambda c, n: {
                "vote": feedback.set_feedback(c, profile_id, story_id, value, n),
            }
        )

    def rating_session(self, profile_id: int) -> JsonDict:
        return self._learn(lambda c, _: personal.session(c, profile_id))

    def submit_rating(self, profile_id: int, story_id: int, choice: str) -> JsonDict:
        return self._learn(lambda c, n: personal.submit(c, profile_id, story_id, choice, n))

    def mark_caught_up(self, cursor: str) -> JsonDict:
        def mark(conn: sqlite3.Connection, _: datetime) -> JsonDict:
            importance.mark_caught_up(conn, cursor)
            return {}

        return self._learn(mark)

    def get_queue(self) -> JsonDict:
        def view(conn: sqlite3.Connection, now: datetime) -> JsonDict:
            return {
                "items": [
                    {**item, "title": story_info(conn, sid)[0]}
                    for sid, item in queue.items(conn, now).items()
                ]
            }

        return self._learn(view)

    def set_queue_item(
        self,
        story_id: int,
        bucket: str,
        why: str,
        restore: bool = False,
    ) -> JsonDict:
        return self._learn(
            lambda c, n: {
                "item": queue.set_item(c, story_id, bucket, why, n, restore=restore),
            }
        )

    def queue_item(self, story_id: int) -> JsonDict:
        return self._learn(lambda c, n: {"item": queue.items(c, n).get(story_id)})

    def remove_queue_item(self, story_id: int) -> JsonDict:
        def remove(conn: sqlite3.Connection, _: datetime) -> JsonDict:
            queue.remove_item(conn, story_id)
            return {}

        return self._learn(remove)

    def undo_queue_remove(self, story_id: int, bucket: str, why: str, added_at: str) -> JsonDict:
        return self._learn(
            lambda c, n: {"item": queue.undo_remove(c, story_id, bucket, why, added_at, n)}
        )

    def list_takeaways(self, story_id: int | None = None) -> JsonDict:
        return self._learn(
            lambda c, _: {
                "items": review.takeaways(c, story_id),
                "suggestion": review.paper_suggestion(c, story_id)
                if story_id is not None
                else None,
            }
        )

    def save_takeaway(
        self,
        story_id: int | None,
        takeaway_id: int | None,
        text: str,
        cue: str,
    ) -> JsonDict:
        return self._learn(
            lambda c, n: {
                "items": review.save_takeaway(c, story_id, takeaway_id, text, cue, n),
            }
        )

    def delete_takeaway(self, takeaway_id: int) -> JsonDict:
        def delete(conn: sqlite3.Connection, _: datetime) -> JsonDict:
            review.delete_takeaway(conn, takeaway_id)
            return {}

        return self._learn(delete)

    def record_term_open(self, term_id: int) -> JsonDict:
        def record(conn: sqlite3.Connection, now: datetime) -> JsonDict:
            review.record_term_open(conn, term_id, now)
            return {}

        return self._learn(record)

    def get_daily_review(self) -> JsonDict:
        return self._learn(lambda c, n: review.daily(c, n))

    def rate_review_card(self, card_id: int, revision: int, grade: str, day: str) -> JsonDict:
        return self._learn(lambda c, n: review.rate(c, card_id, revision, grade, day, n))

    def review_reminder(self, enabled: bool | None = None) -> JsonDict:
        def setting(conn: sqlite3.Connection, _: datetime) -> JsonDict:
            if enabled is not None:
                repo.set_setting(conn, review.REMINDER, "1" if enabled else "0")
            return {"enabled": repo.get_setting(conn, review.REMINDER) == "1"}

        return self._learn(setting)

    def get_reflection(self, week: str | None, scope: str) -> JsonDict:
        return self._learn(lambda c, n: reflection.get(c, week, scope, n))

    def save_reflection(self, week: str, scope: str, note: str) -> JsonDict:
        return self._learn(lambda c, n: reflection.save(c, week, scope, note, n))

    def list_ideas(self, query: str = "", offset: int = 0, story_id: int | None = None) -> JsonDict:
        return self._learn(lambda c, _: ideas.list_ideas(c, query, offset, story_id))

    def save_idea(
        self,
        idea_id: int | None,
        title: str,
        body: str,
        story_ids: list[int],
    ) -> JsonDict:
        return self._learn(lambda c, n: {"idea": ideas.save(c, idea_id, title, body, story_ids, n)})

    def delete_idea(self, idea_id: int) -> JsonDict:
        def delete(conn: sqlite3.Connection, _: datetime) -> JsonDict:
            ideas.delete(conn, idea_id)
            return {}

        return self._learn(delete)

    def _export_target(self, kind: str) -> Path | None:
        if self._pick_export is None:
            raise ReaderError("Open Agentware's desktop window to choose an export destination.")
        try:
            return self._pick_export(kind)
        except OSError as exc:
            raise ReaderError("Could not open the file picker.") from exc

    def export_ideas(self, ids: list[int]) -> JsonDict:
        def write(conn: sqlite3.Connection, _: datetime) -> JsonDict:
            destination = self._export_target("vault")
            if destination is None:
                return {"cancelled": True, "files": [], "failures": []}
            try:
                return {"cancelled": False, **obsidian.export(conn, ids, destination)}
            except OSError as exc:
                raise ReaderError("Could not open the chosen vault.") from exc

        return self._learn(write)

    def list_deadlines(
        self,
        category: str,
        kind: str,
        period: str,
        query: str,
    ) -> JsonDict:
        # Not "window": pywebview names the JS stub's parameters after these, and a parameter
        # called window hides the page's window object, so the call never comes back.
        return self._learn(
            lambda c, n: deadlines.list_deadlines(c, n, category, kind, period, query)
        )

    def open_conference(self, event_id: str) -> JsonDict:
        def show(conn: sqlite3.Connection, _: datetime) -> JsonDict:
            row = conn.execute("SELECT url FROM deadlines WHERE id=?", (event_id,)).fetchone()
            url = deadlines.conference_url(row[0]) if row else None
            if not url:
                raise ReaderError("This conference does not have a website yet.")
            self._open_url(url)
            return {}

        return self._learn(show)

    def export_deadlines(self, ids: list[str]) -> JsonDict:
        def write(conn: sqlite3.Connection, now: datetime) -> JsonDict:
            payload = deadlines.calendar_bytes(conn, ids, now)
            destination = self._export_target("calendar")
            if destination is None:
                return {"cancelled": True}
            if destination.suffix.casefold() != ".ics":
                destination = destination.with_name(destination.name + ".ics")
            try:
                atomic_write(destination, payload)
            except OSError as exc:
                raise ReaderError("Could not save the calendar file.") from exc
            return {"cancelled": False, "name": destination.name}

        return self._learn(write)
