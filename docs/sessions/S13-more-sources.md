# S13 — More sources

> **Slug:** `s13-sources` · **Type:** roadmap · **Depends on:** S02 · Master plan: [`../PLAN.md`](../PLAN.md)

## Goal
Add the sources from the "could improve" list that have free, legitimate access, and document why the others are left out.

## Sources
| Source | Access (researched 2026-11-29) | Plan |
|---|---|---|
| arXiv | `rss.arxiv.org/rss/cs.AI+cs.CL+cs.LG` and the arXiv API; ≤ 1 request / 3 s, one connection; feeds empty at weekends, rebuilt ~05:00 UTC | once per weekday; strong popularity gate (needs a second source or HF upvotes) because volume is huge |
| Anthropic | no official feed; `anthropic.com/sitemap.xml` lists `/news/` URLs with `lastmod` | sitemap diff collector: new or changed `/news/` URLs → fetch page title/description |
| Meta AI | no official feed; community feed (Olshansk/rss-feeds on GitHub) | add as a normal RSS source, labelled "community feed" |
| Keenable web search | `POST api.keenable.ai/v1/search` (keyless `/v1/search/public`), `published_after: "1d"`, `site:` and `exclude_domains` filters, `max_results` ≤ 50 | discovery source for news no feed covers: a few saved queries (e.g. "new open-weight model release", "AI agent framework launch") run every 3 h; results go through the same dedup and junk filter; counts against the same Keenable spend guard as S04 |
| GitHub trending | unofficial `mshibanami.github.io/GitHubTrendingRSS/daily/<lang>.xml`, updated daily | optional RSS source alongside the search API |
| Reddit | RSS retired 13 Nov 2026; public API ends March 2027 | **not added** |
| X / Twitter | pay-per-use only ($0.005 per post read) | **not added** (not free) |

## Tasks
| ID | Task | Model | Owns |
|---|---|---|---|
| T01 | arXiv collector with weekday schedule and rate limit | sonnet | `collectors/arxiv.py`, tests, fixtures |
| T02 | Sitemap-diff collector (Anthropic, reusable for other no-feed sites) | sonnet | `collectors/sitemap.py`, tests, fixtures |
| T04 | Keenable search collector with saved queries and spend guard | sonnet | `collectors/keenable_search.py`, tests, fixtures |
| T03 | Feed config additions (Meta community feed, trending RSS) + status labels for third-party feeds | sonnet | `collectors/feeds.toml`, tests |

## Definition of done
- [ ] Each new source has fixture tests and shows in source status.
- [ ] arXiv never exceeds 1 request / 3 s (test with a fake clock).
- [ ] README lists Reddit and X as unsupported, with the reason.
