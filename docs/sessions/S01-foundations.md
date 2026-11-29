# S01 — Foundations

> **Slug:** `s01-foundations` · **Type:** code · **Runs:** alone (wave 0) · **Priority:** must · **Estimate:** 1 session
> Master plan: [`../PLAN.md`](../PLAN.md)

## Goal
The repo has a working Python package, the shared contracts every later session codes against, a SQLite store, the single HTTP gateway, run traces, and a kill switch. `python -m agentware run --once --dry-run` runs end to end with no sources and writes a trace.

## Why it matters
- **Engineering (15%)**: one clean architecture instead of six collectors each inventing their own HTTP and storage code.
- **Safety bonus**: the audit trail (traces) and kill switch exist from the first commit, so everything later is logged and stoppable for free.
- Contracts frozen here let S02, S03 and S04 run in parallel without merge conflicts.

## Prerequisites
- Team setup done (CLAUDE.md, `.claude/` agents, hooks) — ✅.
- Python 3.12 installed. `pip install ruff mypy pytest` available for `RC`.

## Inputs to read
- `CLAUDE.md` §2, §3, §5
- `docs/research_notes/English AI news digest research/windows_desktop_stack.md` (storage, Python version)
- `docs/research_notes/English AI news digest research/news_sources.md` → "Polite polling"

## Design

### Package layout
```
pyproject.toml
src/agentware/
  __init__.py  __main__.py  cli.py  config.py  models.py  paths.py
  store/      __init__.py  db.py  schema.sql  migrations.py  repo.py
  tools/      __init__.py  http.py  cache.py
  trace/      __init__.py  writer.py
  safety/     __init__.py  killswitch.py
tests/
  conftest.py  fixtures/  test_store.py  test_http.py  test_trace.py  test_killswitch.py  test_cli.py
traces/.gitkeep
```

### Data model
| Table | Key columns | Purpose |
|---|---|---|
| `sources` | `id`, `kind`, `name`, `enabled`, `interval_min`, `state` (`ok/paused/error`), `fail_count`, `paused_until`, `last_ok_at`, `last_error` | registry + health |
| `http_cache` | `url`, `etag`, `last_modified`, `fetched_at` | conditional GET |
| `raw_items` | `id`, `source_id`, `external_id`, `url`, `canonical_url`, `entity_key`, `title`, `text`, `author`, `published_at`, `metric_name`, `metric_value`, `fetched_at`, `drop_reason`, `probation_until` | everything fetched |
| `stories` | `id`, `title`, `first_seen_at`, `last_seen_at`, `score`, `label` (`hot/notable/none`), `importance`, `topics` (JSON), `fields` (JSON, subset of the `Field` enum), `fields_source` (`source_tags/rules/llm`) | one per real-world event |
| `story_items` | `story_id`, `raw_item_id` | cluster membership |
| `story_sources` | `story_id`, `source_id`, `url`, `first_seen_at` | "seen in X, Y, Z" |
| `summaries` | `story_id`, `status` (`done/pending/failed`), `reason`, `title_en`, `intro`, `whats_new`, `what_for`, `model`, `created_at` | English summary |
| `user_state` | `story_id`, `read_at`, `saved_at` | read / bookmark |
| `tombstones` | `fingerprint` (entity key or URL hash), `deleted_at` | never re-ingest deleted stories |
| `star_snapshots` | `entity_key`, `metric_value`, `taken_at` | velocity for GitHub/HF |
| `llm_usage` | `provider`, `model`, `day_pt`, `requests`, `tokens`, `exhausted_until` | quota tracking |
| `runs` | `id`, `started_at`, `finished_at`, `status`, `trace_file`, `counts` (JSON) | run history |
| `settings` | `key`, `value` | user settings |
| `glossary` + `glossary_fts` | `id`, `term`, `norm_term` (casefolded, unique), `expansion` (nullable — most terms are not acronyms), `explanation`, `aliases` (JSON), `fields` (JSON), `status` (`curated/auto/approved/rejected`), `first_story_id`, `mention_count`, `created_at`, `updated_at` | specialized-term dictionary; auto terms added by S04, curated seed in S06 |
| `glossary_mentions` | `term_id`, `story_id`, `seen_at` | which stories use a term |

