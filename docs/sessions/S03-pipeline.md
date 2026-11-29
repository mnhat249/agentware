# S03 — Merge, filter, rank, retention

> **Slug:** `s03-pipeline` · **Type:** code · **Runs:** 5 tasks in parallel, then 1 glue task · **Priority:** must · **Depends on:** S01
> Master plan: [`../PLAN.md`](../PLAN.md)

## Goal
Raw items become ranked stories: duplicates merged into one story that lists every source, junk dropped with a recorded reason, popularity-gated items kept on probation, stories scored and labelled **Hot** / **Notable**, old data cleaned up without re-ingesting it, and a weekly backup.

## Why it matters
- **Usefulness**: the digest is short and clean. The "seen in N sources" view is the app's clearest differentiator — none of the open-source projects surveyed show it.
- **Quota strategy**: every item removed here locally is a token never sent to the LLM.
- **Reliability**: every merge and drop is a traced decision a human can audit.

## Prerequisites
S01 merged. Does not need S02 code (works on `RawItem` fixtures).

## Inputs to read
- `docs/research_notes/English AI news digest research/pipeline_and_prior_art.md` (dedup, junk, ranking, retention).
- Report section "Layered dedup, junk rules and decayed scores keep the feed clean".

## Design

### Order inside one run
`canonicalize → tombstone check → junk rules → dedupe/cluster → popularity gate (probation) → assign fields → rank`

### Fields (ML, DL, CV, NLP, …) without an LLM call
Every story gets 0–3 values from the `Field` enum (S01), from the cheapest signal first:
1. **Source tags** (`pipeline/fields_map.toml`): arXiv `cs.CV`→CV, `cs.CL`→NLP, `cs.LG`/`stat.ML`→ML, `cs.RO`→Robotics, `cs.SD`/`eess.AS`→Speech/Audio, `cs.AI`→ML; HF `pipeline_tag` `text-generation`/`translation`/`summarization`→NLP, `image-classification`/`object-detection`/`image-segmentation`→CV, `text-to-image`/`text-to-video`→Generative, `automatic-speech-recognition`/`text-to-speech`→Speech/Audio, `image-text-to-text`/`visual-question-answering`→Multimodal, `reinforcement-learning`→RL, `robotics`→Robotics; GitHub topics `computer-vision`, `nlp`, `llm`, `reinforcement-learning`, `mlops`, `ai-agents`, …
2. **Keyword rules** on title + text (word boundaries): e.g. "diffusion", "text-to-video" → Generative; "segmentation", "object detection" → CV; "tokenizer", "LLM", "language model" → NLP; "RLHF", "policy gradient" → RL; "jailbreak", "alignment", "red teaming" → AI Safety; "inference server", "quantization", "GPU cluster" → MLOps/Infra.
3. **LLM** (S04) fills in or corrects fields for stories it summarizes; S04's answer wins over rules, never over source tags.
A story's fields are the union over its clustered items (capped at 3, most specific first). `stories.fields_source` records which layer decided.

### Dedup layers (stop at the first match)
1. **Canonical URL** — lowercase host, drop `www.`, strip `utm_*`, `ref`, `fbclid`, `gclid`, `si`, trailing slash, fragments; resolve `t.co` / `bsky.app` redirects once and cache.
2. **Entity key** — `gh:owner/repo`, `arxiv:<id>` (no version, from abs/pdf/HF paper pages), `hf:model:<org/name>` (quantization re-uploads → base model), `hn:<id>` only when no linked URL.
3. **Title similarity** — RapidFuzz `token_set_ratio ≥ 90` against stories first seen in the last 72 h.
4. **Embedding similarity** (optional, if fastembed is installed) — `bge-small-en-v1.5`, cosine ≥ 0.82 to the cluster centroid, last 72 h.

A match attaches the item to the story and adds a `story_sources` row. Every merge emits a `decision` trace event naming the layer and score.

### Junk rules (`pipeline/rules/*.txt`, editable)
- `ads.txt`, `courses.txt`, `giveaways.txt`, `hiring.txt`, `webinars.txt` — regexes matched against title + first 300 chars.
- `ai_allowlist.txt` — an item must match at least one AI term (title or text) unless its source is AI-only (HF, lab blogs, AINews).
- Items that match nothing clearly are marked `ambiguous` for S04 to classify cheaply in the same summary batch.

### Popularity gates and probation
| Source | Gate |
|---|---|
| GitHub search | ≥ 50 stars, or ≥ 25 stars gained in 24 h; `pushed_at` within 30 days |
| Hacker News | ≥ 20 points |
| HF papers | ≥ 5 upvotes |
| HF models | ≥ 20 likes |
| Bluesky | ≥ 30 likes + reposts |
| Lab blogs, custom RSS | no gate |

Items failing **only** the gate get `probation_until = now + 72 h` and are re-checked at 6 h, 24 h and 72 h. If they pass later, they enter as new stories with a `promoted_from_probation` trace event.

