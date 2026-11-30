"""The JS bridge (S07 T00): what the web UI can call as ``window.pywebview.api.<method>``.

Every public method returns JSON-safe data. The UI never sees SQL, keys or file paths, and
it cannot open an arbitrary URL: :meth:`Bridge.open_link` opens only a link that belongs to
the story (never one built from summary text). Errors the user can fix come back as
``{"error": "..."}`` instead of exceptions so the window can show them.

pywebview calls these methods from worker threads; each call opens its own SQLite
connection through the app services, so no connection is shared between threads.
"""

from __future__ import annotations

import sqlite3
import subprocess
import sys
import threading
import webbrowser
from collections.abc import Callable
from contextlib import closing
from typing import Any

from agentware.app import monitor, sources_api
from agentware.app.glossary_api import GlossaryAPI, GlossaryError
from agentware.app.monitor import RunProgress
from agentware.app.serialize import jsonable
from agentware.app.service import AppService, StoryFilter
from agentware.app.sources_api import SourceError
from agentware.models import Field
from agentware.store import connect
from agentware.topics import TopicError, add_topic, list_topics, remove_topic

JsonDict = dict[str, Any]
AGENT_OFF = ("not_running", "stale")


def _spawn_serve() -> subprocess.Popen[bytes]:
    """``python -m agentware serve`` as a background process with no console window.
    It inherits the working directory, so it reads the same ``.env`` as the window."""
    flags = 0
    if sys.platform == "win32":
        flags = (
            subprocess.CREATE_NEW_PROCESS_GROUP
            | subprocess.DETACHED_PROCESS
            | subprocess.CREATE_NO_WINDOW
        )
    return subprocess.Popen(
        [sys.executable, "-m", "agentware", "serve"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=flags,
    )


def _field(value: Any) -> Field | None:
    try:
        return Field(value) if value else None
    except ValueError:
        return None


def _filter(raw: Any) -> StoryFilter | None:
    if not isinstance(raw, dict):
        return None
    read = raw.get("read", "all")
    return StoryFilter(
        read=read if read in ("all", "unread", "saved") else "all",
        source=str(raw["source"]) if raw.get("source") else None,
        topic=str(raw["topic"]) if raw.get("topic") else None,
        field=_field(raw.get("field")),
    )


class Bridge:
    def __init__(
        self,
        *,
        service: AppService | None = None,
        glossary: GlossaryAPI | None = None,
        open_url: Callable[[str], Any] = webbrowser.open,
        status: Callable[[], monitor.RunStatusView] = monitor.run_status,
        conn_factory: Callable[[], sqlite3.Connection] = connect,
        spawn_agent: Callable[[], Any] | None = None,
    ) -> None:
        self._connect = conn_factory
        self._service = service or AppService()
        self._glossary_api = glossary
        self._open_url = open_url
        self._status = status
        self._spawn_agent = spawn_agent or _spawn_serve
        self._spawned: Any = None
        self._progress: dict[str, RunProgress] = {}
        self._lock = threading.Lock()

    def _glossary(self) -> GlossaryAPI:
        if self._glossary_api is None:
            self._glossary_api = GlossaryAPI()  # seeds the glossary on first use
        return self._glossary_api

    # --- state ---------------------------------------------------------------------

    def app_state(self) -> JsonDict:
        """The service's state plus ``agent_off`` when no ``serve`` process is alive: then
        Run now cannot work, so the window offers Start agent instead."""
        out: JsonDict = jsonable(self._service.app_state())
        status = self._status()
        out["next_run_at"] = jsonable(status.next_run_at)
        out["run_state"] = status.state
        if status.state in AGENT_OFF and "killed" not in out["states"]:
            out["states"] = ["agent_off", *out["states"]]
            out["primary"] = "agent_off"
            out["message"] = "The agent is not running, so no new stories arrive."
            out["action"] = "start_agent"
        return out

    def start_agent(self) -> JsonDict:
        """Start ``agentware serve`` in the background if no agent is alive. Starting twice
        from the same window is refused while the first process is still running."""
        with self._lock:
            if self._status().state not in AGENT_OFF:
                return {"ok": True, "started": False}
            if self._spawned is not None and self._spawned.poll() is None:
                return {"ok": True, "started": False}
            try:
                self._spawned = self._spawn_agent()
            except OSError as exc:
                return {"ok": False, "error": f"Could not start the agent ({type(exc).__name__})."}
            return {"ok": True, "started": True}

    # --- onboarding (UC-001) -------------------------------------------------------

    def onboarding(self) -> JsonDict:
        return {"done": self._service.onboarded(), "keys": self._service.key_status()}

    def finish_onboarding(self, start_run: bool = True) -> JsonDict:
        """Mark onboarding done; optionally start the agent and request the first run."""
        self._service.set_onboarded()
        if not start_run:
            return {"ok": True, "run": None}
        started = self.start_agent()
        return {"ok": started["ok"], "run": self._service.run_now(), **started}

    def usage_today(self) -> list[JsonDict]:
        return list(jsonable(self._service.usage_today()))

    def key_status(self) -> dict[str, bool]:
        return self._service.key_status()

    # --- feed and story ------------------------------------------------------------

    def filter_options(self) -> JsonDict:
        sources = [
            {"id": s.source_id, "name": s.name} for s in sources_api.source_statuses() if s.enabled
        ]
        return {
            "sources": sorted(sources, key=lambda s: s["name"].lower()),
            "fields": [f.value for f in Field],
            "topics": [t["name"] for t in self.topics()],
        }

    # --- custom topics (UC-004) ----------------------------------------------------

    def topics(self) -> list[JsonDict]:
        with closing(self._connect()) as conn:
            return [{"name": t.name, "keywords": list(t.keywords)} for t in list_topics(conn)]

    def add_topic(self, name: str, keywords: list[str] | str) -> JsonDict:
        words = keywords.split(",") if isinstance(keywords, str) else list(keywords or [])
        try:
            with closing(self._connect()) as conn:
                add_topic(conn, str(name), [str(w) for w in words])
        except TopicError as exc:
            return {"ok": False, "error": str(exc)}
        return {"ok": True}

    def remove_topic(self, name: str) -> JsonDict:
        with closing(self._connect()) as conn:
            return {"ok": remove_topic(conn, str(name))}

    def list_stories(self, filt: JsonDict | None = None, page: int = 1) -> JsonDict:
        parsed = _filter(filt)
        if parsed is not None:
            self._service.save_filter(parsed)
        return dict(jsonable(self._service.list_stories(parsed, page=int(page or 1))))

    def open_story(self, story_id: int) -> JsonDict | None:
        detail = self._service.open_story(int(story_id))
        return None if detail is None else dict(jsonable(detail))

    def mark_unread(self, story_id: int) -> None:
        self._service.mark_unread(int(story_id))

    def toggle_saved(self, story_id: int) -> bool:
        return self._service.toggle_saved(int(story_id))

    def open_link(self, story_id: int, url: str) -> JsonDict:
        """Open ``url`` in the default browser only if it is one of the story's links."""
        detail = self._service.get_story(int(story_id))
        if detail is None or url not in {link.url for link in detail.links}:
            return {"ok": False, "error": "That link does not belong to this story."}
        self._open_url(url)
        return {"ok": True}

    # --- agent control and live monitoring -------------------------------------------

    def run_now(self) -> str:
        return self._service.run_now()

    def stop(self) -> JsonDict:
        monitor.stop()
        return self.run_status()

    def resume(self) -> JsonDict:
        monitor.resume()
        return self.run_status()

    def pause_schedule(self) -> None:
        self._service.pause()

    def resume_schedule(self) -> None:
        self._service.resume_schedule()

    def run_status(self) -> JsonDict:
        return dict(jsonable(self._status()))

    def run_progress(self, run_id: str) -> JsonDict:
        """Everything seen so far in ``run_id``'s trace. Only new trace lines are read on
        each call (the bridge keeps the running totals), so polling every second is cheap."""
        with self._lock:
            previous = self._progress.get(run_id)
            progress = monitor.run_progress(
                run_id, after=previous.next_after if previous else 0, progress=previous
            )
            self._progress = {run_id: progress}  # one run at a time is enough
            out: JsonDict = jsonable(progress)
        names = {s.source_id: s.name for s in sources_api.source_statuses()}
        out["sources"] = [
            {**row, "name": names.get(row["source_id"], row["source_id"])}
            for row in out["sources"].values()
        ]
        return out

    def list_runs(self, limit: int = 20) -> list[JsonDict]:
        return list(jsonable(monitor.list_runs(limit=int(limit))))

    # --- sources -------------------------------------------------------------------

    def sources(self) -> list[JsonDict]:
        return list(jsonable(sources_api.source_statuses()))

    def set_source_enabled(self, source_id: str, enabled: bool) -> JsonDict:
        try:
            sources_api.set_source_enabled(str(source_id), bool(enabled))
        except SourceError as exc:
            return {"ok": False, "error": str(exc)}
        return {"ok": True}

    def add_custom_feed(self, feed_id: str, name: str, url: str) -> JsonDict:
        try:
            source_id = sources_api.add_custom_feed(str(feed_id), str(name), str(url))
        except SourceError as exc:
            return {"ok": False, "error": str(exc)}
        return {"ok": True, "source_id": source_id}

    def remove_custom_feed(self, source_id: str) -> JsonDict:
        """Remove a feed the user added (``rss:custom:<id>``); built-in sources are kept."""
        prefix = "rss:custom:"
        if not str(source_id).startswith(prefix):
            return {"ok": False, "error": "Only feeds you added can be removed."}
        removed = sources_api.remove_custom_feed(str(source_id)[len(prefix) :])
        return {"ok": removed} if removed else {"ok": False, "error": "Feed not found."}

    # --- glossary ------------------------------------------------------------------

    def glossary_search(self, query: str, field: str | None = None) -> list[JsonDict]:
        g = self._glossary()
        found = (
            g.search(query, field=_field(field))
            if query.strip()
            else g.list_terms(status=None, field=_field(field))
        )
        return list(jsonable(found))

    def get_term(self, term_id: int) -> JsonDict | None:
        term = self._glossary().get_term(int(term_id))
        return None if term is None else dict(jsonable(term))

    def review_queue(self) -> list[JsonDict]:
        return list(jsonable(self._glossary().review_queue()))

    def review_term(self, term_id: int, decision: str) -> JsonDict:
        g = self._glossary()
        try:
            view = (
                g.approve_term(int(term_id))
                if decision == "approve"
                else g.reject_term(int(term_id))
            )
        except GlossaryError as exc:
            return {"ok": False, "error": str(exc)}
        return {"ok": True, "term": jsonable(view)}

    # --- settings ------------------------------------------------------------------

    def get_settings(self) -> JsonDict:
        return self._service.get_settings()

    def update_settings(self, changes: JsonDict) -> JsonDict:
        return dict(jsonable(self._service.update_settings(dict(changes or {}))))
