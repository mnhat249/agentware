# Feature-depth plan — from "AI news digest" to "research companion"

> **Status:** draft, waiting for approval · **Written:** 2026-11-30 · **Owner:** Opus (tech lead)
> **Audience of the features:** students and PhD students who read papers and follow ideas.
> **Evidence:** [`reports/Deep features for paper readers.md`](reports/Deep%20features%20for%20paper%20readers.md) and the notes in [`research_notes/Deep features for paper readers/`](research_notes/Deep%20features%20for%20paper%20readers/).
> **Base reviewed:** branch `dev` @ `7f98c8a` (S01–S08 + arXiv + S07b reader UI).
> **Timing:** code freeze is 2026-11-30 18:00 UTC. Only task **A1** (Activity) is small enough to consider before the freeze; everything else is post-hackathon roadmap that amends S09–S15 and adds S16–S18.

---

## 1. What "deeper" means here

The app today answers *"what happened in AI?"*. A researcher's real questions are harder, and each one is a depth level:

| Level | The reader's question | Today | Target |
|---|---|---|---|
| 1. Notice | What's new? | ✅ ranked briefing, toasts | keep |
| 2. Triage | **Is this relevant to *me*, and is it important?** | global score; topics on/off | personal ranker + "why you're seeing this" + importance signals |
| 3. Understand | **What does this paper actually do, and can I trust the summary?** | intro / What's new / Why it matters; term popovers | paper card with quoted evidence, prerequisites, self-check, code/model links |
| 4. Follow | **How is this idea developing over time?** | nothing | research threads, author following, earlier/later papers |
| 5. Retain | **Will I remember it next month?** | Save button | reading queue, takeaways, spaced review of terms and takeaways |
| 6. Produce | **Can I use it in my own work?** | nothing (S15 export planned) | idea log, compare view, related-work board with real BibTeX |

Research findings that shape the design (details and sources in the report):
- Filtering — deciding what is relevant — is the #1 pain at every seniority level; title+abstract alerts don't show how a paper relates to *your* work.
- Reading aids (Semantic Reader studies) made people faster and more confident but **did not raise accuracy**; readers over-trust AI text (≈12% wrong expansions went unnoticed). → every AI claim on a paper card carries a verbatim quote checked in code.
- Summaries can **hurt strong readers** while Socratic questions **help weak ones**. → add self-check questions, keep summaries short, never replace the abstract.
- LLM summaries over-generalize ~2× more than abstracts. → show the abstract one click away; label AI text.
- Scholar Inbox's main complaint: one interest profile for everything, and "relevant ≠ important". → multiple profiles + importance signals the app already collects (HF upvotes, stars growth, HN points).
- Non-native readers need ~91% more time; vocabulary and "where to start" are the top blockers. → prerequisites from the glossary, plain-English level, reading guide.

## 2. Review of the current app (dev @ 7f98c8a)

| Area | What exists | Gap for researchers |
|---|---|---|
| Story detail (`ui/web/src/screens/Story.tsx`) | intro, What's new, Why it matters, term popovers, Seen in links, Save | same template for a paper and a product launch; no method/results/limitations; no code/model/dataset links; no abstract; no evidence for AI claims |
| Summaries (`summarize/schema.py`, `prompt.py`) | one JSON call per batch of 10 | papers summarized from ≤800 chars of feed text (trace: `article_text … chars: 800`) |
| Ranking (`pipeline/rank.py`) | popularity + sources + AI importance | not personal; S12 affinity is only ×0.8–1.3 |
| Saved (`screens/Saved.tsx`) | flat list | no queue, priority, notes, review |
| Glossary (`glossary/`) | self-growing terms, popovers | no learning loop; not used as prerequisites |
| arXiv (`collectors/arxiv.py`) | 100 latest per run | no authors/labs to follow, no citations, no "similar" |
| Activity (`screens/Activity.tsx`) | status, kill switch, **60 log lines**, history | log lines are noise for readers (side mission, §4) |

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

## 5. Depth features by level

