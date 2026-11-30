# Track 1 — Paper & ideas

> Part of the feature-depth plan: [`../DEPTH-PLAN.md`](../DEPTH-PLAN.md) §10 · Research: [`../reports/Deep features for paper readers.md`](../reports/Deep%20features%20for%20paper%20readers.md)
> **Owner:** you (user) · **Written:** 2026-11-30 · branch `track/paper` · levels: Understand · Follow · Produce

Read [`WAVE-0-shared.md`](WAVE-0-shared.md) first: it must be merged into `dev` before you branch.

Network and LLM work lives here. Budget: ≤ 20 paper-card LLM calls/day on the free Gemini/Groq tiers.

## Tasks (in order, only edit files in *Owns*)
| Order | Task | Features | Owns (only these) | Size |
|---|---|---|---|---|
| 1 | Activity "What came in" | A1 (§4) | `app/monitor.py`, `screens/Activity.tsx`, `ActivityView` in `types/paper.ts`, activity method moved into `reader_paper.py` | S |
| 2 | Scholar layer | §3 | `scholar/**`, `0003_paper.sql` content, `settings/ScholarSettings.tsx` | M |
| 3 | Paper card + quotes + prerequisites + self-check + level toggle | F6–F11 | `summarize/paper_card.py`, `summarize/validate.py`, `summarize/budget.py`, `components/PaperCard.tsx`, `Story.tsx` | L |
| 4 | Threads, follow authors, earlier/later, scoop watch | F12–F15 | `threads/**`, `screens/Threads.tsx` | L |
| 5 | BibTeX export, compare, related-work board | F20, F22, F23 | `export/bibtex.py`, `screens/Compare.tsx`, `threads/board.py` | M |

## 4. Side mission — Activity shows "what came in", not log lines

**Request:** remove the log lines from Activity; show only the current updates — which source brought which article.

**A1 · Activity "What came in"** — sonnet · small · can run before the freeze if approved
- **Today:** `ReaderApp.activity()` (`src/agentware/ui/reader.py:231`) returns `log = p["log"][-60:]` built by `monitor._apply` (`src/agentware/app/monitor.py:197`): "Skipped …", "… merged", "Wrote 10 summaries", "arXiv: 100 posts". `Activity.tsx:107-120` renders it as "What it did".
- **Change:**
  1. `app/monitor.py`: `RunProgress` gets `updates: list[NewArticle]` (`source_id`, `story_id`, `title`), filled from the `decision: new_story` event (already carries `source`, `story`, `title`). `log` stays untouched (the run-monitor/`watch` still use it).
  2. `ui/reader.py` `activity()`: drop `log` from the payload; add `updates`: one entry per source of the current/last check — `{source, name, fetched, new: [{id, title}]}` — `fetched` from the existing `source_ok` rows, titles looked up from the store (English title when summarized, else original), stories deleted since are skipped, max 10 titles per source + `more` count, sources with new articles first.
  3. `ui/web/src/types.ts` (`ActivityView`), `fake.ts`, `screens/Activity.tsx`: replace "What it did" with **"What came in"**: per source a row "arXiv · 3 new" and the titles as links to the story; one closing line "Also checked: Hacker News (30 posts), … — nothing new". While collecting, rows show "checking…/N posts" live; failed sources keep the existing "Didn't answer" line. Empty state: "Nothing new in this check."
  4. History, kill switch, log-folder button unchanged (audit trail stays in `traces/`; the Safety story is not weakened).
- **Tests:** `tests/app/test_monitor.py` (new_story → updates), `tests/ui/test_reader.py` (payload has `updates`, no `log`, deleted story skipped, cap 10), Playwright activity spec, axe.
- **Edge cases:** run still in progress; a check with 0 new stories; titles with HTML/injection text (rendered as text, ≤ 80 chars); source renamed/removed; trace file missing.
- **DoD:** Activity shows no log lines; every new story of the last check is listed under the source that brought it and opens the story; `RC all` passes.

## 3. Shared foundation — `scholar/` metadata layer (do first, post-freeze)

One module that every depth feature reads from. All calls go through `tools/http.py` (timeout, retry, trace).

- **Sources (all free):**
  - Semantic Scholar Graph API — `POST /graph/v1/paper/batch` with `arXiv:<id>` → `tldr`, `influentialCitationCount`, `citationCount`, `venue`, `openAccessPdf`, `citationStyles.bibtex`, `authors`, `embedding.specter_v2`. Recommendations: `GET /recommendations/v1/papers/forpaper/{id}`, `POST /recommendations/v1/papers` with positive/negative ids. Keyless shared pool (429s common) → optional free key in keyring; limiter 1 req/s. Credit "Semantic Scholar" (ODC-BY).
  - Hugging Face — `GET /api/papers/{arxiv_id}` (GitHub repo, project page, upvotes, AI summary), `GET /api/models?filter=arxiv:{id}` + datasets/spaces.
  - arXiv API — authors query (`au:`), ≤ 1 req / 3 s, GET only.
  - OpenAlex — CC0; $0.10/day keyless budget, $1/day with a free key (2026 pricing); fallback when S2 returns 429 and for non-arXiv DOIs. At our volume < $0.01/day, so the free budget is never reached.
  - Not used: Papers with Code (shut down 2025; relaunch API unreliable), CORE, OpenReview (later; read public notes only).
