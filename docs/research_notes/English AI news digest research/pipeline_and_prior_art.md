# Data pipeline techniques and prior art for an offline-capable AI-news aggregator (Python, SQLite, single user), late 2026

Scope note: this covers dedup, junk filtering, ranking, retention, glossary search, and a survey of similar open-source projects. Library docs and primary sources were used where possible. Anything marked as an inference is a design suggestion, not a documented fact. Research was done on 2026-11-29.

## Deduplication: URL canonicalization, entity keys, near-duplicate text, incremental clustering

### Takeaway
Use layered dedup, cheapest first. (1) Canonicalize URLs and derive an entity key such as `arxiv:2501.01234`, `gh:owner/repo`, or `url:<canonical>`. Exact key matches catch most cross-source duplicates. (2) Compare titles with rapidfuzz in a short time window. (3) Optionally use MinHash-LSH (datasketch) or 64-bit SimHash for body text, or a small static embedding model for "same story, different wording". Then assign each item to a story cluster in a single pass with a similarity threshold, and keep a `cluster_sources` table that records "seen in X, Y, Z".

### Cited Findings
**URL canonicalization libraries**
- `w3lib.url.url_query_cleaner` can whitelist parameters, or blacklist them with `remove=True`. It has a `keep_fragments` option. `w3lib.url.canonicalize_url` sorts query parameters and normalizes encoding. You supply the tracking-parameter names yourself. — [w3lib url source](https://w3lib.readthedocs.io/en/latest/_modules/w3lib/url.html); [w3lib URL handling docs (tessl mirror)](https://tessl.io/registry/tessl/pypi-w3lib/files/docs/url-handling.md)
- `detrack` is a zero-dependency PyPI package with a default list of tracking parameters, matched case-insensitively. It covers UTM, social (fbclid, ref, si), ad IDs (gclid, msclkid, wbraid) and analytics (_ga, _gl). — [detrack on PyPI](https://pypi.org/project/detrack/)
- `Unalix` implements the ClearURLs rule specification for removing tracking fields. — [Unalix on PyPI](https://pypi.org/project/Unalix)
- `url-sanitize` removes tracking parameters and also unwraps tracking redirects, using ClearURLs-compatible rules. — [url-sanitize on PyPI](https://pypi.org/project/url-sanitize/)
- `urlpy2` has a `remove_tracking()` method based on ClearURLs and supports wildcards like `utm_*`, but its last release was in 2022. — [urlpy2 GitHub](https://github.com/eon01/urlpy2)
- `shucker` is a Rust-backed library with Python bindings for stripping URLs to canonical form. — [shucker GitHub](https://github.com/palfrey/shucker)
- (The search returned nothing on `courlan`, so it is unverified here.)

**arXiv identifiers**
- Since January 2015 the canonical arXiv ID is `YYMM.NNNNN` (5-digit sequence). From April 2007 to 2014 it was `YYMM.NNNN`. A version suffix (`v1`, `v2`, ...) is optional. Legacy IDs such as `hep-th/9901001` remain valid. — [arXiv identifier help](https://info.arxiv.org/help/arxiv_identifier.html); [arXiv identifier for services](https://info.arxiv.org/help/arxiv_identifier_for_services.html)
- A suggested regex, built by the search tool from those rules (not official): `^\d{2}(0[1-9]|1[0-2])\.\d{4,5}(v\d+)?$`, plus a legacy alternative `[a-z-]+(\.[A-Z]{2})?/\d{7}(v\d+)?`. — derived from [arXiv identifier help](https://info.arxiv.org/help/arxiv_identifier.html)
- Hugging Face Papers pages link to arXiv papers by arXiv ID (discussion of linking). — [HF forum: Linking arXiv papers](https://discuss.huggingface.co/t/linking-arxiv-papers/148026)

**MinHash + LSH (datasketch)**
- `MinHashLSH(threshold=..., num_perm=...)` is configured at construction. `insert(key, minhash)` and `query(minhash)` return unranked candidate keys. `merge()` combines indexes. `insertion_session()` batches bulk inserts, and querying during an open session can be inconsistent. — [datasketch LSH docs](https://ekzhu.com/datasketch/lsh.html)
- The signature is split into `b` bands of `r` rows. A pair with Jaccard `s` becomes a candidate with probability `1-(1-s^r)^b`. datasketch tunes (b, r) so the S-curve sits at the threshold, and `weights` trades false positives against false negatives. To enforce the threshold exactly, verify candidates with `MinHash.jaccard`. — [datasketch LSH docs](https://ekzhu.com/datasketch/lsh.html)
- Storage is in-memory by default, with Redis or Cassandra options. Indexes can be pickled and reloaded. — [datasketch LSH docs](https://ekzhu.com/datasketch/lsh.html)
- Author benchmarks: about 0.03 ms per query on a near-duplicate corpus (over 100x faster than a linear scan), and about 0.4–1 ms on a crowded corpus (about 6x faster). — [datasketch LSH docs](https://ekzhu.com/datasketch/lsh.html)
- datasketch also has MinHash LSH Forest (top-k queries) and LSH Ensemble (containment). — [datasketch LSH docs](https://ekzhu.com/datasketch/lsh.html)

**SimHash**
- Manku, Jain and Das Sarma (WWW 2007) validated 64-bit SimHash fingerprints with Hamming distance k=3 as near-duplicate criteria for 8B web pages. Exhaustive probing at k=3 needs 41,664 probes, so they use permuted tables. — [Manku et al. WWW2007 PDF](https://www.www2007.cpsc.ucalgary.ca/papers/paper215.pdf)
- k=3 on 64-bit fingerprints is described as "typical", and SimHash is used in web and news search to group near-identical results. — [UCR FPGA SimHash paper](https://www.cs.ucr.edu/~vagelis/publications/FPGA%20simhash%20BPOE%202013.pdf)
- 64-bit fingerprints are generally enough to capture similarity. — [Sood & Loguinov, CIKM 2011](https://s1.irl.cs.tamu.edu/people/sadhan/papers/cikm2011.pdf)

**rapidfuzz (title similarity)**
- Scorers: `ratio` is normalized Indel similarity. `partial_ratio` aligns the best substring. `token_sort_ratio` sorts words first. `token_set_ratio` returns 100 when one word set is a subset of the other. `WRatio` is a weighted combination. `QRatio` is a quick ratio. All take `score_cutoff` (0–100, returns 0 below it) and an optional `processor`. — [RapidFuzz fuzz docs](https://rapidfuzz.github.io/RapidFuzz/Usage/fuzz.html)

**Small embeddings on CPU**
- Model2Vec reports that `potion-base-32M` (a static embedding model) reaches 93.21% of all-MiniLM-L6-v2's MTEB score (average 52.13) while being "orders of magnitude faster". — [model2vec results README](https://raw.githubusercontent.com/MinishLab/model2vec/main/results/README.md); [model2vec on PyPI](https://pypi.org/project/model2vec/)
- One third-party model card measured all-MiniLM-L6-v2 at about 4,085 queries/s on CPU and its static distilled model at about 34x faster, at a cost of 2.7 nDCG@10 points. These are the author's own measurements. — [HF model card (ecommerce static)](https://huggingface.co/albertobarnabo/ecommerce-product-search-embeddings-static)
- A Hugging Face post reports a static model at about 107,500 sentences/s on a consumer CPU, against 270/s for all-mpnet-base-v2 and 56/s for gte-large-en-v1.5. — [HF post (tomaarsen)](https://huggingface.co/posts/tomaarsen/582130397731914); [HF blog: static embeddings](https://huggingface.co/blog/static-embeddings)

**Incremental story clustering**
- Classic single-pass clustering compares each new article to existing clusters. The article joins the most similar one, or starts a new cluster if similarity is below a threshold. Known weaknesses are threshold sensitivity, no temporal structure, and limited accuracy. — [Multilingual news clustering, arXiv 2305.18880](https://arxiv.org/pdf/2305.18880)
- A Twitter event-detection baseline joins a new document to its nearest neighbor's cluster if the cosine distance is below a threshold, otherwise it opens a new cluster. This follows the Topic Detection and Tracking lineage. — [FuturED 2024 workshop paper](https://aclanthology.org/2024.futured-1.2.pdf); [Incremental clustering baseline, arXiv 2412.15257](https://arxiv.org/pdf/2412.15257)
- USTORY embeds articles with sentence encoders and keeps compact story summaries, so it can cluster in a single pass. — [USTORY, arXiv 2304.04099](https://ar5iv.labs.arxiv.org/html/2304.04099)
- A study of spurious news narratives uses a DP-Means variant over passage embeddings, updated daily, that infers the cluster count automatically. — [Specious Sites, arXiv 2308.02068](https://arxiv.org/pdf/2308.02068)

### Inferences
- **Canonicalization recipe** (order matters):
  1. Lowercase the scheme and host. Strip `www.` and `m.`, and drop default ports.
  2. Remove the fragment, except where meaningful.
  3. Drop tracking parameters (`utm_*`, `ref`, `ref_src`, `fbclid`, `gclid`, `si`, `s` on x.com, and others) using a maintained list such as detrack or ClearURLs.
  4. Sort the remaining parameters and strip the trailing slash.
  5. Then map the URL to an entity key with per-host rules:
     - `arxiv.org/abs|pdf|html/<id>(vN)?(.pdf)?` → `arxiv:<id>` without the version, kept separately as `arxiv_version`.
     - `huggingface.co/papers/<arxiv id>` → the same `arxiv:` key.
     - `github.com/<owner>/<repo>/...` → `gh:<owner>/<repo>`, lowercased because GitHub names are case-insensitive.
     - `huggingface.co/<org>/<model>` → `hf:model:<org>/<model>`.
     - `news.ycombinator.com/item?id=N` → use the story's linked URL as the key and keep the HN id as a "source mention". Self-posts (Ask/Show HN with no URL) keep `hn:N`.
     - Short links (`t.co`, `bit.ly`, `lnkd.in`, Bluesky post embeds) → resolve with a HEAD request (fall back to GET) and `allow_redirects=True`, a timeout of about 5 s, and a cache in a `url_redirects` table. Skip resolution when offline and retry later.
- **Title thresholds (starting values, tune on your data):** `fuzz.token_set_ratio(a, b, processor=utils.default_process) >= 90`, or `ratio >= 85`, among items from the last 48–72 h. Only treat a match as a duplicate when no conflicting entity keys exist, for example two different repos. Short generic titles ("Release v1.2") should require an entity-key match.
- **MinHash/SimHash thresholds:** Jaccard about 0.7–0.8 on 3–5-word shingles with num_perm=128 for body-text near-duplicates (syndicated copies). For SimHash, Hamming distance ≤3 on 64 bits for near-identical bodies, per Manku. These catch copies, not paraphrases.
- **Embedding thresholds:** for "same story" across differently worded headlines, cosine ≥ about 0.80–0.85 with MiniLM-class models is a common starting point. Static models (Model2Vec) give lower absolute similarities, so calibrate them separately. Neither value is sourced, and both must be calibrated on a labelled sample of about 200 pairs.
- **Cost on a laptop:** for a single user with a few thousand items per day, a brute-force numpy cosine against the last 3–7 days of cluster centroids (about 10k × 256-dim) takes milliseconds, so no ANN index is needed. Model2Vec avoids loading torch. MiniLM via ONNX or fastembed is also viable on CPU.
- **Schema sketch:**
  - `items(id, entity_key, canonical_url, title, simhash, embedding BLOB, cluster_id, ...)`
  - `clusters(id, rep_item_id, centroid BLOB, first_seen, last_seen, source_count)`
  - `cluster_sources(cluster_id, source, item_id, score_at_source, seen_at, UNIQUE(cluster_id, source))`
  - On ingest: exact entity_key match → attach to that cluster. Else a title fuzzy match within the window → attach. Else embedding nearest centroid above the threshold → attach. Else create a new cluster. Update the centroid as a running mean, and only compare against clusters active in the last N days, which handles the temporal weakness noted above.

### Gaps
- No authoritative source gives recommended rapidfuzz or embedding cosine thresholds for news-headline dedup. The values above are heuristics.
- `courlan` (trafilatura's URL library) did not come up in searches and was not verified.
- No source was found on Bluesky link-card structure or on t.co resolution behaviour (rate limits, blocking of HEAD requests).
- There is no head-to-head CPU benchmark of Model2Vec vs MiniLM on identical hardware. The quoted numbers come from different setups.

## Junk filtering: rules, AI-relevance classification, popularity thresholds, probation

### Takeaway
The most-starred comparable project (TrendRadar) uses a hybrid. Keyword rules handle the cheap, frequent pass, with required words, exclude words, regex and count limits. An optional LLM scores items against a natural-language "interests" description with a minimum score, and falls back to keywords if the AI fails. That maps directly onto a local design: regex junk lists → keyword allowlist → optional local or cheap LLM relevance score → popularity gates with a probation queue.

### Cited Findings
- TrendRadar keyword syntax uses normal words, required words (`+`), and exclude or filter words (`!`), and supports regex and count limits. — [TrendRadar README-EN (mirror)](https://glama.ai/mcp/servers/@lizouzt/TrendRadar/blob/1ac577c4bad66ab46d48e9aaee122b9ed7683694/README-EN.md); [byteiota TrendRadar tutorial](https://byteiota.com/trendradar-tutorial-automate-news-tracking-across-35-platforms-with-ai/)
- TrendRadar's AI filtering takes interests described in natural language (an `ai_interests` file). The AI classifies and scores items against a minimum score, and falls back to keyword matching if AI filtering fails. — [TrendRadar README-EN (mirror)](https://glama.ai/mcp/servers/@xhh-im/TrendRadar/blob/f3b7512c7e032057c43d3f1764ea5ac14b144d37/README-EN.md); [everydev TrendRadar](https://www.everydev.ai/tools/trendradar)
- A third-party write-up suggests keywords for the frequent push channel (cheap, deterministic) and AI for the daily digest. This is a blog's suggestion, not documented behaviour. — [byteiota TrendRadar tutorial](https://byteiota.com/trendradar-tutorial-automate-news-tracking-across-35-platforms-with-ai/)
- Auto-News claims it filters content by personal interests and "remove[s] 80%+ noises" using LLMs (OpenAI, Gemini or Ollama). — [auto-news README](https://raw.githubusercontent.com/finaldie/auto-news/main/README.md)
- FreshRSS's OllamaSummarizer extension produces both summaries and tags with a local Ollama model. Those tags could double as relevance labels. — [xExtension-OllamaSummarizer](https://github.com/fspv/xExtension-OllamaSummarizer)
- HN itself applies multiplicative penalties to some domains (about 0.25–0.8, e.g. github.com, reddit.com, youtube.com) and to posts with no URL (0.4 in published code). This is a precedent for source-specific down-weighting rather than hard drops. — [Righto: How HN ranking really works](https://www.righto.com/2013/11/how-hacker-news-ranking-really-works.html)

### Inferences
- **Junk regex lists** (case-insensitive, title plus first ~300 chars):
  - Promotions: `\b(sponsored|promo(code)?|discount|% off|coupon|giveaway|win a|free trial|limited time|black friday)\b`
  - Courses and events: `\b(webinar|register now|join us live|masterclass|bootcamp|course|certification|cohort|enroll)\b`
  - Hiring: `\b(hiring|we'?re hiring|job opening|apply now|careers|internship|\[hiring\])\b`
  - Engagement bait: `\b(thread 🧵|like and retweet|follow for more)\b`
  - Keep each list in a user-editable YAML/TOML file. Record *which* rule fired (`drop_reason`) so the UI can show "dropped: hiring" and the user can whitelist.
- **AI-relevance:** start with a keyword allowlist (LLM, transformer, diffusion, model names, lab names, arXiv cs.CL/cs.LG/cs.AI categories). That gives high recall and costs nothing. Only send *ambiguous* items (matched no allow-word but came from a general source like HN) to an LLM classifier. Batch about 20 titles per call with JSON output `{id, relevant: bool, score 0-10, reason}`. Cache by entity_key so the same item is never classified twice. Offline, either a small local model through Ollama or a Model2Vec embedding plus a logistic regression trained on the user's keep/drop feedback is effectively free.
- **Popularity gates (per-source starting points, tune later):**
  - GitHub repos: ≥50 stars, or ≥20 stars gained in 24 h for trending.
  - HN: ≥30 points, or ≥10 points in the first hour.
  - Reddit: ≥50 upvotes.
  - HF models and papers: ≥10 likes or upvotes.
  - Exempt allow-listed sources (official lab blogs, arXiv from followed authors) from these gates.
- **Probation pattern:** items that fail *only* the popularity gate (not junk rules) go to `status='probation'` with `recheck_at` set to now + 6h, 24h and 72h (exponential backoff), up to a max of about 3 rechecks or 7 days. On recheck, re-fetch the metric (HN API, GitHub stars). If it now passes, or if the item joins a cluster seen in ≥2 sources, promote it to `active` with a `resurrected=1` flag. Otherwise mark it `dropped` and keep only its fingerprint (see Retention). Junk-rule drops never re-enter probation unless the user overrides.

### Gaps
- No published precision or recall figures were found for keyword vs LLM relevance filtering in AI-news contexts. The "80%+ noise" figure from auto-news is the project's own unverified claim.
- No source documents a "probation / re-check" pattern by name. It is a design inference.

## Ranking: hotness, cross-source normalization, LLM importance, labels, notification throttling

### Takeaway
Use an HN-style decay over a log-scaled, per-source-normalized engagement score, multiplied by a cross-source boost, then blended with an optional LLM importance score. HN's formula is `(points-1)^0.8 / (age_h+2)^1.8 × penalties`. Reddit's is `log10(score) + t/45000`. Both show that log or sub-linear vote scaling plus time decay is the standard. Labels ("Hot", "Notable") should be percentile- or threshold-based on the final score, and notifications need rate limits plus per-cluster dedupe.

### Cited Findings
- HN's published formula is `Score = (P-1) / (T+2)^G` with gravity G=1.8 (news.arc). — [Righto 2009: Inside the news.yc ranking formula](https://www.righto.com/2009/06/how-does-newsyc-ranking-work.html)
- The observed HN formula is `(votes-1)^0.8 / (age_hours+2)^1.8 × penalties`. Gravity above the vote exponent guarantees scores decay to zero. Penalties include controversy (more than 20 comments and more comments than votes), domain factors and flags. About 20% of front-page stories were penalized. A story is reranked on upvote, and a random top-50 story is reranked every 30 s. — [Righto 2013: How HN ranking really works](https://www.righto.com/2013/11/how-hacker-news-ranking-really-works.html)
- A variant used by Quality News is `pow(upvotes, 0.8) / pow(ageHours + 2, 1.8)`. — [social-protocols/news README](https://github.com/social-protocols/news/blob/master/README.md)
- Lemmy's ranking uses the same decay with a log-scaled score, and gravity 1.8 is the default. — [Lemmy ranking docs](https://join-lemmy.org/docs/contributors/07-ranking-algo.html)
- Reddit's archived "hot" formula is `sign(s)·log10(max(|s|,1)) + seconds/45000` (45,000 s = 12.5 h). The epoch is 1134028003 (8 Dec 2005). Because of the log, the first 10 votes weigh as much as the next 100. Current Reddit ranking is not published. — [Reddit hot gist](https://gist.github.com/anands/d5d763a3c14c48a44bab); [Medium: How Reddit ranking algorithms work](https://medium.com/hacking-and-gonzo/how-reddit-ranking-algorithms-work-ef111e33d0d9)
- Evan Miller argues the Reddit formula is roughly optimal under a page-reload model (for users visiting every ~5.43 h) but is biased toward high-vote items even with many negative votes. — [Evan Miller: Deriving the Reddit formula](https://www.evanmiller.org/deriving-the-reddit-formula.html)
- TrendRadar push modes are daily, current and incremental. Incremental mode only pushes new items. — [TrendRadar README-EN (mirror)](https://glama.ai/mcp/servers/@lizouzt/TrendRadar/blob/1ac577c4bad66ab46d48e9aaee122b9ed7683694/README-EN.md)
- Auto-News offers a "Weekly Top-k Recap". — [auto-news README](https://raw.githubusercontent.com/finaldie/auto-news/main/README.md)

### Inferences
- **Per-source normalization:** compute `e = log1p(raw_metric)` per source (HN points, GitHub stars gained in 24 h, HF likes, Reddit score). Then z-score it or convert it to a percentile against that source's last 30 days of items, stored as rolling stats in a `source_stats` table. Percentiles are robust and make "top 5% of HN" comparable to "top 5% of GitHub trending". Clip z to [-2, 4].
- **Suggested composite:**
  ```
  base     = 0.6*pct_engagement + 0.4*llm_importance/10          # both in 0..1; if no LLM, base = pct_engagement
  xsrc     = 1 + 0.25*ln(source_count)                           # 1 source ->1.0, 2 ->1.17, 4 ->1.35
  hot      = base*xsrc / ((age_h + 2) ** 1.5)                    # gravity 1.5-1.8; lower for a daily-check user
  ```
  Use `hot` for the live feed. Use a no-decay `importance = base*xsrc` for the weekly digest.
- **Labels:** "Hot" when `hot` is in the top ~5% of the last 7 days *and* age < 24 h, or `source_count ≥ 3`. "Notable" when `importance` is in the top ~15–20%, or `llm_importance ≥ 7`. Store percentile cut-offs, recomputed daily, rather than fixed constants, because the source mix changes.
- **Notification throttling:**
  - Use a token bucket, e.g. max 3 notifications per hour and 15 per day, with quiet hours.
  - Notify at most once per *cluster* (`notified_clusters(cluster_id, notified_at)`). Re-notify only if the cluster crosses a higher tier (Notable → Hot) or source_count grows by ≥2.
  - Coalesce excess items into a single "N more hot stories" digest notification.
- An LLM importance score should be cached per cluster, not per item. Re-score it only when the cluster gains new sources.

### Gaps
- No published method was found for normalizing engagement across heterogeneous sources (HN vs GitHub vs HF) in news aggregators. The percentile approach is an inference.
- No sources were found on recommended weights for blending LLM importance with engagement.

## Retention: 30-day deletion, tombstones/fingerprints, weekly SQLite backup

### Takeaway
Delete items older than 30 days unless bookmarked. Before deleting, write a compact tombstone (entity_key, canonical-URL hash, SimHash, deleted_at) so re-fetched old items are recognized as "already seen" and not shown as new. Back up weekly with `VACUUM INTO` (compact, consistent snapshot) or Python's `Connection.backup()` (incremental, lower CPU).

### Cited Findings
- `VACUUM INTO 'file'` leaves the original unchanged and writes a fully vacuumed, transactionally consistent copy. The target must not exist or must be empty. The output may be corrupt if the run is interrupted. With `synchronous` NORMAL or FULL the output is fsynced. Compared to the backup API it gives minimal output size and purges deleted content, but uses more CPU and is not incremental. Unlike plain VACUUM it is not blocked by another connection's write lock. ROWIDs may change for tables without an explicit INTEGER PRIMARY KEY. — [SQLite VACUUM docs](https://www.sqlite.org/lang_vacuum.html)
- Python's `Connection.backup(target, *, pages=-1, progress=None, name='main', sleep=0.250)` (since 3.7) copies a live database even while other clients access it. `pages>0` copies incrementally with a progress callback. — [Python sqlite3 docs](https://docs.python.org/3/library/sqlite3.html)
- FTS5 external-content tables need triggers to stay in sync on DELETE. A delete must issue `INSERT INTO fts(fts, rowid, ...) VALUES('delete', ...)` with the old values, and `INSERT INTO ft(ft) VALUES('rebuild')` repairs inconsistency. This matters for retention deletes. — [SQLite FTS5 docs](https://www.sqlite.org/fts5.html)

### Inferences
- **Retention job (daily):**
  1. `INSERT OR IGNORE INTO tombstones(entity_key, url_hash, simhash, title_norm, deleted_at) SELECT ... FROM items WHERE published_at < now-30d AND bookmarked=0;`
  2. `DELETE FROM items WHERE ...` with the same condition. FTS triggers handle index removal.
  3. Delete orphan clusters.
  4. Run `PRAGMA optimize` or occasionally `INSERT INTO fts(fts) VALUES('optimize')`.
  - The ingest path checks `tombstones` by entity_key/url_hash before inserting.
  - Prune tombstones after about 180–365 days, or keep them forever since a row is about 100 bytes.
  - Bookmarked items keep their cluster.
- Also tombstone *dropped* junk or probation-failed items (store `drop_reason`), so they are not re-classified on every fetch.
- **Weekly backup:** `VACUUM INTO 'backups/news-YYYY-WW.db'`, run on a fresh connection with no open transaction. Keep the last 4–8 files and delete older ones. If the DB grows large (>500 MB) or the app must keep writing during backup, use `src.backup(dst, pages=1024)` instead. Use WAL mode (`PRAGMA journal_mode=WAL`) so readers don't block the scraper.
- If items use AUTOINCREMENT or explicit INTEGER PRIMARY KEY, VACUUM INTO's ROWID caveat does not apply. Give FTS external-content tables an explicit `content_rowid` that points at an INTEGER PRIMARY KEY.

### Gaps
- The SQLite VACUUM page does not state which version introduced VACUUM INTO (from memory it is 3.27.0, 2019, but this was not verified here).
- No source was found that compares tombstone strategies in feed readers. The design is an inference.

## Accent/diacritic-insensitive and fuzzy glossary search

### Takeaway
Use FTS5 with `tokenize="unicode61 remove_diacritics 2"` for word search, plus a second FTS5 table with `tokenize="trigram remove_diacritics 1"` for substring and partial matches. Normalize query and stored terms in Python (`unidecode` or NFKD-strip, then `casefold()`). Fall back to rapidfuzz `process.extract` over the in-memory glossary for typo tolerance, since FTS5 itself has no fuzzy matching.

### Cited Findings
- unicode61 `remove_diacritics`: `0` = keep diacritics. `1` (default) = remove from Latin script, but not when one codepoint carries multiple diacritics (e.g., U+1ED9 "ộ"), which the docs call a backward-compatibility "bug". `2` = correctly remove from all Latin characters. — [SQLite FTS5 docs](https://www.sqlite.org/fts5.html)
- The trigram tokenizer supports substring matching and indexed `LIKE`/`GLOB`. Options are `case_sensitive` 0/1 and `remove_diacritics` 0/1, and the two cannot both be 1. Queries shorter than 3 characters match no rows. When `remove_diacritics` is set, LIKE and GLOB no longer use the index. — [SQLite FTS5 docs](https://www.sqlite.org/fts5.html)
- Prefix indexes (`prefix='2 3'`) speed up `abc*` queries. `bm25()` ranks matches (lower is better) with per-column weights, e.g. `ORDER BY bm25(t, 10.0, 5.0)`. — [SQLite FTS5 docs](https://www.sqlite.org/fts5.html)
- Python `create_function(name, narg, func, *, deterministic=True)` registers custom SQL functions, such as a `normalize()` UDF usable in queries and generated columns. — [Python sqlite3 docs](https://docs.python.org/3/library/sqlite3.html)
- rapidfuzz scorers (`WRatio`, `token_set_ratio`, and others) with `score_cutoff` and `processor` are suitable for typo-tolerant ranking. — [RapidFuzz fuzz docs](https://rapidfuzz.github.io/RapidFuzz/Usage/fuzz.html)

### Inferences
- `remove_diacritics 2` matters for Vietnamese and other languages with stacked diacritics (ộ, ầ, ữ), where the default `1` fails. Always specify `2` explicitly.
- Suggested pattern:
  ```sql
  CREATE VIRTUAL TABLE glossary_fts USING fts5(term, aliases, definition,
      content='glossary', content_rowid='id',
      tokenize="unicode61 remove_diacritics 2", prefix='2 3');
  CREATE VIRTUAL TABLE glossary_tri USING fts5(term_norm, tokenize="trigram");  -- stores pre-normalized (unidecode+casefold) text so LIKE stays indexed
  ```
  - Query flow: normalize input → FTS5 MATCH with prefix `*` on the last token → if fewer than k hits, query the trigram table → if still nothing (typos), run `rapidfuzz.process.extract(q, all_terms_norm, scorer=fuzz.WRatio, score_cutoff=75, limit=10)`. A glossary of a few thousand terms fits trivially in memory.
  - Pre-normalizing into a `term_norm` column (instead of the trigram `remove_diacritics 1` option) keeps LIKE and GLOB indexed, given the documented limitation.
- `unidecode` transliterates beyond Latin (e.g., Cyrillic, Greek) and handles "đ" → "d", which NFKD stripping does not, because đ is not a combining-mark composition.

### Gaps
- The SQLite page fetch did not cover spellfix1 (a separate SQLite extension for fuzzy spelling). Its availability in Python's bundled SQLite build was not verified.
- The `unidecode` license (GPL-2.0, from memory) was not verified here. `anyascii` or `text-unidecode` are alternatives if licensing matters.

## Prior art: open-source AI news aggregators, digests and AI-enabled RSS readers

### Takeaway
There are many open-source "AI digest" projects, but most are small personal projects. The notable ones are TrendRadar (very large star count; keyword plus AI filtering and multi-channel push), finaldie/auto-news (LLM noise filtering, weekly top-k, Notion reader, TODO extraction), RSSbrew (filters plus daily and weekly digests), and the Miniflux/FreshRSS AI plugin ecosystem. Features worth borrowing for the roadmap:
- weekly top-k digest
- natural-language interest profiles
- feedback- or read-behaviour-driven re-ranking
- chat or MCP access over the archive
- Notion or Markdown export
- Telegram, email or ntfy delivery
- TODO or action-item extraction

### Cited Findings
**AINews (smol.ai / Latent Space)**
- AINews summarizes AI Discords, Reddit and Twitter/X into weekday roundups. One issue reports checking 7 subreddits, 384 Twitter accounts and 30 Discords (214 channels, 2,424 messages). It moved from Buttondown to news.smol.ai, and joined Latent Space in January 2026. No detailed internal pipeline write-up was found. — [Buttondown AINews archive](https://buttondown.com/ainews/archive?page=4); [news.smol.ai](https://news.smol.ai/tags/smol-ai); [Latent Space wiki](https://latent.space/wiki/ainews-3db8768a/)

**Standalone digest projects**
- **TrendRadar** (sansan0, GPL-3.0) aggregates 35+ platforms plus RSS/Atom into a local DB. It filters with keywords and regex, offers optional AI interest scoring with keyword fallback, and pushes to WeCom, Feishu, DingTalk, Telegram, email and ntfy in daily, current or incremental modes. It also exposes an MCP server. Star counts vary by source (~36.6k–47k), so treat them as approximate. — [everydev TrendRadar](https://www.everydev.ai/tools/trendradar); [mcpmarket TrendRadar](https://mcpmarket.com/server/trendradar); [sourcepulse TrendRadar](https://www.sourcepulse.org/projects/11036221)
- **auto-news** (finaldie) ingests RSS, Reddit, tweets, YouTube (transcribing if no transcript) and web articles, and filters "80%+ noise" by personal interest. It produces a "Weekly Top-k Recap", reads through Notion, generates TODO lists from takeaways and journal notes, and has an experimental multi-agent "Deepdive" with web search. LLM backends are OpenAI, Gemini or Ollama. One listing gives about 750 stars. — [auto-news README](https://raw.githubusercontent.com/finaldie/auto-news/main/README.md); [auto-news GitHub](https://github.com/finaldie/auto-news)
- **AI Digest** (Pappet/ai_digest) is a self-hosted LLM news aggregator. It runs a fetch → score → email cycle, and a preview mode writes HTML without sending. — [Pappet/ai_digest](https://github.com/Pappet/ai_digest)
- **RSSbrew** aggregates RSS, applies filters, and generates AI summaries plus daily and weekly digests. — [RSSbrew GitHub](https://github.com/yinan-c/RSSbrew)
- **FeedMind** is an AI RSS briefing tool that sends a daily digest to Telegram or email. It sends only feed summaries, not raw content, to hosted providers, and Ollama support is on its roadmap. — [FeedMind GitHub](https://github.com/black-hak/feedmind)
- **Morning Deck** is a self-hostable AI news intelligence platform. — [morningdeck GitHub](https://github.com/eschnou/morningdeck)
- **Nunti** offers AI summaries, personalized feeds, Telegram delivery and Docker Compose. — [Nunti GitHub](https://github.com/RecNes/nunti)
- **genaiforgenews** collects from HN, RSS, Reddit, Telegram and GitHub, scores items with AI, writes bilingual summaries, and deploys to GitHub Pages. — [genaiforgenews PyPI](https://pypi.org/project/genaiforgenews/)
- **DailyBrief** runs via GitHub Actions, the local OS scheduler or a server, and outputs a single HTML file. — [sourcepulse DailyBrief](https://www.sourcepulse.org/projects/31088130)
- A DEV write-up describes a self-hosted news digest that "re-ranks itself based on what you actually read" (implicit-feedback personalization). — [DEV: self-hosted digest that re-ranks itself](https://dev.to/wildlifechorus/i-built-a-self-hosted-news-digest-that-re-ranks-itself-based-on-what-you-actually-read-4l44)
- A DEV write-up describes a daily AI-news pipeline that scores stories with an LLM, with a human-gated publish step. — [DEV: daily AI news pipeline with LLM scoring](https://dev.to/killer_scofield_d2f41df11/i-built-a-daily-ai-news-pipeline-that-scores-stories-with-an-llm-rss-ai-human-gated-publish-cjp)
- A Towards AI write-up describes a zero-paid-API pipeline using Kestra, Ollama, Notion and Slack. — [Towards AI: Kestra+Ollama pipeline](https://pub.towardsai.net/i-built-an-ai-news-intelligence-pipeline-using-kestra-ollama-notion-slack-zero-paid-apis-52845b810b93)

**RSS readers and AI plugins**
- Neither Miniflux nor FreshRSS has built-in AI summarization. Third-party tools fill the gap:
  - miniflux-ai: Cloudflare Workers plus Miniflux webhooks plus OpenAI, about 12 stars.
  - minigist: Python, any provider or OpenRouter.
  - miniflux-summary-agent: CLI, local Ollama, per-category summaries.
  - FreshRSS official-repo extensions "Ai Summary" (OpenAI, Gemini, Claude, Ollama), "Feed Digest" (OpenAI-compatible) and a Kagi Summarizer.
  - xExtension-OllamaSummarizer: summaries plus auto-tags.
  - rss-ai-middleware: an MCP server that bridges Miniflux or FreshRSS to Ollama or OpenAI for agent Q&A.
  
  — [miniflux-ai (ecosyste.ms)](https://awesome.ecosyste.ms/projects/github.com%2Fzhu327%2Fminiflux-ai); [minigist PyPI](https://pypi.org/project/minigist/); [miniflux-summary-agent PyPI](https://pypi.org/project/miniflux-summary-agent/); [FreshRSS Extensions](https://github.com/FreshRSS/Extensions); [xExtension-OllamaSummarizer](https://github.com/fspv/xExtension-OllamaSummarizer); [rss-ai-middleware PyPI](https://pypi.org/project/rss-ai-middleware/)
- **Oksskolten** is a self-hosted "AI-native" RSS reader with full-text extraction, AI summarization and translation, and MCP-powered AI chat that searches the archive. — [DEV: Oksskolten](https://dev.to/babarot/i-built-a-self-hosted-rss-reader-with-ai-summarization-translation-and-an-mcp-server-316c); [LinuxLinks: Oksskolten](https://www.linuxlinks.com/oksskolten-ai-native-rss-reader/)
- **RSSDeck** (MIT) runs fully locally with Ollama and lets you chat with articles using local LLMs. — [AlternativeTo: RSSDeck](https://alternativeto.net/software/rssdeck/about)
- **Readspace** (AGPLv3, Docker) has AI features that can be fully disabled on self-hosted instances. — [AlternativeTo: Readspace](https://alternativeto.net/software/readspace/about/)
- **FeedWeave** markets itself as local-first AI RSS with "footnotes back to source" (citations). Its open-source status is unconfirmed. — [Product Hunt: FeedWeave](https://www.producthunt.com/posts/feedweave)
- **Precis** is an extensible self-hosted AI-enabled RSS reader focused on notifications. — [Precis on Codeberg](https://codeberg.org/leozqin/precis)
- **NewsBlur** offers a self-hosted MCP server container. — [NewsBlur README](https://raw.githubusercontent.com/samuelclay/NewsBlur/main/README.md)
- Other candidates surfaced but not inspected: feeds.fun and newscope. — [feeds.fun GitHub](https://github.com/burtthecoder/feeds.fun); [newscope GitHub](https://github.com/joinserve/newscope)

### Inferences
Candidate roadmap items, each traced to the prior art above:
1. **Weekly digest** (auto-news "Weekly Top-k", RSSbrew weekly digest). Rank clusters by no-decay `importance`, LLM-summarize the top 10–20 clusters with links, and save to Markdown.
2. **Natural-language interest profile** (TrendRadar `ai_interests`). The user writes "I care about open-weight LLMs, agents, eval methods; not crypto". Use it in the LLM relevance prompt, or embed it and use cosine similarity as a feature.
3. **Feedback-driven filtering and re-ranking** (DEV "re-ranks itself based on what you read"). Log 👍/👎, open, bookmark and hide events, then train a tiny logistic regression on embedding plus source features, or adjust per-source and per-keyword weights.
4. **Q&A over saved items with citations** (Oksskolten MCP chat, RSSDeck chat, FeedWeave footnotes). Use FTS5 bm25 plus embedding hybrid retrieval over bookmarked and recent items, then a local LLM answers with `[n]` citations mapped to item URLs.
5. **MCP server** exposing `search_items`, `get_cluster` and `list_hot` (TrendRadar, Oksskolten, rss-ai-middleware, NewsBlur), so Claude or other agents can query the local DB.
6. **Export to Markdown, Obsidian or Notion** (auto-news Notion reader). Write one Markdown file per bookmarked item, or per weekly digest, with YAML frontmatter (tags, source list, URL) into an Obsidian vault folder.
7. **Multi-channel push** (TrendRadar ntfy/Telegram/email; FeedMind). ntfy is self-hostable and free, which suits a single offline-capable user.
8. **Auto-tagging** (OllamaSummarizer) and **TODO / "try this" extraction** (auto-news).
9. **Privacy mode**: send only summaries or titles to hosted LLMs (FeedMind), or run fully local (RSSDeck).
10. **Interop**: integrate as a Miniflux or FreshRSS companion (webhook or API) instead of reimplementing feed fetching.

### Gaps
- No detailed public write-up of smol.ai AINews's internal dedup, filtering or ranking pipeline was found.
- Maintenance status, last-commit dates and licenses were not verified for most small projects (ai_digest, morningdeck, feedmind, nunti, DailyBrief, feeds.fun, newscope).
- It was not confirmed whether Oksskolten's or RSSDeck's chat features cite sources, or whether FeedWeave is open source.
- No open-source project was found that documents a cross-source "seen in X, Y, Z" story-cluster feature like Techmeme or Google News. This looks like a differentiator rather than established prior art.