Priorities: **P1** = biggest value per effort, do first. Budgets assume the free Gemini/Groq tiers (≈ hundreds of calls/day).

### Level 2 — Triage: "relevant to me, and important"  (amends S10, S12)
- **F1 · Thumbs up / down + personal ranker (P1).** Explicit 👍/👎 on cards (S10 feedback table gets `like`, `dislike`). Per profile, a logistic-regression model on TF-IDF (or local embeddings) of title+abstract, trained in-process (scikit-learn, < 1 s). Weak negatives: random unseen stories (Scholar Inbox method). Bounded blend with the global score so popular-but-unknown items still surface.
- **F2 · Several interest profiles (P1).** e.g. "my thesis: efficient RL", "general LLM news". Each is a tab/filter with its own model and text description (S10 interest profile becomes per-profile). Fixes the top complaint about Scholar Inbox.
- **F3 · Cold start with seed papers (P1).** Onboarding step: paste 3–10 arXiv ids/links of papers you like → positives; then a 10-card "rate these" round of the most uncertain items.
- **F4 · "Why you're seeing this" (P1).** One line per card, computed locally, never by the LLM: "Similar to *X* you liked", "Matches your profile *efficient RL* (terms: offline RL, value function)", "Trending: +240 HF upvotes".
- **F5 · Importance signals for papers (P2).** HF upvotes, GitHub stars growth of the linked repo, HN points, influential citations → "Important" label separate from "Relevant". Daily cap (e.g. 10 papers) + "catch-up" view after days away.

### Level 3 — Understand: "what does it do, can I trust it"  (amends S09)
- **F6 · Paper card (P1).** For stories that are papers: `problem`, `method`, `data/benchmarks`, `results`, `limitations`, plus links (code, models, datasets, project page, PDF) **from APIs only**. One JSON-mode call per paper from abstract (+ HF AI summary + README of linked repo), ≤ 20 papers/day, cached. S2 `tldr` shown as the no-LLM first line when present.
- **F7 · Evidence quotes (P1).** Each card field carries a verbatim quote; code checks it is a substring of the source text, otherwise the field is dropped and shown as "not stated in the abstract". "Show abstract" is always one click away. AI-written text is labelled.
- **F8 · Key-question index (P2).** Paper Plain style: "What problem? What did they find? What are the limits? Can I run it?" — each answer jumps to its quote.
- **F9 · Know these first (P2).** Prerequisites from glossary terms already linked to the story (no extra LLM call), ordered by how basic they are (field + mention count); "new to you" when the reader has never opened the term.
- **F10 · Self-check questions (P2).** 2–3 Socratic questions per paper card ("Why does the method need X?"), answer revealed on click — evidence says this helps novices where summaries don't.
- **F11 · Level toggle (P3).** "Plain English" vs "Expert" rewrite of the card on demand, cached; English only (CLAUDE.md §10).

### Level 4 — Follow: "how is this idea developing"  (new S16)
- **F12 · Research threads (P1).** A thread = name + seed papers + optional keywords. Timeline of matched stories; "N new since you last looked"; feeds come from local similarity to seeds + S2 recommendations for the seed set (positive/negative ids) + arXiv keyword query. Thread recap in the weekly digest (S14).
- **F13 · Follow authors and labs (P2).** From a paper card: "Follow author". Daily arXiv `au:` query (rate-limited, batched) + S2 author papers. New paper by a followed author → its own "From people you follow" section and optional toast.
- **F14 · Earlier / later work (P2).** On a paper card: top references and top citing papers from S2 (by influential citations), each addable to a thread or the queue.
- **F15 · Scoop watch (P3).** For a thread, alert when a new paper cites ≥ 2 of its seed papers.

