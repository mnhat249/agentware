# S09 — Better summaries (source-specific text, quality evaluation)

> **Slug:** `s09-better-summaries` · **Type:** roadmap · **Depends on:** S04 · Master plan: [`../PLAN.md`](../PLAN.md)
> Generic article text through Keenable already ships in S04. This session adds the sources Keenable is not the best fit for, and measures summary quality.

## Goal
Each kind of story is summarized from its best text — a repo's README, a paper's abstract, a model card — and summary quality is measured on a fixed set instead of judged by feel.

## Why it matters
"What's new" and "What it's for" are only as good as the text the model sees. Web pages are covered in S04; GitHub, arXiv and Hugging Face items have better structured text available for free.

## Design
- **Fetcher per kind** (run before Keenable; Keenable stays the generic path for blogs and news pages):
  - GitHub repo → README via `api.github.com/repos/<o>/<r>/readme` (raw media type), badges and HTML stripped.
  - arXiv / HF paper → abstract from the arXiv API (≤ 1 request / 3 s, one connection) or the HF `daily_papers` `ai_summary`/abstract field.
  - HF model → model card (`huggingface.co/<org>/<name>/raw/main/README.md`), front matter kept as metadata.
  - HN → the linked page through S04's Keenable path.
- **Keenable `prompt` mode (optional experiment):** ask Keenable's fetch to answer "What is new here and what is it for?" from the page, and compare it with our own summarizer on the eval set; adopt only if it wins and stays within the free allowance.
- **Pending-queue priority:** stories waiting longest and ranked highest go first after a restart (extends S04's queue).
- **Evaluation set:** 20 fixed stories (5 per kind) summarized with feed text only, with Keenable text, and with source-specific text; you score each 1–5 for accuracy and usefulness.

## Tasks
| ID | Task | Model | Owns |
|---|---|---|---|
| T01 | Source-specific fetchers (README, abstract, model card) in front of Keenable | sonnet | `enrich/github.py`, `enrich/papers.py`, `enrich/hf_cards.py`, `tests/enrich/**` |
| T02 | Queue priority + per-kind input budget | opus | `summarize/budget.py`, `summarize/router.py`, `tests/summarize/**` |
| T03 | Evaluation harness + results | sonnet | `tests/eval/**`, `docs/eval/S09.md` |

## Edge cases
README that is mostly badges or images; README in another language (summary still in English); arXiv API rate limit; private or deleted repo; model card missing.

## Definition of done
- [ ] Source-specific text wins or ties Keenable text for ≥ 15 of 20 eval stories (your scores in `docs/eval/S09.md`).
- [ ] Daily LLM and Keenable usage stay within the free allowances at default settings (measured over 2 days).
- [ ] `RC all` passes; injection fixtures still pass with README and model-card text.
