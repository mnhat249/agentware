# Agentware Agent Report

**Version** 0.1.0 · **Submission track** Research & Study · **Scope** Windows desktop application and background agent

Start with the [Architecture](#3-architecture), [Agent Workflow](#4-agent-workflow), and [Decision-making](#5-decision-making) sections for the implementation. The [safety report](https://github.com/mnhat249/agentware/blob/main/SAFETY.md) covers trust boundaries, cancellation, resource limits, and test evidence.

## 1. Agent Overview

Agentware helps people keep up with AI research and news across papers, lab blogs, model releases, repositories, and community discussions. These sources overlap, use different popularity signals, and rarely explain why an item deserves the reader's attention. Agentware checks the sources in the background, merges duplicate coverage, filters low-quality items, and produces a ranked English briefing with links to original material.

The primary audience is students, graduate researchers, and practitioners who follow AI developments on a Windows computer. The reader connects discovery to research work. Users can save a paper with a reason, follow a topic through a research thread, inspect an abstract-backed paper card, compare papers, record takeaways, and export references, ideas, or conference deadlines. A fresh installation can produce a briefing from public sources before the user has supplied any stories, reading history, or model credentials. [Project README](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/README.md)

## 2. Track

Agentware enters the Agentware 2026 hackathon in **Research & Study**, as declared in the submission manifest. The two internal implementation tracks covered paper research and reader memory. The submission covers the complete system, including collection, ranking, unattended operation, safeguards, and the reader. [Submission manifest](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/.agentware.toml) · [Feature depth plan](https://github.com/mnhat249/agentware/blob/e065e4e459e10f74122e0e50b76a01297e5d765d/docs/DEPTH-PLAN.md)

## 3. Architecture

Agentware separates a Python background runner from a React and TypeScript desktop reader. The two share a local SQLite database. The reader runs inside pywebview on Windows with Edge WebView2 and accesses Python through a bridge with defined operations.

| Layer | Responsibility |
|---|---|
| Entry points and scheduling | The CLI runs a single check or starts `serve`. The desktop reader can start the background process and issue a **Check now** request. The scheduler reads persisted control state and dispatches the same run pipeline. |
| Collection and curation | Source-specific collectors normalize public items. A shared HTTP gateway applies network policy, caching, retry limits, and trace capture. The Python pipeline clusters items, filters junk, assigns fields and topics, and ranks stories. |
| Optional generation and scholarly metadata | A model router produces bounded, structured summaries. The scholar subsystem retrieves paper metadata, repository and artifact links, and citation relationships. The paper-card writer verifies quoted excerpts against stored source text. |
| Local data and delivery | SQLite stores stories, source links, run outcomes, and reader state. The digest writer emits Markdown files. Notification rules control Windows toasts, and status and trace files feed Activity and CLI monitoring. |
| Reader and research tools | The bridge supplies Today, Saved, Activity, Threads, Compare, Review, Ideas, and Deadlines. It handles explicit reader actions, file exports, and opening links from known records. |

[Runner](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/agent/runner.py) · [Scheduler](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/agent/scheduler.py) · [Desktop shell](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/ui/shell.py) · [Reader bridge](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/ui/reader.py) · [Store](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/store/db.py)

### Control path and persistent data

The desktop webview calls named methods on the Python reader bridge. A check request goes from `ReaderBridge.check_now()` to `AppService.run_now()`, which sets `agent.run_now` in SQLite if the request is accepted. The background scheduler reads that flag, along with `agent.paused` and `agent.next_run_at`, before calling `runner.run_once()`. A CLI one-shot calls the same runner directly. The CLI holds a process lock for `serve` in each data directory, and the scheduler has a separate guard against overlapping its own ticks. [Desktop request](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/ui/reader.py) · [App service](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/app/service.py) · [CLI and service lock](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/cli.py)

| Record or file | Identity and use |
|---|---|
| Raw item | The pair `(source_id, external_id)` is unique. Repeat collection updates that source item. The row carries the original URL, fetched text, canonical URL, entity key, metric, and filtering disposition. |
| Story and provenance | A local story ID links the cluster to raw items through `story_items` and source URLs through `story_sources`. This lets one story retain distinct mentions across providers. |
| Summary and research facts | Summary state is keyed by story ID. Paper metadata and quote cards are keyed by normalized arXiv ID. Citation edges are indexed by the looked-up paper, relationship direction, and linked record. The reader joins these records to show what is available for a story. |
| Run and reader state | The run ID ties the database run record to the status snapshot and JSONL trace. Reading state and feedback are stored separately from the source records, with votes scoped to a profile. |

[SQLite schema](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/store/schema.sql) · [Paper storage](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/store/papers.py) · [Reader migration](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/store/0005_reader_features.sql)

## 4. Agent Workflow

```text
CLI, scheduler, or desktop request
  -> collect and store source items
  -> curate, group, and rank stories
  -> validate optional summaries and refresh available paper metadata
  -> maintain local state and refresh eligible deadlines
  -> publish the Markdown digest and send eligible local notifications
  -> record the run outcome and counters
```

1. **Trigger.** Start a check with `agentware run --once`, a due background interval, or **Check now** in the desktop app. The runner loads settings, opens and migrates the database if needed, assigns a run ID, starts a trace, and checks the kill switch. The offline `--dry-run` path records setup and status without contacting sources.
2. **Collect.** Poll the enabled sources that are not under an active pause. The shipped runner forces these checks when it is triggered, including by the background schedule. Each collector converts its response into a common record with source identity, a link, title, timestamp when available, and engagement data where the source provides it. Conditional GETs can return an unchanged response. Failed sources are recorded individually.
3. **Curate.** Store raw items, merge repeated coverage into stories, apply junk and relevance rules, and place eligible low-engagement items on probation. Compute the baseline score and store each story's links and decisions.
4. **Summarize and enrich.** When providers are available, select a bounded batch of stories and obtain article text through the enrichment chain. Submit structured summary requests, validate each response, and rerank affected stories. Fetch scholarly metadata for eligible arXiv IDs and cache eligible paper details, verified quote cards, and thread citation links as available.
5. **Maintain state and publish.** Run due retention and backup work, maintain the reading queue, and refresh the conference cache when eligible. Write a timestamped Markdown digest and update `digests/latest.md`. Send any eligible local notifications and persist the terminal run status and counters.
6. **Inspect the result.** Activity shows what each source contributed and recent outcomes. The digest links back to original sources, and the trace records how the run reached its result. With the digest's default settings, the main list contains up to 20 stories and the separate arXiv section can contain up to 15 papers.

The empty-sandbox demo, run `r_20261130T170740Z_c399`, processed 100 items from arXiv, Hugging Face, Hacker News, and OpenAI RSS in 17.947 seconds of recorded run time. It saved 66 new stories and wrote a digest with 20 main stories and six papers. The trace records zero generated summaries or paper cards. Semantic Scholar returned HTTP 429. These counts describe one run under the demo configuration. [Workflow source](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/agent/runner.py) · [Demo trace](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/traces/run-20261130T170740Z.jsonl)

### Trigger behavior and handoffs

| Entry point | Work performed |
|---|---|
| `run --once` | Executes the pipeline directly with the CLI trigger. A dry run opens local state and records a trace with network activity skipped. A run with `--sources-only` stops after collection. |
| `serve` | Checks the persisted schedule and control flags on a 30-second tick by default. If a sleep gap exceeds three ticks, a due scheduled check gets a default 60-second wake grace period before a single run. |
| Desktop **Check now** | Starts the background service if needed, then requests a scheduled cycle through SQLite. The bridge reports paused, killed, or already-running conditions when they prevent a new request. |

The collector records its HTTP cache validators only after successfully storing the response's items. Failed ingestion discards pending validators, so retrieval can be attempted again. The processing stage then uses stored item IDs, persists the merge or filtering result, and passes eligible story IDs to the summary router. When a validated summary adds importance or removes an ambiguous off-topic story, the runner recomputes the ranking. [Collection registry](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/collectors/registry.py) · [Pipeline](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/pipeline/run.py) · [Runner](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/agent/runner.py)

The summary router combines those candidates with pending stories that are still eligible in SQLite. It reserves arXiv slots within the run limit and leaves excess work pending. If no hosted model key is present, it records the reason and skips the summary enrichment and model-call stages. Scholarly lookup continues as a separate stage. The digest then writes a dated file followed by `latest.md`, using atomic replacement for each file. [Summary router](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/summarize/router.py) · [Digest writer](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/digest/markdown.py)

## 5. Decision-making

### Story identity, relevance, and ranking

- **Deduplication.** The pipeline tries a canonical URL, a known entity key such as an arXiv ID or repository, RapidFuzz title similarity, and optional local embedding similarity. The title and embedding stages use a 72-hour candidate window. The title stage requires a score of at least 90 and applies checks for conflicting entities and differing numbers. The embedding threshold is 0.82 cosine similarity when the local model is available.
- **Filtering.** Rules flag spam, ads, giveaways, hiring, webinars, and courses. General-interest sources use strong and weak AI keyword matches. Weak matches may be sent for model judgment when they are summarized. Source-specific engagement thresholds can place near-misses on 72-hour probation. The pipeline can reconsider them when engagement or corroborating coverage changes. Direct arXiv items have a paper-specific exemption from the junk-word rules.
- **Global ranking.** The default score blends 70% engagement and 30% validated importance, increases with the number of distinct sources, and decays with age. Engagement is a percentile within the source kind and the story uses the strongest available item signal. The ranker substitutes an importance of 3 out of 5 when no valid value is stored. Among eligible stories in the seven-day ranking window, the top 5% are Hot and the top 20% include Hot and Notable. Stories seen only via arXiv are excluded from these news labels.
- **Personal ranking.** Today can blend the global percentile at 80% and a local relevance percentile at 20% for the active profile. It uses profile text, collected seed papers, and explicit Like or Dislike votes. A TF-IDF and logistic regression model is fit locally when the training data supports it. Cold-start and sparse-feedback cases use text similarity or the global order. Explanations cite the matching profile terms, a seed, or a liked story. These are relevance signals and ranking heuristics. [Deduplication](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/pipeline/dedupe.py) · [Filter](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/pipeline/filter.py) · [Global ranker](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/pipeline/rank.py) · [Personal ranker](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/pipeline/personal.py)

### Ranking mechanisms

The global score uses the following defaults.

```text
quality = 0.70 * engagement_percentile + 0.30 * (importance / 5)
source_multiplier = 1 + 0.25 * ln(number_of_distinct_sources)
score = quality * source_multiplier / (age_in_hours + 2)^1.5
```

Age is based on the latest available publication time within the cluster, with the first-seen time as a fallback. An item without an engagement metric uses a neutral score of 0.5. The desktop's Important view uses a separate set of signals, including Hugging Face upvotes, Hacker News points, GitHub star gains, and available influential citation counts. It persists up to ten daily slots. Reader relevance estimates affect the Today and Catch up views. The background digest uses the stored global ranking. [Global score](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/pipeline/rank.py) · [Important and Catch up](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/pipeline/importance.py) · [Reader briefing](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/ui/reader.py)

The personal model represents text with TF-IDF unigrams and bigrams. Likes and collected profile seeds serve as positive examples. Dislikes are explicit negatives, and a bounded sample of unread, unrated items can supply lower-weight negatives. If the classifier lacks training examples, the reader can still use similarity to profile terms or examples. Rating rounds can select items near the model's decision boundary. The ranker and its evidence labels run locally. [Personal ranker](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/pipeline/personal.py)

### Research and review

Threads use local BM25 matching over recent stories, with higher weight for user-provided keywords than terms drawn from seed papers. The thread keeps a last-seen time to highlight new results. Followed authors and related papers depend on the available metadata and citation links. The user writes claims and chooses which papers to attach on the related-work board.

The summary builder gives each item an opaque ID, masks URLs, and delimits source text as untrusted data. The validator checks returned IDs, required fields, allowed values, lengths, and URL-like or instruction-following content. The digest joins links from stored source records. A paper card retains a generated field or self-check answer only when its normalized quote appears in the combined title and abstract and the generated text passes the local checks. Quote matching verifies the presence of an excerpt. Assessing whether it supports a claim requires reading the source. Glossary prerequisites use local matching. Daily review offers up to five due glossary or takeaway cards and uses the reader's grade to update the next due date. [Thread matching](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/threads/match.py) · [Summary validation](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/summarize/validate.py) · [Quote checks](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/summarize/quotes.py) · [Review scheduler](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/learn/review.py)

### Reader workflows

| User workflow | Backend steps and output |
|---|---|
| **Research and cite** | Open a collected paper to read stored metadata and quote-checked card fields. Add an arXiv seed to a thread. Thread keywords and seed text feed local BM25 matching, while background metadata refresh can populate references and citations. **Compare** reads two to four stored papers side by side. The Related-work board attaches chosen papers to claims written by the reader. BibTeX uses usable provider records or generates entries from known metadata with deterministic citation keys for the same export set. |
| **Read and remember** | Save a story to Now, This week, or Someday with a reason. Record a takeaway linked to the story. Daily Review draws from due glossary and takeaway cards. The user's grade changes the interval, ease, and next due date. Weekly Reflection uses recorded reading, saving, and liking activity. Catch up uses a persisted date window to show unread stories after an absence. |
| **Write and plan** | Create an idea and link it to a story. Obsidian export updates Agentware-managed Markdown blocks and preserves text outside those blocks. Deadlines reads the cached CCFDDL feed, then creates an iCalendar file for the events the user selects. The desktop file picker supplies the destination for these exports. |

[Paper bridge](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/ui/reader_paper.py) · [BibTeX export](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/export/bibtex.py) · [Review](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/learn/review.py) · [Reader export bridge](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/ui/reader_learn.py) · [Obsidian writer](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/export/obsidian.py)

## 6. Models

| Model or method | Role in the release |
|---|---|
| Google Gemini `gemini-3.5-flash-lite`, then `gemini-3.1-flash-lite` | Primary configured models for English summaries, bounded importance and tag suggestions, glossary candidates, and quote-backed paper cards. |
| Groq `openai/gpt-oss-20b`, then `llama-3.1-8b-instant` | Fallback models for the same tasks. The Groq adapter requests strict JSON Schema for supported GPT-OSS models and JSON-object output for the configured Llama fallback. |
| `BAAI/bge-small-en-v1.5` via FastEmbed | Optional local embeddings for near-duplicate detection. The operator explicitly downloads the model with `agentware embed --download`. A scheduled check never downloads it. |
| scikit-learn TF-IDF and logistic regression | Local preference estimation for reader profiles. Profile descriptions, feedback, and ranking inputs remain on the machine. |

The hosted chain skips providers without a key and models that have hit applicable local limits. Summary defaults are up to 40 stories per run, including up to 20 reserved places for arXiv when available. The paper-card writer uses the same provider chain and allows up to 20 new card records per day. The configured order and application budgets are release settings, and actual provider quotas depend on the account. The user can run collection, filtering, ranking, and digest writing with summaries pending. An archived desktop-triggered run records successful Gemini requests and 40 accepted summaries. [Model defaults](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/config.py) · [Provider routing](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/summarize/router.py) · [Paper-card writer](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/summarize/paper_card.py) · [Desktop-triggered trace](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/traces/run-20261130T141507Z.jsonl)

## 7. Tools & Integrations

| System | Use |
|---|---|
| arXiv, GitHub, Hugging Face | Collect recent arXiv AI papers, GitHub repository search results and release feeds, and Hugging Face Daily Papers and trending models. |
| Hacker News, Bluesky, and RSS/Atom | Read Algolia-backed Hacker News results, public Bluesky author feeds, bundled AI news feeds, and user-configured RSS feeds. |
| Keenable and Trafilatura | Fetch article text where available. The article-text chain tries a fresh cache entry, Keenable, local extraction, and feed text in that order. |
| Semantic Scholar plus Hugging Face | Batch paper metadata by arXiv ID. Read title, abstract, TLDR, citation counts, authors, and citation styles when returned. Fetch citation and reference edges for thread papers. Hugging Face supplies available code, dataset, and model links. |
| Gemini and Groq | Receive bounded source text for structured text generation when a key is configured. Their SDK-independent clients use the shared HTTP gateway. |
| CCFDDL and iCalendar | Refresh a cached public conference deadline feed when due. Users select events for local `.ics` export. |
| SQLite, Markdown, and BibTeX | Store durable state locally. Produce digest and board Markdown, Obsidian-compatible idea files, and BibTeX from records with bibliographic metadata. |
| Windows interfaces | Use WebView2 for the reader, Credential Manager through keyring for supported keys, Windows Toasts when installed, and native file pickers for user-directed exports. |

MCP integration and OpenAlex fallback appear in the design material. The current release exposes the desktop bridge and CLI and has no MCP server or client and no OpenAlex requests. [Bundled sources](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/collectors/feeds.toml) · [Article enrichment](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/enrich/__init__.py) · [Scholarly service](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/scholar/service.py) · [Calendar integration](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/learn/deadlines.py) · [Reader exports](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/ui/reader_learn.py) · [Project plan](https://github.com/mnhat249/agentware/blob/e065e4e459e10f74122e0e50b76a01297e5d765d/docs/PLAN.md)

## 8. Permissions

| Surface | Permission boundary |
|---|---|
| Network reads | The run gateway allows GET requests to public HTTP(S) hosts for sources and linked content. It checks the scheme and destination on HTTP redirects. Private, loopback, and link-local addresses are blocked by default. The operator can change the private-host setting locally. |
| Network writes | POST requests must use HTTPS on the default port and match an exact host in the code allowlist. The hosts are `generativelanguage.googleapis.com`, `api.groq.com`, `api.keenable.ai`, and `api.semanticscholar.org`. POST redirects and other HTTP methods are refused. The models have no tool or network permissions. |
| Local files and processes | Automated output uses the configured data and trace paths. User-invoked BibTeX and board exports go to the app's export folder. Idea and calendar exports use destinations chosen in the desktop picker. The app can start its own background runner. There is no model-controlled shell or general filesystem operation. |
| User data and credentials | Preferences, feedback, review grades, and private notes stay local. Request payloads can include public story text, article URLs for extraction, or paper IDs, including explicitly added thread seeds that need metadata. Keys are read from the process environment, Credential Manager, or a private `.env` and used for their corresponding services. The local process runs with the user's OS permissions. |
| User-facing effects | The permitted notification channel is a local Windows toast. Default caps are three notifications per hour and 15 per day, with deduplication and local quiet hours from 23:00 to 07:00. The agent has no email, chat posting, repository modification, or calendar-account write integration. |

The operator can stop runs from Activity or with `agentware stop`. The persisted `STOP` flag blocks scheduled runs and causes active runs to abort at their checks. The run watcher closes the shared HTTP client on a stop request. `agentware resume` clears the flag. JSONL traces log decisions, timings, counters, and provider outcomes with credential-pattern redaction. They support post-run inspection and can be modified by someone with write access to the trace directory. [Egress policy](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/safety/egress.py) · [HTTP gateway](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/tools/http.py) · [Kill switch](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/safety/killswitch.py) · [Trace writer](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/trace/writer.py) · [Environment template](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/.env.example)

## 9. State Management

- **Primary store.** The database is `agentware.db` inside the data directory, which defaults to `%LOCALAPPDATA%\Agentware`. `AGENTWARE_HOME` overrides the directory. SQLite uses write-ahead logging, foreign keys, bounded waits on busy databases, and transactions for grouped writes. Schema changes are numbered and transactional. The release uses schema version 8.
- **Operational state.** Time of next run, pause and run-now flags, source failure streaks, run records, notification history, and provider usage persist across restarts. Source validators such as ETag and Last-Modified, article text, scholarly metadata, and deadlines are cached. Paper citation counts are eligible for refresh after three days. A paper missing from Semantic Scholar is cached as a miss for 24 hours.
- **Reader state.** Profiles, votes, rating session position, saved reasons, takeaways, review due dates, completed-week reflections, ideas, threads, followed authors, and related-work claims persist locally. Eligible `Someday` entries expire after 30 days with seven days for recovery. Daily reader event, briefing, and review history older than 90 days is trimmed.
- **Retention and backups.** The default policy removes eligible unsaved stories after 30 days, with tombstones to prevent immediate re-ingestion. A later successful maintenance pass can retry failed cleanup or backup work. The weekly SQLite backup keeps six copies by default.
- **Monitoring and audit.** `status.json` is an atomically updated status snapshot for Activity, `agentware status`, and `agentware watch`. Per-run JSONL records carry a shared run ID. Checkout runs normally write into `traces/`. Installed builds use the data directory unless `AGENTWARE_TRACES_DIR` is set. The writer tries a fallback folder and can keep bounded in-memory events if disk logging is unavailable.

[Data paths](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/paths.py) · [SQLite setup](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/store/db.py) · [Migrations](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/store/migrations.py) · [Retention](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/store/retention.py) · [Reader history](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/learn/state.py) · [Trace archive](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/traces/README.md)

## 10. Error Handling

| Failure | Behavior |
|---|---|
| Transient HTTP or source failure | The gateway applies a default 20-second timeout, a 5 MiB response limit, and up to three retries for eligible failures, with jitter and bounded `Retry-After` handling. Model requests have a separate timeout setting. A source circuit breaker begins on the third consecutive failure with a 30-minute pause and doubles up to 12 hours. Other sources continue. |
| Missing keys, quota, or provider rejection | Keyless runs preserve local curation. Summary routing retries minute limits up to twice, skips a model exhausted for the day, and can disable a rejected provider for the remainder of a run. A safety-blocked summary batch can split to isolate the blocked story. |
| Invalid model output | The summary router re-asks invalid items once and leaves unresolved items pending. The digest can show the original title and source links. Unsupported paper-card fields are omitted. Suspicious input can suppress a paper-card request. |
| Scholarly metadata or calendar unavailable | Scholar service errors are recorded and eligible work can be retried in a future run. A metadata outage can leave Compare and BibTeX with fewer usable papers. A failed calendar refresh preserves the existing cache. |
| Core failure, abort, or partial result | A fatal collection or curation error makes a run `failed`. A kill-switch interruption makes it `killed`. Later stages are isolated where possible. Check the `digest_written` counter and the digest event to confirm delivery because an `ok` run can still include individual stage errors. |

[HTTP gateway](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/tools/http.py) · [Source registry](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/collectors/registry.py) · [Summary routing](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/summarize/router.py) · [Runner error handling](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/agent/runner.py)

## 11. Autonomy

| Unattended after a trigger | Requires the operator or reader |
|---|---|
| Poll due sources, normalize and merge stories, filter and rank items, and write a briefing. | Install and launch the agent. Choose optional feeds, credentials, or local resource paths. |
| Enrich eligible stories, validate model text, refresh available paper metadata and conference data, and write audit records. | Review source material, judge claims, select seed papers, provide feedback, and decide which stories to save. |
| Maintain local state and backups, refresh due state, and send permitted local notifications. The scheduler checks every 30 seconds, uses a default 60-minute run interval, and coalesces missed checks after sleep. | Pause, stop, or resume background checks. Create notes and board claims, grade review cards, select what to export, and approve the destination when the desktop picker is used. |

**Observed verification.** Nine archived live traces cover CLI, scheduled, and desktop-triggered runs. The empty-sandbox trace verifies an unattended trigger-to-digest run with real sources. The Trap Pack exercises ten repository samples in two modes using a mock model that deliberately follows injected text. All 20 sample runs passed the reported checks. The official inputs were unavailable in the repository. The report records a remaining gap where binary garbage containing AI keywords can enter the feed. Paraphrased instructions can also evade text-pattern checks. The mock tests establish results for the listed fixtures and invariants. General prompt-injection resistance and comprehension gains were outside the evaluation. [Live traces](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/traces/README.md) · [Trap Pack results](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/tests/trap_pack/RESULTS.md)

The desktop run history and JSONL log let an operator verify a check without needing a live view of its terminal. In addition to the empty-sandbox trace, the archive includes a desktop-triggered run with 40 accepted summaries and a scheduled run with three recorded notifications. Each observation describes one run. The safety report explains how to verify delivery when a stage fails and what the validation tests cover. [Desktop-triggered run](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/traces/run-20261130T141507Z.jsonl) · [Scheduled run](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/traces/run-20261130T141143Z-2.jsonl) · [Safety report](https://github.com/mnhat249/agentware/blob/main/SAFETY.md)

## References

- Design background. [English AI News Digest Research](https://github.com/mnhat249/agentware/blob/e065e4e459e10f74122e0e50b76a01297e5d765d/docs/reports/English%20AI%20news%20digest%20research.md) · [Deep Features for Paper Readers](https://github.com/mnhat249/agentware/blob/e065e4e459e10f74122e0e50b76a01297e5d765d/docs/reports/Deep%20features%20for%20paper%20readers.md)
- Reporting method. Timothy Kassis, Vinayak Agarwal, Yuhuan He, Darshil Patel, and Aubrey M. Brueckner (2026). *Scientific Agent Skills: A Library of Procedural Knowledge for Research Agents*. [arXiv:2609.00065](https://arxiv.org/abs/2609.00065)