### Level 5 — Retain: "will I remember it"  (amends S12, S15; new S17)
- **F16 · Reading queue (P1).** Save becomes triage: *Now* / *This week* / *Someday*; Someday items expire after 30 days unless promoted; "why I saved this" one-line note at save time (fixes "forgot why I saved it").
- **F17 · Takeaways (P2).** After reading, write or accept 1–3 takeaway cards (AI suggestion from the paper card, edited by you).
- **F18 · Spaced review (P2).** Daily ≤ 5 items (Readwise finding: 5/day beats 15) mixing glossary terms you opened and your takeaways; SM-2-style intervals; one toast per day at most, off by default.
- **F19 · Weekly reflection (P3).** Monday view: what you read, saved, liked per thread; prompts "What surprised you?" stored as a note.

### Level 6 — Produce: "use it in my work"  (amends S14, S15; new S18)
- **F20 · Real BibTeX export (P1).** From `paper_meta.bibtex` (S2) or arXiv metadata — never from the LLM; stable citation keys (Better BibTeX style `author+year+word`); export saved/thread/selection as `.bib`.
- **F21 · Idea log (P2).** Notes not tied to one story: "idea" linked to the stories that sparked it; searchable; exported to Obsidian with backlinks (S15). Export is re-runnable: it updates the app-owned block of each note and never overwrites what you wrote below it.
- **F22 · Compare view (P2).** 2–4 paper cards side by side on fixed facets (problem, method, data, results, limitations, code) — reuses F6, no extra LLM call.
- **F23 · Related-work board (P3).** Group papers of a thread into claims ("Methods that use X"), each with citation keys; export Markdown + `.bib`. Cited Q&A (S14) uses paper cards + quotes as its evidence.
- **F24 · Deadline calendar (P3).** AI conference deadlines from the MIT-licensed aideadlin.es data; `.ics` export.

## 6. How this maps onto the session files

| Session | Amendment |
|---|---|
| S09 Better summaries | + `scholar/` layer (§3), F6 paper card, F7 quotes, S2 TLDR; eval set gains a "faithfulness" score |
| S10 Feedback loop | + F1 thumbs + ranker, F2 profiles, F3 seed papers, F4 why-line |
| S11 Settings/onboarding | + seed-paper step and optional S2/OpenAlex keys in the wizard |
| S12 Reading power-ups | affinity multiplier replaced by F1; + F16 reading queue; FTS search also indexes paper cards |
| S13 More sources | + S2 recommendations and arXiv author query as *thread/author* sources (F12, F13) |
| S14 Knowledge | weekly digest = per-thread recap; Q&A grounded in paper cards + quotes; MCP tools gain `get_paper_card`, `list_threads` (read-only) |
| S15 Export/notes | + F20 BibTeX, F21 idea log, takeaways in Obsidian export |
| **S16 Research threads (new)** | F12–F15, F5 |
| **S17 Learn & retain (new)** | F8–F11, F17–F19 |
| **S18 Write with sources (new)** | F22–F24 |

## 7. Waves and tasks (non-overlapping `owns`)

> For two people, use the split in §10 and the per-person files in [`depth/`](depth/) instead of this single-team order.

| Wave | ID | Task | Model | Owns |
|---|---|---|---|---|
| 0 | A1 | Activity "What came in" (§4) | sonnet | `app/monitor.py`, `ui/reader.py` (activity only), `ui/web/src/{types.ts,fake.ts,screens/Activity.tsx}`, tests |
| 1 | D1 | `scholar/` clients (S2, HF, arXiv authors) + limiter + cache migration | sonnet | `scholar/**`, `store/0003_paper_meta.sql`, `safety/egress.py`, tests |
| 1 | D2 | Feedback 👍/👎 storage + API | sonnet | `app/feedback.py`, migration slot agreed with D1, tests |
| 2 | D3 | Paper card + quote validation (F6–F7) | opus | `summarize/paper_card.py`, `summarize/validate.py`, tests + injection fixtures |
| 2 | D4 | Personal ranker + profiles + why-line (F1–F4) | opus | `pipeline/personal.py`, `pipeline/rank.py`, tests |
| 3 | D5 | Threads + author following + earlier/later (F12–F14) | sonnet | `threads/**`, tests |
| 3 | D6 | Reading queue + takeaways + spaced review (F16–F18) | sonnet | `learn/**`, tests |
| 3 | D7 | BibTeX export + idea log + compare (F20–F22) | sonnet | `export/bibtex.py`, `app/ideas.py`, tests |
| 4 | U1 | UI for waves 1–3 (Figma addendum first) | sonnet | `ui/web/src/**` (screens named in the design) |

