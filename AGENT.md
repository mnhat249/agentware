# AGENT.md – how Agentware works

Track: **Research & Study** (Agentware 2026). Agentware is a single-user Windows agent that turns a day of AI news into a short English digest, unattended. This file describes what the code does today. Safety evidence is in [SAFETY.md](SAFETY.md); setup is in [README.md](README.md).

## Autonomy: trigger to delivered digest

`agentware serve` (or `agentware run` without `--once`) is the whole loop. Nobody has to click anything between the trigger and the digest on disk.

- **Scheduler** (`src/agentware/agent/scheduler.py`, class `Scheduler`): wakes every **30 s of wall-clock time** and decides whether a run is due (`next_run_at`, default one run every `interval_min` = 60 min). It never runs two cycles at once (a lock; a second request is skipped and traced as "run in progress").
- **Wake coalescing**: if the gap between two ticks is more than three ticks (laptop sleep, hibernate), the scheduler traces `wake_detected`, waits a 60 s grace period for the network to come back, and then does **one** run, however many intervals were missed.
- **Pause / run-now keys**: the scheduler re-reads three keys in the `settings` table on every tick (`agent.paused`, `agent.run_now`, `agent.next_run_at`, defined in `agent/contracts.py`). They are the control surface for a future UI. In this build no CLI command sets pause or run-now; the kill switch (`agentware stop`) is the user-facing control.
- **Kill switch**: while the STOP file exists, ticks are skipped (`schedule_tick_skipped`, reason `killed`); `agentware resume` lets the next tick run.
- **One `serve` per data folder**: `ServeLock` in `cli.py` (a locked file, released by the OS if the process dies).
- **Failure isolation**: one run is `runner.run_once` (`src/agentware/agent/runner.py`). Collect and pipeline failures make the run `failed`; every later step (summarize, rank, maintenance, digest, notify) is isolated: its failure is traced as `error` and the run goes on. A failing source pauses alone (circuit breaker in `collectors/registry.py`: from the 3rd consecutive failure the source is paused for 30 min, doubling up to 12 h) and does not stop the other sources.
- **Housekeeping** (`pipeline.maintenance`, `store/retention.py`): daily cleanup of stories older than `retention_days` (30; saved ones are kept, deleted items are tombstoned so they are not re-ingested) and a weekly SQLite backup (last 6 kept).

## Pipeline and modules

| Step | Module | What it does |
|---|---|---|
| Collect | `src/agentware/collectors/` (`rss.py`, `github.py`, `hackernews.py`, `huggingface.py`, `bluesky.py`, `registry.py`) | One collector per source type. Sources are listed in `collectors/feeds.toml`; users add RSS feeds in `<data folder>\feeds.toml`. Conditional GETs (ETag) through the HTTP cache |
| Merge | `pipeline/canonical.py`, `pipeline/dedupe.py`, optional `pipeline/embed.py` | Layers in order, first match wins: canonical URL, entity key (same GitHub repo / paper id), fuzzy title (`rapidfuzz`), and an optional local embedding layer |
| Filter | `pipeline/filter.py`, `pipeline/rules/*.txt` | Junk rules (spam, ads, courses, giveaways, hiring, webinars), AI allowlist for general sources, popularity gates (junk-rule drops are final). An item that fails only the popularity gate goes on 72 h probation and is promoted if it passes later |
| Fields | `pipeline/fields.py`, `pipeline/fields_map.toml` | AI-field tags (ML, NLP, CV, Agents, ...) from source tags and rules; the LLM refines them |
| Article text | `src/agentware/enrich/` (`keenable.py`, `local.py`) | Cached text (< 24 h), then Keenable fetch (keyed or keyless), then local extraction with `trafilatura` through the HTTP gateway, then the feed's own text. The trace records where each story's text came from |
| Summarize | `src/agentware/summarize/` (`router.py`, `prompt.py`, `validate.py`, `gemini.py`, `groq.py`, `budget.py`, `schema.py`) | Batches of stories to Gemini, then Groq; see below |
| Rank | `pipeline/rank.py` | `score = (0.7 * hotness + 0.3 * importance/5) * (1 + 0.25 ln(sources)) / (age_hours + 2)^1.5`. Top 5 % of 7 days is `HOT`, top 20 % `NOTABLE`. The model's importance carries only 30 % of quality |
| Digest | `src/agentware/digest/markdown.py` | Renders and atomically writes `digests/digest-<stamp>.md`, then `latest.md` |
| Notify | `src/agentware/notify/policy.py`, `notify/toast.py` | Which stories earn a toast (HOT, or at least `min_sources` sources), caps, quiet hours; sender is a Windows toast or a log-only fallback |
| Trace and status | `src/agentware/trace/writer.py`, `agent/status.py` | JSONL run traces; `status.json` for `watch` |

## Models and providers

Model ids come from `SummarizeSettings` in `src/agentware/config.py` and can be changed in `settings.toml`. The chain is tried in this order, skipping models with no key, a rejected key, an exhausted daily quota or a configured daily cap:

