# Agentware AI News Digest — Master Plan

> **Status:** draft, waiting for approval · **Updated:** 2026-11-30 · **Owner:** Opus (tech lead)
> **Detailed plans:** one file per session in [`docs/sessions/`](sessions/).
> **Evidence:** [`docs/reports/English AI news digest research.md`](reports/English%20AI%20news%20digest%20research.md) and [`docs/research_notes/`](research_notes/).
> **Language:** everything is English — repo, app, summaries, glossary.
> **UI:** not designed yet. It will be drawn in **Figma** first (Session 6); no screen layout or UI toolkit is decided in this plan.

---

## 1. Product in one paragraph

A free, single-user Windows background app that collects AI news on a schedule (GitHub, Hugging Face, Hacker News, AI lab blogs, Bluesky, any RSS feed), merges stories that are about the same thing, drops junk, ranks what matters, reads the real article behind each top story (Keenable, with a local fallback), and writes a short English summary for each story with links taken from the original sources. It notifies the user about very hot stories, keeps 30 days of history, and leaves a trace of every run so a human can see what it fetched, decided and called.

## 2. Goals and non-goals

**Goals (hackathon scoring in brackets)**
- Runs unattended from trigger to delivered digest. *(Autonomy 30%)*
- A digest someone would actually read every day. *(Usefulness 25%)*
- Survives broken feeds, timeouts, missing or exhausted API keys and hostile input. *(Reliability 20%)*
- Clean modules, scoped permissions, docs a stranger can follow in < 15 min. *(Engineering 15%)*
- Guardrails in code, live status, kill switch, audit trail. *(Safety bonus +4)*

**Non-goals**
- Multiple users, accounts, sync, cloud hosting.
- Paid APIs or paid tiers of anything.
- Sources without free access (Reddit, X).
- Deciding the UI look before the Figma design exists.

## 3. Feature map → session

