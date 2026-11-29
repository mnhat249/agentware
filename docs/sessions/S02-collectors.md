# S02 — Collectors

> **Slug:** `s02-collectors` · **Type:** code · **Runs:** 1 contract task, then 5 in parallel · **Priority:** must · **Depends on:** S01
> Master plan: [`../PLAN.md`](../PLAN.md)

## Goal
Every source in scope returns `RawItem`s through one interface. A source that fails is paused on its own with a readable error; the run continues with the others.

## Why it matters
- **Usefulness**: coverage of the places AI news actually appears.
- **Reliability**: feeds move and APIs time out (two lab feeds moved in 2026); the circuit breaker keeps the agent working unattended.

## Prerequisites
S01 merged (`tools.http`, `store.repo`, `RunTrace`).

## Inputs to read
- `docs/research_notes/English AI news digest research/news_sources.md` — every endpoint below was live-tested there on 2026-11-29.
- Report section "Six source families are free today, but three need workarounds".

## Design

### Collector interface (`collectors/base.py`)
```python
class Collector(Protocol):
    kind: str                     # "github", "hf_papers", ...
    def fetch(self, ctx: CollectContext) -> list[RawItem]: ...
```
`CollectContext` gives `http`, `trace`, `since` (last successful run), `config` and `now`. Collectors never write to the DB; the registry does.

### Sources and endpoints
| Kind | Endpoint | Auth | Interval | Metric |
|---|---|---|---|---|
| `github_search` | `api.github.com/search/repositories?q=<topic or keyword> created:>now-7d&sort=stars&order=desc&per_page=50` for topics `llm`, `ai-agents`, `machine-learning`, `generative-ai`, keyword `"large language model"` | optional `GITHUB_TOKEN` (10 → 30 searches/min) | 60 min | `stargazers_count` + velocity from `star_snapshots` |
| `github_releases` | `github.com/<owner>/<repo>/releases.atom` for a watch list | none, ETag | 60 min | — |
| `hf_papers` | `huggingface.co/api/daily_papers?date=<YYYY-MM-DD>` (today and yesterday) | none (500 req / 5 min) | 60 min | `paper.upvotes` |
| `hf_models` | `huggingface.co/api/models?sort=trendingScore&limit=30` | none | 60 min | `likes`, `trendingScore` |
| `hackernews` | `hn.algolia.com/api/v1/search_by_date?tags=story&query=<term>&restrictSearchableAttributes=title&numericFilters=points>20,created_at_i><t>` for terms `LLM`, `GPT`, `Claude`, `Gemini`, `AI model`, `open source model`, `agent` | none | 30 min | `points`; re-score stories < 48 h old |
| `rss` (lab blogs) | OpenAI `openai.com/news/rss.xml` (3 h, ~870 KB, no validators) · DeepMind `deepmind.google/blog/rss.xml` · Google AI `blog.google/innovation-and-ai/technology/ai/rss/` · Google Research `research.google/blog/rss/` · HF `huggingface.co/blog/feed.xml` · Mistral `mistral.ai/news/rss` · AINews `latent.space/feed` keeping titles that start `[AINews]` | none | 60 min (OpenAI 3 h) | — |
| `bluesky` | `public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed?actor=<handle>&filter=posts_no_replies&limit=30` over a handle list (starting: `simonwillison.net`, `natolambert.bsky.social`, `sungkim.bsky.social`, `hf.co`) | none | 30 min | `likeCount + repostCount` |
| `rss` (custom) | any URL the user adds | none | user-set | — |

All URLs and handle lists live in `collectors/feeds.toml` so moved feeds are a config change, not a code change.

### Circuit breaker (`collectors/registry.py`)
- On error: `fail_count += 1`; after 3 consecutive failures → `paused` for 30 min, doubling up to 12 h; success resets.
- Error messages are human-readable: `HTTP 404 — feed moved?`, `Timed out after 20 s`, `Rate limited, retry at 14:32`, `Feed has not changed in 30 days (stale)`.
- Redirects to a new permanent URL are logged and shown in status (`moved to <url>`).

## Tasks

