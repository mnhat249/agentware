"""Reader-facing bridge for the redesigned window (S07b, `docs/ui/redesign/`).

The window speaks to readers, not operators: a briefing grouped by day with top stories,
topics with plain names, an agent status the reader can act on (check now, stop, start
again), and setup that ends with the first briefing. The app keeps the background agent
(`agentware serve`) alive itself; the reader never starts it by hand.

No key value ever crosses this bridge: summaries are reported only as ``on`` / ``off``.
"""

from __future__ import annotations

import json
import os
import re
import sys
from collections.abc import Callable
from contextlib import closing
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit

from agentware import paths
from agentware.agent.contracts import status_file
from agentware.agent.status import read_status
from agentware.app import monitor, sources_api
from agentware.app.serialize import jsonable
from agentware.app.service import AI_KEYS, StoryCard, StoryFilter
from agentware.app.sources_api import SourceError
from agentware.models import Field
from agentware.store import repo
from agentware.topics import list_topics
from agentware.ui.bridge import AGENT_OFF, Bridge, JsonDict
from agentware.ui.process import process_alive

KEY_TOPICS_OFF = "ui.topics_off"  # Field values the reader turned off
TOP_STORIES = 3
TOP_WINDOW_HOURS = 24
MAX_STORIES = 400
UPDATES_PER_SOURCE = 10
TITLE_MAX = 80

TOPIC_NAMES: dict[Field, str] = {
    Field.NLP: "Language models",
    Field.CV: "Computer vision",
    Field.SPEECH_AUDIO: "Speech & audio",
    Field.GENERATIVE: "Image & video generation",
    Field.MULTIMODAL: "Multimodal AI",
    Field.ROBOTICS: "Robotics",
    Field.AGENTS: "AI agents",
    Field.AI_SAFETY: "AI safety",
    Field.ML: "Machine learning",
    Field.DL: "Deep learning",
    Field.RL: "Reinforcement learning",
    Field.MLOPS_INFRA: "Tools & infrastructure",
}

INTERVAL_PRESETS = (30, 60, 180, 1440)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


