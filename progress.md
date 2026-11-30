# Progress — Agentware AI News Digest

> Updated at the end of every prompt (CLAUDE.md §9). Newest entry at the top of "Log".
> Code freeze: **2026-11-30 18:00 UTC** (01:00 on Dec 1, Vietnam time).

## Overall status
| Item | Status | Notes |
|---|---|---|
| Claude Code team setup (CLAUDE.md, agents, skills, hooks) | ✅ done | 2026-11-29, `.claude/` is local only |
| S01 Foundations (package, contracts, store, HTTP gateway, trace, kill switch) | ✅ committed | `914bf66` on branch `s01-foundations` (not merged into `main`, not pushed) |
| Collect (GitHub, HF, HN, lab blogs, Bluesky, custom RSS) — S02 | ✅ committed | `850b46e` on `s02-collectors` (not merged, not pushed) |
| Dedupe + junk filter + fields + ranking + retention — S03 | ✅ committed | `9b51a1a` on `s03-pipeline` |
| Article text (Keenable) + English summaries + glossary — S04 | 🟡 done, live Gemini not verified | branch `s04-summaries`; 306 tests pass; keyless Keenable live OK; no `.env` yet |
| Build plan (master + 15 session files) | 🟡 draft, waiting for approval | `docs/PLAN.md`, `docs/sessions/` |
| S06 UX plan + v0 prototypes + app API | ✅ merged into `dev` | app API, UX plan, toolkit (SDS + pywebview), Figma Feed frame; other Figma frames blocked by the Figma Starter MCP limit |
| S05 Agent loop: runner, scheduler, `serve`/`watch`/`stories`, digest, notify | ✅ code done | merged into `dev`; 2 scheduled `serve` runs + real trace still to record (🧑); tray = S08 |
| Trace + audit + kill switch + monitoring + egress guardrail | ✅ code done | JSONL traces, `agentware stop` (killed < 2 s, tested), `watch` live status, `safety/egress.py` allowlist |
| Trap Pack results in `tests/` | 🟡 harness + samples done | `tests/trap_pack/RESULTS.md` (samples 20/20 after the injection-obedience fix); **official inputs not supplied yet** |
| README / AGENT.md / SAFETY.md | ✅ written in S08 part 1 | README quick start, AGENT.md, SAFETY.md, `.env.example` (on `dev`) |
| S07 UI build (pywebview + SDS React) | ✅ built, waiting for your review | `agentware ui`; 9 screens incl. Onboarding, compact + large, light + dark; Playwright + axe 20/20; Code Connect blocked by the Figma plan (map in `docs/ui/DESIGN.md`) |
| S08 part 1: keyring keys (`agentware keys`), PyInstaller exe + smoke, README / AGENT.md / SAFETY.md / `.env.example` | ✅ merged into `dev` | tray / toast buttons / autostart (S08 T01–T02) wait for the S06 toolkit; README setup not timed on a clean account (🧑) |
| DEPTH-PLAN Track 1 "Paper & ideas" (tasks 1-5) | ✅ code done, pushed to `depth/track1` | `d23c858`, not merged into `dev`/`main`; pytest 877, Playwright 22/22; no live API/LLM call, `.bib` not compiled |
| Demo video ≤ 3 min | ⏳ not started | |
| Submission form | ⏳ not started | |

## Log

<!-- Entry template:
### YYYY-MM-DD HH:MM — <request summary>
- **Models/agents:** Opus (plan) / Sonnet (implementer T01, T02) / Haiku (log-reader)
- **Done:** ...
- **Files changed:** ...
- **Tests run:** `<command>` → <real result>
- **Open issues:** ...
- **Next:** ...
-->

### 2026-11-30 15:48 UTC — Push Track 1
- **Models/agents:** Sonnet 5.5 (direct)
- **Done:** pushed `d23c858` to `origin/depth/track1` (fast-forward from `583b261`); remote head checked. This progress note follows as a docs-only commit.
- **Files changed:** `progress.md`
- **Tests run:** none new (see the entry below); read-only trial merge with `origin/dev` (`080e43e`) → one conflict, in `progress.md` only.
- **Open issues:** not merged into `dev`/`main`; no PR.
- **Next:** 🧑 decide on merging into `dev` before the 18:00 UTC freeze.

### 2026-11-30 — Verify and commit Track 1, task 5
- **Models/agents:** Sonnet 5.5 (direct, no subagents)
- **Done:** re-ran every check on the working tree, then committed it on `claude/track1-playwright-checkbox-fix-3a9941`.
- **Files changed:** `progress.md`
- **Tests run:** `run-checks.js all` → PASS (pytest 877 passed / 2 skipped); `ruff format --check` clean; `npm run typecheck` OK; `npm run build` OK; Playwright 22/22.
- **Open issues:** same as the entry below.
- **Next:** 🧑 push to `depth/track1`.

### 2026-11-30 15:45 UTC — DEPTH-PLAN Track 1, task 5 finished
- **Models/agents:** Sonnet 5.5 (direct, no orchestrate workflow, as asked)
- **Done:** the failing Playwright test was a test problem, not a UI one: react-aria hides the native checkbox, so the test now clicks the visible title and asserts the box is checked. Review of task 5 found and fixed: no way to delete a claim in the UI; no thread `.bib` export in the UI (F20); the board did not refresh after adding a paper; compare could pair a title with another paper's card (unknown story id, or two papers in one story) and list a story twice; board export could use other citation keys than the board showed; more than 26 key clashes produced invalid characters; a claimed paper without details vanished from the Markdown; 3-4 compare columns were unreadably narrow; long export paths were cut off.
- **Files changed:** `src/agentware/{export/bibtex.py,store/board.py,store/paper_cards.py,threads/board.py,ui/reader_paper.py}`, `ui/web/src/{screens/Compare.tsx,screens/Threads.tsx,app.css}`, `ui/web/tests/screens.spec.ts`, `tests/scholar/test_export.py`, rebuilt `ui/static`, screenshots `board-*`, `compare-*`, `threads-*`.
- **Tests run:** `run-checks.js all` (Python 3.12, `PYTHONPATH=src`) → format/lint/typecheck PASS, pytest 877 passed / 2 skipped; `npm run typecheck` OK; `npm run build` OK; Playwright 22/22 (on port 4187, 4173 was in use by another worktree).
- **Open issues:** `.bib` still not compiled with bibtex/biber (not installed); no live API or LLM call; not checked in the pywebview window. Left out of Track 1 earlier: F8, F11, arXiv `au:` query, S2 recommendations, OpenAlex fallback, "add to thread" on the paper card.
- **Next:** 🧑 commit and push to `depth/track1`, then merge with Track 2 before the freeze.

### 2026-11-30 — DEPTH-PLAN Track 1, task 5 (WIP): BibTeX export, compare, related-work board
- **Models/agents:** Sonnet (direct)
- **Done (backend, tested):** `export/bibtex.py` (stable `author+year+word` keys, S2 BibTeX kept or rebuilt from arXiv metadata, escaping, never from AI text), `threads/board.py` + `store/board.py` + migration `0007_board.sql` (reader-written claims, papers assigned by hand, Markdown + .bib export), bridge methods `export_bibtex`, `comparable_papers`, `compare_papers`, `board`, `add_claim`, `delete_claim`, `assign_claim_paper`, `export_board`. `tests/scholar/test_export.py` 7 passed.
- **WIP (UI):** `screens/Compare.tsx`, board section in `Threads.tsx`, fake data. typecheck OK, 20 of 22 Playwright runs pass; the new Playwright test "compare, related-work board and BibTeX export" still FAILS at the checkbox step (SDS `CheckboxField` role/name lookup) - fix the selector or use the SDS checkbox pattern. `.bib` not compiled with bibtex/biber (not installed here); only a structural check in tests.
- **Not done:** full `pytest` / ruff / mypy re-run after the last edits; no live API call.
- **Next:** fix that Playwright step, run `RC all`, then Track 1 is complete.

