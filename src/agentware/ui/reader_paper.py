"""Paper & ideas bridge methods (Track 1 of the depth plan): the Activity page now, then
scholar metadata, paper cards, threads and exports. Add methods here only;
``ReaderBridge`` inherits this mixin."""

from __future__ import annotations

from contextlib import closing
from typing import TYPE_CHECKING

from agentware.app import monitor
from agentware.app.serialize import jsonable
from agentware.keys import get_key
from agentware.scholar.service import S2_KEY_NAME
from agentware.store import papers, repo
from agentware.ui.bridge import Bridge, JsonDict

UPDATES_PER_SOURCE = 10
TITLE_MAX = 80


class PaperBridgeMixin(Bridge):
    if TYPE_CHECKING:  # provided by ReaderBridge

        def status(self) -> JsonDict: ...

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

    def scholar_status(self) -> JsonDict:
        """Paper details: how many papers are known and whether a Semantic Scholar key is set
        (never its value)."""
        with closing(self._connect()) as conn:
            count = papers.count_papers(conn)
        return {"papers": count, "key": bool(get_key(S2_KEY_NAME))}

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