class ReaderBridge(Bridge):
    def __init__(
        self,
        *,
        alive: Callable[[int, datetime], bool] = process_alive,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self._process_alive = alive

    # --- the background agent ----------------------------------------------------

    def _agent_alive(self) -> bool:
        if self._status().state in AGENT_OFF:
            return False
        snapshot = read_status(status_file(paths.data_dir()))
        return snapshot is not None and self._process_alive(snapshot.pid, snapshot.updated_at)

    def _starting(self) -> bool:
        return self._spawned is not None and self._spawned.poll() is None

    def start_agent(self) -> JsonDict:
        """Start ``agentware serve`` unless an agent process is really there."""
        with self._lock:
            if self._agent_alive() or self._starting():
                return {"ok": True, "started": False}
            try:
                self._spawned = self._spawn_agent()
            except OSError as exc:
                return {"ok": False, "error": f"Could not start the agent ({type(exc).__name__})."}
            return {"ok": True, "started": True}

    # --- topics ------------------------------------------------------------------

    def _topics_off(self) -> set[str]:
        with closing(self._connect()) as conn:
            raw = repo.get_setting(conn, KEY_TOPICS_OFF)
        try:
            data = json.loads(raw) if raw else []
        except ValueError:
            data = []
        valid = {f.value for f in Field}
        return {str(v) for v in data if str(v) in valid} if isinstance(data, list) else set()

    def _save_topics_off(self, off: set[str]) -> None:
        with closing(self._connect()) as conn:
            repo.set_setting(conn, KEY_TOPICS_OFF, json.dumps(sorted(off)))

    def followed_topics(self) -> JsonDict:
        """The 12 built-in topics (plain names, on/off) and the reader's own keyword topics."""
        off = self._topics_off()
        with closing(self._connect()) as conn:
            own = [{"name": t.name, "keywords": list(t.keywords)} for t in list_topics(conn)]
        return {
            "topics": [
                {"id": f.value, "name": n, "on": f.value not in off} for f, n in TOPIC_NAMES.items()
            ],
            "own": own,
        }

    def set_topic_followed(self, topic_id: str, on: bool) -> JsonDict:
        if topic_id not in {f.value for f in Field}:
            return {"ok": False, "error": "Unknown topic."}
        off = self._topics_off()
        if on:
            off.discard(topic_id)
        else:
            off.add(topic_id)
        self._save_topics_off(off)
        return {"ok": True}

    # --- setup (UC-R1) -------------------------------------------------------------

    def summaries(self) -> str:
        """``on`` when a Gemini or Groq key is configured (``.env`` or Credential Manager)."""
        keys = self._service.key_status()
        return "on" if any(keys.get(k) for k in AI_KEYS) else "off"

    def setup_state(self) -> JsonDict:
        settings = self._service.get_settings()
        return {
            "done": self._service.onboarded(),
            "summaries": self.summaries(),
            "topics": self.followed_topics()["topics"],
            "interval_min": settings.get("interval_min", 60),
            "notify": settings.get("notify", {}).get("max_per_day", 0) > 0,
        }

    def finish_setup(
        self,
        topics_off: list[str] | None = None,
        interval_min: int = 60,
        notify: bool = True,
        start: bool = True,
    ) -> JsonDict:
        """Save the setup choices, mark setup done, start the agent and ask for a check."""
        valid = {f.value for f in Field}
        self._save_topics_off({t for t in (topics_off or []) if t in valid})
        interval = interval_min if interval_min in INTERVAL_PRESETS else 60
        limit = 3 if notify else 0
        notify_cfg = {"max_per_day": limit, "max_per_hour": limit}
        saved = self._service.update_settings({"interval_min": interval, "notify": notify_cfg})
        if not saved.ok:
            return {"ok": False, "error": "Could not save your choices."}
        self._service.set_onboarded()
        if not start:
            return {"ok": True, "check": None}
        return {"ok": True, **self.check_now()}

    # --- agent status in reader terms (UC-R6) ----------------------------------------

    def ensure_agent(self) -> JsonDict:
        """Keep one background agent alive (called when the window opens). Does nothing
        while the reader has stopped the agent."""
        if self._status().kill_switch:
            return {"ok": True, "started": False}
        return self.start_agent()

    def status(self) -> JsonDict:
        """One state for the status line: checking · waiting · paused · stopped ·
        not_responding · starting, with the times the UI turns into words."""
        st = self._status()
        paused = "paused" in self._service.app_state().states
        if st.kill_switch:
            state = "stopped"
        elif not self._agent_alive():
            starting = st.state == "not_running" or self._starting()
            state = "starting" if starting else "not_responding"
        elif st.state == "running":
            state = "checking"
        elif paused:
            state = "paused"
        else:
            state = "waiting"
        runs = monitor.list_runs(limit=5)
        finished = next((r for r in runs if r.finished_at is not None), None)
        return {
            "state": state,
            "paused": paused,
            "step": st.step if state == "checking" else None,
            "next_check_at": jsonable(st.next_run_at) if state == "waiting" else None,
            "updated_at": jsonable(finished.finished_at) if finished else None,
            "last_result": finished.status if finished else None,
            "offline": bool(
                finished
                and finished.counts.get("sources", 1) == 0
                and finished.counts.get("sources_failed", 0) > 0
            ),
        }

    def check_now(self) -> JsonDict:
        """Make sure the agent runs, then ask it for a check now. The agent ignores
        requests while automatic checks are paused, so that is reported, not hidden."""
        if "paused" in self._service.app_state().states:
            return {"check": "paused", "agent_started": False}
        started = self.ensure_agent()
        return {"check": self._service.run_now(), "agent_started": bool(started.get("started"))}

    def stop_agent(self) -> JsonDict:
        """The kill switch: the current check stops within seconds, nothing new starts."""
        monitor.stop()
        return self.status()

    def start_agent_again(self) -> JsonDict:
        monitor.resume()
        self.ensure_agent()
        return self.status()

    def activity(self) -> JsonDict:
        """Activity page: now (counts of the current or last check), what came in per source,
        history. The plain log lines stay in the run monitor and the trace files."""
        status = self.status()
        st = self._status()
        now: JsonDict = {"items": st.items}
        updates: list[JsonDict] = []
        if st.run_id:
            p = self.run_progress(st.run_id)
            sources = p["sources"]
            now |= {
                "sources_total": len(sources),
                "sources_ok": sum(1 for s in sources if s["state"] == "ok"),
                "sources_failed": [s["name"] for s in sources if s["state"] == "error"],
                "merged": p["merged"],
                "dropped": sum(p["dropped"].values()),
                "new_stories": p["new_stories"],
                "finished": p["finished"],
            }
            updates = self._updates(p)
        history = [
            {
                "started_at": jsonable(r.started_at),
                "result": r.status,
                "new_stories": r.counts.get("stories_new", 0),
                "problems": r.counts.get("sources_failed", 0),
            }
            for r in monitor.list_runs(limit=12)
        ]
        return {"status": status, "now": now, "updates": updates, "history": history}

    def _updates(self, progress: JsonDict) -> list[JsonDict]:
        """Per source of the current or last check: posts fetched and the new stories it
        brought (titles from the store; deleted stories are skipped). Sources with new
        stories come first."""
        by_source: dict[str, list[JsonDict]] = {}
        with closing(self._connect()) as conn:
            for u in progress.get("updates", []):
                story = repo.get_story(conn, u["story_id"])
                if story is None:
                    continue
                summary = repo.get_summary(conn, story.id or 0)
                title = (summary.title_en if summary and summary.title_en else story.title) or ""
                by_source.setdefault(u["source_id"], []).append(
                    {"id": story.id, "title": " ".join(title.split())[:TITLE_MAX]}
                )
        rows: list[JsonDict] = []
        for s in progress["sources"]:
            new = by_source.get(s["source_id"], [])
            rows.append(
                {
                    "source_id": s["source_id"],
                    "source": s["name"],
                    "state": s["state"],
                    "fetched": s["items"],
                    "new": new[:UPDATES_PER_SOURCE],
                    "more": max(0, len(new) - UPDATES_PER_SOURCE),
                }
            )
        rows.sort(key=lambda r: (-(len(r["new"]) + r["more"]), r["source"].lower()))
        return rows

    # --- briefing (UC-R2) ------------------------------------------------------------

    def briefing(self, topic: str | None = None) -> JsonDict:
        """Top stories of the last 24 h, then every other story of the last 7 days, best
        first. ``topic`` is a built-in topic id or one of the reader's own topics; without
        it, stories whose topics are all turned off are left out."""
        field = topic if topic in {f.value for f in Field} else None
        filt = StoryFilter(read="all", field=Field(field) if field else None,
                           topic=topic if topic and not field else None)  # fmt: skip
        cards = self._service.list_stories(filt, page=1, page_size=MAX_STORIES).items
        if topic is None:
            off = self._topics_off()
            cards = [c for c in cards if not c.fields or not set(c.fields) <= off]
        top = [c for c in cards if c.age_hours < TOP_WINDOW_HOURS][:TOP_STORIES]
        top_ids = {c.id for c in top}
        rest = [c for c in cards if c.id not in top_ids]
        return {
            "status": self.status(),
            "summaries": self.summaries(),
            "top": [self._card(c) for c in top],
            "stories": [self._card(c) for c in rest],
            "topic_names": {f.value: n for f, n in TOPIC_NAMES.items()},
        }

    @staticmethod
    def _card(card: StoryCard) -> JsonDict:
        out: JsonDict = dict(jsonable(card))
        names = [TOPIC_NAMES[Field(f)] for f in card.fields if f in {x.value for x in Field}]
        out["topic"] = names[0] if names else (card.topics[0] if card.topics else None)
        return out

    def saved(self) -> list[JsonDict]:
        page = self._service.list_stories(StoryFilter(read="saved"), page=1, page_size=MAX_STORIES)
        return [self._card(c) for c in page.items]

    def term(self, term_id: int) -> JsonDict | None:
        detail = self._glossary().get_term(int(term_id))
        if detail is None:
            return None
        t = detail.term
        return {"id": t.id, "term": t.term, "expansion": t.expansion, "meaning": t.explanation}

    # --- following: sources (UC-R5) -------------------------------------------------

    def add_feed(self, url: str) -> JsonDict:
        """Add a feed from its link only: the id and the name come from the host name."""
        host = (urlsplit(str(url).strip()).hostname or "").removeprefix("www.")
        base = _slug(host)[:30] or "feed"
        base = base if len(base) >= 2 else f"{base}-feed"
        existing = {s.source_id for s in sources_api.source_statuses()}
        feed_id, n = base, 2
        while f"rss:custom:{feed_id}" in existing:
            feed_id, n = f"{base}-{n}", n + 1
        try:
            source_id = sources_api.add_custom_feed(feed_id, host or "My feed", str(url))
        except SourceError as exc:
            return {"ok": False, "error": str(exc)}
        return {"ok": True, "source_id": source_id, "name": host}

    # --- folders (judges: audit trail) ----------------------------------------------

    def open_log_folder(self) -> JsonDict:
        return _open_folder(paths.traces_dir())

    def open_data_folder(self) -> JsonDict:
        return _open_folder(paths.data_dir())


def _open_folder(folder: Any) -> JsonDict:
    try:
        folder.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(folder)  # Windows only
        else:  # pragma: no cover - the app targets Windows
            return {"ok": False, "error": "Opening folders works on Windows only."}
    except OSError:
        return {"ok": False, "error": "Could not open the folder."}
    return {"ok": True}


__all__ = ["AGENT_OFF", "TOPIC_NAMES", "ReaderBridge"]