## 8. Out of scope (for now) and open decisions

- **Not now:** chat with the full PDF (PDF parsing + large token use), audio overviews, citation-graph visualisation, OpenReview reviews, paid tools (alphaXiv Pro, Feedly Leo, RR+).
- 🧑 **Decide:** run A1 before the freeze, or after? Get a free Semantic Scholar key (form + email) or stay keyless with backoff? Allow an optional native-language gloss for hard terms (helps non-native readers, but conflicts with "everything in English" in CLAUDE.md §10)? Spaced-review toast on or off by default?

## 9. Definition of done (whole plan)

- [ ] Every AI field on a paper card has a quote that is a substring of the source, or is hidden (tested, incl. injection fixtures).
- [ ] No link, citation or BibTeX entry is produced by the LLM (test scans card output).
- [ ] Each 👍/👎 changes the next ranking in a test; a fresh profile with 5 seed papers ranks a held-out similar paper in the top 10.
- [ ] Daily LLM calls stay within the free tier at defaults (measured over 2 days); S2/arXiv limiters never exceed their rates (fake clock tests).
- [ ] A thread shows "new since last look" correctly across restarts.
- [ ] Exported `.bib` compiles with `biber`/`bibtex` on a sample.
- [ ] `RC all` passes; traces show every scholar call.

---

## 10. Split into two independent tracks (you · your teammate)

Goal: two people work in parallel on separate branches without touching each other's files. The cut follows the data: **Track 1** owns everything that comes *from outside* about a paper (network, scholar APIs, LLM). **Track 2** owns everything that comes *from the reader* (feedback, ranking, queue, memory). Track 2 needs no network and no LLM calls, so it never competes for the free-tier budget.

| | **Track 1 — Paper & ideas** (you) | **Track 2 — Reader & memory** (teammate) |
|---|---|---|
| Depth levels | Understand · Follow · Produce | Triage · Retain |
| Features | A1, §3 `scholar/` layer, F6–F11, F12–F15, F20, F22, F23 | F1–F5, F16–F19, F21, F24 |
| Network / LLM | yes (S2, HF, arXiv, OpenAlex; ≤ 20 paper-card calls/day) | none, except F24 (one GitHub raw fetch/day) |
| Branch | `track/paper` (from `dev` after wave 0) | `track/reader` (from `dev` after wave 0) |
| Effort | S + M + L + L + M ≈ 1 S, 2 M, 2 L | ≈ 3 S, 4 M, 1 L |

### 10.1 Wave 0 — shared seams (do together, ~1–2 h, one commit on `dev` before splitting)
These are the only files both tracks would otherwise edit. Fix them once, then nobody edits another track's file.
1. **Migrations:** add both files now with the agreed tables — `store/0003_paper.sql` (Track 1: `paper_meta`, `paper_authors`, `threads`, `thread_papers`, `followed_authors`) and `store/0004_reader.sql` (Track 2: `feedback`, `profiles`, `profile_seeds`, `queue`, `takeaways`, `review_cards`, `ideas`, `idea_links`, `deadlines`) — and register both in `MIGRATIONS`. Later schema changes: a new file numbered at **merge time** by whoever merges second (the runner applies numbers in order, so two tracks must never both pick the same next number).
2. **Python API:** `ui/reader.py` gets two empty mixins it inherits from — `ui/reader_paper.py` (Track 1) and `ui/reader_learn.py` (Track 2). Each track adds its bridge methods only in its own mixin.
3. **TypeScript:** `types.ts` re-exports from new `types/paper.ts` and `types/learn.ts`; `fake.ts` spreads `fake/paper.ts` and `fake/learn.ts`; `api.ts` interface extends `PaperApi & LearnApi`.
4. **Screens and slots:** `App.tsx` gets nav entries + empty screens `screens/Threads.tsx` (T1) and `screens/Review.tsx` (T2). `Story.tsx` (T1-owned) renders three slot components that start empty: `components/PaperCard.tsx` (T1), `components/StoryActions.tsx` and `components/WhyLine.tsx` (T2). `SettingsPage.tsx` renders `settings/ScholarSettings.tsx` (T1) and `settings/LearnSettings.tsx` (T2).
5. **Egress:** add `api.semanticscholar.org`, `api.openalex.org`, and the aideadlin.es raw GitHub path to `safety/egress.py` + SAFETY.md in one go.