| ID | Task | Model | Wave | Owns |
|---|---|---|---|---|
| T00 | Collector interface, registry, circuit breaker, `feeds.toml` loader | sonnet | 0 | `collectors/__init__.py`, `collectors/base.py`, `collectors/registry.py`, `collectors/feeds.toml`, `tests/collectors/test_registry.py` |
| T01 | GitHub search + releases + star snapshots | sonnet | 1 | `collectors/github.py`, `tests/collectors/test_github.py`, `tests/fixtures/github/**` |
| T02 | Hugging Face papers + trending models | sonnet | 1 | `collectors/huggingface.py`, `tests/collectors/test_huggingface.py`, `tests/fixtures/huggingface/**` |
| T03 | Hacker News via Algolia | sonnet | 1 | `collectors/hackernews.py`, `tests/collectors/test_hackernews.py`, `tests/fixtures/hackernews/**` |
| T04 | RSS/Atom (lab blogs + custom feeds, AINews filter, staleness) | sonnet | 1 | `collectors/rss.py`, `tests/collectors/test_rss.py`, `tests/fixtures/rss/**` |
| T05 | Bluesky author feeds | sonnet | 1 | `collectors/bluesky.py`, `tests/collectors/test_bluesky.py`, `tests/fixtures/bluesky/**` |

### Common requirements for T01–T05
- Use `ctx.http.get(...)` only. Map each response to `RawItem` with `external_id`, `url` (original link), `title`, `text` (≤ 2,000 chars), `author`, `published_at` (UTC), `metric_name`, `metric_value`, `source_tags` (GitHub `topics`; HF model `pipeline_tag` and `tags`; arXiv categories when present, e.g. `cs.CV`; feed `category` elements). Tags are copied as-is; mapping to fields happens in S03.
- Record one real response per endpoint as a fixture (scrubbed of anything personal) and test against it.
- Emit one `tool_call` trace event per request and one `decision` event per skipped item with the reason.
- Never raise for one bad item; skip it with a trace event.

### Task-specific edge cases
- **T01:** search rate limit reached (403 with `x-ratelimit-remaining: 0`) → stop this run's GitHub calls, report reset time; repo with 0 stars; star snapshot missing for velocity → velocity unknown, not zero; forks and archived repos skipped.
- **T02:** empty papers list on weekends; model re-uploads (GGUF quantizations of one base) tagged with the base model id so S03 can merge them.
- **T03:** stories without `url` (Ask HN) → link to the HN item; HN item linking to a GitHub repo keeps the GitHub URL as `url` and the HN link as a second link.
- **T04:** feed with invalid XML (feedparser `bozo`) still yields what it can; entries with no date use fetch time and are flagged; 304 Not Modified → zero items, success; AINews entries without the `[AINews]` prefix skipped.
- **T05:** deleted or private handle → that handle errors, others continue; reposts skipped; post with an external link embed uses the embed URL as `url`.

## Definition of done
- [ ] `RC all` passes on `main`.
- [ ] Each collector has ≥ 6 fixture-based tests, including at least one failure path.
- [ ] A live run `python -m agentware run --once --sources-only` (flag added by T00) collects from every source; the trace shows per-source counts and any error.
- [ ] Turning a feed URL into a 404 pauses only that source after 3 runs; `agentware status` shows `paused` with the message.

## Demo checkpoint
`agentware status` lists every source with state, last success, item count and last error.

## Human gates
- Approve plan, approve merge.
- Optional: you add a `GITHUB_TOKEN` to `.env` to raise the search limit.

## Risks
| Risk | Mitigation |
|---|---|
| HF endpoints are undocumented and can change | fixtures + loud error in status; config switch to disable |
| Bluesky handles go dormant | handle list in config; staleness flag |
| OpenAI feed is large and has no validators | 3 h interval; only new entries are parsed |

## Out of scope
arXiv, Anthropic sitemap, Meta (S13). Reddit and X (no free access). Dedup and filtering (S03).

## Handoff
`registry.collect_all(ctx) -> CollectResult` returns items per source plus `SourceStatus`; S05 calls it.