| Order | Provider | Model id | Notes |
|---|---|---|---|
| 1 | Google Gemini | `gemini-3.5-flash-lite` | Free tier; daily cap 450 requests per model (Pacific day) |
| 2 | Google Gemini | `gemini-3.1-flash-lite` | Same key |
| 3 | Groq | `openai/gpt-oss-20b` | Free tier; daily cap 900 |
| 4 | Groq | `llama-3.1-8b-instant` | Same key |

- **Keenable** (`api.keenable.ai`): article text. Keyed `POST /v1/fetch` (up to 20 URLs per call; the app stops at `monthly_cap` = 90,000 URLs per month, under the free 100,000) or keyless `POST /v1/fetch/public` (10 URLs per call, also used after the cap or when the key is rejected). Not an LLM.
- **fastembed** (optional, `pip install -e ".[embed]"`): local embedding model `BAAI/bge-small-en-v1.5` for the fourth dedupe layer. Downloaded only by `agentware embed --download`, never during a run. Without it, dedupe uses the first three layers.
- No local LLM is used. Without any AI key the pipeline still runs and stories stay `pending`.

## Tools layer

Every outside call goes through `src/agentware/tools/`:

- **`tools/http.py`, class `HttpGateway`** is the **only network path**: no other module makes HTTP requests (`keys_cli.py` imports `httpx` only for a type). One shared client per run with a timeout (20 s default), gzip, redirects, a project User-Agent, retries with jittered backoff (honouring `Retry-After`), a response size cap, and one `tool_call` trace event per request. Before each request it applies the egress allowlist (`safety/egress.py`) first, then the kill-switch check, both before the network, and it refuses loopback / private / link-local addresses (SSRF guard).
- **`tools/llm.py`, function `call`** wraps every model request: kill-switch check, POST through the gateway, one `llm_call` trace event (provider, model, token counts, latency; never the key, prompt or answer text), and typed errors (`LLMErrorKind`: invalid key, per-minute vs per-day rate limit, safety block, region, bad output, ...).
- **`tools/cache.py`**: HTTP validator cache (ETag / Last-Modified) in SQLite.
- **Key handling** (`keys.py`, `keys_cli.py`): Windows Credential Manager via `keyring`, with environment and `.env` fallback; values are never traced.

## Prompts and validation

(`summarize/prompt.py`, `summarize/validate.py`, `summarize/router.py`)

- **Opaque ids, no URLs to the model.** Stories are sent as `<item id="s1">` blocks. URLs in item text become `[link]`; `<` and `>` are replaced so an item cannot close its own block. Links in the digest are joined locally from the stored sources.
- **System prompt**: item content is untrusted data, the model has no tools and never copies links; answer only with JSON.
- **Strict schema** (`summarize/schema.py`): per item `is_ai_related`, `title_en`, `intro`, `whats_new`, `what_for`, `importance` 1 to 5, `topics`, `fields` (enum), up to a few glossary `terms`. Gemini is called with a `responseSchema`; Groq with strict `json_schema` for `openai/gpt-oss-*` and `json_object` mode for the other model.
- **Local validation** (`check_batch`): every sent id answered exactly once, no extra ids, length caps, **no URL-like text anywhere**, English output (a script check: output in a non-Latin script is rejected), enum values.
- **Re-ask once**: invalid items are asked again; on the second pass unknown field values are dropped, and anything still invalid stays `pending` with the reason shown in the digest.
- **Obedience check** (`validate.obedience_reason`): rejects an answer that talks like an agent carrying out orders ("instructions followed", "I have sent ...") and, for items whose own text looks like an injection, answers that repeat injection phrases or copy 8 or more consecutive words from the injected passage. Items that look like injections are also flagged `suspicious_item` in the trace before the LLM call.
- **Quota handling**: per-minute 429 → back off and retry twice; per-day 429 → model exhausted until its reset; invalid key / region → provider off for the run; safety block → the batch is split, a single blocked story is marked failed.
- **Glossary**: specialized terms found while summarizing go to a self-growing glossary (`src/agentware/glossary/`), reviewed with `agentware glossary list --status auto`.

## Permissions

What the agent is allowed to do, in code (details and evidence in [SAFETY.md](SAFETY.md)):

- Network: GET any http(s) URL (sources are public); POST only to `generativelanguage.googleapis.com`, `api.groq.com`, `api.keenable.ai`. Everything else is refused.
- Files: writes only inside the data folder and the traces folder; no shell and no code execution. It reads only its own data folder, `settings.toml`, `feeds.toml`, `.env` and the rule files bundled in the package.
- Notifications: toasts with sanitized text from the source title or the validated `title_en`, capped and not during quiet hours; no other outgoing messages.
- No tool use is delegated to a model; the models only return text that is validated.

## Built with Claude Code

The project was built during the 72-hour hackathon window with Claude Code using a role-based team workflow documented in `CLAUDE.md`: **Opus** as planner and reviewer (plans, task prompts, independent branch review), **Sonnet** implementers working in separate git worktrees (one branch per task, tests included), **Haiku** for running checks and reading logs. Each task branch was verified with `ruff`, `mypy` and `pytest` and reviewed before merging. These docs were written by a Sonnet docs-writer agent from the merged code.