### 10.2 Track 1 — Paper & ideas (you)
| Order | Task | Features | Owns (only these) | Size |
|---|---|---|---|---|
| 1 | Activity "What came in" | A1 (§4) | `app/monitor.py`, `screens/Activity.tsx`, `ActivityView` in `types/paper.ts`, activity method moved into `reader_paper.py` | S |
| 2 | Scholar layer | §3 | `scholar/**`, `0003_paper.sql` content, `settings/ScholarSettings.tsx` | M |
| 3 | Paper card + quotes + prerequisites + self-check + level toggle | F6–F11 | `summarize/paper_card.py`, `summarize/validate.py`, `summarize/budget.py`, `components/PaperCard.tsx`, `Story.tsx` | L |
| 4 | Threads, follow authors, earlier/later, scoop watch | F12–F15 | `threads/**`, `screens/Threads.tsx` | L |
| 5 | BibTeX export, compare, related-work board | F20, F22, F23 | `export/bibtex.py`, `screens/Compare.tsx`, `threads/board.py` | M |

### 10.3 Track 2 — Reader & memory (teammate)
| Order | Task | Features | Owns (only these) | Size |
|---|---|---|---|---|
| 1 | 👍/👎 feedback storage + API | F1 (storage) | `app/feedback.py`, `0004_reader.sql` content, `components/StoryActions.tsx` | S |
| 2 | Personal ranker, profiles, cold start with seed papers, why-line | F1–F4 | `pipeline/personal.py`, `pipeline/rank.py`, `screens/Setup.tsx`, `components/WhyLine.tsx`, `components/StoryCard.tsx`, `screens/Today.tsx` | L |
| 3 | Importance label + daily cap + catch-up | F5 | `pipeline/importance.py` (uses metrics already in `raw_items`) | S |
| 4 | Reading queue (now / this week / someday) | F16 | `learn/queue.py`, `screens/Saved.tsx` | M |
| 5 | Takeaways + spaced review of terms and takeaways + weekly reflection | F17–F19 | `learn/review.py`, `learn/reflection.py`, `screens/Review.tsx`, `settings/LearnSettings.tsx` | M |
| 6 | Idea log | F21 | `learn/ideas.py`, `screens/Ideas.tsx` | M |
| 7 | Deadline calendar + `.ics` | F24 | `learn/deadlines.py`, `screens/Deadlines.tsx` | S |

Track 2's ranker uses title + feed text (already stored) as the paper text, so it does not wait for Track 1's abstracts. Its seed papers are stored as arXiv ids; matching uses local text, not the S2 API.

### 10.4 Rules while the tracks run
- Each track edits only the files in its own "Owns" column plus its own new files; a needed change in the other track's file is a message to the other person, not an edit.
- Each track merges into `dev` through its own PR; the second to merge rebases on `dev` first and renumbers any new migration.
- Both tracks keep `RC all` green on their branch; traces must show every new network call (Track 1).
- `progress.md`: each person adds their own log entry; on conflict keep both entries (newest first).

### 10.5 Joint work after both tracks land (small, do together)
- F5 + citations: add S2 influential citations (Track 1 data) to Track 2's importance label.
- F17 + paper card: suggest takeaways from Track 1's paper card instead of writing them from scratch.
- Ranker on abstracts: Track 2's ranker reads `paper_meta.abstract` when present.
- Threads use the personal ranker to order "new since last look".
