# Free data sources for an AI-news aggregator desktop app (state as of 29 Nov 2026)

Method note: most endpoints below were **live-probed on 2026-11-29** with `curl` from a Windows machine, using a custom User-Agent (`ai-news-digest-research/0.1`). Results marked "(live probe 2026-11-29)" are first-hand observations of the endpoint itself; the endpoint URL serves as the source link. Documentation claims are cited to the official docs. Anything not verified is marked **UNVERIFIED**.

---

## 1. GitHub: finding newly trending AI repos without scraping github.com/trending, plus releases Atom feeds

### Takeaway
Use the official Search API with a "created in the last N days, sorted by stars" query. A free personal access token (PAT) raises search from 10 to 30 requests/min and core from 60 to 5,000 requests/hr. GitHub has no "star velocity" field: the app has to store star-count snapshots between polls and compute deltas itself. Per-repo `releases.atom` feeds work, need no auth, and support ETag/304.

### Cited Findings
- **Endpoint (verified working):** `GET https://api.github.com/search/repositories?q=topic:llm+created:>2026-11-15&sort=stars&order=desc&per_page=N` returned 200, `total_count: 8818`, `incomplete_results: false`, with items such as `alesha-pro/llm.asm` (3,511 stars, created 2026-11-25). Useful item fields are `full_name`, `html_url`, `stargazers_count`, `created_at`, `pushed_at` and `topics`. — [GitHub Search API (live probe 2026-11-29)](https://api.github.com/search/repositories?q=topic:llm+created:%3E2026-11-15&sort=stars&order=desc)
- A broader query, `q=llm+in:name,description,topics+created:>2026-11-22&sort=stars`, returned `total_count: 15508`. Topic-only queries miss repos that have no topic tags. — [GitHub Search API (live probe 2026-11-29)](https://api.github.com/search/repositories?q=llm+in:name,description,topics+created:%3E2026-11-22&sort=stars)
- **Unauthenticated limits seen in response headers:** `X-RateLimit-Resource: search`, `X-RateLimit-Limit: 10`. `/rate_limit` reported `core: limit 60` and `search: limit 10`. The search response had `Cache-Control: no-cache` and no ETag. — [GitHub rate_limit endpoint (live probe 2026-11-29)](https://api.github.com/rate_limit)
- Primary limits: unauthenticated is 60 requests/hr per IP; a PAT gets 5,000 requests/hr. Secondary limits: at most 100 concurrent requests and 900 points/min for REST (a GET costs 1 point). — [GitHub Docs: Rate limits for the REST API](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api)
- Search limits: authenticated is 30 requests/min, unauthenticated is 10 requests/min. Each search returns at most 1,000 results, and repository search considers at most 4,000 matching repos. A query fails if it is longer than 256 characters (excluding qualifiers) or uses more than five AND/OR/NOT operators. On timeout, `incomplete_results: true` is set and partial results are returned. — [GitHub Docs: Search REST API](https://docs.github.com/en/rest/search/search)
- **Releases Atom feed (verified):** `https://github.com/{owner}/{repo}/releases.atom`, for example `https://github.com/ollama/ollama/releases.atom`, returns `application/atom+xml` with a weak `ETag`. A repeat request with `If-None-Match` returned **304**. — [ollama releases.atom (live probe 2026-11-29)](https://github.com/ollama/ollama/releases.atom)
- **Unofficial trending feed:** `https://mshibanami.github.io/GitHubTrendingRSS/daily/python.xml` returned 200 with an item `pubDate` of Sun, 29 Nov 2026 08:20 GMT, so it is updated daily. It is a third-party project derived from the github.com/trending page, so it can break without notice. — [GitHubTrendingRSS (live probe 2026-11-29)](https://mshibanami.github.io/GitHubTrendingRSS/daily/python.xml)

### Inferences
- Suggested polling pattern: one to three search queries per poll (for example `topic:llm`, `topic:ai-agents`, `topic:machine-learning`, or an `in:name,description,topics` keyword query), each with `created:>{today-7d}` and `sort=stars`. That fits easily in 10/min even without a token. A PAT costs nothing and removes the risk of hitting the 60/hr core limit if the app also calls repo or release endpoints.
- Star velocity: store `(repo, stargazers_count, timestamp)` on each poll and rank by stars gained per hour since the last snapshot, or by stars per day since `created_at` for repos seen for the first time.
- Search results get no ETag (`Cache-Control: no-cache`), so conditional requests won't save quota on search. Conditional requests are still useful for `releases.atom`.
- Results are inherently noisy. Sorting new repos by stars surfaces some spam and star-farmed repos, so a minimum-stars threshold plus a pushed_at recency check is advisable.

### Gaps
- GitHub's docs page did not say whether 304 responses count against the REST rate limit (the fetched page did not mention it). The often-cited claim that conditional 304s are free is **UNVERIFIED** this session.
- The stargazers endpoint with `starred_at` timestamps (Accept `application/vnd.github.star+json`) could reconstruct star history. Its current behavior and cost were **not verified** here, and paginating it is expensive for popular repos.
- The ToS position of third-party trending-feed services was not researched.

---

## 2. Hugging Face: Daily Papers, trending models, trending spaces

### Takeaway
All three endpoints work anonymously and return JSON with ranking fields (`upvotes`, `likes`, `trendingScore`, `downloads`) and an ETag. Anonymous access gets 500 API requests per 5-minute window, far more than a 30–60 min poller needs. A free token doubles this to 1,000.

### Cited Findings
- **Daily Papers:** `GET https://huggingface.co/api/daily_papers?limit=N` returns a list. Top-level keys are `paper, publishedAt, title, summary, mediaUrls, thumbnail, numComments, submittedBy, organization, isAuthorParticipating`. `paper` contains `id` (the arXiv id, e.g. `2611.33885`), `authors, publishedAt, submittedOnDailyAt, title, summary, upvotes, discussionId, projectPage, ai_summary, ai_keywords, ai_summary_model, organization`. No `githubStars` key appeared in this sample. — [HF daily_papers (live probe 2026-11-29)](https://huggingface.co/api/daily_papers?limit=2)
- A `date=YYYY-MM-DD` parameter works: `?date=2026-11-27&limit=100` returned 22 papers whose top upvote counts were 37, 60, 67, 116 and 139. — [HF daily_papers by date (live probe 2026-11-29)](https://huggingface.co/api/daily_papers?date=2026-11-27&limit=100)
- **Trending models:** `GET https://huggingface.co/api/models?sort=trendingScore&limit=N` returns fields `id/modelId, likes, trendingScore, downloads, tags, pipeline_tag, library_name, createdAt, private`. One example item was `likes: 6696, trendingScore: 733`. Filtering by `&pipeline_tag=text-generation` works, and that response also included `author, gated, lastModified, sha`. — [HF models API (live probe 2026-11-29)](https://huggingface.co/api/models?sort=trendingScore&limit=3)
- **Trending spaces:** `GET https://huggingface.co/api/spaces?sort=trendingScore&limit=N` returns `id, likes, trendingScore, sdk, tags, createdAt, private`. — [HF spaces API (live probe 2026-11-29)](https://huggingface.co/api/spaces?sort=trendingScore&limit=2)
- **Response headers observed:** `ETag: W/"..."`, `RateLimit: "api";r=499;t=239`, `RateLimit-Policy: "fixed window";"api";q=500;w=300`. — [HF daily_papers (live probe 2026-11-29)](https://huggingface.co/api/daily_papers?limit=2)
- Official limits are per 5-minute fixed window. Anonymous users (per IP) get 500 API / 3,000 resolver / 100 page requests; free logged-in users get 1,000 / 5,000 / 200. Anonymous and free limits are "subject to change". Exceeding a limit returns HTTP 429 with the IETF-draft `RateLimit` headers. `huggingface_hub` >= 1.2.0 automatically waits on 429. — [HF Docs: Hub Rate limits](https://huggingface.co/docs/hub/rate-limits)

### Inferences
- Canonical URLs to link to: `https://huggingface.co/papers/{paper.id}` for papers, `https://huggingface.co/{id}` for models and `https://huggingface.co/spaces/{id}` for spaces. The paper id also gives the arXiv abstract link `https://arxiv.org/abs/{id}`.
- The `trendingScore` scale is not documented. It is best used as a relative rank within one response, not as an absolute signal across categories.
- Trending models are not all "news". Many are GGUF quantizations and re-uploads (e.g. `prism-ml/...-GGUF`), so de-duplicating by base model or excluding the `gguf` tag may help.
- No token is needed. Adding an optional free `HF_TOKEN` field in settings is cheap insurance in case anonymous limits are tightened.

### Gaps
- The HF Hub API reference page (huggingface.co/docs/hub/api) was not fetched, so `daily_papers` and `sort=trendingScore` are confirmed by live behavior only, not by documentation. Neither appears to be a formally stable, documented contract (**UNVERIFIED**).
- How `trendingScore` is computed (time window, likes-based or downloads-based) was not found.

---

## 3. Hacker News: Firebase API vs Algolia HN Search API, filtering for AI stories

### Takeaway
Algolia's `search_by_date` endpoint, with `tags=story`, a points threshold, a time window and **`restrictSearchableAttributes=title`**, is the most efficient way to get AI stories in one call. The official Firebase API has no rate limit, but it requires one request per item and offers no text search.

### Cited Findings
- Firebase API: the docs state "There is currently no rate limit". Endpoints are `/v0/topstories` (up to 500, includes jobs), `/v0/newstories` (up to 500), `/v0/beststories`, `/v0/item/<id>.json` and `/v0/updates`. Item fields include `score`, `time` (Unix), `url` and `descendants` (comment count). — [HackerNews/API on GitHub](https://github.com/HackerNews/API)
- `https://hacker-news.firebaseio.com/v0/topstories.json` returned a JSON array of item IDs. — [HN Firebase (live probe 2026-11-29)](https://hacker-news.firebaseio.com/v0/topstories.json)
- **Algolia endpoint (verified):** `https://hn.algolia.com/api/v1/search_by_date?tags=story&query=LLM&numericFilters=points>50,created_at_i>{unix_ts}&hitsPerPage=N` returned 200. Hit fields are `title, url, points, num_comments, created_at, created_at_i, objectID, author, story_text, _tags, updated_at, children`. — [HN Algolia (live probe 2026-11-29)](https://hn.algolia.com/api/v1/search_by_date?tags=story&query=LLM)
- **Gotcha observed:** without restricting attributes, `query=LLM` returned unrelated stories ("Show HN: I made a tiny live replica of SFO", 525 points), presumably matched in `story_text` or by fuzzy matching. Adding `restrictSearchableAttributes=title` returned on-topic titles ("LLM Inevitabilism", "Learning to Reason with LLMs"). — [HN Algolia title-restricted (live probe 2026-11-29)](https://hn.algolia.com/api/v1/search?tags=story&query=LLM&restrictSearchableAttributes=title&numericFilters=points%3E100)
- With the relevance-sorted `/search` endpoint and no time filter, results are all-time popular items (2023–2025 dates in the probe above), so a `created_at_i>` filter or `search_by_date` is needed for "news". — [HN Algolia (live probe 2026-11-29)](https://hn.algolia.com/api/v1/search?tags=story&query=LLM&restrictSearchableAttributes=title&numericFilters=points%3E100)
- `hitsPerPage=1000` was accepted (1,000 hits returned). — [HN Algolia (live probe 2026-11-29)](https://hn.algolia.com/api/v1/search?tags=story&hitsPerPage=1000&query=a)
- No `X-RateLimit` or `ETag` headers were present on the Algolia response. — [HN Algolia (live probe 2026-11-29)](https://hn.algolia.com/api/v1/search_by_date?tags=story&query=LLM)

### Inferences
- Recommended approach: run one `search_by_date` call per poll with `tags=story`, `numericFilters=created_at_i>{now-48h},points>{threshold}`, `restrictSearchableAttributes=title` and a modest `hitsPerPage`, then filter titles locally with an AI keyword list (LLM, GPT, Claude, Gemini, Llama, OpenAI, Anthropic, DeepMind, Mistral, agent, transformer, diffusion, "AI " with word boundaries). Algolia's `query` is a single relevance query, so OR-ing many keywords may work less well than local keyword filtering. Two or three narrow calls, or one broad recent-stories call plus local filtering, are both reasonable.
- The HN discussion URL is `https://news.ycombinator.com/item?id={objectID}`. `url` can be empty for Ask HN and Show HN text posts.
- Points keep changing after first sight, so re-score items on each poll for up to about 48 h.

### Gaps
- The Algolia API docs page (hn.algolia.com/api) rendered empty through the fetch tool. The commonly cited limit of **10,000 requests/hour per IP is UNVERIFIED** this session. A 30–60 min poller is far below it either way.

---

## 4. AI lab blogs: current RSS/Atom feed URLs

### Takeaway
Feeds that work today: OpenAI, Google DeepMind, Google AI (Keyword blog, new URL), Google Research, Hugging Face blog and Mistral (new URL). **AINews has moved** to Latent Space, and the old `news.smol.ai/rss.xml` has been stale since 2026-09-09. **Anthropic and Meta AI publish no official feed.** The safest Anthropic option is the official `sitemap.xml` (`/news/*` URLs with `lastmod`); community-generated feeds exist as a fallback.

### Cited Findings
- **OpenAI:** `https://openai.com/news/rss.xml` returned 200 `text/xml`, channel title "OpenAI News", latest item pubDate Tue, 24 Nov 2026. It is advertised via `<link rel="alternate" type="application/rss+xml" href="https://openai.com/news/rss.xml">` on openai.com/news/. **Gotcha:** the body is about **870 KB** and the response had **no ETag and no Last-Modified**, so a conditional GET still returns 200. — [OpenAI News RSS (live probe 2026-11-29)](https://openai.com/news/rss.xml)
- **Google DeepMind:** `https://deepmind.google/blog/rss.xml` returned 200, channel "Google DeepMind News". **Gotcha:** it is served gzip-compressed even when the client does not send `Accept-Encoding`, so raw bytes look like binary. ETag (`"08CiSA"`) works and returns 304. — [DeepMind RSS (live probe 2026-11-29)](https://deepmind.google/blog/rss.xml)
- **Google AI (The Keyword, AI section):** the old URL `https://blog.google/technology/ai/rss/` now returns **301 → `https://blog.google/innovation-and-ai/technology/ai/rss/`**, which is a working RSS 2.0 feed (channel "AI"). — [Google Keyword AI RSS (live probe 2026-11-29)](https://blog.google/innovation-and-ai/technology/ai/rss/)
- **Google Research:** `https://research.google/blog/rss/` returned 200 `application/rss+xml`, channel "The latest research from Google". It sends `Last-Modified` (Wed, 25 Nov 2026), but `If-Modified-Since` still returned 200, so conditional GETs are not honored. — [Google Research RSS (live probe 2026-11-29)](https://research.google/blog/rss/)
- **Hugging Face blog:** `https://huggingface.co/blog/feed.xml` returned 200, about 272 KB. ETag works and returns 304. — [HF blog feed (live probe 2026-11-29)](https://huggingface.co/blog/feed.xml)
- **Mistral:** the canonical feed advertised on mistral.ai/news is `<link rel="alternate" ... href="https://mistral.ai/news/rss">`. `https://mistral.ai/rss.xml` returns 301 to `/news/rss`, and `https://mistral.ai/news/rss.xml` returns **404**. The feed has 94 items with `pubDate` and an ETag; the latest item pubDate is Thu, 05 Nov 2026. — [Mistral RSS (live probe 2026-11-29)](https://mistral.ai/news/rss)
- **AINews (smol.ai):** `https://news.smol.ai/` now returns **301 → `https://latent.space/news/`**. The old `https://news.smol.ai/rss.xml` still returns 200 (about 2.2 MB, 716 items), but its newest item is dated **2026-09-09**, so it is stale. `https://latent.space/feed` (`www.latent.space/feed` redirects there) is live: 20 items, newest 2026-11-28, with AINews issues identifiable by titles starting `[AINews]`. A section feed at `latent.space/s/ainews/feed` returned 404. — [Latent Space feed (live probe 2026-11-29)](https://latent.space/feed); [news.smol.ai old feed (live probe 2026-11-29)](https://news.smol.ai/rss.xml)
- **Anthropic: no official feed.** `https://www.anthropic.com/news/rss.xml` and `https://www.anthropic.com/rss.xml` both return 404, and `https://www.anthropic.com/news` has no `<link rel="alternate">` feed tag. The official `https://www.anthropic.com/sitemap.xml` returned 200 with 598 URLs, 282 of them under `/news/`, with `lastmod` values. The newest were `/news/ipo-close` (2026-11-20) and `/news/anthropic-prices-initial-public-offering` (2026-11-18). — [Anthropic sitemap (live probe 2026-11-29)](https://www.anthropic.com/sitemap.xml)
- Community-generated Anthropic feed: `https://raw.githubusercontent.com/Olshansk/rss-feeds/main/feeds/feed_anthropic_news.xml` returned 200, channel "Anthropic News", `lastBuildDate` Fri, 20 Nov 2026, so it is being maintained. — [Olshansk/rss-feeds Anthropic (live probe 2026-11-29)](https://raw.githubusercontent.com/Olshansk/rss-feeds/main/feeds/feed_anthropic_news.xml)
- **Meta AI: no official feed found.** `https://ai.meta.com/blog/rss/` returns 404 and no feed `<link>` tag was found on `https://ai.meta.com/blog/`. A community feed, `https://raw.githubusercontent.com/Olshansk/rss-feeds/main/feeds/feed_meta_ai.xml` (channel "AI at Meta Blog"), returned 200 with `lastBuildDate` Sat, 14 Nov 2026. — [Olshansk/rss-feeds Meta AI (live probe 2026-11-29)](https://raw.githubusercontent.com/Olshansk/rss-feeds/main/feeds/feed_meta_ai.xml)

### Inferences
- Anthropic: polling `sitemap.xml` and diffing `/news/` URLs by `lastmod` uses only first-party data and needs no HTML scraping of article bodies. The title can come from the URL slug or from one fetch of the article page's `<title>`/OG tags. This is more robust than a third-party feed, which can stop at any time. A `lastmod` change may also mean an edit rather than a new post, so the app should track already-seen URLs.
- Because the OpenAI feed is about 870 KB with no conditional support, it should be polled less often (e.g. every 2–3 h) or at least fetched with gzip and deduplicated by `guid`/`link`.
- The redirects (Google, Mistral, smol.ai) show that feed URLs drift. The app should follow redirects, log permanent 301s, and flag feeds whose newest item is older than about 30 days (as with AINews) as possibly stale.
- The Meta AI blog is probably JavaScript-rendered, which may explain why no feed link was found. Community feeds rely on scraping by a third party.

### Gaps
- Whether Meta's blog page embeds a feed link only after JS rendering was not checked (the probe used plain curl). The "no official Meta feed" finding is high-confidence but not exhaustive.
- No ToS pages for these blogs were reviewed. Reading public RSS feeds for personal use is ordinary, but this was not formally checked.

---

## 5. Bluesky: public AppView API without login

### Takeaway
`public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed` works with no auth and returns like/repost/reply/quote/bookmark counts. Responses are cached (`max-age=30`) and Bluesky publishes no hard AppView rate limit, describing it as "generous". **`searchPosts` is blocked (403) on the public host**, so keyword search is not available without auth. Follow a curated list of handles instead.

### Cited Findings
- `GET https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed?actor=karpathy.bsky.social&limit=2&filter=posts_no_replies` returned 200 with `Cache-Control: public, max-age=30` and keys `feed, cursor`. Post fields are `uri, cid, author, record, bookmarkCount, replyCount, repostCount, likeCount, quoteCount, indexedAt, labels`. The returned post was `likeCount: 234, repostCount: 5`, with **`indexedAt: 2023-05-27`**, meaning that account's latest non-reply post is years old. — [Bluesky getAuthorFeed (live probe 2026-11-29)](https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed?actor=karpathy.bsky.social&limit=2&filter=posts_no_replies)
- `GET https://public.api.bsky.app/xrpc/app.bsky.feed.searchPosts?q=LLM&limit=2` returned **403 Forbidden** (an HTML error page). — [Bluesky searchPosts (live probe 2026-11-29)](https://public.api.bsky.app/xrpc/app.bsky.feed.searchPosts?q=LLM&limit=2)
- Verified active handles via `app.bsky.actor.getProfile` (followers / posts as of probe): `simonwillison.net` (Simon Willison, 52,763 / 5,090), `hf.co` (Hugging Face, 17,129 followers, only 3 posts), `natolambert.bsky.social` (Nathan Lambert, 15,396 / 2,255), `sungkim.bsky.social` (Sung Kim, 9,406 / 9,373). — [Bluesky getProfile (live probe 2026-11-29)](https://public.api.bsky.app/xrpc/app.bsky.actor.getProfile?actor=simonwillison.net)
- Docs: the direct AppView endpoints (`api.bsky.app`, `public.api.bsky.app`) do not support authentication. `public.api.bsky.app` is cached and is the recommended host for public web use cases. AppView limits are described as generous without specific numbers; developers hitting limits are asked to contact Bluesky. PDS-hosted account requests are limited to 3,000 per 5 minutes per IP. — [bluesky-social/bsky-docs: rate-limits.md](https://raw.githubusercontent.com/bluesky-social/bsky-docs/main/docs/advanced-guides/rate-limits.md)

### Inferences
- Canonical post URL: convert `at://{did}/app.bsky.feed.post/{rkey}` to `https://bsky.app/profile/{handle}/post/{rkey}`.
- Ranking signals: `likeCount + 2*repostCount + quoteCount`, normalized by the author's follower count and post age.
- A handle list with 20–50 handles, each polled once per 30–60 min, is a negligible load. Treat the handle list as user-editable, because account activity varies (karpathy's Bluesky account looks dormant, and the `hf.co` account has only 3 posts).
- An alternative is a curated feed generator via `app.bsky.feed.getFeed?feed=at://...`. Whether that works unauthenticated on public.api.bsky.app was **not tested**.

### Gaps
- No specific curated "AI researchers" feed generator URIs or starter packs were verified this session.
- Other candidate AI-lab handles (official OpenAI, Anthropic, DeepMind and Meta accounts on Bluesky) were not verified to exist or be active.

---

## 6. Roadmap sources: arXiv, Reddit, X/Twitter

### Takeaway
**arXiv** is free and reliable, but it requires at most 1 request per 3 s on a single connection, and RSS feeds are empty on weekends. **Reddit has effectively closed free access:** RSS was retired on 13 Nov 2026 and the public Data API ends March 2027. **X has no free read tier.** It is pay-per-use only ($0.005 per post read), so it is not realistic for a free app.

### Cited Findings
- **arXiv RSS:** `https://rss.arxiv.org/rss/cs.CL` and `https://export.arxiv.org/rss/cs.AI` both return 200 `application/rss+xml`. On Sunday 2026-11-29 the `cs.LG` feed was an **empty channel** (892 bytes) with `<skipDays>Saturday, Sunday</skipDays>` and `lastBuildDate` Sun, 29 Nov 2026 05:00 +0000. Items only appear on announcement days, and the feed is rebuilt around 05:00 UTC. — [arXiv RSS cs.LG (live probe 2026-11-29)](https://rss.arxiv.org/rss/cs.LG)
- **arXiv API:** `https://export.arxiv.org/api/query?search_query=cat:cs.CL&sortBy=submittedDate&sortOrder=descending&max_results=N` returns an Atom feed with `opensearch` totals. — [arXiv API query (live probe 2026-11-29)](https://export.arxiv.org/api/query?search_query=cat:cs.CL&sortBy=submittedDate&sortOrder=descending&max_results=2)
- arXiv terms for its legacy APIs (OAI-PMH, RSS, arXiv API): "make no more than one request every three seconds, and limit requests to a single connection at a time", applied across all machines you control. Metadata is CC0. A project must not imply endorsement by arXiv, and arXiv encourages linking to abstract pages. — [arXiv API Terms of Use](https://info.arxiv.org/help/api/tou.html)
- **Reddit:** Reddit will stop supporting RSS on 13 Nov (2026) and public API access ends in March 2027. Developers of approved apps must register before 12 Jan 2027 or lose access. Reddit offers no RSS replacement outside moderator communities (Discord Relay Devvit app), and AI tools will need commercial deals. — [TechCrunch, 30 Sep 2026](https://techcrunch.com/2026/09/30/reddit-is-killing-rss-feeds-ending-public-api-access-because-of-ai-bots/)
- Reddit's Responsible Builder Policy (announced Nov 2025) requires app registration and use-case approval. Personal developers report repeated denials. — [r/redditdev announcement thread (mirror)](https://r.datuan.dev/r/redditdev/comments/1oug31u/introducing_the_responsible_builder_policy_new/nrxva1s/?context=3); third-party summary [Activepieces](https://www.activepieces.com/blog/reddit-api-access-in-2026-how-to-get-started). The official policy page at support.reddithelp.com returned 403 to the fetch tool, so it could not be read directly.
- The claim that unauthenticated `.json` endpoints return 403 since 30 May 2026 comes from a vendor blog only (**UNVERIFIED**). — [redditapis.com blog](https://www.redditapis.com/blogs/reddit-data-api-2026)
- Live check: `https://www.reddit.com/r/LocalLLaMA/.rss` and `/top.json` failed with "Could not connect to server" from the test machine's network, which looks like a network-level block on that connection, so they could not be tested. — (live probe 2026-11-29, no response)
- **X/Twitter:** the official pricing is pay-per-usage, with credits bought upfront and no subscription. A Post read costs $0.005, and pay-per-use is capped at 3M Post reads per billing cycle. There is no ongoing free read allowance. New paying users get a one-time $20 credit after adding a card and making a purchase. — [X API docs: Pricing](https://docs.x.com/x-api/getting-started/pricing)
- Pay-per-use became the default in Feb 2026, replacing the $200 Basic entry plan. — [Open Terms Archive memo](https://opentermsarchive.org/en/memos/x-replaces-its-dollar200-entry-level-api-plan-with-a-pay-per-use-model/); [GIGAZINE, 9 Feb 2026](https://gigazine.net/gsc_news/en/20260209-x-api-pay-per-use)

### Inferences
- arXiv: one RSS fetch per category per day after about 05:30 UTC on weekdays is enough. Polling every 30 min is wasted load. If several categories are fetched, wait 3 s or more between requests. Combined feeds (e.g. `rss.arxiv.org/rss/cs.AI+cs.CL+cs.LG`) may cut request count (**UNVERIFIED** syntax this session). arXiv volume is very high, so HF Daily Papers upvotes work better as a popularity filter, with arXiv kept as a raw "firehose" option.
- Reddit should be **dropped from the roadmap**, or kept as "manual link only". Free RSS is gone and the API is closing for unapproved third parties.
- X should be dropped. Even small volumes cost money, and scraping x.com violates its ToS. Bluesky is the free social substitute.

### Gaps
- No primary Reddit source (r/modnews post, Reddit Data API wiki) could be read directly. The Reddit timeline depends on TechCrunch and secondary sources.
- Whether `.json` and `.rss` endpoints still answer for logged-out users after 13 Nov 2026 could not be tested from this network.

---

## 7. Polite polling: ETag/If-Modified-Since, User-Agent, Python libraries

### Takeaway
Conditional GET support varies by host. Use it everywhere (it is free where unsupported), but don't rely on it to limit bandwidth for OpenAI and Google Research. Send a descriptive User-Agent, accept gzip, follow redirects, back off on 429 using `RateLimit`/`Retry-After` headers, and set per-source polling intervals instead of a global 30-minute loop.

### Cited Findings
- Conditional-GET support observed (sending the returned `ETag` in `If-None-Match` and/or `Last-Modified` in `If-Modified-Since`):
  - 304 returned: HF blog feed, AINews old feed, GitHub `releases.atom`, DeepMind RSS.
  - No validators sent: OpenAI RSS, Google Keyword RSS (checked before following its 301), Mistral `/rss.xml` (checked before its 301).
  - Validators sent but a 200 returned anyway: Google Research (Last-Modified only).
  - Mistral's canonical `/news/rss` does send an ETag (304 behavior not separately tested).
  — [live probes 2026-11-29: HF blog](https://huggingface.co/blog/feed.xml), [DeepMind](https://deepmind.google/blog/rss.xml), [OpenAI](https://openai.com/news/rss.xml), [Google Research](https://research.google/blog/rss/), [Mistral](https://mistral.ai/news/rss)
- HF API JSON responses carry a weak ETag plus `RateLimit`/`RateLimit-Policy` headers and return 429 when the limit is exceeded. — [HF Docs: Hub Rate limits](https://huggingface.co/docs/hub/rate-limits)
- GitHub exposes `X-RateLimit-Limit/Remaining/Used/Reset/Resource` headers, and search responses are `Cache-Control: no-cache`. — [GitHub API (live probe 2026-11-29)](https://api.github.com/rate_limit)
- arXiv requires spacing requests by 3 s or more on a single connection. — [arXiv API ToU](https://info.arxiv.org/help/api/tou.html)
- Bluesky's public AppView sends `Cache-Control: public, max-age=30`. — [Bluesky getAuthorFeed (live probe 2026-11-29)](https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed?actor=karpathy.bsky.social&limit=2)

### Inferences
- Suggested per-source intervals: HN Algolia and Bluesky every 30–60 min; GitHub search and HF trending every 60 min (their rankings change slowly); HF Daily Papers every 1–2 h; lab blogs every 1–3 h (OpenAI every 3 h because of its 870 KB body); arXiv once per weekday after 05:30 UTC; Anthropic sitemap every 2–3 h.
- Implementation: use `httpx.Client(http2=False, follow_redirects=True, timeout=20, headers={"User-Agent": "AINewsDigest/0.1 (personal, non-commercial; +contact-url)"})`. Store `ETag`/`Last-Modified` per URL on disk (SQLite) and send them back. Pass the response bytes to `feedparser.parse(...)`, or use feedparser's own `etag=`/`modified=` arguments and check `d.status == 304`. httpx decompresses gzip automatically, which handles the DeepMind gzip-always quirk. On 429/5xx, back off exponentially and honor `Retry-After`/`RateLimit` `t=`. Avoid putting personal email addresses in the User-Agent; a project URL is enough.
- De-duplicate across sources by a normalized canonical URL (strip `utm_*`, trailing slash), because the same story often appears on HN, Bluesky and the lab blogs.

### Gaps
- feedparser's and httpx's current APIs (e.g. feedparser's `etag`/`modified` arguments, `d.status`, and its User-Agent handling) were not re-checked against their docs this session. They are described from prior knowledge and should be treated as **UNVERIFIED**.
- Site-specific User-Agent policies (e.g. whether any of these hosts block generic Python UAs) were not systematically tested. All probes used a custom UA and none were blocked, apart from the Reddit network failure and the Bluesky `searchPosts` 403.