### Ranking
```
hot      = percentile_within_source(log1p(metric))      # 0..1
boost    = 1 + 0.25 * ln(n_sources)
quality  = 0.7 * hot + 0.3 * (importance / 5)            # importance from S04, default 3
score    = quality * boost / (age_hours + 2) ** 1.5
label    = "hot" if score in top 5% of the last 7 days, "notable" if in top 20%, else none
```
Weights live in `config.py`. A no-decay score is kept for the weekly digest (S14).

### Retention
- Daily: stories with `last_seen_at` older than 30 days and not saved → write tombstones (entity key + canonical URL hash) → delete story, items, summaries; FTS rows removed in the same transaction.
- Ingest checks `is_tombstoned` before anything else (drop reason `tombstoned`).
- Weekly: `VACUUM INTO backups/agentware-<date>.db` (target must not exist; write to a temp name, then rename), keep the newest 6.

## Tasks

| ID | Task | Model | Wave | Owns |
|---|---|---|---|---|
| T01 | Canonical URL + entity keys | sonnet | 1 | `pipeline/canonical.py`, `tests/pipeline/test_canonical.py` |
| T02 | Incremental clustering + `story_sources` | opus | 1 | `pipeline/dedupe.py`, `pipeline/embed.py`, `tests/pipeline/test_dedupe.py`, `tests/fixtures/pipeline/clusters.json` |
| T03 | Junk rules + allowlist + gates + probation | sonnet | 1 | `pipeline/filter.py`, `pipeline/rules/**`, `tests/pipeline/test_filter.py` |
| T04 | Ranking + labels + retention + backup | sonnet | 1 | `pipeline/rank.py`, `store/retention.py`, `tests/pipeline/test_rank.py`, `tests/test_retention.py` |
| T06 | Field assignment: source-tag map + keyword rules | sonnet | 1 | `pipeline/fields.py`, `pipeline/fields_map.toml`, `tests/pipeline/test_fields.py` |
| T05 | `pipeline/run.py` gluing the steps in order (calls `fields.assign` before ranking) | sonnet | 2 | `pipeline/__init__.py`, `pipeline/run.py`, `tests/pipeline/test_run.py` |

T02 imports T01's functions only through their signatures agreed in the T01/T02 prompts (`canonical_url(url) -> str`, `entity_key(item) -> str | None`).

### Edge cases (each needs a test)
- **T01:** arXiv `abs/2501.01234v3` and `pdf/2501.01234` → same key; GitHub URLs with `/tree/main` or `.git`; HF `papers/<id>` ↔ arXiv id; IDN hosts; URL with only tracking params.
- **T02:** two different repos with near-identical titles ("awesome-llm") must **not** merge (key beats title); same story posted 4 days apart stays separate (window); a cluster's display title is taken from the highest-authority source (lab blog > HF > GitHub > HN > Bluesky).
- **T06:** arXiv paper tagged `cs.CV` + `cs.LG` → CV and ML; HF model `text-to-image` → Generative; HN story "New segmentation model beats SAM" → CV by keyword; "Pipeline" in a data-engineering title does not trigger anything; story with 5 matches capped at 3; no match → empty list (S04 may fill it).
- **T03:** "Free course on LLMs" dropped as `course`; "We're hiring ML engineers" dropped as `hiring`; a real paper titled "A course of …" not dropped (word-boundary rules); off-topic HN story dropped as `off_topic`; item promoted after probation.
- **T04:** brand-new story with 1 source vs 1-day-old story in 4 sources — ordering matches the formula; saved story older than 30 days survives cleanup; deleted story re-fetched is dropped as `tombstoned`; backup when the target file exists.

## Definition of done
- [ ] `RC all` passes on `main`.
- [ ] Labelled fixture of ~40 items (duplicates across sources, junk, a late-trending repo, a tombstoned item) gives the expected clusters, drops and top-5 order (`pytest -q tests/pipeline/test_run.py`).
- [ ] Every drop and merge appears in the trace with a reason.

## Demo checkpoint
`python -m agentware run --once` (with S02 merged) prints a table: collected → dropped (by reason) → merged → stories, and the top 10 stories with their sources.

## Human gates
Approve plan, approve merge. Look at the top-10 table once and say if the order feels right — that tunes the weights.

## Risks
| Risk | Mitigation |
|---|---|
| Thresholds are research starting values, not proven | fixture set + one manual tuning pass; S10 adds feedback buttons |
| Embedding model download is ~67 MB | optional extra (`pip install agentware[embed]`); layers 1–3 work without it |

## Out of scope
LLM-based importance and ambiguous-item classification (S04). Feedback-driven tuning (S10).

## Handoff
`pipeline.run.process(items, ctx) -> PipelineResult` (stories created/updated, drops, merges). S04 summarizes `PipelineResult.stories_needing_summary`; S05 calls `process` inside the run loop.