Schema version lives in `PRAGMA user_version`; `migrations.py` applies numbered steps.

### Trace event format (JSONL, one file per run: `traces/run-<UTC timestamp>.jsonl`)
```json
{"ts":"2026-11-30T09:00:01Z","run_id":"r_...","step":"collect","event":"tool_call","tool":"http.get","source":"hn","input":{"url":"..."},"output":{"status":200,"items":17},"ms":412}
```
Events: `run_start`, `tool_call`, `decision` (merge / drop / keep, with `reason`), `llm_call`, `error`, `notify`, `run_end`. Secrets and full page bodies are never written; long text is truncated to 300 chars.

### Kill switch
A flag file `%LOCALAPPDATA%\Agentware\STOP` plus an in-process `threading.Event`. `tools/http.py` and later the LLM tools check it before every call and raise `KillSwitchTriggered`; in-flight `httpx` requests are cancelled by closing the shared client.

## Tasks

| ID | Task | Model | Wave | Owns |
|---|---|---|---|---|
| T01 | Project skeleton + config + CLI | sonnet | 0 | `pyproject.toml`, `__init__.py`, `__main__.py`, `cli.py`, `config.py`, `paths.py`, `.env.example`, `tests/conftest.py`, `tests/test_cli.py`, `traces/.gitkeep` |
| T02 | Models + SQLite store + migrations + repository | opus | 1 | `models.py`, `store/**`, `tests/test_store.py` |
| T03 | HTTP gateway + cache + trace writer + kill switch | sonnet | 1 | `tools/**`, `trace/**`, `safety/**`, `tests/test_http.py`, `tests/test_trace.py`, `tests/test_killswitch.py`, `tests/fixtures/http/**` |

T01 runs first (it owns the shared root files); T02 and T03 run in parallel after it.

### T01 — Project skeleton
- `pyproject.toml`: package `agentware` under `src/`, Python ≥ 3.12, deps `httpx`, `feedparser`, `pydantic>=2`, `rapidfuzz`, `tomli-w`, `google-genai` (S04), `trafilatura` (S04 fallback), `keyring` (S08); optional extras `embed = ["fastembed"]` (S03 layer 4) and `windows = ["windows-toasts"]` (S05/S08); dev deps `pytest`, `pytest-httpx` (or `respx`), `ruff`, `mypy`. Ruff + mypy + pytest config inside. All later sessions' dependencies are declared here so no later task has to edit `pyproject.toml` (a shared file); UI dependencies are added in S07 after the toolkit decision.
- `paths.py`: `data_dir()` → `%LOCALAPPDATA%\Agentware` (override with `AGENTWARE_HOME` for tests), `traces_dir()` → `<repo>/traces` when run from source, otherwise data dir.
- `config.py`: pydantic settings with defaults (interval 60 min, notification caps, retention 30 days); load/save `settings.toml`.
- `cli.py`: `agentware run --once [--dry-run]`, `agentware status`, `agentware stop` (creates the STOP file), `agentware resume`.
- `.env.example`: `GEMINI_API_KEY=`, `GROQ_API_KEY=`, `KEENABLE_API_KEY=` (optional — keyless works), `GITHUB_TOKEN=` (optional), `HF_TOKEN=` (optional), `AGENTWARE_HOME=` — names only, each with a one-line comment on where to get it and whether it is required.
- Update `CLAUDE.md` §3 "Run the agent" to `python -m agentware run --once`.
- **Edge cases:** missing `%LOCALAPPDATA%` → fall back to `~/.agentware`; unreadable `settings.toml` → defaults + a warning in the trace.
- **Verify:** `RC all`; `python -m agentware --help` exits 0.

