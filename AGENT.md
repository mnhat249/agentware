# Agentware Agent Report

**Version** 0.1.0 · **Submission track** Research & Study · **Platform** Windows 10/11 desktop app plus a background agent · **License** MIT

Agentware is a Windows agent that keeps a reader up to date on AI research and news. It checks papers, lab blogs, model releases, repositories, and community discussion in the background. It merges duplicate coverage, filters noise, ranks what is left, and writes an English briefing that links back to the original sources. A desktop reader then turns that briefing into research work: saving, following, comparing, reviewing, and exporting.

This report explains how the agent is built and how one run flows from trigger to result. [SAFETY.md](SAFETY.md) covers trust boundaries, guardrails, the kill switch, the audit trail, and test evidence.

**Contents**

1. [Agent overview](#1-agent-overview)
2. [Track](#2-track)
3. [Architecture](#3-architecture)
4. [Code structure](#4-code-structure)
5. [Agent workflow](#5-agent-workflow)
6. [Scheduling and control](#6-scheduling-and-control)
7. [Decision-making](#7-decision-making)
8. [Reader workflows](#8-reader-workflows)
9. [Models](#9-models)
10. [Tools and integrations](#10-tools-and-integrations)
11. [Permissions](#11-permissions)
12. [State management](#12-state-management)
13. [Error handling](#13-error-handling)
14. [Autonomy](#14-autonomy)
15. [Running it](#15-running-it)
16. [Known limits](#16-known-limits)

## 1. Agent overview

| Question | Answer |
|---|---|
| Who is it for? | Students, graduate researchers, and practitioners who follow AI on a Windows computer. |
| What problem does it solve? | AI news is spread over many sources that overlap, use different popularity signals, and rarely say why an item matters. Reading all of them by hand takes hours a week. |
| What does the agent do on its own? | On each check it collects from 21 sources, normalizes items, merges duplicates, filters junk and off-topic posts, ranks stories, optionally writes validated summaries, looks up paper metadata, writes a Markdown digest, and sends capped local notifications. |
| What does the reader do? | Reads the briefing, saves stories with a reason, follows topics through research threads, compares papers, reviews terms and takeaways, and exports BibTeX, Obsidian notes, or conference deadlines. |
| What does it need to start? | Nothing. A fresh install with an empty data folder produces a ranked briefing from public sources. A Gemini or Groq key adds English summaries but is optional. |

## 2. Track

Agentware enters the Agentware 2026 hackathon in **Research & Study**, as declared in [`.agentware.toml`](.agentware.toml). Development ran in two internal tracks, paper research and reader memory. The submission covers the full system: collection, ranking, unattended operation, safeguards, and the reader.

## 3. Architecture

Agentware has two processes that share one local SQLite database.

- **The agent** (`agentware serve`, or `agentware run --once`) is a Python process. It owns the schedule, the run pipeline, all network access, and the digest.
- **The reader** (`python -m agentware.ui`) is a pywebview window over Microsoft Edge WebView2. It shows a React and TypeScript interface and calls Python through one bridge object, `ReaderBridge`. It can start the agent and ask it for a check, but it never runs the pipeline itself.

```mermaid
flowchart LR
    subgraph Reader["Reader process: python -m agentware.ui"]
        UI["React UI<br/>src/ui/web"]
        BR["ReaderBridge<br/>ui/reader.py + mixins"]
        UI -- "window.pywebview.api.*" --> BR
    end

    subgraph Agent["Agent process: agentware serve"]
        SCH["Scheduler<br/>agent/scheduler.py"]
        RUN["Runner<br/>agent/runner.py"]
        GW["HTTP gateway<br/>tools/http.py"]
        SCH --> RUN
        RUN --> GW
    end

    subgraph Local["Data folder: %LOCALAPPDATA%/Agentware"]
        DB[("agentware.db<br/>SQLite, WAL")]
        ST["status.json"]
        STOP["STOP flag"]
        DG["digests/*.md"]
        TR["traces/*.jsonl"]
    end

    subgraph Net["Internet"]
        SRC["Sources<br/>arXiv, HF, HN, GitHub,<br/>Bluesky, RSS"]
        LLM["Gemini / Groq"]
        EXT["Semantic Scholar,<br/>Keenable, CCFDDL"]
    end

    BR -- "start serve" --> SCH
    BR -- "agent.run_now, agent.paused" --> DB
    BR -- "write / delete" --> STOP
    BR -- "poll" --> ST
    BR -- "reader state" --> DB
    SCH -- "read control flags" --> DB
    RUN --> DB
    RUN --> ST
    RUN --> DG
    RUN --> TR
    RUN -.->|check| STOP
    GW --> SRC
    GW --> LLM
    GW --> EXT
```

The two processes never call each other directly. The reader steers the agent only through three shared signals: control rows in the SQLite `settings` table (`agent.run_now`, `agent.paused`, `agent.next_run_at`), the `STOP` file, and the `status.json` snapshot that the agent writes and the reader polls. This keeps the agent running when the window is closed and lets the CLI and the window control the same agent.

| Layer | Responsibility | Main modules |
|---|---|---|
| Entry points | CLI commands, the `serve` loop, and the desktop window | `cli.py`, `agent/scheduler.py`, `ui/shell.py` |
| Run orchestration | One run from start to `run_end`, with status, trace, and kill-switch checks | `agent/runner.py`, `agent/status.py`, `agent/contracts.py` |
| Collection | Source-specific collectors that produce typed items through one gateway | `collectors/*`, `tools/http.py`, `tools/cache.py` |
| Curation | Canonical URLs, junk rules, deduplication, fields, ranking | `pipeline/*` |
| Generation | Article text, prompt building, provider chain, validation, paper cards | `enrich/*`, `summarize/*`, `tools/llm.py` |
| Research data | Paper metadata, citation graph, threads, deadlines | `scholar/*`, `threads/*`, `learn/deadlines.py` |
| Delivery | Markdown digest and Windows toasts | `digest/markdown.py`, `notify/*` |
| Safety | Egress policy, kill switch, trace redaction | `safety/*`, `trace/writer.py` |
| Storage | SQLite connection, migrations, repositories, retention | `store/*` |
| Reader | Bridge, reader features, exports | `ui/*`, `app/*`, `learn/*`, `export/*`, `glossary/*` |

## 4. Code structure

```text
agentware/
├── AGENT.md, SAFETY.md, README.md, LICENSE, pyproject.toml, .agentware.toml, .env.example
├── src/
│   ├── agentware/                 Python package (the agent and the bridge)
│   │   ├── cli.py                 run, serve, watch, stories, summarize, status, stop, resume, embed, ui, keys
│   │   ├── config.py              Settings (pydantic) loaded from settings.toml
│   │   ├── paths.py               data folder, traces folder, STOP file, backups
│   │   ├── keys.py, keys_cli.py   key lookup: env, Credential Manager, .env
│   │   ├── agent/                 runner, scheduler, status snapshot, contracts
│   │   ├── collectors/            arxiv, huggingface, hackernews, github, bluesky, rss, registry, feeds.toml
│   │   ├── tools/                 HTTP gateway, HTTP cache, LLM call wrapper
│   │   ├── safety/                egress allowlist, kill switch
│   │   ├── pipeline/              canonical, filter, dedupe, embed, fields, rank, importance, personal, run
│   │   ├── enrich/                article text: Keenable, local extraction
│   │   ├── summarize/             router, prompt, gemini, groq, schema, validate, quotes, paper_card, budget
│   │   ├── scholar/               Semantic Scholar, Hugging Face links, citation graph, rate limiter
│   │   ├── threads/               research threads, BM25 matching, related-work board
│   │   ├── learn/                 queue, review, reflection, ideas, deadlines, reader state
│   │   ├── glossary/              106 curated terms (terms.toml), seeding, search, validation
│   │   ├── digest/                Markdown digest writer
│   │   ├── notify/                toast policy and sender
│   │   ├── export/                BibTeX, Obsidian, atomic file writes
│   │   ├── store/                 db.py, migrations.py, schema.sql + 0002–0008, repositories, retention
│   │   ├── trace/                 JSONL trace writer with redaction
│   │   ├── app/                   services shared by CLI and reader: service, monitor, feedback, profiles
│   │   └── ui/                    shell (window), bridge, ReaderBridge + PaperBridgeMixin + LearnBridgeMixin, static/
│   └── ui/web/                    React + Vite source (Figma Simple Design System, MIT)
│       └── src/screens/           Today, Story, Saved, Following, Threads, Compare, Review, Ideas, Deadlines, Activity, Setup, Settings
├── tests/                         pytest suite, including tests/trap_pack
└── traces/                        archived JSONL traces of real runs
```

How the modules depend on each other:

```mermaid
flowchart TD
    CLI["cli.py"] --> SCHED["agent/scheduler"]
    CLI --> RUNNER["agent/runner"]
    SHELL["ui/shell"] --> READER["ui/reader: ReaderBridge"]
    READER --> APP["app/service, app/monitor"]
    READER --> LEARN["learn, threads, export, glossary"]
    SCHED --> RUNNER
    RUNNER --> COLL["collectors/registry"]
    RUNNER --> PIPE["pipeline/run"]
    RUNNER --> SUMM["summarize/router"]
    RUNNER --> SCHOL["scholar/service"]
    RUNNER --> DIG["digest/markdown"]
    RUNNER --> NOTI["notify/policy"]
    COLL --> HTTP["tools/http: gateway"]
    SUMM --> ENR["enrich"]
    SUMM --> LLM["tools/llm"]
    ENR --> HTTP
    LLM --> HTTP
    SCHOL --> HTTP
    HTTP --> EGR["safety/egress"]
    HTTP --> KS["safety/killswitch"]
    RUNNER --> KS
    RUNNER --> TRACE["trace/writer"]
    COLL --> STORE["store"]
    PIPE --> STORE
    SUMM --> STORE
    SCHOL --> STORE
    APP --> STORE
    LEARN --> STORE
```

Every outbound request in the agent goes through `tools/http.py`. Collectors, enrichment, model clients, Semantic Scholar, and the deadline feed all receive the same gateway object, so the egress policy, kill switch, size limit, retries, and trace logging apply to all of them.

## 5. Agent workflow

### 5.1 Triggers

```mermaid
flowchart LR
    A["agentware run --once"] -->|"trigger = cli"| R["runner.run_once()"]
    B["serve: next_run_at is due"] -->|"trigger = scheduled"| R
    C["Reader: Check now"] --> D["ReaderBridge.check_now()"]
    D --> E{"paused?"}
    E -- yes --> F["report paused, no request"]
    E -- no --> G["ensure_agent(): start serve if not alive"]
    G --> H["AppService.run_now(): agent.run_now = 1"]
    H --> I["serve reads the flag on its next tick"]
    I -->|"trigger = run_now"| R
```

| Entry point | What happens |
|---|---|
| `agentware run --once` | Runs one cycle in the current process and exits. `--dry-run` opens local state and writes a trace without network calls. `--sources-only` stops after collection. Exit codes: 0 ok, 1 error, 3 killed. |
| `agentware serve` | Takes `serve.lock` in the data folder (a second `serve` exits with code 4), then ticks every 30 seconds and starts a run when `agent.next_run_at` is due. The default interval is 60 minutes. |
| Reader **Check now** | Starts `serve` if no agent process is alive, then sets `agent.run_now`. If checks are paused it returns `paused` instead of silently queuing. |

### 5.2 One run, step by step

`runner.run_once()` performs one cycle. It never raises for a failing step. The outcome carries the status.

```mermaid
sequenceDiagram
    autonumber
    participant T as Trigger
    participant R as Runner
    participant K as KillSwitch
    participant G as HTTP gateway
    participant DB as SQLite
    participant S as status.json
    participant TR as Trace JSONL

    T->>R: run_once(trigger)
    R->>R: load settings, new run_id r_UTCSTAMP_HEX
    R->>S: begin_run(run_id)
    R->>DB: connect and migrate
    R->>K: start_watcher (poll 0.5 s)
    R->>TR: open trace, emit run_start
    R->>DB: start_run(run_id, trace_file)
    R->>K: check()
    R->>G: collect from enabled sources
    G-->>R: typed items per source
    R->>DB: store raw items, then save HTTP validators
    R->>K: check()
    R->>DB: pipeline: canonicalize, filter, dedupe, fields, rank
    R->>K: check()
    R->>G: summarize (only with a model key)
    R->>DB: store validated summaries, rerank if needed
    R->>K: check()
    R->>G: scholar: metadata, paper cards, thread links
    R->>K: check()
    R->>DB: maintenance: queue, history, retention, backup
    R->>G: refresh conference deadlines when due
    R->>K: check()
    R->>R: write dated digest, then latest.md
    R->>K: check()
    R->>R: notify: capped toasts, review reminder
    R->>DB: finish_run(status, counts)
    R->>TR: emit run_end(status, counts, ms)
    R->>S: end_run(idle or killed)
```

| Step | Module | What it does | If it fails |
|---|---|---|---|
| Setup | `agent/runner.py` | Loads settings, opens and migrates the database, assigns the run ID, starts the stop watcher and the trace, records the run in `runs`. | A store error ends the run as `failed` before any network call. |
| Collect | `collectors/registry.py` | Polls every enabled source that is not paused by its circuit breaker. A triggered run ignores per-source intervals but respects pauses. Each collector returns items with source ID, external ID, URL, title, time, and a metric when the source has one. Conditional GETs can return "not modified". | Each source fails alone. A fatal registry error fails the run. |
| Pipeline | `pipeline/run.py` | Per item: canonical URL and entity key → tombstone check → junk, allowlist, and popularity gate (with probation) → dedupe into a story → display title and fields. Then ranks all recent stories. | Fails the run. |
| Summarize | `summarize/router.py` | Selects up to 40 stories (20 places reserved for arXiv), fetches article text, sends delimited prompts down the provider chain, validates each answer, and stores it. Without a key it records why and skips. | Traced. Stories stay pending and the run continues. |
| Rerank | `pipeline/rank.py` | When summaries add importance or mark a story off-topic, recomputes the ranking. | Traced, previous ranking kept. |
| Scholar | `scholar/service.py`, `summarize/paper_card.py`, `threads/service.py` | Batch metadata for new arXiv IDs, quote-checked paper cards, references and citations for thread papers. | Traced, retried in a later run. |
| Maintenance | `learn/queue.py`, `learn/state.py`, `store/retention.py` | Expires old Someday items, trims reader history, removes old unsaved stories, takes the weekly backup. | Traced, retried later. |
| Deadlines | `learn/deadlines.py` | Refreshes the CCFDDL conference feed at most once per 24 hours. | Old cache kept. |
| Digest | `digest/markdown.py` | Writes `digests/digest-YYYYMMDD-HHMM.md` and then `digests/latest.md`, each atomically. Main list up to 20 stories, separate arXiv section up to 15 papers. | Traced. `digest_written` stays 0. |
| Notify | `notify/policy.py` | Sends Windows toasts for eligible stories under the hourly and daily caps and quiet hours. May add a review reminder. | Traced. |
| Finish | `agent/runner.py` | Records the final status and counters, emits `run_end`, and sets the status snapshot to idle or killed. | A failed `finish_run` turns `ok` into `failed`. A killed run stays killed. |

Between steps the runner calls `killswitch.check()`. Steps after the pipeline run inside `isolated()`, which traces any exception and moves on to the next step. Only the kill switch escapes `isolated()`. So a broken optional stage cannot take away the digest, and a stop request always ends the run.

### 5.3 Inside the pipeline

```mermaid
flowchart TD
    I["Raw item"] --> C["Canonical URL + entity key<br/>arXiv ID, repo, model id"]
    C --> TB{"Tombstoned?"}
    TB -- yes --> X1["drop: removed earlier by retention"]
    TB -- no --> J{"Junk rules and AI relevance"}
    J -- "spam, ads, hiring, courses" --> X2["drop with reason"]
    J -- "weak AI match" --> AMB["keep as ambiguous<br/>model may judge later"]
    J -- ok --> P{"Popularity gate"}
    AMB --> P
    P -- "below threshold" --> PR["probation 72 h"]
    P -- ok --> D{"Dedupe"}
    D -- "same canonical URL" --> M["merge into story"]
    D -- "same entity key" --> M
    D -- "title fuzz >= 90 within 72 h" --> M
    D -- "embedding cosine >= 0.82, optional" --> M
    D -- "no match" --> N["new story"]
    M --> F["display title from most authoritative source<br/>fields from the whole cluster"]
    N --> F
    F --> RK["rank all stories of the last 7 days"]
```

Items are processed in source-authority order, so a lab blog or arXiv entry usually supplies the story's display title even when Hacker News saw it first.

### 5.4 Inside summarization

```mermaid
flowchart TD
    S["Candidate story IDs<br/>this run + still pending"] --> SEL["Select up to 40<br/>20 reserved for arXiv"]
    SEL --> K{"Any model key?"}
    K -- no --> SKIP["record reason, leave pending"]
    K -- yes --> TXT["Article text chain:<br/>fresh cache → Keenable → local extraction → feed text"]
    TXT --> PB["Prompt builder:<br/>opaque IDs, URLs masked, angle brackets neutralized,<br/>items in delimited untrusted blocks"]
    PB --> CH["Provider chain:<br/>gemini-3.5-flash-lite → gemini-3.1-flash-lite →<br/>openai/gpt-oss-20b → llama-3.1-8b-instant"]
    CH --> V{"Local validation:<br/>IDs, fields, lengths, allowed values,<br/>no URLs, no instruction-following"}
    V -- valid --> W["store summary, importance, tags,<br/>glossary candidates"]
    V -- invalid --> RA["re-ask once"]
    RA --> V2{"valid?"}
    V2 -- yes --> W
    V2 -- no --> PEND["keep pending<br/>digest shows original title + links"]
```

The chain skips a provider without a key, a model over its daily cap, a model that reported quota exhaustion, and a provider that rejected its key during this run. A safety-blocked batch is split so one blocked story does not block the rest.

### 5.5 Observed run

The empty-sandbox run `r_20261130T170740Z_c399` started from an empty data folder with no model key. It processed 100 items from arXiv, Hugging Face, Hacker News, and OpenAI RSS in 17.9 seconds. It saved 66 new stories and wrote a digest with 20 main stories and six papers. Semantic Scholar returned HTTP 429 and the run still finished `ok` with the digest written. See [`traces/run-20261130T170740Z.jsonl`](traces/run-20261130T170740Z.jsonl). These numbers describe that one run under its configuration.

## 6. Scheduling and control

`serve` runs `Scheduler.tick()` every 30 seconds. Each tick reads the persisted control state and decides what to do.

```mermaid
flowchart TD
    T["tick every 30 s"] --> R["read agent.paused, agent.run_now,<br/>agent.next_run_at from SQLite"]
    R --> KS{"STOP file present?"}
    KS -- yes --> K1["status = killed<br/>drop run_now as skipped"]
    KS -- no --> P{"paused?"}
    P -- yes --> P1["status = paused<br/>drop run_now as skipped"]
    P -- no --> B{"run already in progress?"}
    B -- yes --> B1["skip: run_now is not queued"]
    B -- no --> D{"run_now, or next_run_at <= now?"}
    D -- no --> I["status = idle"]
    D -- yes --> W{"woke from sleep, gap > 3 ticks,<br/>and not run_now?"}
    W -- yes --> G["wait 60 s grace in 1 s slices"]
    G -- "STOP or exit during grace" --> K1
    G -- ok --> RUN
    W -- no --> RUN["run_once(trigger)"]
    RUN --> N["next_run_at = finish + interval<br/>status = idle"]
```

The scheduler protects the schedule against bad state. If `agent.next_run_at` is corrupt it runs now. If it lies more than one interval in the future (for example after a clock change) it is clamped to one interval. The last value the process decided is also kept in memory, so a failed database write cannot cause a burst of runs.

```mermaid
stateDiagram-v2
    [*] --> idle: serve starts
    idle --> running: due or run_now
    running --> idle: run_end ok or failed
    running --> killed: STOP observed
    idle --> paused: agent.paused = 1
    paused --> idle: agent.paused = 0
    idle --> killed: STOP written
    paused --> killed: STOP written
    killed --> idle: agentware resume removes STOP
```

| Control | Who sets it | Effect |
|---|---|---|
| `agent.run_now` | Reader **Check now** through `AppService.run_now()` | One run on the next tick. Dropped while paused, killed, or busy. |
| `agent.paused` | Reader settings | No new scheduled runs. An active run continues. |
| `STOP` file | `agentware stop`, reader **Stop the agent** | The active run aborts at its next check. No new runs until `agentware resume` or **Start again**. |
| `serve.lock` | `serve` | One `serve` per data folder. Released by the OS if the process dies. |

## 7. Decision-making

### 7.1 Story identity and relevance

- **Deduplication.** The pipeline tries, in order, a canonical URL, a known entity key (arXiv ID, GitHub repository, Hugging Face model), RapidFuzz title similarity, and optional local embedding similarity. Title and embedding matching look at a 72-hour candidate window. The title stage needs a score of at least 90 and refuses matches whose entities or numbers conflict. The embedding stage needs cosine similarity of at least 0.82 and runs only when the local model has been downloaded.
- **Filtering.** Rules flag spam, ads, giveaways, hiring posts, webinars, and courses. General-interest sources must match AI keywords. A weak match is kept as ambiguous and can be judged off-topic by the model when it is summarized. Low-engagement items from community sources go on a 72-hour probation and can be reconsidered when engagement or a second source appears. Direct arXiv items are exempt from the junk-word rules.

### 7.2 Global ranking

```text
quality           = 0.70 * engagement_percentile + 0.30 * (importance / 5)
source_multiplier = 1 + 0.25 * ln(number_of_distinct_sources)
score             = quality * source_multiplier / (age_in_hours + 2) ^ 1.5
```

- Engagement is a percentile within the source kind. A story uses its strongest item. An item without a metric counts as 0.5.
- Importance is the validated model value from 1 to 5. Without one, the ranker uses 3.
- Age uses the newest publication time in the cluster, or the first-seen time.
- Within the seven-day window the top 5% are labeled **Hot** and the top 20% **Notable**. Stories seen only on arXiv do not get these news labels.

The digest uses this stored global ranking.

### 7.3 Personal ranking

The reader's Today view can blend 80% global percentile with 20% personal relevance for the active profile. The personal model runs locally in `pipeline/personal.py`:

- TF-IDF over unigrams and bigrams, with logistic regression.
- Positives: liked stories and collected profile seed papers. Negatives: disliked stories, plus a small lower-weight sample of unread, unrated items.
- With too little data it falls back to text similarity against the profile, then to the global order.
- Each estimate carries a short reason (matching profile terms, a seed, or a liked story). Rating rounds can pick stories near the model's decision boundary.

The **Important** view uses separate signals (Hugging Face upvotes, Hacker News points, GitHub star gains, influential citations) and keeps up to ten daily slots. **Catch up** shows unread stories since a saved date.

### 7.4 Research and grounding

- **Threads** match recent stories with local BM25, weighting the reader's keywords above terms taken from seed papers.
- **Paper cards** keep a generated field only if its supporting quote, after normalization, appears in the stored title and abstract. A quote match proves the excerpt exists in the source. Whether it supports the claim is for the reader to judge.
- **Links** shown in the digest and reader always come from stored source records, never from model text.
- **Daily review** offers up to five due glossary or takeaway cards. The reader's grade sets the next due date.

## 8. Reader workflows

```mermaid
flowchart LR
    TODAY["Today<br/>ranked briefing"] --> STORY["Story<br/>summary, sources, terms"]
    STORY --> SAVE["Save<br/>Now / This week / Someday + reason"]
    STORY --> TAKE["Takeaway"]
    STORY --> IDEA["Idea"]
    STORY --> VOTE["Like / Dislike"]
    VOTE --> PERS["personal model"]
    PERS --> TODAY
    TAKE --> REV["Review<br/>daily cards"]
    STORY --> PAPER["Paper card<br/>quote-checked"]
    PAPER --> THREAD["Threads<br/>follow a topic"]
    PAPER --> CMP["Compare 2–4 papers"]
    THREAD --> BOARD["Related-work board"]
    CMP --> BIB["BibTeX export"]
    IDEA --> OBS["Obsidian export"]
    DL["Deadlines<br/>CCFDDL"] --> ICS[".ics export"]
    ACT["Activity<br/>status, runs, stop"]
```

| Workflow | Backend steps and output |
|---|---|
| **Research and cite** | Open a paper to see stored metadata and quote-checked card fields. Add an arXiv seed to a thread. Thread keywords and seed text feed BM25 matching, and the background run fills in references and citations. **Compare** shows two to four stored papers side by side. The related-work board attaches chosen papers to claims the reader writes. BibTeX uses provider records or builds entries with deterministic keys. |
| **Read and remember** | Save a story to Now, This week, or Someday with a reason. Record a takeaway. Daily Review draws due glossary and takeaway cards and reschedules them by grade. Weekly Reflection summarizes reading, saving, and liking. |
| **Write and plan** | Create an idea linked to stories. Obsidian export updates only Agentware-managed blocks and keeps other text. Deadlines reads the cached CCFDDL feed and writes an `.ics` file for the selected events. The native file picker chooses the destination. |
| **Monitor and control** | Activity polls the status snapshot, shows progress and new stories per source, lists recent runs, and offers **Check now**, **Stop the agent**, and **Start again**. |

## 9. Models

| Model or method | Role |
|---|---|
| Google Gemini `gemini-3.5-flash-lite`, then `gemini-3.1-flash-lite` | Primary models for English summaries, bounded importance and tags, glossary candidates, and paper cards. |
| Groq `openai/gpt-oss-20b`, then `llama-3.1-8b-instant` | Fallbacks for the same tasks. GPT-OSS uses strict JSON Schema output, the Llama fallback uses JSON-object output. |
| `BAAI/bge-small-en-v1.5` via FastEmbed | Optional local embeddings for near-duplicate detection. Downloaded only by `agentware embed --download`, never by a scheduled run. |
| scikit-learn TF-IDF + logistic regression | Local personal relevance. Profiles and votes never leave the machine. |

Defaults: up to 40 summarized stories per run, batches of 10 (5 with article text), up to 20 new paper cards per day, and a local cap of 450 Gemini requests per model per Pacific day and 900 Groq requests per model per UTC day. Models receive text and a response schema only. They have no tools and no network access.

## 10. Tools and integrations

| System | Host | Use |
|---|---|---|
| arXiv | `export.arxiv.org` | Newest papers in cs.AI, cs.CL, cs.CV, and cs.LG by default. |
| Hugging Face | `huggingface.co` | Daily Papers, trending models, and code, dataset, and model links for papers. |
| Hacker News | `hn.algolia.com` | AI stories with their points. |
| GitHub | `api.github.com` | Repository search and release feeds, star counts. |
| Bluesky | `public.api.bsky.app` | Public author feeds. |
| RSS and Atom | Per feed in `collectors/feeds.toml` | Lab blogs and AI newsletters, plus the reader's own feeds. |
| Keenable and Trafilatura | `api.keenable.ai`, local | Article text. Keenable also works without a key at a lower limit. |
| Semantic Scholar | `api.semanticscholar.org` | Title, abstract, TLDR, authors, citation counts, references, and citations. |
| Gemini and Groq | `generativelanguage.googleapis.com`, `api.groq.com` | Structured text generation when a key exists. |
| CCFDDL | `ccfddl.com` | Conference deadline calendar, parsed with `icalendar`. |
| Windows | local | WebView2 for the reader, Credential Manager via `keyring`, Windows toasts, native file pickers. |

The release has no MCP server or client and makes no OpenAlex requests, although both appear in early design notes.

## 11. Permissions

| Surface | Boundary |
|---|---|
| Network reads | GET to public `http`/`https` hosts. Every redirect hop is checked. Private, loopback, link-local, and reserved addresses are blocked unless `http.allow_private_hosts = true`. |
| Network writes | POST only over HTTPS, default port, no credentials in the URL, and only to the four hosts fixed in `safety/egress.py`: Gemini, Groq, Keenable, and Semantic Scholar. Every other method is refused. |
| Files | Automated writes go to the data and trace folders. BibTeX and board exports go to the app export folder. Idea and calendar exports go where the reader picks in the native dialog. Obsidian export refuses paths that resolve through links. |
| Processes | The reader can start its own `serve`. Nothing runs a shell or a model-chosen command. |
| User-facing effects | Local Windows toasts only, at most 3 per hour and 15 per day by default, deduplicated, with quiet hours 23:00–07:00. No email, chat, repository, or calendar-account writes. |

Details and test evidence are in [SAFETY.md](SAFETY.md#guardrails).

## 12. State management

All state lives in one data folder: `%LOCALAPPDATA%\Agentware` by default, or the folder in `AGENTWARE_HOME`.

```text
%LOCALAPPDATA%\Agentware\
├── agentware.db           SQLite (WAL, foreign keys, busy timeout), schema version 8
├── settings.toml          optional overrides of config.py defaults
├── status.json            live status snapshot, replaced atomically
├── STOP                   present only while the kill switch is on
├── serve.lock, serve.pid  one serve per data folder
├── digests\               digest-YYYYMMDD-HHMM.md and latest.md
├── backups\               weekly SQLite backups, six kept
└── traces\                JSONL traces (a source checkout writes to <repo>\traces instead)
```

```mermaid
erDiagram
    sources ||--o{ raw_items : collects
    stories ||--|{ story_items : clusters
    raw_items ||--o| story_items : "assigned to"
    stories ||--o{ story_sources : "linked sources"
    stories ||--o| summaries : has
    stories ||--o| user_state : "read and saved"
    profiles ||--o{ feedback : scopes
    stories ||--o{ feedback : receives
    profiles ||--o{ profile_seeds : seeds
    paper_meta ||--o{ paper_authors : has
    paper_meta ||--o| paper_cards : has
    paper_meta ||--o{ paper_links : "cites or cited by"
    threads ||--o{ thread_papers : follows
    board_claims ||--o{ board_claim_papers : "supported by"
    ideas ||--o{ idea_links : "links stories"
    glossary ||--o{ glossary_mentions : "appears in"
```

| Group | Tables | Notes |
|---|---|---|
| Collection | `sources`, `raw_items`, `http_cache`, `article_cache`, `star_snapshots`, `tombstones` | `(source_id, external_id)` is unique. ETag and Last-Modified are saved only after the items were stored. |
| Stories | `stories`, `story_items`, `story_sources`, `summaries` | One story keeps every source mention. |
| Research | `paper_meta`, `paper_authors`, `paper_cards`, `paper_links`, `paper_links_fetched`, `threads`, `thread_papers`, `followed_authors`, `board_claims`, `board_claim_papers` | Keyed by normalized arXiv ID. Metadata is refreshed after three days, and a Semantic Scholar miss is cached for 24 hours. |
| Reader | `user_state`, `feedback`, `profiles`, `profile_seeds`, `rating_sessions`, `queue`, `takeaways`, `review_cards`, `reflections`, `ideas`, `idea_links`, `idea_exports`, `reader_events`, `briefing_daily`, `review_daily`, `deadlines`, `glossary`, `glossary_mentions` | Never sent anywhere. Daily history older than 90 days is trimmed. Someday items expire after 30 days with 7 days to restore. |
| Operations | `runs`, `settings`, `llm_usage` | `settings` holds the control flags. `runs` links each run ID to its status, counters, and trace file. |

Migrations are numbered SQL files, each applied in one transaction and tracked by `PRAGMA user_version` (`store/migrations.py`). Retention removes eligible unsaved stories after 30 days and leaves tombstones so they are not collected again.

## 13. Error handling

| Failure | Behavior |
|---|---|
| Source timeout or transient error | 20-second timeout, 5 MiB response limit, up to three retries with jitter and bounded `Retry-After`. From the third consecutive failure the source pauses 30 minutes, doubling up to 12 hours. Other sources continue. |
| Missing key, quota, or rejected key | Keyless runs still collect, rank, and write the digest. Minute limits are retried up to twice, a model exhausted for the day is skipped, and a rejected provider is disabled for the run. |
| Invalid model output | One re-ask. If it is still invalid, the story stays pending and the digest shows its original title and links. Unsupported paper-card fields are dropped. |
| Scholar or calendar unavailable | The error is traced and retried in a later run. Cached data stays. |
| Fatal collection or pipeline error | The run ends `failed`. |
| Kill switch | The run ends `killed`, and `run --once` exits with code 3. |
| Partial result | An `ok` run can still contain step errors. Confirm delivery with `counts.digest_written` and the `digest_written` trace event. |

## 14. Autonomy

| Unattended after a trigger | Needs the operator or reader |
|---|---|
| Poll sources, normalize, merge, filter, rank, and write the briefing. | Install and open Agentware. Optionally add keys, feeds, or a profile. |
| Fetch article text, summarize, validate, refresh paper metadata and deadlines, and write traces. | Read and judge claims, choose seed papers, vote, save, and write notes. |
| Keep the schedule (30-second ticks, 60-minute interval, sleep coalescing), retention, backups, and capped toasts. | Pause, stop, or resume. Choose what to export and where. |

Once the window has started the agent, a complete check from trigger to digest runs with no further input. The archive in [`traces/`](traces/README.md) holds nine real runs from the CLI, the schedule, and the desktop. It includes the empty-sandbox run, a desktop-triggered run with 40 accepted summaries, and a scheduled run with three notifications.

## 15. Running it

```powershell
python -m venv .venv
.venv\Scripts\pip install -e ".[ui,windows]"
.venv\Scripts\python -m agentware.ui --large
```

The window starts the background agent by itself. Useful CLI commands:

```powershell
agentware run --once        # one check now, then exit
agentware serve             # background schedule (one per data folder)
agentware watch             # live status from status.json
agentware status            # kill switch, schedule, sources, recent runs
agentware stop              # kill switch on
agentware resume            # kill switch off
agentware keys set gemini   # store a key in Windows Credential Manager (hidden prompt)
```

Optional extras: `embed` (FastEmbed near-duplicate model), `windows` (toasts), `ui` (pywebview), `build` (PyInstaller), and `dev` (tests).

## 16. Known limits

- **Glossary underlines on a brand-new install.** The 106 curated terms are seeded the first time the glossary API is used (Review or the AI terms list). Until then, summaries show no term underlines.
- **`agentware ui --large`.** The CLI's argument parser rejects options after `ui`. Use `agentware ui` or `python -m agentware.ui --large`.
- **Text-pattern injection checks** can miss paraphrased instructions. See [SAFETY.md](SAFETY.md#prompt-injection-defense).
- **DNS rebinding.** Destination checks and the connection resolve names separately.
- **Popularity metrics** come from third parties and can be gamed.

## References

- [SAFETY.md](SAFETY.md) · [Trace archive](traces/README.md) · [Trap Pack results](tests/trap_pack/RESULTS.md)
- Design background: [English AI News Digest Research](https://github.com/mnhat249/agentware/blob/e065e4e459e10f74122e0e50b76a01297e5d765d/docs/reports/English%20AI%20news%20digest%20research.md) · [Deep Features for Paper Readers](https://github.com/mnhat249/agentware/blob/e065e4e459e10f74122e0e50b76a01297e5d765d/docs/reports/Deep%20features%20for%20paper%20readers.md)
- Reporting method: Kassis et al. (2026), *Scientific Agent Skills: A Library of Procedural Knowledge for Research Agents*, [arXiv:2609.00065](https://arxiv.org/abs/2609.00065)
