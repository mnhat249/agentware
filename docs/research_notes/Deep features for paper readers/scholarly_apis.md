# Free scholarly data APIs for deeper paper features (status as of late Nov 2026)

Scope: free, zero-cost APIs a single-user local Windows Python app (Agentware) can call to add citation counts, influential citations, references/citing papers, author info, "similar papers", TLDRs, code links, venue info, OA PDF links and BibTeX on top of its existing arXiv + HF daily papers feeds. Research done 2026-11-30 with Keenable search/fetch.

## Semantic Scholar (S2) Academic Graph + Recommendations API

### Takeaway
S2 is still the single best free source for TLDRs, influentialCitationCount, SPECTER embeddings, BibTeX (citationStyles) and seed-based recommendations, and it works keyless — but the keyless pool is shared and 429s are common, so a free API key (1 req/s on all endpoints, by email form, no fixed turnaround) is effectively required for a reliable background app. The data license is ODC-BY with attribution and no redistribution of the API itself.

### Cited Findings
- Graph API endpoints (base `https://api.semanticscholar.org/graph/v1`): `GET /paper/{paper_id}`, `POST /paper/batch`, `GET /paper/search`, `GET /paper/search/bulk`, `GET /paper/search/match` (title match), `GET /paper/{id}/authors`, `GET /paper/{id}/citations`, `GET /paper/{id}/references`, `GET /author/{author_id}`, `POST /author/batch`, `GET /author/search`, `GET /author/{id}/papers`, `GET /snippet/search` — [S2 Graph API docs](https://api.semanticscholar.org/api-docs/graph)
- Paper fields available include `tldr`, `embedding` (versions `specter_v1` / `specter_v2`), `influentialCitationCount`, `openAccessPdf`, `isOpenAccess`, `externalIds`, `venue`, `publicationVenue`, `citationStyles` (BibTeX). IDs accepted include `arXiv:<id>`, `DOI:<doi>`, `CorpusId:<n>` — [S2 Graph API docs](https://api.semanticscholar.org/api-docs/graph)
- Recommendations API: a single-paper GET (path `/recommendations/v1/papers/forpaper/{paper_id}`) and a POST taking `positivePaperIds` and `negativePaperIds` lists; `limit` default 100, max 500; `from` pool = `recent` (default) or `all-cs` — [S2 Recommendations docs](https://api.semanticscholar.org/api-docs/recommendations)
- Keyless: "Most Semantic Scholar endpoints are available to the public without authentication, but they are rate-limited to 1000 requests per second shared among all unauthenticated users. Requests may also be further throttled during periods of heavy use." Some endpoints require a key. "The introductory rate limit for an API key is 1 RPS on all endpoints." Key arrives by email — [S2 API product page](https://semanticscholar.org/product/api)
- Tutorial: unauthenticated users share a single key's traffic; an individual key gives 1 req/s across all endpoints, sometimes higher after review — [S2 tutorial](https://development.semanticscholar.org/product/api%2Ftutorial)
- Older rate-limit regime (for history): unauthenticated pool was 5,000 requests / 5 min shared; authenticated was 1 rps for /paper/batch, /paper/search, /recommendations and 10 rps for others; later "Rate Plan redesign: All new key requests receive a 1 RPS rate limit on all endpoints" plus "Unauthenticated pool reduction". The release-notes repo only covers Mar 2023–Nov 2024 and was archived 2025-01-27 — [s2-folks API release notes](https://github.com/allenai/s2-folks/blob/main/API_RELEASE_NOTES.md)
- Practitioners in 2026 report keyless 429s under any load (e.g., GitHub Actions runners) and pace keyed calls at ~1.1 s — [benchmark-radar issue #80, Aug 2026](https://github.com/ktwu01/benchmark-radar/issues/80); [semantic-scholar-mcp README](https://github.com/smaniches/semantic-scholar-mcp/blob/main/README.md)
- Docs checked Oct 21, 2026 still state 1 rps intro key / shared 1,000 rps keyless pool — [SciSpace guide, Oct 2026](https://scispace.com/guides/semantic-scholar-api)
- Status: StatusGator reports S2 API operational on 2026-11-29; last acknowledged outage 2026-06-16 — [StatusGator](https://statusgator.com/services/semantic-scholar-api)
- License: attribution to "Semantic Scholar" required on site/materials; you may not "repackage, sell, rent, lease, lend, distribute, or sublicense the API"; no exceeding reasonable request volume; data licenses ODC-BY (some datasets CC BY-NC) — [S2 API License Agreement](https://www.semanticscholar.org/product/api/license)

### Inferences
- For Agentware: batch all digest papers per run into one `POST /paper/batch` call with `fields=tldr,citationCount,influentialCitationCount,openAccessPdf,externalIds,venue,publicationVenue,citationStyles` using `arXiv:` IDs — one request per run fits easily in 1 rps.
- "Following authors" maps cleanly to `/author/{id}/papers` polled daily; "similar papers from seed papers" maps to the POST recommendations endpoint with the user's starred papers as positives and dismissed as negatives.
- Ship with keyless mode + exponential backoff as default, and an optional `S2_API_KEY` in `.env` (judges may not get a key in 15 min since approval is by email with unknown turnaround).
- Displaying S2 data locally to one user is fine; show "Data: Semantic Scholar" attribution in the UI.

### Gaps
- No official 2025–2026 changelog found (release-notes repo archived); current limits come from the live product page.
- TLDR coverage for very new arXiv papers (hours/days old) not quantified in any source found; brand-new papers likely lack `tldr` and citation data at first.
- Whether `embedding` field is still returned on `/paper/batch` in 2026 was not independently verified.

## OpenAlex (works, authors, topics, related_works, cited_by) and its 2026 pricing change

### Takeaway
OpenAlex data is CC0 and free, but since Feb 2026 the API is usage-billed: keyless gets $0.10/day, a free key gets $1/day (singleton lookups free, list $0.0001, search $0.001). For a single-user app doing a few hundred lookups a day this is free; it gives cited_by_count, counts_by_year, referenced_works, related_works, topics, authorships, OA locations and (new in 2026) semantic "find similar works".

### Cited Findings
- Feb 25, 2026 blog: "API keys are now required" (as announced in January); every API key gets "$1 of free usage per day"; usage-based pricing introduced — [OpenAlex blog, 2026-02-25](https://blog.openalex.org/openalex-api-new-features-and-usage-based-pricing)
- pyalex: "Starting February 13, 2026, an API key is required"; singleton requests (`/works/W123`) free, list requests 1 credit — [pyalex README](https://github.com/J535D165/pyalex)
- Later docs soften this: "casual use of the API" works with no key; a free key "raises your daily budget 10×" and is required for cursor paging past the first page — [OpenAlex Authentication, updated Nov 2026](https://help.openalex.org/api/authentication)
- Cost table: singleton free; list $0.0001; search $0.001; rerank +$0.001; PDF content download $0.01. Budgets: $1/day with key, $0.10/day without. Per-second: 10/s no key, 30/s free key; 429 on over-budget. `GET /rate-limit` shows usage. Key via `?api_key=` or `Authorization: Bearer`. Sync filters (`from_updated_date` etc.) require paid plan (403) — [OpenAlex LLM Quick Reference](https://docs.openalex.org/api-guide-for-llms)
- Until June 27, 2026 everyone could send 100 req/s; older docs listing 100 are outdated. Paid plans: Member $5,000/yr, Member+ $10,000, Partner from $20,000; prepaid usage in $1 steps — [Glasp summary of OpenAlex pages, Nov 2026](https://glasp.co/posts/data-sources-openalex); [OpenAlex Pricing](https://help.openalex.org/access/pricing)
- The `mailto` polite pool was replaced by API keys in Feb 2026; `mailto` is ignored — [OpenAlex Deprecations](https://help.openalex.org/api/deprecations)
- Work fields: `related_works`, `referenced_works`, `cited_by_count`, `counts_by_year`, `topics`, `concepts` (deprecated, use Topics), `primary_location`, `best_oa_location`, `open_access`, `authorships`, `ids` (incl. DOI/arXiv), `fwci`, `citation_normalized_percentile`; cited-by via `filter=cites:W...`; bulk DOI lookup `filter=doi:a|b|...`; other deprecations: `host_venue`, `grants` — [OpenAlex LLM Quick Reference](https://help.openalex.org/api/llm-quick-reference/)
- Semantic "find similar works" by text via `search.semantic` (formerly `/find/works`), only for works with abstracts (~217M), combinable with filters; added to pyalex Feb 2026 — [pyalex README](https://github.com/J535D165/pyalex/blob/main/README.md); semantic search is limited to 1 req/s — [OpenAlex LLM Quick Reference](https://docs.openalex.org/api-guide-for-llms)
- License: "Every record is released under a CC0 public-domain license" — [Glasp summary quoting OpenAlex pricing page](https://glasp.co/posts/data-sources-openalex)

### Inferences
- Agentware daily cost estimate: ~50 papers × 1 filtered list call (batched DOI/arXiv filter of up to ~50 IDs = $0.0001) + a few `cites:` lists ≈ well under $0.01/day — free even keyless ($0.10/day), but a free key is recommended.
- OpenAlex is the best CC0 fallback when S2 429s, and the right source for cited_by lists and author pages (cache-safe because CC0).
- Key provisioning: a key can be requested via `POST https://api.openalex.org/api-keys {"email": ...}` and activated by email click; the app must never invent an email.

### Gaps
- How `related_works` is computed in 2026 (topic/concept overlap vs embeddings) was not confirmed.
- Lag before a new arXiv preprint appears in OpenAlex not quantified.

## Crossref, Unpaywall, OpenCitations, CORE (DOI metadata, OA PDFs, citation links)

### Takeaway
All four are free; Crossref tightened rate limits (Dec 2025, Jul 2026), Unpaywall needs only a real email (100k/day), OpenCitations is keyless with an optional free token, CORE is very tight keyless (100 tokens/day). Most arXiv-only ML preprints lack DOIs, so these matter mostly once a paper is published at a venue.

### Cited Findings
- Crossref from 2025-12-01: public pool 5 req/s single record (concurrency 1), 1 req/s lists; polite pool (email in `mailto` or User-Agent) 10 req/s single DOI, 3 req/s lists, concurrency 3 — [Crossref blog, 2025-11-05](https://crossref.org/blog/announcing-changes-to-rest-api-rate-limits)
- From 2026-07-21 Crossref rate-limits by type and by email address; repeated invalid emails may get blocked — [Crossref community, 2026-07-21](https://community.crossref.org/t/refining-rest-api-limits-for-improved-stability-and-reliability/16137)
- Metadata Plus (paid, from USD 550/yr) limits change on 2027-02-01 — [Crossref community](https://community.crossref.org/t/changes-to-the-metadata-plus-rate-limits-and-monthly-snapshot-format/16712.md); [fshy Crossref entry](https://fshy.ajam.dev/p/crossref) — PAID, not needed.
- Unpaywall: `api.unpaywall.org/v2/{doi}?email=...`; "Please limit use to 100,000 calls per day" — [Unpaywall REST API](https://unpaywall.org/api); `email=test@example.com` returns 422; key fields `is_oa`, `oa_status`, `best_oa_location.url_for_pdf`, `license`, `version` — [Hyperresearch guide, Sep 2026](https://hyperresearch.ai/guides/open-access-full-text-for-agents)
- Unpaywall search endpoint answers 410 since 2026-09-18; Unpaywall no longer makes its own snapshots (data in OpenAlex snapshot) — [fshy Unpaywall entry](https://fshy.ajam.dev/p/unpaywall)
- OpenCitations Index API v2 (`https://api.opencitations.net/index/v2`): `/citations/{id}`, `/references/{id}`, `/citation-count/{id}`, `/reference-count/{id}`, `/citation/{oci}`; IDs DOI/PMID/OMID; fields include `author_sc`/`journal_sc` self-citation flags; access token optional, sent in `authorization` header — [OpenCitations Index API](https://api.opencitations.net/index); data "can be freely re-used for any purpose" — [OpenCitations blog](https://opencitations.hypotheses.org/tag/rest-api)
- CORE API v3: keyless 100 tokens/day, max 10/min, no full text; registered personal 1,000 tokens/day, 25/min; simple query 1 token, complex 3–5 — [CORE API docs](https://api.core.ac.uk/docs/v3); keyless first call can 429 on shared IPs — [Hyperresearch guide](https://hyperresearch.ai/guides/open-access-full-text-for-agents)

### Inferences
- For OA PDF links, prefer S2 `openAccessPdf` / OpenAlex `best_oa_location`; for arXiv papers the arXiv PDF is already OA. Unpaywall/CORE are optional extras.
- Crossref and Unpaywall both need a real user email — collect it in setup as an optional `.env` value; never hardcode a fake one.

### Gaps
- No source on whether CORE's free tier terms allow use in a non-academic personal app.

## DBLP, OpenReview, arXiv (listing/OAI-PMH/BibTeX)

### Takeaway
DBLP is keyless and ODC-BY but punishes bursts — pace ≤1 req/s. OpenReview v2 allows guest read of public notes (reviews/decisions for ICLR etc.) via openreview-py, but it suffered a major API security incident on 2025-11-27. arXiv API limit is unchanged at 1 req / 3 s, single connection; metadata is CC0; OAI-PMH moved to `oaipmh.arxiv.org/oai`.

### Cited Findings
- DBLP endpoints: `https://dblp.org/search/publ/api`, `/search/author/api`, `/search/venue/api`; params `q`, `format=json`, `h` (≤1000), `f` offset — [dblp FAQ](https://dblp.org/faq/How+to+use+the+dblp+search+API)
- DBLP burst behaviour measured 2026-10-03: requests 1–3 OK, 4th 429, then connections failed; no rate-limit header, so 1/s recommended — [ToolUniverse dblp_tool](https://zitniklab.hms.harvard.edu/ToolUniverse/en/_modules/tooluniverse/dblp_tool.html); data under ODC-BY — [research skill doc](https://github.com/brycewang-stanford/Auto-Empirical-Research-Skills/blob/main/skills/43-wentorai-research-plugins/skills/domains/cs/dblp-api/SKILL.md)
- OpenReview: v2 API `https://api2.openreview.net` is current; guest client `OpenReviewClient(baseurl=...)` can read public notes; accepted papers via `get_all_notes(content={'venueid': venue_id})`; reviews/decisions via `details='replies'` and filtering invitations ending in `Official_Review`, `Decision`, `Meta_Review` — [openreview-py examples](https://github.com/openreview/openreview-py/blob/master/examples.md); [OpenReview docs](https://docs.openreview.net/how-to-guides/data-retrieval-and-modification/how-to-get-all-notes-for-submissions-reviews-rebuttals-etc.md); `get_notes` max 1000 per call — [openreview-py llm.txt](https://github.com/openreview/openreview-py/blob/master/llm.txt)
- 2025-11-27 incident: `profiles/search` with `group` param leaked anonymous reviewer/author/AC identities; patched within ~1 hour; scraped data for >10k ICLR 2026 papers; OpenReview ToS forbids circumventing readability rules — [OpenReview statement](https://openreview.net/forum/user%7Cstatement_regarding_api_security_incident); [ICLR blog, 2025-12-03](https://blog.iclr.cc/2025/12/03/iclr-2026-response-to-security-incident)
- arXiv API ToU: max one request every three seconds, single connection, across all legacy APIs (API, OAI-PMH, RSS); metadata usable under CC0 1.0; don't imply arXiv endorsement; link to abstract pages — [arXiv API Terms of Use](https://info.arxiv.org/help/api/tou.html)
- arXiv OAI-PMH base URL changed to `https://oaipmh.arxiv.org/oai` (March 2025 rewrite) — [SciSpace arXiv guide](https://scispace.com/guides/arxiv-api)
- arXiv 2026-02 429 wave: users saw 429s around Feb 25–26, 2026; arXiv added capacity; POST queries bypass the Fastly cache and hit 429 faster than GET — [arXiv API Google group](https://groups.google.com/a/arxiv.org/d/msgid/api/5605757c-e942-4296-82c0-81f4ee2d33ffn%40arxiv.org)
- arXiv's 2026-10-01 "rate limit policy" caps author submissions (2/month), not the API — [arXiv blog](https://blog.arxiv.org/2026/10/01/updated-rate-limit-policy%20https:/blog.arxiv.org/2026/10/01/updated-rate-limit-policy)

### Inferences
- Use only GET to arXiv to benefit from cache. BibTeX: S2 `citationStyles.bibtex` covers it in the same batch call; alternatively generate BibTeX locally from arXiv metadata (CC0), avoiding another arXiv request.
- OpenReview: only use public notes via guest access (venue, decision, public reviews); never use profile-search endpoints. Venue IDs must be known per conference (e.g. `ICLR.cc/2026/Conference`).

### Gaps
- Did not verify the arXiv `arxiv.org/bibtex/{id}` endpoint's existence/terms in 2026.
- No source found on OpenReview guest-API rate limits or whether guest access was restricted after the incident.

## Hugging Face Papers API, Papers with Code status, GitHub API

### Takeaway
Papers with Code was shut down by Meta on 2025-07-24/25; paperswithcode.com 302-redirects to HF Trending Papers. HF rebuilt PwC as open source at paperswithcode.co (Apache 2.0), but its API had outages (500s in Sept 2026). The HF papers API is the practical successor for code links + linked models/datasets/spaces; GitHub REST gives repo stars at 60/h keyless or 5,000/h with a token.

### Cited Findings
- HF paper metadata: `GET https://huggingface.co/api/papers/{arxiv_id}` → authors (with HF usernames if claimed), summary + AI-generated summary, project page, GitHub repo, upvotes; linked artifacts via `https://huggingface.co/api/models?filter=arxiv:{id}`, `/api/datasets?filter=arxiv:{id}`, `/api/spaces?filter=arxiv:{id}` — [huggingface/skills huggingface-papers SKILL.md](https://github.com/huggingface/skills/blob/main/skills/huggingface-papers/SKILL.md)
- Daily feed: `GET /api/daily_papers` with `p`, `limit` (1–100), `date`, `week`, `month`, `submitter`, `sort` (`publishedAt`|`trending`); papers can be submitted to Daily Papers only up to 14 days after arXiv publication — [HF skills](https://huggingface.co/buckets/huggingface/skills/tree/skills/huggingface-papers/SKILL.md); [mirror with 14-day rule](https://raw.githubusercontent.com/sickn33/antigravity-awesome-skills/main/skills/hugging-face-papers/SKILL.md)
- PwC shutdown: Meta shut paperswithcode.com on July 24–25, 2025 without notice; redirected to `huggingface.co/papers/trending`; final dumps preserved in the `pwc-archive` org on HF Hub (Sept 2025); HF repo `huggingface/paperswithcode` recreates it at `paperswithcode.co` — [unknownobserver, Oct 2026](https://unknownobserver.com/posts/papers-with-code-shutdown-to-open-source); [huggingface/paperswithcode](https://github.com/huggingface/paperswithcode)
- Sept 29, 2026 user report: `paperswithcode.co/api/v1/...` returned 500 on every endpoint while huggingface.co/papers was fine (community report, not official) — [Reddit r/huggingface](https://reddit.com/r/huggingface/comments/1wt6u97/is_paperswithcode_down)
- GitHub REST: 60 req/h unauthenticated, 5,000 req/h with personal access token — [GitHub Docs](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api)

### Inferences
- Code links: HF `githubRepo` field first, then S2/OpenAlex/abstract-regex fallback; GitHub stars only for papers shown (cache 24 h) to stay under 60/h keyless.
- Treat paperswithcode.co as optional/unreliable; do not make it a required dependency.

### Gaps
- No official HF rate-limit numbers for `/api/papers` found; HF_TOKEN is optional for these reads.
- HF API terms for redistribution of the AI-generated summaries not checked.

## Local CPU embedding options for paper similarity

### Takeaway
Small general models (all-MiniLM-L6-v2 22–23M/384d, bge-small-en-v1.5 33M/384d MIT) are fast on CPU and competitive; SPECTER2 (110M/768d) is best for citation-style paper-to-paper proximity but weaker for query search and has compressed score ranges. New 2026 science-specific small models (sciseek-nano 47M/384d) beat all of them on literature search benchmarks.

### Cited Findings
- SciRepEval proximity: SPECTER2 proximity 81.41, SPECTER2 base 81.10, all-MiniLM-L6-v2 80.74; search: MiniLM 79.63 vs SPECTER2 base 78.42; params 110M vs 22M — [SemCSE GitHub](https://github.com/inas-argumentation/SemCSE)
- SciSeek / LitSearch (Nov 2026): sciseek-nano 47M, 384d, 53 MB → 0.646 / 0.512; bge-small-en-v1.5 33M → 0.499 / 0.428; all-MiniLM-L6-v2 23M → 0.468 / 0.355; SPECTER2 110M → 0.297 / 0.248; BM25 0.471 / 0.394 — [sciseek-nano model card](https://d6108366.hf-mirror.com/daniel-gomm/sciseek-nano)
- bge-small-en-v1.5: 33.36M params, 384 dims, max 512 tokens, MIT license — [HF model card](https://huggingface.co/BAAI/bge-small-en-v1.5)
- SPECTER2 similarity scores cluster tightly (0.756–0.945), needing very precise thresholds; MiniLM gave better separation — [arXiv 2509.15292](https://arxiv.org/html/2509.15292v1)
- SPECTER2 via `adapters` on CPU: "tens of minutes for thousands of works" on a commodity laptop — [arXiv 2609.26218](https://arxiv.org/html/2609.26218)

### Inferences
- For Agentware (dozens of papers/day), any of these runs fine on CPU; bge-small or MiniLM is the pragmatic default (small download, simple sentence-transformers). Alternatively skip local models and use S2's precomputed `embedding.specter_v2` from the batch call.
- Keep BM25/TF-IDF as a zero-download fallback (BM25 beats MiniLM on SciSeek).

### Gaps
- No CPU latency numbers (ms per abstract) found; no data found for nomic-embed-text size/speed in this research pass.
- sciseek-nano license not checked.

## What can be cached locally to stay within limits

### Takeaway
Cache per-paper metadata aggressively; refresh only volatile counts. Licenses allow it: OpenAlex CC0, arXiv metadata CC0, OpenCitations free reuse, S2 ODC-BY with attribution (no redistributing the API).

### Cited Findings
- arXiv ToU allows you to "Retrieve, store, transform, and share descriptive metadata" — [arXiv API ToU](https://info.arxiv.org/help/api/tou.html)
- OpenAlex singleton lookups are free and `/rate-limit` checks don't count; budget resets at midnight UTC — [OpenAlex Authentication](https://help.openalex.org/api/authentication); [Glasp summary](https://glasp.co/posts/data-sources-openalex)
- Practitioners store computed embeddings on disk so re-runs only encode new items — [CLEF 2026 CheckThat! notebook](https://ceur-ws.org/Vol-4283/paper61.pdf)
- arXiv GET queries hit the Fastly cache; POST does not — [arXiv API group](https://groups.google.com/a/arxiv.org/d/msgid/api/5605757c-e942-4296-82c0-81f4ee2d33ffn%40arxiv.org)

### Inferences
- Immutable/slow (cache indefinitely, keyed by arXiv ID): title, authors, abstract, BibTeX, TLDR, venue, code link, embeddings, S2/OpenAlex ID mapping.
- Volatile (TTL 1–7 days): citationCount, influentialCitationCount, cited_by lists, GitHub stars, HF upvotes/linked models.
- Negative cache (e.g. "no TLDR yet", 404) with short TTL (~1 day) to avoid hammering for brand-new papers.
- One SQLite table per source with `fetched_at` plus a central token-bucket per host (arXiv 1/3 s, S2 1/s, DBLP 1/s, Crossref list 1/s) inside the existing `tools/` layer.

### Gaps
- No explicit S2 statement found on how long cached S2 data may be kept.