### T02 — Models + store
- Pydantic models from PLAN §8 with strict types; `DropReason` enum (`ad`, `course`, `giveaway`, `off_topic`, `low_popularity`, `duplicate`, `tombstoned`, `stale`).
- `Field` enum — the fixed list of AI fields used for filtering stories and glossary terms: `ML`, `DL`, `CV`, `NLP`, `RL`, `Speech/Audio`, `Generative`, `Multimodal`, `Robotics`, `Agents`, `MLOps/Infra`, `AI Safety`. Extending it is a numbered change in `models.py` only.
- `RawItem.source_tags: list[str]` — raw labels from the source (arXiv categories, HF `pipeline_tag`, GitHub topics) used by S03 to assign fields without an LLM call.
- `GlossaryTerm` model + `TermStatus` enum (`curated`, `auto`, `approved`, `rejected`).
- `db.py`: connect with WAL, `busy_timeout=5000`, foreign keys on; single writer helper.
- `schema.sql` with every table above + indexes on `canonical_url`, `entity_key`, `stories.score`, `story_sources.story_id`.
- `repo.py`: typed functions only (no raw SQL outside `store/`): `upsert_raw_item`, `get_story_by_key`, `attach_item_to_story`, `set_summary`, `mark_read`, `toggle_saved`, `record_source_result`, `add_tombstone`, `is_tombstoned`, `start_run`, `finish_run`.
- **Edge cases:** DB file locked by another process → retry then clear error; DB from a newer schema version → refuse to open with a message; Unicode titles round-trip.
- **Verify:** `pytest -q tests/test_store.py` (≥ 15 tests, temp DB per test).

### T03 — HTTP gateway, trace, kill switch
- `tools/http.py`: one shared `httpx.Client` (20 s timeout, gzip, follow redirects, `User-Agent: Agentware/0.1 (+https://github.com/mnhat249/agentware)`); `get(url, *, source, conditional=True)` returns `Response | NotModified`; retries 3× with jittered backoff on 5xx/408/timeouts; honours `Retry-After`; never retries 4xx except 429; logs a `tool_call` trace event; logs redirects so moved feeds can be spotted.
- `tools/cache.py`: ETag / Last-Modified stored in `http_cache` through `store.repo`.
- `trace/writer.py`: context manager `RunTrace` that opens the JSONL file, `emit(step, event, **fields)`, redacts keys matching `key|token|secret|authorization`.
- `safety/killswitch.py`: `is_stopped()`, `stop()`, `resume()`, `check()` raising `KillSwitchTriggered`.
- **Edge cases:** 304 response; redirect loop; non-UTF-8 body; huge body (> 5 MB) truncated; STOP file appears mid-retry; trace dir not writable.
- **Verify:** `pytest -q tests/test_http.py tests/test_trace.py tests/test_killswitch.py` with mocked transport — no real network.

## Definition of done
- [ ] `RC all` passes on `main` after merge (format, lint, typecheck, tests).
- [ ] `python -m agentware run --once --dry-run` exits 0 and writes `traces/run-*.jsonl` with `run_start` and `run_end`.
- [ ] `python -m agentware stop` then `run --once` exits with "stopped by kill switch" and a trace `error` event.
- [ ] No module outside `tools/` imports `httpx`; no module outside `store/` contains SQL (checked with `grep`).

## Demo checkpoint
Run `python -m agentware run --once --dry-run` and open the newest file in `traces/` — you see a start and end event and the run in `agentware status`.

## Human gates
- Approve the session plan before dispatch.
- Approve the merge into `main`.

## Risks
| Risk | Mitigation |
|---|---|
| Schema needs changes later | `migrations.py` from day one; later changes are numbered migrations |
| Over-design slows the hackathon | Only the tables listed; no ORM |

## Out of scope
Any real source, any LLM call, any UI.

## Handoff to S02–S05
`models.py`, `store.repo`, `tools.http.get`, `trace.writer.RunTrace`, `safety.killswitch.check` are stable. S02–S04 may start in parallel.