| Feature (from the brief) | Session |
|---|---|
| Collect from GitHub, HF, HN, lab blogs, Bluesky; custom RSS; failing source pauses alone | [S02](sessions/S02-collectors.md) |
| Merge duplicates (same repo / paper / link / content); show every source | [S03](sessions/S03-pipeline.md) |
| Drop ads, courses, giveaways, off-topic, low stars/points; dropped items can come back | [S03](sessions/S03-pipeline.md) |
| English title, intro, *What's new*, *What it's for*; Gemini → Groq; links never from AI; clear "why not summarized" | [S04](sessions/S04-summaries.md) |
| Summaries based on the real article text (Keenable fetch, local fallback) — moved up from "could improve" | [S04](sessions/S04-summaries.md) |
| Ranking by hotness, sources, AI importance; Hot / Notable labels | [S03](sessions/S03-pipeline.md) + [S04](sessions/S04-summaries.md) |
| Scheduled runs, Run now, Pause, notifications with hourly cap, traces, kill switch, Trap Pack | [S05](sessions/S05-agent-loop.md) |
| Reading UI: widget, pin on top, light/dark, 6 per page, detail, filters, read/save, Run now, source status, settings, glossary | **Design:** [S06](sessions/S06-ui-design-figma.md) · **Build:** [S07](sessions/S07-ui-build.md) |
| Glossary that grows by itself: specialized terms (not only acronyms) found while summarizing are saved with a short definition and the stories that use them | collection + search in [S04](sessions/S04-summaries.md), listed in the digest in [S05](sessions/S05-agent-loop.md) |
| 100+ curated AI terms, review list for auto-collected terms (approve / edit / reject) | seed + review API in [S06](sessions/S06-ui-design-figma.md), screen in [S07](sessions/S07-ui-build.md) |
| AI fields per story (ML, DL, CV, NLP, RL, Speech/Audio, Generative, Multimodal, Robotics, Agents, MLOps/Infra, AI Safety) and filtering by field | source tags + rules in [S03](sessions/S03-pipeline.md), LLM in [S04](sessions/S04-summaries.md), filter in [S05](sessions/S05-agent-loop.md) CLI/digest and [S06](sessions/S06-ui-design-figma.md) API |
| Tray, close-to-tray, autostart, single instance, toasts, keys in Credential Manager, packaging | [S08](sessions/S08-desktop-packaging.md) |
| 30-day cleanup (keep saved), no re-ingest of deleted items, weekly backup | [S03](sessions/S03-pipeline.md) |
| "Could improve" list + research ideas | [S09–S15](#6-session-index) |

## 4. Architecture

```
                ┌───────────── scheduler (next_run_at, Run now, Pause, kill switch) ─────────────┐
                ▼                                                                                 │
  collectors/   one module per source · circuit breaker · ETag cache · fixtures                  │
                ▼  RawItem                                                                        │
  pipeline/     canonical → dedupe (clusters) → filter (+probation) → fields → rank               │
                ▼  Story                                                                          │
  enrich/       article text: Keenable fetch (keyless or keyed) → local extractor fallback       │
                ▼                                                                                 │
  summarize/    router: Gemini → Groq → pending queue (persisted) · reasons when missing         │
                ▼  terms                                                                          │
  glossary/     validate → dedupe → save auto terms + mentions · FTS + fuzzy search              │
                ▼                                                                                 │
  store/        SQLite (WAL) in %LOCALAPPDATA%\Agentware · retention · backup · FTS5             │
                ▼                                                                                 │
  app/          UI-agnostic service API (list, filter, page, read, save, status, settings, glossary)
                ▼                      ▼                           ▼                              │
  ui/  (after Figma)        notify/ toasts (throttled)      digest/ Markdown digest file          │
  desktop/  tray · autostart · single instance · keyring ────────────────────────────────────────┘
  trace/    one JSONL file per run in traces/  ·  tools/  http + llm wrappers (timeout, retry, trace)
```

**Rule:** everything above `ui/` works headless. The agent is complete and demo-able (Markdown digest + toasts + traces) before any UI exists.

## 5. Decisions already made

| Area | Decision | Caveat | Detail |
|---|---|---|---|
| Runtime | Python 3.12, package `src/agentware/`, run with `python -m agentware` | Windows-Toasts needs ≥ 3.11 | S01 |
| Storage | SQLite WAL, single writer, `busy_timeout`, data in `%LOCALAPPDATA%\Agentware` | keep off OneDrive | S01 |
| HTTP | `httpx` (20 s timeout, gzip, redirects, project User-Agent) + `feedparser`; ETag/Last-Modified cache; honour `Retry-After` | some hosts ignore conditional GET | S01, S02 |
| Sources | verified URLs in `collectors/feeds.toml`; Reddit and X dropped; arXiv and Anthropic later | feeds drift — staleness + redirect checks | S02 |
| Summaries | Gemini `gemini-3.5-flash-lite` → `gemini-3.1-flash-lite` → Groq `openai/gpt-oss-20b` → `llama-3.1-8b-instant`; 10 stories per batch, 5 when article text is included; strict JSON; opaque IDs; no URLs | free limits unpublished; learn from 429s | S04 |
| Article text | **Keenable** `POST api.keenable.ai/v1/fetch` (up to 20 URLs per call, `max_chars` ~4,000, `max_age_hours` 24). Keyless `/v1/fetch/public` by default (free, 1,000 req/h, needs `X-Keenable-Title: Agentware`); optional `KEENABLE_API_KEY` (100,000 free requests/month, then $4 per 1,000 — app caps usage below the free allowance). Fallback: local `trafilatura` extraction, then feed text | page URLs are sent to Keenable; paywalled/blocked pages fall back | S04 |
| Fields | fixed `Field` enum of 12 values; assigned from source tags (arXiv categories, HF `pipeline_tag`, GitHub topics) → keyword rules → LLM; 0–3 per story; separate from the existing topics (*New models*, *Using Claude*…) | rule map needs tuning on real data | S01, S03, S04 |
| Glossary growth | LLM names ≤ 3 specialized terms per story with a ≤ 200-char definition; code accepts a term only if it appears in the story text, is not a name or generic word, and has no URL; dedup by normalized term, aliases and fuzzy match; ≤ 10 new terms per run; saved as `auto`, never overwrites `curated`/`approved` | definitions are model text — shown as "auto" until you approve | S04, S06 |
| Dedup | canonical URL → entity key → RapidFuzz title (≥ 90, 72 h window) → local embeddings (fastembed `bge-small-en-v1.5`, cosine ≈ 0.82) | thresholds are starting values to calibrate | S03 |
| Ranking | per-source percentile of `log1p(metric)` × cross-source boost × importance blend ÷ `(age_h + 2)^1.5` | weights untested | S03 |
| Notifications | token bucket 3/hour, 15/day, once per story, overflow summary toast | tune on real volume | S05 |
| Secrets | `keyring` → Windows Credential Manager (`gemini`, `groq`, optional `keenable`), backend set explicitly; env var only as dev fallback (`.env`, never committed) | ~1,280 chars per secret | S08 |
| Packaging | PyInstaller one-folder, `--windowed`, no UPX + plain `pip install -e .` path | SmartScreen / AV warnings on unsigned exe | S08 |
| **UI toolkit** | **Not decided.** Chosen at the end of S06 from the Figma design (candidates: PySide6, pywebview) | — | S06 |

## 6. Session index

Each session is one Claude Code session driven by `/orchestrate` (see §7). ⏰ Code freeze **2026-11-30 18:00 UTC** (01:00 Dec 1, Vietnam time).

| # | Session | Type | Depends on | Priority for freeze |
|---|---|---|---|---|
| [S01](sessions/S01-foundations.md) | Foundations | code, runs alone | — | **must** |
| [S02](sessions/S02-collectors.md) | Collectors | code: 1 contract task, then 5 in parallel | S01 | **must** |
| [S03](sessions/S03-pipeline.md) | Merge, filter, fields, rank, retention | code: 5 in parallel, then 1 glue task | S01 | **must** |
| [S04](sessions/S04-summaries.md) | Article text (Keenable) + English summaries + glossary growth | code: 1 wrapper task, 5 in parallel, then 1 glue task | S01 | **must** |
| [S05](sessions/S05-agent-loop.md) | Agent loop, safety, digest, Trap Pack | code: 1 core task, then 4 in parallel | S02–S04 | **must** |
| [S06](sessions/S06-ui-design-figma.md) | UI design in Figma + UI-agnostic app API + curated glossary and term review | design + code | S05 | should |
| [S07](sessions/S07-ui-build.md) | UI build (scope set by S06) | code | S06 | should |
| [S08](sessions/S08-desktop-packaging.md) | Tray, toasts, autostart, keys, packaging, docs, submission | code + docs + you | S05 (S07 optional) | **must** |
| [S09](sessions/S09-better-summaries.md) | Better summaries (source-specific text, quality eval) | roadmap | S04 | later |
| [S10](sessions/S10-feedback-loop.md) | Feedback loop + interest profile | roadmap | S07 | later |
| [S11](sessions/S11-settings-onboarding.md) | Live settings, in-app keys, first-run wizard | roadmap | S07, S08 | later |
| [S12](sessions/S12-reading-power-ups.md) | Search, shortcuts, toast buttons, personal ranking | roadmap | S07 | later |
| [S13](sessions/S13-more-sources.md) | arXiv, Anthropic, Meta, more | roadmap | S02 | later |
| [S14](sessions/S14-knowledge.md) | Weekly digest, Q&A with citations, local MCP server | roadmap | S04 | later |
| [S15](sessions/S15-export-notes.md) | Export (Markdown/Obsidian/Notion), notes, tags, phone push | roadmap | S07 | later |

S02, S03 and S04 only depend on S01's contracts, so they can run in parallel worktrees if time is short (their `owns` never overlap).

**If time runs out before the freeze:** ship S01–S05 + the packaging/docs part of S08. The headless agent (Markdown digest + toasts + traces + Trap Pack results) is a complete submission; the UI becomes the first post-hackathon session.

## 7. How every session runs

1. **Opus** reads the session file + `progress.md` + current code, then `/plan-feature` turns the session file into `.claude/plans/<slug>.md`. 🧑 You approve.
2. `/write-task-prompts` — Opus writes a self-contained prompt per task.
3. `/dispatch-tasks` — **Sonnet** implementers run in parallel, one git worktree + branch `task/<slug>/<ID>` each, only touching their `owns`.
4. `/verify` — **Haiku** `test-runner` runs the checks on each branch; **Haiku** `log-reader` summarizes failing logs.
5. `/review-branch` — **Opus** `reviewer` with a clean context answers the 5 review questions.
6. 🧑 You approve → `/integrate-branches` merges in order and re-runs all checks.
7. `progress.md` gets a log entry; the session's *Demo checkpoint* is shown to you; 🧑 you approve any `git push`.

## 8. Shared contracts (frozen in S01)

Every later session codes against these. Changing one needs a wave-0 task of its own.

- `src/agentware/models.py` — `RawItem` (with `source_tags`), `Story` (with `fields`), `StorySource`, `Summary`, `SummaryStatus`, `SourceStatus`, `RunTrace`, `DropReason`, `Field`, `GlossaryTerm`, `TermStatus`.
- `src/agentware/store/schema.sql` — tables listed in [S01](sessions/S01-foundations.md#data-model).
- `src/agentware/tools/http.py` — the only way to reach the network.
- `src/agentware/trace/writer.py` — the only way to write a trace event.
- `src/agentware/config.py` — settings with defaults; user overrides in `%LOCALAPPDATA%\Agentware\settings.toml`.

## 9. Definition of done for the whole hackathon build

- [ ] `pip install -e .` + `python -m agentware run --once` on a clean Windows user account produces a ranked digest with at least 4 working sources.
- [ ] With no API key: digest still produced, every story says why it has no summary.
- [ ] With no Keenable key: article text still fetched through the keyless endpoint; with Keenable unreachable, summaries fall back to local extraction or feed text.
- [ ] Each summarized story shows 1–3 fields; `agentware stories --field NLP` filters correctly.
- [ ] A real run adds specialized terms to the glossary (status `auto`, linked to their stories) and the digest lists them under "New terms this run".
- [ ] `traces/` holds at least one real unattended run, start to finish.
- [ ] `tests/trap_pack/` holds the Trap Pack results with honest pass/fail notes.
- [ ] Kill switch stops a run mid-way and cancels in-flight calls (shown in the demo).
- [ ] README (< 15 min setup), AGENT.md, SAFETY.md, `.env.example` match the real code.
- [ ] No secrets in git; `run-checks all` passes on `main`.
- [ ] Demo video ≤ 3 min and the submission form — done by you.

## 10. Human approval gates 🧑

- This plan and every session plan before dispatch.
- Every merge into `main` and every `git push`.
- The Figma design sign-off and the UI toolkit choice (S06).
- Anything that sends data off this machine beyond fetching public feeds, calling the LLM APIs and sending public article URLs to Keenable (e.g. phone push in S15).
- Adding or changing any API key (Gemini, Groq, Keenable) — you do it yourself; Claude never types or reads key values.
- Demo video and submission.

## 11. Top risks

| Risk | Impact | Mitigation | Session |
|---|---|---|---|
| Time: 8 sessions before the freeze | UI may not ship | Headless agent is complete on its own; UI is S06–S07 | all |
| Free LLM limits change silently | no summaries | learn limits from 429s/headers; pending queue; fallback chain | S04 |
| Keenable unavailable, rate-limited or out of free requests | thinner summaries | keyless → keyed → local extractor → feed text; monthly cap in config; never blocks a run | S04 |
| Feed URLs move | silent data loss | staleness + redirect checks; status shows it; URLs in config | S02 |
| Prompt injection in feed text (Trap Pack) | wrong or harmful summaries | items as data, no tools, ID echo, schema + length checks, local scoring | S04, S05 |
| Windows-Toasts activator in frozen exe untested | toast buttons dead | test early in S08; win11toast fallback; buttons optional | S08 |
| Glossary fills with wrong or junk terms | bad definitions shown to you | in-text check, name/generic block lists, 10 new terms per run, `auto` label, review list in S06 | S04, S06 |
| Dedup thresholds wrong | missed merges or wrong merges | labelled fixture set; tune once on real data; feedback in S10 | S03 |