- **Store:** migration `0003_paper_meta.sql` — `paper_meta(arxiv_id PK, story_id, title, authors JSON, abstract, tldr, venue, year, bibtex, code_url, models JSON, datasets JSON, citation_count, influential_count, embedding BLOB, fetched_at, refreshed_at)` + `paper_authors`. Static fields kept forever; counts refreshed every 3 days; "not found yet" cached 24 h.
- **Safety:** add `api.semanticscholar.org`, `api.openalex.org` to `safety/egress.py` allowlist (SAFETY.md update); API text is untrusted data like any feed; no secret in traces.
- **Local similarity:** BM25 (no download) by default; optional `bge-small-en-v1.5` (33M, 384-d) or S2 SPECTER2 vectors when present.

## Features
- **F6 · Paper card (P1).** For stories that are papers: `problem`, `method`, `data/benchmarks`, `results`, `limitations`, plus links (code, models, datasets, project page, PDF) **from APIs only**. One JSON-mode call per paper from abstract (+ HF AI summary + README of linked repo), ≤ 20 papers/day, cached. S2 `tldr` shown as the no-LLM first line when present.
- **F7 · Evidence quotes (P1).** Each card field carries a verbatim quote; code checks it is a substring of the source text, otherwise the field is dropped and shown as "not stated in the abstract". "Show abstract" is always one click away. AI-written text is labelled.
- **F8 · Key-question index (P2).** Paper Plain style: "What problem? What did they find? What are the limits? Can I run it?" — each answer jumps to its quote.
- **F9 · Know these first (P2).** Prerequisites from glossary terms already linked to the story (no extra LLM call), ordered by how basic they are (field + mention count); "new to you" when the reader has never opened the term.
- **F10 · Self-check questions (P2).** 2–3 Socratic questions per paper card ("Why does the method need X?"), answer revealed on click — evidence says this helps novices where summaries don't.
- **F11 · Level toggle (P3).** "Plain English" vs "Expert" rewrite of the card on demand, cached; English only (CLAUDE.md §10).
- **F12 · Research threads (P1).** A thread = name + seed papers + optional keywords. Timeline of matched stories; "N new since you last looked"; feeds come from local similarity to seeds + S2 recommendations for the seed set (positive/negative ids) + arXiv keyword query. Thread recap in the weekly digest (S14).
- **F13 · Follow authors and labs (P2).** From a paper card: "Follow author". Daily arXiv `au:` query (rate-limited, batched) + S2 author papers. New paper by a followed author → its own "From people you follow" section and optional toast.
- **F14 · Earlier / later work (P2).** On a paper card: top references and top citing papers from S2 (by influential citations), each addable to a thread or the queue.
- **F15 · Scoop watch (P3).** For a thread, alert when a new paper cites ≥ 2 of its seed papers.
- **F20 · Real BibTeX export (P1).** From `paper_meta.bibtex` (S2) or arXiv metadata — never from the LLM; stable citation keys (Better BibTeX style `author+year+word`); export saved/thread/selection as `.bib`.
- **F22 · Compare view (P2).** 2–4 paper cards side by side on fixed facets (problem, method, data, results, limitations, code) — reuses F6, no extra LLM call.
- **F23 · Related-work board (P3).** Group papers of a thread into claims ("Methods that use X"), each with citation keys; export Markdown + `.bib`. Cited Q&A (S14) uses paper cards + quotes as its evidence.

### 10.4 Rules while the tracks run
- Each track edits only the files in its own "Owns" column plus its own new files; a needed change in the other track's file is a message to the other person, not an edit.
- Each track merges into `dev` through its own PR; the second to merge rebases on `dev` first and renumbers any new migration.
- Both tracks keep `RC all` green on their branch; traces must show every new network call (Track 1).
- `progress.md`: each person adds their own log entry; on conflict keep both entries (newest first).

## Definition of done
- [ ] Every AI field on a paper card has a quote that is a substring of the source, or is hidden (tested, incl. injection fixtures).
- [ ] No link, citation or BibTeX entry is produced by the LLM.
- [ ] S2/arXiv limiters never exceed their rates (fake-clock tests); every scholar call appears in the trace.
- [ ] A thread shows "new since last look" correctly across restarts.
- [ ] Exported `.bib` compiles with `bibtex`/`biber` on a sample.
- [ ] Activity shows no log lines; each new story is listed under the source that brought it.
- [ ] `RC all` passes.