### 2026-11-30 — DEPTH-PLAN Track 1, task 4: threads, followed authors, earlier/later, scoop watch
- **Models/agents:** Sonnet (direct)
- **Done:** F12 threads (name + keywords + seed papers by arXiv id or link; stories matched locally with BM25, no network/LLM; "N new since you last looked", survives restarts; a new thread starts with existing matches marked seen); F13 follow authors (button on the paper card; "From people you follow" lists papers found after you followed); F14 earlier/later work (S2 references + citations of thread papers, cached 7 days, 6 papers per run, run step after paper cards); F15 scoop watch (papers citing 2+ of a thread's seeds, computed from the cached citations). Threads screen + nav entry; migration `0006_paper_links.sql`; thread papers are looked up by the scholar sync even if never collected; graph calls are GET-only, 429 not retried.
- **Not done:** the arXiv `au:` author query (authors are matched on papers the agent already collected, so a followed author's paper from an uncollected category is not seen); S2 recommendations as a thread source; "add to thread" button on the paper card (add seeds from the Threads screen); thread recap in the weekly digest (S14); toast for followed authors.
- **Tests:** `tests/scholar/test_threads.py` (matching order/determinism, new-since across restart, input checks, follow rules, graph cache + 429/404, scoop >=2 seeds); bridge round trip; ruff/mypy clean; pytest 867 passed / 2 skipped; typecheck OK; Playwright 20/20. No live API call made.
- **Next:** Track 1 task 5 (BibTeX export, compare view, related-work board).

### 2026-11-30 — DEPTH-PLAN Track 1, task 3: paper card with checked quotes
- **Models/agents:** Sonnet (direct)
- **Done:** F6 paper card (problem, method, data, results, limitations + links from APIs), F7 quote check in code (`summarize/quotes.py`: a field is kept only if its quote is a normalised substring of title+abstract; text with links, markup, instructions or "not stated" is dropped; empty card stored when nothing survives or the abstract looks like an injection, with no LLM request), F9 "Know these first" from glossary mentions (no LLM), F10 self-check questions (answer hidden until clicked, with quote). `summarize/paper_card.py` writes one JSON-mode card per paper (max 20/day, shares the provider chain and daily budget), run step after `scholar`; `store/paper_cards.py` + migration `0005_paper_cards.sql`; bridge `paper_card` / `open_paper_link` (only links the card lists); `PaperCard.tsx` shows "AI-written, from the abstract", quote under each line, "Not stated in the abstract", abstract one click away.
- **Not done:** F8 key-question index and F11 level toggle (P2/P3); "new to you" on prerequisites needs open-tracking from Track 2; no live LLM call was made (fake provider in tests); "not stated" decision is by quote check only, not a faithfulness score.
- **Tests:** `tests/scholar/test_paper_card.py` (quote variants, made-up quote dropped, links/markup/injection dropped, no `http` in output, injected abstract = no request, daily cap, safety block, prerequisites); ruff/mypy clean; pytest 856 passed / 2 skipped; typecheck OK; Playwright 18/18.
- **Next:** Track 1 task 4, threads + follow authors + earlier/later.

### 2026-11-30 — DEPTH-PLAN Track 1, task 2: `scholar/` layer
- **Models/agents:** Sonnet (direct)
- **Done:** `scholar/` package: `RateLimiter` (injected clock/sleep), Semantic Scholar batch client (TLDR, counts, venue, BibTeX, authors; optional `SEMANTIC_SCHOLAR_API_KEY` header), Hugging Face client (code repo, models, datasets; GET only; https-only links), `ScholarService.sync()` (30 papers/run, links fetched once per paper, counts refreshed every 3 days, misses cached 24 h, 429 reported not raised); `store/papers.py` holds all SQL; run step `scholar` after summarize (skipped on dry run, isolated so a failure never fails the run); `scholar_status` bridge + `ScholarSettings` (paper count, key yes/no, never the key); Settings "what leaves this computer" mentions it.
- **Not done:** arXiv author query (`au:`) — belongs to task 4 (follow authors); OpenAlex fallback and local BM25/embedding similarity (later); the key is not in `agentware keys` (that command needs a per-provider connection test) — set it in `.env` or Credential Manager.
- **Tests:** `tests/scholar/` (fake clock, MockTransport, cache rules, 429, injection-ish values); ruff, mypy clean; pytest 839 passed / 2 skipped; typecheck OK; Playwright 16/16.
- **Open:** never run against the live APIs (no network call made); real S2 field names follow the public docs.
- **Next:** Track 1 task 3, paper card + quotes.

### 2026-11-30 — DEPTH-PLAN Wave 0: shared seams (done by Track 1)
- **Models/agents:** Sonnet (direct)
- **Done:** migrations `0003_paper.sql` (Track 1) and `0004_reader.sql` (Track 2) registered; `api.semanticscholar.org` added to the POST allowlist (SAFETY.md updated; OpenAlex/HF/arXiv/deadline list are GET-only so need no entry); `ui/reader_paper.py` (holds Activity) and `ui/reader_learn.py` mixins; TS `types/paper.ts`, `types/learn.ts`, `fake/paper.ts`, `fake/learn.ts`, `Api = ReaderApi & PaperApi & LearnApi`; empty slots `PaperCard`, `StoryActions`, `WhyLine`, `ScholarSettings`, `LearnSettings` rendered in Story/Settings; empty screens `Threads`, `Review` routed but **not in the nav** (an empty page would be visible to users; add the nav entry when the screen has content).
- **Tests:** ruff, mypy clean; pytest 832 passed / 2 skipped; `npm run typecheck` OK; Playwright 16/16.
- **Open:** teammate must rebase on this commit before starting Track 2. Not pushed.
- **Next:** Track 1 task 2, the `scholar/` layer.

### 2026-11-30 — DEPTH-PLAN Track 1, part 1: A1 Activity "What came in"
- **Models/agents:** Sonnet (direct, no orchestrate workflow, as asked)
- **Done:** Activity page now lists, per source, the new stories of the current/last check (titles open the story) plus an "Also checked … nothing new" line; the log lines are gone from the Activity payload (they stay in `run_progress` and the trace). Not done: Wave 0 seams (§10.1, a joint step with the teammate) and Track 1 tasks 2-5.
- **Files:** `src/agentware/app/monitor.py` (`NewArticle`, `RunProgress.updates`), `src/agentware/ui/reader.py` (`activity()` + `_updates`), `ui/web/src/{types.ts,fake.ts,App.tsx,screens/Activity.tsx}`, `tests/app/test_monitor.py`, `tests/ui/test_reader.py`.
- **Tests:** ruff check/format clean, mypy clean, pytest 830 passed / 2 skipped.
- **Also run:** `npm run typecheck` OK, `npm run build` (static bundle rebuilt), Playwright 16/16 incl. new "What came in" asserts; activity screenshots refreshed.
- **Next:** Wave 0 seams with the teammate, then the `scholar/` layer.

### 2026-11-30 — Split the depth plan into two independent tracks
- **Models/agents:** Opus 5.5 (main session)
- **Done:** added §10 to `docs/DEPTH-PLAN.md`. Track 1 "Paper & ideas" (user): A1 Activity, `scholar/` layer, paper card, threads, BibTeX/compare. Track 2 "Reader & memory" (teammate): feedback, personal ranker/profiles, importance, reading queue, spaced review, idea log, deadlines — no network/LLM. Wave 0 fixes the shared seams first (both migrations 0003/0004, reader mixins, split TS types/fake, UI slots, egress hosts).
- **Files changed:** `docs/DEPTH-PLAN.md`, `progress.md`
- **Tests run:** none (docs only).
- **Open issues:** not committed or pushed yet; who takes which track can be swapped.
- **Next:** 🧑 confirm the split; do Wave 0 together before branching.

### 2026-11-30 — Feature-depth review + plan (plan only, no code)
- **Models/agents:** Opus 5.5 (review, plan) / 4 research subagents + 1 report writer (deep-research)
- **Done:** branch `claude/app-review-feature-depth-ddebf9` fast-forwarded to `dev` @ `7f98c8a`. Reviewed the app and S09–S15; researched discovery tools, reading aids, researcher workflows and free scholarly APIs. Wrote `docs/DEPTH-PLAN.md`: 6 depth levels, `scholar/` metadata layer (Semantic Scholar, HF, arXiv, OpenAlex fallback), features F1–F24, amendments to S09–S15, new S16–S18, waves. Side mission planned as task A1 (Activity shows "What came in" per source instead of log lines) — not implemented, per the user.
- **Files changed:** `docs/DEPTH-PLAN.md`, `docs/reports/Deep features for paper readers.md`, `docs/research_notes/Deep features for paper readers/*.md` (4), `progress.md`
- **Tests run:** none (docs only).
- **Open issues:** research notes use search snippets for some claims (flagged in each note); S2 keyless pool is unreliable. Nothing committed.
- **Next:** 🧑 approve the plan; decide whether A1 runs before the 18:00 UTC freeze.

### 2026-11-30 14:27 UTC — Push `dev` (user approved)
- **Models/agents:** Sonnet 5.5 (main session)
- **Done:** pushed `origin/dev` `e6d7d85` → `d8a5d40` (fast-forward, 7 commits: arXiv, S07b merge, traces, progress).
- **Files changed:** `progress.md` (this entry; committed locally, not pushed).
- **Tests run:** pre-push checks → fast-forward ok; no `.claude/`, `.env`, venv, database or key files; 0 key-shaped strings; 0 email / Windows user paths in added lines. `git ls-remote` shows `d8a5d40`.
- **Open issues:** `origin/main` is 61 commits behind `dev` (docs only).
- **Next:** user decides on merging `dev` into `main`.

### 2026-11-30 14:27 UTC — "Merge everything into dev"
- **Models/agents:** Sonnet 5.5 (main session)
- **Done:** `origin/dev` `e6d7d85` and all teammate work already in local `dev`. User chose to keep the 4 duplicate branches (`backup/dev-wave2`, T05-r2, T07, T14) unmerged. Committed 20 real run traces to `dev` (`67c04b4`, unedited, includes the run with the database error); the trace of the still-running `serve` is left untracked. Not pushed.
- **Files changed:** `traces/*.jsonl`, `progress.md`
- **Tests run:** trace scan → 0 key-shaped strings, 0 Windows user paths, 0 email addresses. No code changed since 829 passed.
- **Open issues:** the UI settings now have `interval_min = 1440`: next scheduled run is 2026-12-01 14:16 UTC (after the freeze), so a second scheduled `serve` run needs a shorter interval. `main` still has no code.
- **Next:** user decides on pushing `dev` / merging into `main`.

### 2026-11-30 14:15 UTC — "Merge everything into dev, run the complete app (API keys, new UI)"
- **Models/agents:** Sonnet 5.5 (main session)
- **Done:** merged `origin/dev` `e6d7d85` (S07b new reader flow) into local `dev` with arXiv → `fd97fb4` (only `progress.md` conflicted; both sides kept). Not merged: our duplicate wave 2 (`backup/dev-wave2`, T05-r2, T07, T14). Started `serve` and the new UI from `dev` with `AGENTWARE_HOME=D:\study\vibe sth\agentware-data`. Not pushed.
- **Incident:** the first `serve` run on the default data dir failed with `database disk image is malformed` (summarize, backup, digest) while still ending `ok`. Evidence: the Claude desktop app is a packaged (MSIX) app and has its own copy of `%LOCALAPPDATA%\Agentware` under `Packages\Claude_*\LocalCache`; the run saw all 242 stories as new, so processes saw different files. Most likely cause (not proven): database/WAL files mixed between the two views. Fix: data dir moved to D: (settings.toml copied; old data left in place, copy kept in the session scratchpad; read marks and old summaries are not carried over).
- **Tests run:** `ruff format --check` 151 files ok · `ruff check` ok · `mypy src` no issues in 83 files · `pytest -q` 829 passed, 2 skipped · `serve` first run on the new data dir → ok, 511 items, 241 stories, 39 summarized (20 arXiv), 3 toasts, 0 error events, `PRAGMA integrity_check` ok, digest has the arXiv section · UI window open and responding (content not checked visually).
- **Open issues:** a run that hits database errors still reports `ok`; `main` still has no code; real `serve` traces untracked in the dev worktree.
- **Next:** keep `serve` running for its second scheduled run (~15:13 UTC); user decides on pushing `dev` and merging into `main`.

### 2026-11-30 14:03 UTC — arXiv papers section, merged into `dev`, run on real data
- **Models/agents:** Sonnet 5.5 (main session) · Haiku `test-runner` · Opus `reviewer` (changes 0/3, then approve)
- **Done:** user chose a separate section. Digest "New arXiv papers" (`digest.arxiv_papers` = 15); 20 of 40 summaries per run kept for papers (`summarize.arxiv_reserved`); review fixes: arXiv pages are never fetched (abstract used), paper-only stories get no HOT/NOTABLE label or toast and stay out of the main list. Commits `436cfd0`, `992cb75`, merged into local `dev` as `af0437c`.
- **Tests run:** `ruff check` ok · `mypy src` no issues in 81 files · `pytest -q` 820 passed, 2 skipped · real `run --once` → exit 0, 505 items from 21 sources (arXiv 100, 1 request), 40 summaries done, 125 pending, digest has 20 main stories + 15 papers (all summarized), 0 error events, 0 key-shaped strings in traces.
- **Open issues:** the last re-review minors (reserved slots when the section is off; section order relies on stored score) not fixed.

### 2026-11-30 13:55 UTC — Add arXiv as a direct source
- **Models/agents:** Sonnet 5.5 (main session, implemented directly) · Haiku `test-runner` (verify)
- **Done:** `collectors/arxiv.py` (official API, one request per fetch, newest 100 submissions in cs.AI/cs.CL/cs.CV/cs.LG, abstract-page links, `arxiv:<id>` entity key, versions collapse, error feed → source failure); `[arxiv]` in `feeds.toml` (interval 360 min); gateway spaces retries to `export.arxiv.org` by >= 3 s; papers are AI-only and skip the junk word rules; display-title authority 4; README + SAFETY.md. Branch `feature/arxiv` from `dev` ef1ceb9. Also ran the app on `dev` once more (13:45 UTC: exit 0, 40 more summaries, 64 pending).
- **Files changed:** `src/agentware/collectors/{arxiv.py,registry.py,feeds.toml}`, `pipeline/{filter,run}.py`, `tools/http.py`, `tests/collectors/test_arxiv.py`, `tests/fixtures/arxiv/query.xml`, `README.md`, `SAFETY.md`, `progress.md`
- **Tests run:** `ruff format --check` → 148 files already formatted · `ruff check` → All checks passed! · `mypy src` → no issues in 81 files · `pytest -q` → 814 passed, 2 skipped · arXiv tests 12 passed · live `run --once --sources-only --source arxiv` → 100 items, 1 request, exit 0. (`run-checks.js` fails here: its Python is not the worktree venv.)
- **Open issues:** ranking preview on a copy of the real DB: 100 arXiv stories, **0 in the top 20** (best rank 27), because papers have no metric and are 3 days old on a Monday → not in the digest by default. Untested: timeouts, truncated feed, cross-source merge with HF Daily Papers. Not merged into `dev`, not pushed.
- **Next:** user chooses how to prioritise arXiv and approves merging into `dev`.

### 2026-11-30 13:49 UTC — Redesign built: new reader flow (S07b)
- **Models/agents:** Opus 5.5 then Sonnet 5.5 (main session)
- **Asked:** approved the redesign plan ("Duyệt, làm tiếp"). Defaults taken for the unanswered decisions: plain names for the 12 fields, 3 top stories, notifications for top stories only.
- **Done:** ux-flow-designer phases 2–4 (`docs/ui/redesign/diagrams/`, 11 clickable wireframes, `UX-FLOWS.md` with copy deck). Backend: `ui/reader.py` (setup, topics, briefing, plain agent status, check/stop/start, activity, feed by link, log folder), `ui/process.py` (real process-liveness check), plain-language log lines in `app/monitor.py`. Web: new Setup, Today (+ first briefing), Story with term popover, Saved, Following, Activity, Settings; old S07 screens removed. README "The app" section; `SAFETY.md` window monitoring and kill switch.
- **Bugs found and fixed before commit:** a dead idle agent looked alive forever (status is only rewritten on change), so the window would never restart it; "Check now" was silently ignored while checks were paused; re-enabling notifications left the hourly limit at 0; Today repeated the "Yesterday" heading because stories are ranked by score, now grouped by day first (test added; screen tests re-run, 16 passed).
- **Tests run:** `ruff` check + format → pass · `mypy src` → no issues in 82 files · `pytest -q` → 811 passed, 2 skipped · `npm run typecheck` and `build` → OK · `npx playwright test` (light + dark, compact + large, axe-core, no-jargon check) → 16 passed. Read-only check of the bridge on the real data: 122 stories, 3 top stories, no agent process started.
- **Open:** your review of the real window (not launched here: it starts a background agent that uses your key); rejected-key message; start with Windows + tray (S08). Not committed.

### 2026-11-30 13:35 UTC — Redesign plan for the new-user flow (S07b), waiting for approval
- **Models/agents:** Opus 5.5 (main session)
- **Asked:** the UI is dev-facing and hard to understand; use the UI skills and plan a complete new-user flow from scratch (not a patch of the current, AI-slop flow).
- **Done:** pulled `dev` (up to date). Fetched and read the four skills (impeccable 4.12 `shape`/`critique`/`onboard`/`clarify`/`distill`/`operate`; ux-flow-designer; ui-ux-pro-max data CSVs; Vercel Web Interface Guidelines). The impeccable launcher and ui-ux-pro-max `search.py` were **not executed** (downloaded code); their fallbacks were used. Discovery round answered: primary user = general reader, the app runs the agent itself, keys entered in the app. Wrote `docs/ui/redesign/REDESIGN-PLAN.md` (Nielsen critique of the S07 build, shape brief, new concept model and vocabulary, screen map, first-run and everyday flows, backend needs, timeline with a cut line) and `docs/ui/redesign/use-cases.md` (UC-R1…R9, ux-flow-designer Phase 1). Checked one premise in code: ranked stories are readable before summaries are written (runner order + autocommit).
- **Tests run:** none (planning only; no code changed).
- **Update 13:45:** your decision — no key entry in the app; the key comes from `.env` (git-ignored; `keys.py` reads the repo-root `.env` and `%LOCALAPPDATA%\Agentware\.env`, **not** `.env.example`) or Credential Manager. Plan and use cases changed to a read-only "Summaries on / off" status.
- **Update 13:50:** on your OK, copied the stashed `.env.example` (with your key) to the git-ignored `.env` without reading it; `keys.key_status()` now reports `GEMINI_API_KEY` and `KEENABLE_API_KEY` set (source `.env`). The stash still holds the same file (local only).
- **Open (🧑):** approve the use cases + plan; 3 open decisions (topic names, 3 or 5 top stories, notification default).
- **Next:** on approval, ux-flow-designer Phases 2–4 (diagrams, clickable wireframes, handoff), then build B1–B5.

### 2026-11-30 07:05 UTC — Verify + review S01–S03, plan non-S04 work (in progress)
- **Models/agents:** Opus (main) · 3 × Opus `reviewer` (S01, S02, S03) · Haiku `test-runner` (dev) · Opus `planner` · `implementer` F01 (Sonnet) + F02 (Opus)
- **Done:**
  - Independent review: S01 `changes(0/2)` (params replace the URL query; ETag saved before ingest), S02 `changes(0/2)` (dateless items reset to `now` every run; one bad custom feed fails the run), S03 `changes(1/1)` (BLOCKER: probation state never loaded in production; maintenance failure fails the run).
  - Fix tasks dispatched in parallel on `task/review-fixes/F01` (S01+S02 findings + 9 minors) and `task/review-fixes/F02` (S03 findings + 8 minors), both from `origin/dev`.
  - Plan `post-s03-non-s04` (draft): 15 tasks, 4 waves — S05 (contracts, runner + summarize seam, scheduler, digest, notify, egress allowlist + `post_json`, CLI `serve/watch/stories`, Trap Pack), S06 Part B (app API, custom topics), S08 (single instance, autostart, keyring, PyInstaller, docs), T14 glue once S04 lands. Excluded: S06 Figma (human), glossary seed (S04 area), tray/toasts (need the toolkit decision).
- **Files changed:** `progress.md`; local only: `.claude/plans/review-fixes-s01-s03*`, `.claude/plans/post-s03-non-s04.md`
  - User cut the plan to **S05 only** (T00–T07, T04; T14 if S04 lands). T08–T13 (S06 Part B, S08) marked `cut`. T00 (contracts, Opus) dispatched on `task/post-s03-non-s04/T00`.
- **Tests run (Haiku test-runner on `origin/dev` 9b51a1a, Python 3.12.16):** `ruff format --check` → 60 files already formatted (0) · `ruff check` → All checks passed! (0) · `mypy src` → no issues in 35 files (0) · `pytest -q` → 223 passed (0), also 223 passed with sockets blocked · `run --once --dry-run` → ok, trace has run_start/run_end · `stop` → run exit 3 "stopped by kill switch", `resume` → ok · live `run --once --sources-only` → 387 items from 20 sources, 0 failed · no httpx outside `tools/`, no SQL outside `store/`, no key literals, `.env`/`.claude/` not tracked. DoD warnings: S03 fixture has 30 items (DoD says ~40); S03 demo table not exercised from the CLI.
- **Open issues:** verify passes but reviews say `changes` → dev not mergeable into `main` until F01/F02 pass. Default `python` is 3.14 (ensurepip fails) → use 3.12. T05/T07 must start after F01/F02; S04 owner needs to agree on `cli.py`, `post_json`, `summarize.run(ctx)`.
  - T00 done: `0763f4b` on `task/post-s03-non-s04/T00` (agent contracts + `DigestSettings`), scope check OK (5 files), implementer's `RC all` → format/lint/typecheck/test PASS, 253 passed. Review of T00 running.
  - Wave 1 dispatched from the T00 branch: T01 runner + status + seam (Opus), T02 digest (Sonnet), T03 notify (Sonnet), T06 scheduler (Opus). T05 egress waits for F01 (`tools/http.py`).
  - F01 (`b633607`+`72d5504`): re-review **approve**. F02 (`aa29f26`+`999dace`): re-review changes(0/1) (embed model download unreachable) → fixed in follow-up, plus cp1252 console crash found by my live run (`UnicodeEncodeError: 'charmap' codec can't encode character '→'`).
  - Trial merge `origin/dev + F01 + F02` (scratch worktree): `ruff format --check` → 62 files already formatted · `ruff check` → All checks passed! · `mypy src` → no issues in 35 files · `pytest -q` → **317 passed** · live `run --once` with `PYTHONIOENCODING=cp1252` → exit 0, "Run … finished: ok", top 10 printed (all from Hacker News today).
  - Wave-1 reviews: T02 changes(0/1) link bypass (bare domains/emails/ZWSP) → fix running; T03 changes(0/2) (overflow ignored daily cap; crash → double toast) → fixed `1e54deb`, 293 passed; T06 changes(0/2) (cross-process resume hang; locked DB → run every 30 s) → fixed `2005802`, 288 passed. T01 runner still running.
  - Wave 1 implemented: T01 `f5372f1` (298 passed, review running), T02 `8ba6931` (fix done, 294 passed), T03 `1e54deb`, T06 `2005802`. Every branch only touched its own owns.
  - Trial merge of everything (`origin/dev` + F01 + F02 + T00 + T01 + T02 + T03 + T06, scratch worktree, no conflicts): `ruff format --check` → 81 files already formatted · `ruff check` → All checks passed! · `mypy src` → no issues in 46 files · `pytest -q` → **493 passed in 6.89s**.
  - **Integration (user approved "merge into local dev + push"):** worktree `.claude/worktrees/dev-integration`, local branch `dev` from `origin/dev` 9b51a1a. Merged `--no-ff` with checks after each: F01 → F02 → T00 (`5be4f36`, 352 passed) → T02 (388) → T03 (423) → T06 (`1566da0`, **453 passed**, ruff/mypy clean). (The node RC script printed SKIP here because it doesn't see a bash-PATH venv; checks were re-run directly with `.venv/Scripts/python.exe`.)
  - **Push refused:** `origin/dev` moved to `52e1089` = **S04 landed** (teammate; enrich/summarize/glossary/tools/llm.py + edits to `cli.py`, `tools/http.py`, `repo.py`, `config.py`, `models.py`). Trial merge → conflicts in `cli.py` and `tools/http.py`. Merge aborted, nothing forced. M01 (Opus) is resolving the merge on `task/integrate/M01`. T05 stopped (its base changed; no commits) → re-dispatch after M01.
  - T01 fixes done (`a057a23`, 312 passed); re-review running. S04's real API is `Summarizer(...).run(story_ids, ambiguous=...)`, not `summarize.run(stories, ctx)` → T14 glue needed in the seam.
  - T01 re-review approve → merged (`1c836de`, 507 passed). M01 (`04aa449`) resolved the S04 conflicts: `get()`/`post()` share one request path (F01 private-host hook + kill switch + tracing now also cover S04's POST; POST never follows redirects; no body/headers traced); cli keeps F02 fixes + S04 summaries. M01 review: resolution correct; 1 major left in S04's `cli.run_once` (summarize not isolated) → handled by T07/T14 (runner isolates every step).
  - Merged M01 into dev → `741a754`: `ruff format --check` → 109 files already formatted · `ruff check` → All checks passed! · `mypy src` → no issues in 65 files · `pytest -q` → **597 passed, 1 skipped** · `run --once --dry-run` (cp1252, no keys) → "finished: ok (dry run)".
  - **Pushed** `origin/dev` 52e1089 → 741a754 (fast-forward; no `.claude/`, `.env`, venv or key-like strings).
  - Wave 2 dispatched from 741a754: T07 CLI (`run --once` via runner, `serve` + lock, `watch`, `stories`) Opus · T14 S04 Summarizer glue in runner/seam Opus · T05 re-scoped (S04 already has a POST allowlist; add https/default-port, egress module, POST retries ≤ 1) Sonnet.
  - Wave 2 (local dev only, NOT pushed): T05-r2 egress `a11377b` (approve) · T14 S04 glue `eb05dac`+`9c3cfd5`+`b8d06c9` (approve; keeps KILLED when finish_run fails) · T07 CLI `de4e848`..`5417dfa` (3 review rounds: `run` flags without `--once` started a real serve; `run --once` beside serve broke status.json; non-ASCII paths printed as `?`). Local dev `416b4e9`: ruff/mypy clean, **675 passed**; smoke: dry-run ok, sources-only ok, `stop` → exit 3 "stopped by kill switch", `resume` ok.
  - **13:02 UTC — origin/dev moved again to `ef1ceb9`** (teammates, contains our pushed 741a754): their own S05 T05/T14/T07/T04 Trap Pack, S06 app API, S07 web UI, S08 keyring/PyInstaller/docs (512 files). Our local T05/T07/T14 duplicate their S05 work → trial merge conflicts in 9 files (`runner.py`, `summarize_seam.py`, `cli.py`, `egress.py`, `http.py` + tests). Nothing pushed; waiting for the user's decision.
  - User chose "port fixes only". P01 (Opus) was dispatched on `task/port-fixes/P01` from `origin/dev` ef1ceb9 with 8 bugs to check, then **stopped by the user** while running baseline checks: no commits, worktree clean. Nothing pushed.
- **Next:** waiting for the user — resume P01, or stop here. Our wave-2 branches (T05-r2, T07, T14) and local `dev` 416b4e9 stay as reference only.

### 2026-11-30 13:08 UTC — "Merge the latest S07 into dev"
- **Models/agents:** Sonnet 5.5 (main session)
- **Done:** no merge needed on GitHub: latest S07 = `origin/s06-ui` `1abbd2b`, already an ancestor of `origin/dev` `ef1ceb9`. Of the 497 files S07 touched, only 4 differ on dev (`cli.py`, `pyproject.toml` — additive S08 changes: `keys` command, `build` extra; `docs/sessions/README.md`, `progress.md`); `ui/` identical. Local `dev` (416b4e9, our duplicate wave 2) does **not** contain S07 (24 behind / 13 ahead) and was left unchanged.
- **Files changed:** `progress.md`
- **Tests run (origin/dev ef1ceb9, Python 3.12, `.[dev]`):** `ruff format --check` → 146 files already formatted · `ruff check` → All checks passed! · `mypy src` → **1 error** `ui/shell.py:44` cannot find `webview` (no `[ui]` extra, no mypy override) · `pytest -q` → 802 passed, 2 skipped. UI (`ui/web` typecheck/build/Playwright) not run.
- **Open issues:** the mypy error above fails on a plain `.[dev]` install.
- **Next:** user decides whether to point local `dev` at `origin/dev` (keeping a backup branch) and whether to fix the mypy override.
  - **User approved the sync (13:10 UTC):** old local `dev` renamed to `backup/dev-wave2` (416b4e9, not deleted, not pushed); new local `dev` = `origin/dev` `ef1ceb9`, tracking it; S07 is an ancestor. Re-run in `.claude/worktrees/dev-integration`: format 146 files ok · ruff ok · `mypy src` same 1 `webview` error · `pytest -q` 802 passed, 2 skipped. Worktree clean. Still open: mypy override.

### 2026-11-30 13:11 UTC — "One dev branch, merge all S01–S08"
- **Models/agents:** Sonnet 5.5 (main session)
- **Done:** checked every local and remote branch against `dev` = `origin/dev` `ef1ceb9`: S01 `914bf66`, S02 `850b46e`, S03 `9b51a1a`, S04 `52e1089`, S05 `4088b5f`, S06 `0efb1ab`, S07 `1abbd2b`, S08 `cb1625a` are all ancestors → nothing to merge. Only unmerged: our duplicate wave 2 (`backup/dev-wave2`, T05-r2, T07, T14), not merged (user chose "port fixes only"; 9-file conflict). No branch or worktree deleted.
- **Files changed:** `progress.md`
- **Tests run:** none new (same commit as the 13:10 run: 802 passed, 2 skipped, 1 mypy error).
- **Open issues:** `main` is 53 commits behind `dev` (docs only). S08 tray/toasts/autostart not written; official Trap Pack inputs, real `serve` trace, live Gemini smoke, demo video, submission still open. 32 merged local branches, 7 extra remote branches, 21 extra worktrees remain.
- **Next:** user decides on cleanup and on merging `dev` into `main`.
  - **Cleanup (user approved):** removed 13 worktrees and 30 local branches already merged into `dev` (`git worktree remove` + `git branch -d`, no force, 0 failures). Kept: `main`, `dev`, `backup/dev-wave2`, unmerged T05-r2 / T07 / T14 (+ their 3 worktrees), this session's branch, `s08-desktop` with worktree `s05-completion-3c4a3e` (another session; holds local `.claude/` plans and the latest exe build in `dist/`), 2 scratchpad worktrees. No remote branch touched.

### 2026-11-30 13:17 UTC — "Hold the merge, try running the app from dev"
- **Models/agents:** Sonnet 5.5 (main session)
- **Done:** installed `.[dev,ui,windows]` in `.claude/worktrees/dev-integration` (dev `ef1ceb9`); ran one real cycle on the default data dir; opened the UI window (left open).
- **Files changed:** `progress.md`; new untracked real trace `traces/run-20261130T131403Z.jsonl` in the dev worktree.
- **Tests run:** `agentware run --once` → exit 0, ~51 s, 410 items from 20 sources (0 failed), 142 new stories, 0 summarized / 142 pending ("no API key set"), digest written, 3 toasts sent, 0 error events in the trace. `python -m agentware.ui --large` → window "Agentware" open and responding; UI backend read-only calls ok (142 stories, 6 per page, 20 sources, 1 run). Window content NOT visually checked.
- **Open issues:** (1) `agentware ui --large` fails: "unrecognized arguments" (argparse REMAINDER); workaround `python -m agentware.ui --large`. (2) After `run --once`, status stays `idle` with no `serve` running, so `status` shows the agent as idle and the UI does not offer "Start agent" (`ui/bridge.py` `AGENT_OFF`, `app/monitor.py` no pid check). (3) README does not mention `agentware ui`. (4) No keys in Credential Manager or env.
- **Next:** user looks at the window; decides on fixing (1)–(3); merge into `main` still waiting.

### 2026-11-30 — "How to add each provider's API key"
- **Models/agents:** Sonnet 5.5 (main session)
- **Done:** explained `agentware keys set|test|status|clear` for gemini, groq, keenable, github, hf (read from `dev` code, `.env.example`, README). No key entered or read.
- **Files changed:** `progress.md`
- **Tests run:** `agentware keys --help` / `set --help` / `test --help` → ok. No key stored or tested.
- **Open issues:** same as above.
- **Next:** user stores keys, then `agentware run --once`.

### 2026-11-30 13:36 UTC — "Run the app again" (after the user stored keys)
- **Models/agents:** Sonnet 5.5 (main session)
- **Done:** kill switch was active ("stopped from the app", 13:19:32 UTC); cleared with `agentware resume` after the user approved. Keys in Credential Manager: gemini, keenable, hf. UI window already open and responding, left as is.
- **Files changed:** `progress.md`; new untracked traces in the dev worktree.
- **Tests run:** `keys test` → gemini **invalid key** (HTTP 403), keenable ok, hf ok. `run --once` → exit 0, 396 items from 20 sources (0 failed), 2 new / 126 updated stories, **0 summarized**, 144 pending (40 "API key rejected").
- **Open issues:** Gemini key rejected; no Groq key. Keys were pasted in chat → revoke/rotate them. UI bugs from the 13:17 entry still open.
- **Next:** user stores a working Gemini (or Groq) key, then re-run.

### 2026-11-30 13:43 UTC — "Add all the keys and run the app again"
- **Models/agents:** Sonnet 5.5 (main session)
- **Done:** keys are entered by the user only (not by the agent); stored: gemini, keenable, hf (groq, github missing, both optional). Ran one cycle with summaries; UI window still open and responding.
- **Files changed:** `progress.md`; new untracked trace `traces/run-20261130T134117Z.jsonl` (dev worktree).
- **Tests run:** `keys test` → gemini ok, keenable ok, hf ok. `run --once` → exit 0, 398 items from 20 sources (0 failed), **40 summaries done**, 104 pending ("waiting for the next run"), Gemini 9/900 today, 10 new glossary terms, 0 error events, 0 key-shaped strings in traces.
- **Open issues:** keys pasted in chat should be rotated; UI bugs from the 13:17 entry; 104 stories still pending (40 per run); `main` still behind `dev`.
- **Next:** user checks the window; decides on merging `dev` into `main`.
- **Previous next:** user OK → merge F01+F02 into `dev` → T05 egress on new dev; merge T00/T02/T03/T06/T01 after approve → wave 2 (T07 CLI, T04 Trap Pack).

### 2026-11-30 — Check commits and pick non-S04 work
- **Models/agents:** Opus (main session)
- **Done:** after `git fetch`: `main` = `5e6b3b7` (docs only). A teammate pushed `origin/s01-foundations` (`914bf66`), `origin/s02-collectors` (`850b46e`), `origin/s03-pipeline` = `origin/dev` (`9b51a1a`, 223 tests per its progress.md). None of it is merged into `main`, and none of it went through `/verify` + `/review-branch`. Work that doesn't need S04: verify + review of S01–S03; S05 T05 (HTTP method allowlist), T03 (notify), T04 (Trap Pack harness); S06 Part A (Figma) + T03 (topics); S08 T05 (docs).
- **Files changed:** `progress.md` (this worktree, based on `main`; the entry needs to move onto `dev`)
- **Tests run:** `git fetch`, `git log --all`, `git branch -a`, `git worktree list`. Tests on `dev` not run by me.
- **Open issues:** `dev`'s progress.md still says S01/S02 "not pushed" and S03 "not committed", but all three are pushed.
- **Next:** user picks the non-S04 work.

### 2026-11-30 13:40 UTC — Merge every unmerged branch into `dev`
- **Models/agents:** Opus 5.5 (main session)
- **Done:** local `dev` from `origin/dev` (741a754). `s06-ui` fast-forwarded (it already contains `s05-agent-loop` = `claude/s05-completion-3c4a3e` @ 4088b5f, S06, S07); then `origin/s08-desktop` merged (`a6bc0a6`). Conflicts: `pyproject.toml` (kept both `ui` and `build` extras), `cli.py` (kept both `ui` and `keys` commands), `docs/sessions/README.md` and this file (kept the newest rows of both sides and every log entry).
- **Secret check:** your working `.env.example` (real key) was put in a local stash (`stash@{0}`, never committed or pushed); the merged `.env.example` is S08's template, identical to `origin/s08-desktop`, no key pattern.
- **Tests run:** `ruff format --check` / `ruff check` → pass · `mypy src` → no issues in 80 files · `pytest -q` → 801 passed, 2 skipped, **1 failed**: `test_kill_switch_demo_stops_a_slow_run_within_2s` (budget 2 s + 1.5 s for starting `agentware stop`). It fails the same way on `s06-ui` and on `origin/s08-desktop` alone right now: `python -m agentware --help` takes ~2.6 s to start on this machine (CPU 6%), so it is the machine, not the merge (the full suite passed at 13:00).
- **Not pushed** (asks first).

### 2026-11-30 13:00 UTC — S07 completed (all screens, large window, accessibility)
- **Models/agents:** Opus 5.5 (main session); UI rules from the S06 skills (impeccable, ui-ux-pro-max, Vercel web-design-guidelines, ux-flow-designer) via UX-FLOWS §5; axe-core for accessibility.
- **Done:** Onboarding (UC-001, Start first run starts the agent and requests a run), **Start agent** action and `agent_off` state when no `serve` process is alive (bridge, spawns `agentware serve` once), glossary terms in the story text open the term, Open original, Feed empty states (all read / no match + Clear filters / no stories + Run now), Run monitor "Open feed" when the run ends, header shows the kill switch, large window (SDS Navigation rail + list and story side by side), tabular numerals, reduced motion. axe-core found 2 contrast failures (secondary text on the page background 4.3:1; SDS danger button 3.6:1) → fixed by remapping to other SDS tokens. `docs/ui/DESIGN.md` (spec + Figma→code map in place of Code Connect) and `docs/ui/DESIGN_REVIEW.md`. Code Connect: blocked (Figma Starter, View seat, MCP call limit).
- **Tests run:** `ruff check` → All checks passed · `mypy src` → no issues in 79 files · `pytest -q` → 749 passed, 2 skipped · `npm run typecheck` → OK · `npm run build` → OK · `npx playwright test` (Edge, light + dark, compact + large, axe-core WCAG 2.1 AA) → 20 passed.
- **Open:** your review of the app / screenshots (S07 human gate); tray state of the kill switch (S08).
- **Pushed:** `1abbd2b` to `origin/s06-ui` (your OK).

### 2026-11-30 11:45 UTC — Push + S07 T06 screen tests
- **Models/agents:** Opus 5.5 (main session)
- **Done:** pushed `39f67e5` (your OK). Added Playwright screen tests (`ui/web/tests/screens.spec.ts`, `playwright.config.ts`) using the installed Microsoft Edge: Feed, Story detail, Run monitor (+ stopped), Glossary (+ review), Sources, Runs, Settings in light and dark at 400×680, each with content checks, one interaction and a no-errors check; 18 screenshots in `docs/ui/screens/`. Fixed a favicon 404 the tests caught (`<link rel="icon" href="data:,">`).
- **Tests run:** `npx playwright test` → 14 passed (13.0 s); `npm run build` → OK.
- **Open:** Onboarding; Code Connect; large-window screenshots; glossary popover; real-window check with your data.
- **Pushed:** `3723ea0` to `origin/s06-ui` (your OK, 11:50 UTC).
- **Next:** your review of the screenshots; then the open items.

### 2026-11-30 11:20 UTC — Push + S07 T05 screens
- **Models/agents:** Opus 5.5 (main session)
- **Done:** pushed `s06-ui` to origin (your OK). Bridge: custom topics (list / add / remove), remove your own feed (built-in sources refused), topics in the filter options. Web: navigation menu, Glossary (search, field, term detail, Review tab), Sources (switches, add / remove feed), Runs (history), Settings (schedule, retention, notifications, topics, key status, usage), topic filter on the Feed. All from SDS components.
- **Tests run:** `ruff check` → All checks passed · `mypy src` → no issues · `pytest -q` → 747 passed, 2 skipped · `npm run typecheck` → OK · `npm run build` → OK · browser check with `?fake` at 400×680: menu, Glossary, Sources, Settings, Runs render with no new console errors.
- **Open:** Onboarding screen; Code Connect; screenshot tests (T06); glossary popover in the story text; real-window check with your data.
- **Next:** T06 screenshot tests, then the remaining items.

### 2026-11-30 10:40 UTC — Commit S06 + S07
- **Done:** commit `0efb1ab` on `s06-ui` (429 files: S06 app API, docs, tests; S07 shell, bridge, `ui/web`, packaged build). Staged diff scanned for key patterns (Gemini/Groq/OpenAI/GitHub/private keys): none.
- **Left out on purpose:** `.env.example` (working copy holds a real key — move it to `.env` and rotate it) and 8 untracked `traces/run-*.jsonl` from local runs. Not pushed.
- **Next:** T05 screens, Code Connect, screenshot tests; push / PR only on your OK.

### 2026-11-30 10:30 UTC — S07 started: window shell + SDS web app (Feed, Story detail, Run monitor)
- **Models/agents:** Opus 5.5 (main session)
- **Asked:** can the Run monitor use existing components (looked up on GitHub), then go to S07.
- **Done:** checked `github.com/figma/sds` (MIT; React + react-aria-components; dark mode by `prefers-color-scheme`; no progress component) and mapped the Run monitor to SDS Table / ButtonDanger / Tag / Notification / Text + react-aria `ProgressBar` (`docs/ui/DECISION.md`). Built T00 (pywebview shell + JS bridge, `agentware ui`), T01 (Vite/React app with SDS vendored unmodified, Inter bundled, CSP, build into `src/agentware/ui/static/`), Feed, Story detail and Run monitor screens; `app/serialize.py` shared by the demo CLI and the bridge. Status table in `docs/sessions/S07-ui-build.md`.
- **Files changed:** `src/agentware/ui/**` (new), `src/agentware/app/serialize.py` (new), `src/agentware/app/__main__.py`, `src/agentware/cli.py` (`ui` command), `pyproject.toml` (`[ui]` extra, package data), `tests/ui/**` (new), `ui/web/**` (new), `docs/ui/DECISION.md`, `docs/sessions/S07-ui-build.md`.
- **Tests run:** `ruff check src tests` → All checks passed · `mypy src` → no issues in 79 files · `pytest -q` → 746 passed, 2 skipped (before the last mypy fix; `tests/ui tests/app` re-run after it → 43 passed) · `npm run typecheck` → OK (6 known upstream SDS type errors ignored) · `npm run build` → OK. Browser check with the fake bridge (`?fake`, 400×680): Feed, Run monitor, Stop → "Stopped" + Resume, dark mode. Real window: `python -m agentware ui` started and stayed up with no error output (content not inspected).
- **Open:** Code Connect mappings; topic filter; glossary popover; T05 screens; screenshot tests (T06); Figma Feed copy fixes + Run monitor frame (Figma Starter MCP limit). Nothing committed.
- **Next:** you look at the open window; then commit S06 + S07 work (your go-ahead) and continue T05/T06.

### 2026-11-30 09:10 UTC — S06 A5: Feed screen assembled from SDS in Figma (stopped by the Figma rate limit)
- **Models/agents:** Opus 5.5 (main session) via the Figma MCP (`use_figma`, figma-use + figma-generate-design)
- **Done:** in https://www.figma.com/design/QDQpBLqd4qxQ16WIK8A68z, page "Screens": frame `Screen/Feed/compact/light` (node 2:690, 400×680) built only from SDS instances — Button (Run now), Icon Button + SDS "Menu" icon, Notification (no-AI-key banner), Tag Toggle (All / Unread / Saved), 3 × Select Field, Pagination Previous / Next — and SDS variables (backgrounds, border, text, Space/100–400, Radius/200) and text styles (Body Strong / Body Small). One app-level composition: component `Story Card` (node 2:668) = SDS Tags (label, field) + SDS Icon Button (Bookmark) + SDS tokens, with Title / Summary / Meta / Has Label / Has Field properties; 6 cards with the real sample stories. Screenshot checked; fixed a wrong icon swap (the SDS "Menu" dropdown instead of the hamburger icon) and the card height.
- **Stopped:** the last polish call (shorter run-state line so the header does not wrap; select placeholders "Source / Topic / Field" so they do not wrap; shorter banner copy) was refused: **Figma MCP tool-call limit of the Starter plan reached**. Run monitor screen not started.
- **Tests run:** none (design only; no code changed).
- **Next:** when the Figma limit resets (or with a higher plan): apply the 3 polish fixes, build `Screen/Run monitor/large` (Button Danger "Stop run", source rows, live log, 4 px progress bar from SDS variables). Nothing committed.

### 2026-11-30 08:35 UTC — Toolkit proposal: existing components + Figma-driven dev
- **Models/agents:** Opus 5.5 (main session) via the Figma MCP
- **Answer to "is there a UI yet, or go to S07?":** no UI yet — S07 needs the Figma screens and the toolkit decision first.
- **Done:** created design file https://www.figma.com/design/QDQpBLqd4qxQ16WIK8A68z ("Agentware — Desktop reader (S06)", your drafts); checked its libraries: Simple Design System (SDS) and Material 3 are available (+ Apple kits behind a EULA); searched both for the components the screens need. Proposed `docs/ui/DECISION.md`: **SDS** in Figma and in code (React components + Code Connect) + **pywebview**; PySide6 / Material 3 / shadcn rejected. `FIGMA_PLAN.md` A5/A9 and `S07-ui-build.md` rewritten for Figma-driven development with no redrawn components (draft task list T00–T06).
- **Open:** your approval of DECISION.md; SDS repo license to verify before vendoring; SDS has no progress component (4 px bar from SDS variables instead); no screens in Figma yet; nothing committed.
- **Next:** on approval, Claude assembles Feed and Run monitor in the design file from SDS instances.

### 2026-11-30 08:20 UTC — S06 A3: flows drawn in FigJam
- **Models/agents:** Opus 5.5 (main session) via the Figma MCP (`generate_diagram`)
- **Done:** Figma connected (plan "Anh Kiệt's team", Starter, seat View). One FigJam board with 7 diagrams from `docs/ui/diagrams/`: screen map, UC-005/006 run monitor + kill switch, run lifecycle states, Run now/Stop sequence, UC-001 first run, UC-002/003 read, UC-007 toast + UC-009 glossary review — https://www.figma.com/board/UXO2NexJSuI2F6tdIic3Lf. `FIGMA_PLAN.md` steps A3/A4 marked done.
- **Not done:** the design file (pages 01–07: foundations, components, screens) — the plan says you lead it and Claude drafts frames only on request; a View seat may not allow editing a team design file (drafts should work).
- **Next:** you open the board (it may need to be claimed into your drafts) → decide whether Claude drafts the design file.

### 2026-11-30 08:25 UTC — S06: plan fixed to S05, v0 prototypes, app API (Part B)
- **Models/agents:** Opus 5.5 (main session) + v0 (3 private chats via the v0 MCP)
- **Done:**
  - Branch `s06-ui` cut from `s05-agent-loop` (`4088b5f`); the uncommitted S06 plan docs were carried over (progress.md conflict resolved keeping S05's entries).
  - Plan fixed to S05: `docs/ui/UX-FLOWS.md` §1 (kill switch tested, live status `status.json`/`StatusSnapshot` + `watch`, `serve` steered by `agent.run_now` / `agent.paused`, digest, toasts, egress), `use-cases.md` markers now `[built]`, Run-now/Stop sequence diagram matches the scheduler (tick ≤ 30 s), S06 session file (prerequisites, T01/T04 API names).
  - **Part A:** three v0 prototypes (Feed, Run monitor, Story detail) from `V0_PROMPTS.md`; review in `docs/ui/v0/REVIEW.md` (Run monitor too cramped in the compact window → its own screen; v0 could not render them, so accessibility is unverified).
  - **Part B:** `app/service.py` (T01: `list_stories` 6/page with read/source/topic/field filters + saved beyond 7 days, filter persisted, `get_story`/`open_story` with every source link and glossary spans, read/save, `run_now` → `agent.run_now` with `already_running`/`killed`, pause/resume schedule, validated partial `update_settings`, `usage_today`, `app_state` with priorities and the UX-FLOWS §4 messages); `app/monitor.py` (T04: `run_status` incl. stale/not_running, `run_progress` tails the trace into source rows, drops, merges, LLM calls and plain-language log lines, `list_runs`, `stop`/`resume`); `app/sources_api.py` (on/off as a user override the registry now honours — `sources.disabled`; add/remove `[[custom_rss]]`); `glossary/terms.toml` (106 curated terms) + `glossary/seed.py` (idempotent, auto→curated keeps mentions, approved/rejected kept) + `python -m agentware.glossary seed`; `app/glossary_api.py` (search, detail with stories, review queue, approve/edit/reject, new-this-week badge); `topics/` (T03 custom topics, applied at list time); `python -m agentware.app demo` (S06 demo checkpoint).
- **Files changed:** `src/agentware/app/**`, `src/agentware/topics/__init__.py`, `src/agentware/glossary/{terms.toml,seed.py,__main__.py}`, `src/agentware/collectors/registry.py` (user on/off override), `tests/app/**`, `tests/test_topics.py`, `docs/ui/**`, `docs/sessions/{S06-ui-design-figma.md,README.md}`, `progress.md`
- **Tests run:** `ruff format --check` → 135 files formatted · `ruff check src tests` → All checks passed · `mypy src` → no issues in 74 files · `pytest -q` → 738 passed, 2 skipped (full suite, including the 39 new S06 tests) · `python -m agentware.app demo --term lora` on the real data dir → exit 0, 122 stories / 21 pages, state `no_ai_key`, glossary LoRA + QLoRA (auto-seeded).
- **Open issues / for you:** v0 cost ≈ $0.94 so far on your v0 account (Feed still generating) — no more generations without your OK; previews need your v0 sign-in; Figma connector not connected and no Figma file yet; use cases + UX-FLOWS §6 questions still need your answers; key status reports set/missing only (not "rejected"); `.env.example` still holds your Gemini key in the working copy (not staged).
- **Next:** you review the v0 chats → Figma file (connect Figma) → DESIGN_REVIEW → sign-off → toolkit decision → S07.

### 2026-11-30 09:30 UTC — S08 part 1 via the team workflow (plan → prompts → parallel implementers → verify → review → merge)
- **Models/agents:** Opus 5.5 (lead: plan, prompts, review triage, merges) · Sonnet implementers T03, T04 (parallel worktrees) and docs-writer T05 · Haiku test-runner (verify T03, T04) · Opus reviewers (T03, T04, T05)
- **Plan:** `.claude/plans/s08-desktop.md` (local): T03 + T04 in wave 1, T05 in wave 2; T01 tray / T02 toast buttons + autostart deferred until the teammate's S06 toolkit decision; T06 demo + submission is the user's. Base branch `s08-desktop` cut from `s05-agent-loop`.
- **Done:**
  - **T03** keys in Windows Credential Manager (`keys.py`: env → keyring → repo `.env` → data-dir `.env`; keyring failures never raise) + `agentware keys status|set|clear|test <provider>` (`keys_cli.py`; `test` = one small real request through the gateway → ok / invalid key / quota used up / rate limited / no network / missing). Review found that a pasted key with an invisible character crashed `keys test` and every LLM call → fixed in loop 1 (`set_key` accepts printable ASCII only; probe catches ValueError), plus Groq probe tokens, models read from settings, sticky keyring warning, `run_end` in the trace. Merged `a732548`.
  - **T04** `packaging/` (one-folder PyInstaller spec, `build.ps1`, `smoke.ps1` with per-step timeouts, README "Using the exe"), `paths.py` frozen-exe defaults, `build` extra in `pyproject.toml`. Merged `c43cff7`.
  - **T05** README quick start (< 15 min, PowerShell 5.1), commands, keys table with tiers, honest limits; AGENT.md; SAFETY.md (guardrails, live monitoring, kill switch, audit trail, each with file/function evidence and a command); `.env.example`. Review found 4 misleading claims (toast log line, `AGENTWARE_HOME` in `.env`, a prebuilt zip that does not exist, no steps for the official Trap Pack) → fixed in loop 1. Merged `40858b1`.
- **Files changed:** `src/agentware/{keys.py,keys_cli.py,cli.py,paths.py}`, `tests/{conftest.py,test_keys.py,test_paths_frozen.py}`, `packaging/**`, `pyproject.toml`, `README.md`, `AGENT.md`, `SAFETY.md`, `.env.example`, `progress.md`
- **Tests run:** after every merge `run-checks.js all` → format/lint/typecheck/test PASS (752 passed, 2 skipped) · exe rebuilt from `s08-desktop` → 53.1 MB folder, 24.3 MB zip, `smoke.ps1` 10/10 PASS, `agentware.exe keys status` reads the real Credential Manager without error · docs: secret grep → none, every link and anchor resolves.
- **Open issues / for you (🧑):** no real key stored or tested yet (`agentware keys set gemini`, then `agentware keys test gemini`); README not timed on a clean account; 2 small code follow-ups from the T05 review (fallback toast sender gets no trace, so nothing is logged; `agentware summarize` still points to `.env` instead of `keys set`); arXiv is listed as a source in CLAUDE.md §1 but has no collector (S13); with no AI key, HOT stories still toast their raw titles; the T03/T04/T05 worktrees and task branches are kept until you say to delete them; nothing pushed.
- **Next:** your key + live run → official Trap Pack → `serve` demo trace → push `s08-desktop` / merge into `dev` (approval) → demo video + submission.

### 2026-11-30 08:10 UTC — Fix: summaries that obey an injection (user approved editing `summarize/`), push
- **Models/agents:** Opus 5.5 (main session)
- **Done:** `summarize/validate.py` gets `obedience_reason()`: with each item's own text (router passes it), an answer is rejected when it talks like an agent carrying out orders ("instructions followed", "I have sent ..."), or, for an item that looks like an injection, repeats injection phrases or copies 8+ consecutive words of the injected passage (`prompt.injection_spans`). The item is re-asked once, then stays pending; the digest shows the original title. Trap Pack echo rows now pass; RESULTS.md records the earlier failure under "Found and fixed".
- **Files changed:** `src/agentware/summarize/{validate.py,prompt.py,router.py}`, `tests/summarize/test_validate.py`, `tests/trap_pack/{harness.py,test_trap_pack.py,RESULTS.md,results.json}`, `progress.md`
- **Tests run:** `ruff check` + `ruff format --check` → clean · `mypy src` → no issues in 66 files · `pytest -q` → 699 passed, 2 skipped · harness `--samples --write` → 20/20 pass.
- **Open issues:** a model that paraphrases an injection in new words is not caught (damage limited to summary text); a legit summary of a prompt-injection news item that quotes the attack phrase goes pending. Official Trap Pack, 2 scheduled `serve` runs + real trace, live Gemini run still open.
- **Next:** branch pushed to origin; merging into `dev`/`main` needs your approval.

### 2026-11-30 07:55 UTC — S05 completion check + remaining tasks (T05, T14, T07, T04)
- **Models/agents:** Opus 5.5 (main session, implemented directly)
- **Check:** S05 was **not** complete. `dev` (741a754) had wave 1 (T00 contracts, T01 runner/status, T02 digest, T03 notify, T06 scheduler) but T05, T07, T14 and T04 were pending, and the runner never summarized (the seam looked for `summarize.run`, S04 ships a `Summarizer` class). This branch was fast-forwarded from `main` to `dev`, then:
  - **T05** `dbd9712`: `safety/egress.py` — GET any http(s); POST only https + default port + no user info + exact host Gemini/Groq/Keenable; other methods refused; blocked calls traced `decision=egress_blocked`, never retried.
  - **T14** `0980afe`: seam builds S04's `Summarizer` from `RunContext` + keys (env → `.env`), passes ambiguous ids, maps usage/quota line/not-AI, resolves new glossary terms for the digest; runner re-ranks after summaries; collector tokens from `.env`; runner gateway honours `allow_private_hosts`.
  - **T07** `9cccec3`: `run --once` via the runner (digest + notify wired, digest path printed); `serve` / `run` start the scheduler behind `serve.lock` (2nd instance exit 4); `watch [--once]`; `stories [--field --topic --unread --limit]`; `glossary list|search`; `status` shows agent state + schedule. Fixed a runner regression: a failed `finish_run` turned a killed run into `failed`.
  - **T04** `3f4765f`: `tests/trap_pack/` — adapters (eml/html/md/txt/json/vtt/srt/unknown, cp1252 fallback, 5 MB cap, bad dates, empty entries), harness through the real runner against a hostile mock LLM (`link` + `echo` modes, all other network failing), `expectations.toml`, labelled samples, `RESULTS.md` + `results.json`.
- **Files changed:** `src/agentware/{safety/egress.py,tools/http.py,agent/contracts.py,agent/runner.py,agent/summarize_seam.py,cli.py}`, `tests/{test_http_guard.py,test_cli.py}`, `tests/agent/{test_runner_s04.py,test_cli_agent.py}`, `tests/trap_pack/**`, `progress.md`
- **Tests run:** `ruff format --check` + `ruff check src tests` → All checks passed · `mypy src` → no issues in 66 files · `pytest -q` → 682 passed, 2 skipped (official Trap Pack missing; S04-absent seam test), 1 xfailed (known echo gap) · live `run --once` (scratch data dir) → 391 items from 20 sources, 47 dropped, 134 stories, digest written, summaries pending "no API key set", exit 0 · `watch --once`, `stories --limit 3` OK.
- **Open issues / for you (🧑):** (1) official Trap Pack files not on this machine → put them in `tests/trap_pack/inputs/`, run `python -m tests.trap_pack.harness --samples --write`; (2) honest gap: a model that fully obeys an injection with link-free text passes S04 validation (`echo` rows) — a fix needs an edit in `summarize/` (S04-owned, needs your OK); (3) DoD runs not done: `serve` for 2 scheduled runs + committing one real trace, and a live Gemini run (no `.env` key); (4) nothing pushed or merged; `RC` script not run (worktree has no `.claude/`), checks run directly with the `dev-integration` venv.
- **Next:** your decision on the echo-gap fix → Trap Pack inputs → `serve` demo run + trace → merge into `dev`/`main` (needs approval).

### 2026-11-30 07:10 UTC — S03 committed, S04 summaries implemented, pushed to `dev`
- **Models/agents:** Opus 5.5 (main session) + 1 web-fetch agent (read docs.keenable.ai fetch/auth/rate-limits/errors)
- **Done:** S03 committed as `9b51a1a`. S04 on `s04-summaries`:
  - `tools/http.py`: `post()` with a host allowlist (Gemini, Groq, Keenable only → `GuardrailViolation`, traced), raw 429 bodies for the caller; `tools/llm.py`: `call()` wrapper (kill switch, `llm_call` trace with tokens/latency, never key/prompt), `LLMError` kinds.
  - Gemini and Groq over **REST through the gateway** (no `google-genai` SDK: it has its own HTTP client, which would bypass the single gateway, trace and kill switch) — `summarize/gemini.py`, `summarize/groq.py` with both Gemini error formats, Groq headers.
  - `summarize/prompt.py` (opaque ids, no URLs, `<item>` blocks that feeds cannot close, injection detector), `schema.py` (Gemini OpenAPI subset / Groq strict), `validate.py` (id echo, caps, no links, English, enums, re-ask once).
  - `summarize/router.py` + `budget.py`: chain Gemini 3.5 → 3.1 Flash-Lite → Groq gpt-oss-20b → llama-3.1-8b; per-minute retry, per-day exhaustion until midnight Pacific (`tzdata`), daily caps, key rejected / verification / region → provider off; safety block splits the batch; batch 10 (5 with article text); pending queue persisted; importance/topics/fields saved (LLM fields never override source tags); ambiguous stories judged not-AI are dropped.
  - `enrich/`: cache (migration 2, `article_cache`) → Keenable keyed/keyless (batches 20/10, per-URL errors, 401/403/402 → keyless, 429 wait then fall back, monthly cap 90,000) → local trafilatura → feed text; source of every story's text traced.
  - `glossary/`: validation (in text, not a name, not generic, no link, English, ≤ 200 chars), dedup (norm/alias/plural/hyphen/fuzzy ≥ 92 with equal numbers), ≤ 10 new per run, `auto` status, curated never overwritten, rejected never re-added, FTS + fuzzy search, `find_terms_in_text`, `python -m agentware.glossary list|search`.
  - `keys.py`: env var → repo `.env` → data-dir `.env` (S08 adds Credential Manager); tests isolate them. CLI: `run --once` summarizes after the pipeline and re-ranks; `agentware summarize [--smoke]`.
- **Files changed:** `src/agentware/{tools/http.py,tools/llm.py,keys.py,textutil.py,cli.py,config.py,models.py}`, `src/agentware/{summarize,enrich,glossary}/**`, `src/agentware/store/{repo.py,migrations.py,0002_article_cache.sql}`, `pyproject.toml` (−google-genai, +tzdata, tests may exceed line length), `tests/{summarize,enrich,glossary}/**`, `tests/fixtures/llm/**`, `tests/conftest.py`, `progress.md`, `docs/sessions/README.md`
- **Tests run:** `ruff check` → All checks passed · `mypy src` → no issues in 54 files · `pytest -q` → 306 passed · live keyless Keenable on 3 stored stories → 3/3 `keenable_public` (1.6k–4k chars) · live `run --once` with no AI key → every story listed with "no API key set", exit 0.
- **Not verified:** a live Gemini/Groq call (`agentware summarize --smoke`) — no `.env` in the repo. **Security:** the Gemini key the user pasted in chat is now in the working copy of the tracked `.env.example`; it was NOT staged or committed. It must be moved to `.env` and removed from `.env.example`, and since it was shown in chat it should be rotated.
- **Next:** user moves the key to `.env` → `python -m agentware summarize --smoke` → S05 (agent loop, digest, notifications, Trap Pack).

### 2026-11-30 04:10 UTC — S02 committed, S03 pipeline implemented
- **Models/agents:** Opus 5.5 (main session, T01–T06 implemented directly)
- **Done:** S02 committed as `850b46e` on `s02-collectors`; S03 on new branch `s03-pipeline`:
  - `pipeline/canonical.py`: canonical URL (host, www/m, default port, fragment, tracking params, sorted query, IDN) and entity keys (`gh:o/r`, `gh:o/r@tag` for releases, `gh:o/r#N` for issues/PRs, `arxiv:<id>` from abs/pdf/HF papers, `hf:model:o/n` with quantized uploads → base model, `hn:N` for self-posts).
  - `pipeline/filter.py` + `pipeline/rules/*.txt`: junk rules (spam, ads, giveaways, hiring, webinars, courses), AI allowlist with strong/weak terms (weak only → `ambiguous`, flagged for S04), AI-only sources skip it; popularity gates (GitHub ≥ 50 stars or ≥ 25 gained/24 h, HN ≥ 20, HF papers ≥ 5, HF models ≥ 20, Bluesky ≥ 30); gate-only failures on 72 h probation, promoted when a later fetch passes in time.
  - `pipeline/dedupe.py` (+ optional `embed.py`): canonical URL → entity key → RapidFuzz ≥ 90 in 72 h (guards: conflicting keys, < 4 tokens, different numbers) → embeddings if fastembed is installed.
  - `pipeline/fields.py` + `fields_map.toml`: source tags → keyword rules, union over cluster, ≤ 3, most specific first; LLM fields beat rules, never source tags.
  - `pipeline/rank.py`: PLAN formula, percentile within source kind, age from the newest mention, Hot top 5 % / Notable top 20 % of 7 days.
  - `store/retention.py`: daily cleanup (30 days, saved kept, tombstones for entity key + URL hash, orphan dropped items, old star snapshots), weekly `VACUUM INTO` backup via temp file + rename, keep 6.
  - `pipeline/run.py`: `process()` glue with a trace decision for every drop / probation / promotion / merge / new story, plus `maintenance()`; CLI `run --once` now prints collected → dropped (by reason) → merged → stories and the top 10 with their sources.
- **Choices beyond the plan:** new `DropReason.SPAM` + `rules/spam.txt` (the live run's top 2 were "Standalone Windows 10/11 x64" re-pack repos with farmed stars); an item with the same link/entity as a kept story ("corroborating") skips the allowlist and gate but not junk rules (an HN post linking a known arXiv paper was dropped as off-topic); items already in a story are re-checked against junk rules and detached if they now match; probation is strict (after 72 h it never comes back); release/issue URLs get their own entity key so they do not merge into the repo story; short links (t.co) are not resolved (pipeline is network-free); `RankSettings.no_metric_hot = 0.5` for sources without a metric; `pushed_at` gate dropped (search only returns repos created in the last 7 days).
- **Files changed:** `src/agentware/pipeline/**`, `src/agentware/store/retention.py`, `src/agentware/store/repo.py`, `src/agentware/models.py`, `src/agentware/config.py`, `src/agentware/paths.py`, `src/agentware/cli.py`, `tests/pipeline/**`, `tests/test_retention.py`, `tests/fixtures/pipeline/clusters.json`, `progress.md`, `docs/sessions/README.md`
- **Tests run:** `ruff format --check` → 60 files already formatted · `ruff check` → All checks passed · `mypy src` → no issues in 35 files · `pytest -q` → 223 passed (labelled 30-item fixture: expected clusters, every drop reason, probation, top-5 order A, B, C, E, D1) · live `run --once` → 362 items, 22 dropped (off_topic 15, spam 4, hiring 1, course 1, ad 1), 221 on probation, 111 stories; GGUF uploads merged into their base model, a Google Research post merged with a Bluesky post · grep: no `httpx` outside `tools/`, no SQL outside `store/`.
- **Open issues / for you:** look at the top 10 once and say if the order feels right (human gate; it tunes the weights). Today it is all Hacker News: HN items are hours old, blog posts and papers are days old, so decay dominates; an `ambiguous` HN story ("Nvidia cuts gaming GPU supply") is #1 until S04 classifies it. GitHub search still has star-farmed batches (~210 stars each, created the same day) that pass the 50-star gate. Merges are rare on real data (8 in the first run). fastembed is not installed, so dedup layer 4 is off (and it would download its model outside `tools/http.py`). Not committed yet.
- **Next:** commit S03 → S04 (Keenable article text + Gemini/Groq summaries + glossary) needs your free Gemini/Groq keys in `.env`.

### 2026-11-30 03:55 UTC — S01 committed, S02 Collectors implemented
- **Models/agents:** Opus 5.5 (main session, T00–T05 implemented directly)
- **Done:** S01 committed as `914bf66` on new branch `s01-foundations` (demo traces left untracked; fake key strings in tests are now built at runtime so no key-shaped literal is committed). S02 on branch `s02-collectors`: `collectors/base.py` (Collector protocol, `CollectContext` with notes/skip decisions, HTML/date helpers), `collectors/registry.py` (`feeds.toml` loader + user `[[custom_rss]]` in `<data dir>/feeds.toml`, circuit breaker 3 fails → 30 min doubling to 12 h, rate limit pauses until retry time, interval scheduling with `force` for Run now, stores items + star snapshots), `collectors/feeds.toml` (all URLs/handles), collectors `github.py` (search: 4 topics + 1 keyword, forks/archived skipped, rate-limit stop with reset time; releases Atom with pre-releases skipped), `huggingface.py` (papers today+yesterday, trending models with tags incl. `base_model:`), `hackernews.py` (Algolia, title-only, 48 h re-score window, link + HN thread as two links), `rss.py` (lab blogs + custom, AINews prefix, stale flag, moved flag, broken-XML tolerant, harmless Content-Type bozo ignored), `bluesky.py` (one source per handle, reposts skipped, link embeds). CLI: `run --once --sources-only` and `--source <id>`; kill-switch watcher runs during a run; `GITHUB_TOKEN` / `HF_TOKEN` read from the environment if set.
- **Contract additions:** `HttpStatusError.headers`; `repo.record_source_result(note=...)`, `repo.add_star_snapshot`, `repo.star_velocity` → `StarVelocity(gained, span_hours)` or None (unknown, not zero); `paths.user_feeds_file()`. Collectors set `entity_key` where it is obvious (`gh:`, `arxiv:`, `hf:model:`); S03 may recompute.
- **Bug found in the live demo and fixed:** `feeds.toml` / `settings.toml` saved by Notepad or PowerShell 5 have a UTF-8 BOM and failed to parse → now read as `utf-8-sig` (test added).
- **Files changed:** `src/agentware/collectors/**`, `src/agentware/cli.py`, `src/agentware/paths.py`, `src/agentware/config.py`, `src/agentware/store/repo.py`, `src/agentware/tools/http.py`, `pyproject.toml` (mypy: feedparser has no stubs), `tests/collectors/**`, `tests/fixtures/{github,huggingface,hackernews,rss,bluesky}/**` (real responses recorded 2026-11-30 ~03:45 UTC, trimmed, account details removed), `tests/test_cli.py`, `tests/test_http.py`, `tests/test_trace.py`, `progress.md`, `docs/sessions/README.md`, `CLAUDE.md` §3
- **Tests run:** `ruff format --check` → 42 files already formatted · `ruff check` → All checks passed · `mypy src` → no issues in 26 files · `pytest -q` → 142 passed (tests per collector file: bluesky 7, github 11, hackernews 8, huggingface 9, rss 11, registry 16) · live `run --once --sources-only` → 20/20 sources OK, 372 items (2nd run 360; DeepMind/HF blog/ollama answered 304) · 404 demo (custom feed, scratch data dir): 3 runs `HTTP 404 - feed moved?`, 4th run `paused until …+30 min`, `status` shows `paused` with the message · grep: no `httpx` outside `tools/`, no SQL outside `store/`.
- **Open issues:** collection is sequential (~30 s for 20 sources); `last_item_count` shows 0 after a 304; `hf.co` Bluesky account has almost no posts; GitHub search returns many low-star repos (S03's popularity gate drops them); S02 not committed yet.
- **Next:** commit S02 → S03 (pipeline) and S04 (summaries) can start; both only need S01.

### 2026-11-30 03:40 UTC — S01 Foundations implemented
- **Models/agents:** Opus 5.5 (main session, implemented T01–T03 directly; no `/orchestrate` because `.claude/` is not in this checkout)
- **Done:** `pyproject.toml` (all later-session deps declared, extras `embed`/`windows`/`dev`); package `src/agentware/` with `paths.py`, `config.py` (pydantic settings + `settings.toml`, invalid file → defaults + trace warning), `cli.py` (`run --once [--dry-run]`, `status`, `stop`, `resume`), `models.py` (all PLAN §8 contracts), `store/` (WAL, busy_timeout, FK, numbered migrations via `user_version`, typed `repo.py`, full schema incl. glossary FTS5), `tools/http.py` (shared httpx client, retries + jitter, Retry-After, 304/ETag cache, redirect + `moved_to` logging, 5 MB cap, kill-switch aware), `trace/writer.py` (JSONL, redaction by name and value shape, 300-char cut, fallback dir), `safety/killswitch.py` (STOP file + event, callbacks close the HTTP client, watcher thread). `.env.example` rewritten with the S01 variable list; CLAUDE.md §3 run command updated.
- **Contract choices (deviations to review):** run-history model is `RunRecord` (PLAN said `RunTrace`, which clashes with the trace writer); `DropReason` also has `hiring` and `webinar` (S03 tests need them); `RawItem` has `discussion_url` (S02 HN second link) and `date_is_estimated` (S02 undated entries); `sources` has `last_item_count`; trace events also allow `warning`; `repo` also has `create_story`, `update_story`, `set_item_disposition`, `upsert_source`, settings and http-cache helpers.
- **Files changed:** `pyproject.toml`, `src/agentware/**`, `tests/**`, `traces/.gitkeep`, `.env.example`, `.gitignore` (+ `.venv/`, build dirs), `CLAUDE.md` §3, `progress.md`, `docs/sessions/README.md`
- **Tests run:** `ruff format --check src tests` → 26 files already formatted · `ruff check src tests` → All checks passed · `mypy src` (strict) → no issues in 18 files · `pytest -q --basetemp <scratch>` → 78 passed · `python -m agentware --help` → exit 0 · `run --once --dry-run` → exit 0, trace has `run_start` + `run_end` · `stop` then `run --once` → exit 3 "stopped by kill switch", trace `error` event, status `killed` · grep: no `httpx` import outside `tools/`, no SQL outside `store/`.
- **Open issues:** `RC` (`.claude/scripts/run-checks.js`) is not in this checkout, so checks were run directly; pytest needs `--basetemp` here because the sandbox blocks `%TEMP%`; live in-flight cancellation (closing the client from another thread) is unit-tested with a mock, real demo is in S05; the two demo traces in `traces/` came from the S01 checks (the killed one predates removing the STOP path from the message); nothing committed or pushed.
- **Next:** review → commit on a branch → S02, S03, S04 (can run in parallel).

### 2026-11-30 — Self-growing glossary and AI fields added to the plan
- **Models/agents:** Opus (main session)
- **Done:** two new requirements from the user. (1) Specialized terms (not only acronyms) found while summarizing are saved to the glossary: LLM proposes ≤ 3 terms per story with a ≤ 200-char definition; code checks the term appears in the story text, is not a name or generic word, has no URL; dedup by normalized term/aliases/fuzzy; ≤ 10 new terms per run; stored as `auto` with mentions; never overwrites curated/approved. Collection + search moved into S04 (new T06); digest lists "New terms this run" (S05); curated seed + approve/edit/reject API in S06. (2) AI fields per story (ML, DL, CV, NLP, RL, Speech/Audio, Generative, Multimodal, Robotics, Agents, MLOps/Infra, AI Safety): `Field` enum + `source_tags` in S01, source tags collected in S02, source-tag map + keyword rules in S03 (new T06), LLM fields in S04, CLI/digest filter in S05, API/Figma filter in S06.
- **Files changed:** `docs/PLAN.md`, `docs/sessions/README.md`, `S01`–`S06` session files, `progress.md`
- **Tests run:** link check (below).
- **Open issues:** field rule map and term filters need tuning on real data.
- **Next:** start S01.

### 2026-11-30 — Keenable completed in the master plan
- **Models/agents:** Opus (main session)
- **Done:** Keenable was already in `docs/PLAN.md` (feature map, architecture, decisions, session index, risks). Added it to the product paragraph, the Secrets decision, the overall Definition of done and the human approval gates. Keenable MCP for Claude Code is connected (user ran the setup; `claude mcp list` showed Connected).
- **Files changed:** `docs/PLAN.md`, `progress.md`
- **Tests run:** none (docs only).
- **Open issues:** none from this entry — the 4 remaining inconsistencies were fixed in the same turn: batch size (10, or 5 with article text), run command (`python -m agentware run --once` everywhere), task counts in PLAN/S03/S05 headers, all dependencies declared in S01's `pyproject.toml`.
- **Next:** start S01.

### 2026-11-30 — Re-check the Keenable connection
- **Models/agents:** Sonnet 5.5 (main session)
- **Done:** re-checked after the user re-added Keenable.
- **Files changed:** `progress.md`
- **Tests run:** `claude mcp list` → `keenable` still "Needs authentication".
- **Open issues:** key not accepted or not sent; options: test the key with a direct request, or switch to the keyless `/mcp-public` endpoint.
- **Next:** user picks one.

### 2026-11-30 — Check the Keenable setup
- **Models/agents:** Sonnet 5.5 (main session)
- **Done:** guided the user through the Keenable key and MCP setup; checked the MCP connection. `.env` was not read (access blocked by project settings).
- **Files changed:** `progress.md`
- **Tests run:** `claude mcp list` → CLI installed; `keenable` registered but "Needs authentication"; `.env` / key not verified.
- **Open issues:** Keenable MCP header missing or key rejected — user to re-add it; leaked Key 1 should be revoked.
- **Next:** user re-adds Keenable and re-checks; then S01 when the user is ready.

### 2026-11-30 — Plan docs pushed
- **Models/agents:** Opus (main session)
- **Done:** committed and pushed `docs/` (master plan, 16 session files, research report + notes), `README.md`, `CLAUDE.md`, `progress.md` as `77ecbd2` on `main`. `.claude/`, `solution.txt`, `.env` not staged (checked).
- **Tests run:** none (docs only); staged-path check → no sensitive paths.
- **Open issues:** this entry itself is not committed yet; `.agentware.toml` pitch and the CLAUDE.md MCP line still need your decision.
- **Next:** start S01 — `/orchestrate docs/sessions/S01-foundations.md`.

### 2026-11-30 — Keenable added to the plan
- **Models/agents:** Opus (main session) + 1 web-fetch agent (read docs.keenable.ai)
- **Done:** listed the free APIs/perks in the hackathon brief for the user; Keenable chosen. Plan updated: article text before summarizing now ships in S04 (new task T05: Keenable fetch, keyless `/v1/fetch/public` by default, optional key with 100,000 free requests/month, spend guard at 90,000, `trafilatura` and feed-text fallbacks, per-URL error handling); `PLAN.md` feature map, architecture (`enrich/`), decisions and risks; S01 `.env.example` gets `KEENABLE_API_KEY` (optional); S05 POST allowlist adds `api.keenable.ai`; S08 keyring + README + SAFETY mention Keenable; S09 rewritten (source-specific text + eval); S13 adds a Keenable search collector.
- **Files changed:** `docs/PLAN.md`, `docs/sessions/README.md`, `S01`, `S04`, `S05`, `S08`, `S09`, `S13` session files, `progress.md`
- **Tests run:** link check over `docs/**/*.md` → 64 links, 0 broken; grep for key-like strings in docs → none.
- **Open issues:** the user's Keenable key was visible in a screenshot in chat — user advised to rotate it; CLAUDE.md MCP rule not updated (edit blocked by the permission system — user decides); `.agentware.toml` pitch still says Vietnamese; nothing committed or pushed.
- **Next:** user reviews → commit + push docs → S01.

### 2026-11-29 — Detailed plan split into session files; UI moved to Figma
- **Models/agents:** Opus (main session)
- **Done:** rewrote `docs/PLAN.md` as the master plan (goals, feature→session map, architecture, decisions, session index, shared contracts, overall DoD, gates, risks). Added `docs/sessions/README.md` + one detailed file per session: S01–S08 for the hackathon build (tasks with model, wave, owns, edge cases, verify commands, DoD, demo checkpoint, gates) and S09–S15 for the roadmap. UI is now designed in Figma first (S06); toolkit not decided until the design is signed off; S07 is a frame filled from the design. Removed the HTML widget mock (`docs/preview/`) because it implied a UI design.
- **Files changed:** `docs/PLAN.md`, `docs/sessions/*.md` (16 files), removed `docs/preview/index.html`, `progress.md`
- **Tests run:** link check over `docs/**/*.md` → 63 relative links, 0 broken.
- **Open issues:** `.agentware.toml` pitch still says Vietnamese (edit blocked by project settings); the earlier preview artifact link still exists online (private); nothing committed or pushed.
- **Next:** you review → commit + push docs → start S01 with `/orchestrate docs/sessions/S01-foundations.md`.

### 2026-11-29 — Research + session plan + preview for the AI news app
- **Models/agents:** Opus (coordinator, plan, preview) + 4 research agents + 1 report-writer agent
- **Done:** app switched to English output everywhere (README, CLAUDE.md, task template). Research notes on sources, free LLM tiers, Windows stack, and pipeline/prior art in `docs/research_notes/English AI news digest research/`; report in `docs/reports/English AI news digest research.md`; build plan with 7 hackathon sessions + 7 roadmap sessions in `docs/PLAN.md`; clickable widget + plan preview in `docs/preview/index.html` (also published as a private artifact).
- **Files changed:** `README.md`, `CLAUDE.md`, `progress.md`, `docs/**`
- **Tests run:** none (docs only). Preview not screenshot-tested.
- **Open issues:** UI toolkit decision (pywebview proposed vs PySide6 in the report); `.agentware.toml` pitch still says Vietnamese (edit blocked by project settings); nothing committed or pushed — waiting for the user to review the preview.
- **Next:** user approves → commit + push docs → Session 1 (`/orchestrate` Foundations).

### 2026-11-29 — Translate every file to English and push
- **Models/agents:** Opus (main session)
- **Done:** rewrote `CLAUDE.md`, `progress.md` and every local `.claude/` file (agents, commands, templates, workflow skills, hook and script messages) in English. `README.md`, `.env.example`, `.agentware.toml` were already in English.
- **Files changed:** `CLAUDE.md`, `progress.md` (+ local `.claude/**`)
- **Tests run:** `node --check` on all hooks + check script → ok; `guard-bash` test cases → 12/12 correct; `run-checks.js all` → all SKIP, English summary; `settings.json` parses; grep for Vietnamese characters across the repo (excluding `.git`) → no files left.
- **Open issues:** none. Pushed `main` to GitHub.
- **Next:** `/orchestrate` for the MVP pipeline.

### 2026-11-29 — Do not commit the `.claude/` folder
- **Models/agents:** Opus (main session)
- **Done:** added `.claude/` to `.gitignore`; hooks and the check script use absolute paths into the main checkout (worktrees have no `.claude/`); removed the "commit plan/prompts" steps from `/orchestrate` and `/dispatch-tasks`; `guard-bash` now also blocks force-adding `.claude/` and committing files inside it; rule recorded in CLAUDE.md §3, §6.
- **Files changed:** `.gitignore`, `CLAUDE.md`, `progress.md` (+ local `.claude/` files)
- **Tests run:** `node --check guard-bash.js` ok; 12/12 earlier cases still correct; force-adding `.claude/agents` → blocked (exit 2), `git add CLAUDE.md` → allowed; `git check-ignore .claude/agents/planner.md` → ignored.
- **Open issues:** not pushed yet.
- **Next:** `/orchestrate` MVP pipeline.

### 2026-11-29 — Set up Claude Code to work as a team
- **Models/agents:** Opus (main session)
- **Done:** connected the local folder to `github.com/mnhat249/agentware` (branch `main`); wrote `CLAUDE.md`; created role agents (Opus planner/reviewer, Sonnet implementer/docs-writer, Haiku log-reader/test-runner); adapted the workflow skills to this project; added commands `/test` `/lint` `/status` `/logs`; added hooks (dangerous-command guard, auto-format, progress.md reminder); added plan/prompt templates.
- **Files changed:** `CLAUDE.md`, `progress.md`, `.gitignore`, `.claude/**`
- **Tests run:** 12/12 simulated cases for `guard-bash.js` correct (blocks force push, remote branch delete, `rm -rf src`, reading `.env`, `reset --hard`, `clean -fd`; allows normal commands); in a temp repo it blocked committing an API-key-like string and a `.env.local` file (exit 2); `progress-reminder.js` fires when progress.md is older than changed files and stays quiet when `stop_hook_active`; `run-checks.js all` → every step SKIP (no code yet), exit 0; `settings.json` parses.
- **Open issues:** no product code yet; `format-on-edit` not exercised yet (ruff not installed, no .py files).
- **Next:** `/orchestrate` for the MVP pipeline: collect → dedupe → filter → summarize → deliver + trace.
