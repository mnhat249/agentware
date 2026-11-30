"""Paper & ideas bridge methods (Track 1 of the depth plan): the Activity page now, then
scholar metadata, paper cards, threads and exports. Add methods here only;
``ReaderBridge`` inherits this mixin."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import closing
from typing import TYPE_CHECKING, Any

from agentware.app import monitor
from agentware.app.serialize import jsonable
from agentware.keys import get_key
from agentware.scholar.service import S2_KEY_NAME
from agentware.store import paper_cards, papers, repo
from agentware.threads.service import ThreadError, ThreadService
from agentware.timeutil import utcnow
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

    def paper_card(self, story_id: int) -> JsonDict | None:
        """Everything the paper card shows for a story, or None when it is not a known paper.
        AI text only appears with the quote that backs it; links come from the APIs."""
        with closing(self._connect()) as conn:
            arxiv_id = paper_cards.paper_for_story(conn, int(story_id))
            meta = papers.get_paper(conn, arxiv_id) if arxiv_id else None
            if arxiv_id is None or meta is None:
                return None
            card = paper_cards.get_card(conn, arxiv_id)
            needs = paper_cards.prerequisites(conn, int(story_id))
        return {
            "arxiv_id": arxiv_id,
            "tldr": meta.tldr,
            "abstract": meta.abstract,
            "venue": meta.venue,
            "year": meta.year,
            "citations": meta.citation_count,
            "influential": meta.influential_count,
            "authors": meta.authors[:8],
            "code_url": meta.code_url,
            "models": [{"name": m.name, "url": m.url} for m in meta.models],
            "datasets": [{"name": d.name, "url": d.url} for d in meta.datasets],
            "pdf_url": f"https://arxiv.org/pdf/{arxiv_id}",
            "card": card,
            "prerequisites": needs,
        }

    def open_paper_link(self, story_id: int, url: str) -> JsonDict:
        """Open a paper link (code, model, dataset, PDF) only if the paper card lists it."""
        card = self.paper_card(story_id)
        allowed: set[str] = set()
        if card is not None:
            allowed = {str(card["pdf_url"])}
            if card["code_url"]:
                allowed.add(str(card["code_url"]))
            allowed |= {str(x["url"]) for x in card["models"] + card["datasets"]}
        if url not in allowed:
            return {"ok": False, "error": "That link does not belong to this paper."}
        self._open_url(url)
        return {"ok": True}

    # --- research threads, followed authors, earlier / later work -------------------------

    def threads(self) -> list[JsonDict]:
        out: list[JsonDict] = self._with_threads(lambda s: s.summary())
        return out

    def _with_threads(self, fn: Callable[[ThreadService], Any]) -> Any:
        with closing(self._connect()) as conn:
            return fn(ThreadService(conn, utcnow))

    def thread(self, thread_id: int) -> JsonDict | None:
        """One thread with its timeline; opening it counts as looking at it."""
        view: JsonDict | None = self._with_threads(lambda s: s.open(int(thread_id)))
        return view

    def create_thread(self, name: str, keywords: list[str], seeds: list[str]) -> JsonDict:
        return self._thread_action(lambda s: {"id": s.create(name, keywords, seeds)})

    def add_thread_paper(self, thread_id: int, ref: str) -> JsonDict:
        return self._thread_action(
            lambda s: {"arxiv_id": s.add_paper(int(thread_id), ref, seed=True)}
        )

    def delete_thread(self, thread_id: int) -> JsonDict:
        return self._thread_action(lambda s: _deleted(s, int(thread_id)))

    def _thread_action(self, fn: Callable[[ThreadService], JsonDict]) -> JsonDict:
        try:
            return {"ok": True, **self._with_threads(fn)}
        except ThreadError as exc:
            return {"ok": False, "error": str(exc)}

    def set_author_followed(self, author_id: str, name: str, follow: bool) -> JsonDict:
        self._with_threads(lambda s: s.set_following(str(author_id), str(name), bool(follow)))
        return {"ok": True}

    def followed_authors(self) -> JsonDict:
        view: JsonDict = self._with_threads(lambda s: s.followed())
        return view

    def paper_neighbors(self, story_id: int) -> JsonDict | None:
        """Earlier work (references), later work (citations) and followable authors."""
        with closing(self._connect()) as conn:
            arxiv_id = paper_cards.paper_for_story(conn, int(story_id))
            return ThreadService(conn, utcnow).neighbors(arxiv_id) if arxiv_id else None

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


def _deleted(service: ThreadService, thread_id: int) -> JsonDict:
    service.delete(thread_id)
    return {}
