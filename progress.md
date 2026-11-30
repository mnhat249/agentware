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
| UI design in Figma | ⏳ not started | S06 — toolkit decided after design |
| S05 Agent loop: runner, scheduler, `serve`/`watch`/`stories`, digest, notify | ✅ code done | branch `s05-agent-loop` (pushed; on top of `dev` 741a754); 2 scheduled `serve` runs + real trace still to record (🧑) |
| Trace + audit + kill switch + monitoring + egress guardrail | ✅ code done | JSONL traces, `agentware stop` (killed < 2 s, tested), `watch` live status, `safety/egress.py` allowlist |
| Trap Pack results in `tests/` | 🟡 harness + samples done | `tests/trap_pack/RESULTS.md` (samples 20/20 after the injection-obedience fix); **official inputs not supplied yet** |
| S08 part 1: keyring keys (`agentware keys`), PyInstaller exe + smoke, README / AGENT.md / SAFETY.md / `.env.example` | ✅ merged on `s08-desktop` (40858b1, not pushed) | tray / toast buttons / autostart (S08 T01–T02) wait for the S06 toolkit; README setup not timed on a clean account (🧑) |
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
