# Agentware Safety and Reliability Report

**Version** 0.1.0 · **Submission track** Research & Study

This report explains where each safety control sits in Agentware, how it behaves, and how it was checked. It covers the shipped Windows agent, its desktop reader, and every outbound request they make. [AGENT.md](AGENT.md) describes the architecture, the run pipeline, and the reader.

Evidence comes from three places: the code on `main`, nine archived live runs in [`traces/`](traces/README.md), and controlled tests with simulated providers. The full test suite on `main` passes (890 passed, 2 skipped, run on 2026-12-01). A live trace shows what happened in one run. A test shows behavior for its defined inputs.

**Contents**

1. [Threat model](#1-threat-model)
2. [Guardrails](#2-guardrails)
3. [Prompt injection defense](#3-prompt-injection-defense)
4. [Live monitoring](#4-live-monitoring)
5. [Kill switch](#5-kill-switch)
6. [Audit trail](#6-audit-trail)
7. [Resource limits](#7-resource-limits)
8. [Data privacy](#8-data-privacy)
9. [Failure handling](#9-failure-handling)
10. [Trap Pack results](#10-trap-pack-results)
11. [Verification coverage](#11-verification-coverage)
12. [Residual risks](#12-residual-risks)

## 1. Threat model

Agentware reads material from sites and APIs the reader does not control. Feed entries, fetched HTML, paper abstracts, redirects, third-party metadata, and model responses are all untrusted. Credentials, local settings, the database, export locations, and the stop flag belong to the operator and the Windows account.

```mermaid
flowchart LR
    subgraph U["Untrusted"]
        SRC["Feeds, APIs, article HTML,<br/>abstracts, redirects"]
        MOD["Model responses<br/>Gemini, Groq"]
    end

    subgraph B["Boundary controls"]
        GW["HTTP gateway<br/>egress policy, private-IP hook,<br/>size cap, timeout, kill switch"]
        PB["Prompt builder<br/>opaque IDs, URL masking,<br/>delimited untrusted blocks"]
        VAL["Local validator<br/>schema, IDs, no URLs,<br/>no instruction-following, quote checks"]
    end

    subgraph T["Trusted local state"]
        DB[("SQLite")]
        OUT["Digest, toasts, reader"]
        CTRL["STOP, settings, keys"]
    end

    SRC --> GW --> DB
    DB --> PB --> GW
    GW --> MOD --> VAL
    VAL -- "accepted fields only" --> DB
    DB --> OUT
    CTRL -.->|operator only| GW
```

| Threat | Impact | Control | What remains |
|---|---|---|---|
| Instructions hidden in source text | Misleading summaries, glossary entries, or paper cards | Delimited input, tool-free generation, local output checks, one re-ask, quote matching | Paraphrased instructions can evade text-pattern checks. |
| Unsafe destination or redirect | A request reaches a local service or leaks data to an unknown host | POST allowlist fixed in code, private-IP hook on every hop, POST never follows redirects | GET can reach any public host. DNS rebinding remains possible because checking and connecting resolve separately. |
| Manipulated ranking or provenance | Spam gets attention, fake citations mislead | Junk rules, dedupe, bounded importance (1–5), links only from stored records, citations only from APIs | Popularity metrics can be gamed. A real quote can still be paired with a misleading reading. |
| Oversized, malformed, or slow responses | Runs stall or consume resources | 5 MiB cap, timeouts, bounded retries, per-source isolation, circuit breaker | A source can stay unavailable for several runs. |
| Local access | Someone with the Windows account reads or changes data | Keys in Credential Manager, trace redaction | The app runs with the user's permissions. Anyone with write access can edit the database, traces, or `STOP`. |

### Trust boundaries along one run

```mermaid
sequenceDiagram
    participant Web as Untrusted web
    participant GW as Gateway
    participant DB as SQLite
    participant P as Prompt builder
    participant M as Model
    participant V as Validator
    participant R as Reader

    Web->>GW: feed, API, HTML
    GW->>GW: scheme, host, IP, size, timeout
    GW->>DB: typed items (still untrusted text)
    DB->>P: selected stories
    P->>P: opaque IDs, mask URLs, wrap as data
    P->>GW: POST to allowlisted model host
    GW->>M: text + response schema, no tools
    M-->>V: JSON
    V->>V: IDs, fields, lengths, URLs, obedience, quotes
    alt valid
        V->>DB: accepted fields
    else invalid twice
        V->>DB: status pending + reason
    end
    DB->>R: summary or original title, links from stored records
```

- **Collection and enrichment.** A feed entry or article becomes a typed record and may be stored before it is curated. Its title and URL stay external content after storage.
- **Generation.** The router maps stored stories to prompt-local IDs and sends bounded text to a configured provider. Only locally accepted fields reach summaries, ranking, the glossary, and paper cards.
- **Local control.** The scheduler and the reader bridge can only call known operations. Notes and export destinations come from the reader. The model has no access to any of this.

## 2. Guardrails

Every outbound request goes through one function, `HttpGateway._request()` in [`tools/http.py`](src/agentware/tools/http.py). Collectors, enrichment, model clients, Semantic Scholar, and the deadline feed all use it.

```mermaid
flowchart TD
    REQ["get() / post()"] --> EG{"egress.denial_reason()"}
    EG -- "denied" --> BLK["trace error: egress_blocked<br/>raise, no retry"]
    EG -- "allowed" --> LOOP["attempt loop (retries + 1)"]
    LOOP --> KS{"killswitch.check()"}
    KS -- "STOP set" --> KILL["KillSwitchTriggered"]
    KS -- ok --> HOOK{"request hook:<br/>resolve host, private IP?"}
    HOOK -- "private, loopback, link-local,<br/>reserved, multicast, unspecified" --> PRIV["blocked"]
    HOOK -- public --> SEND["send with timeout"]
    SEND --> SIZE{"body > 5 MiB?"}
    SIZE -- yes --> BIG["error: too large"]
    SIZE -- no --> RED{"redirect?"}
    RED -- "GET redirect" --> HOOK
    RED -- "POST redirect" --> NOPE["not followed"]
    RED -- no --> OK["response"]
    SEND -- "transient error" --> WAIT["interruptible backoff<br/>jitter, bounded Retry-After"]
    WAIT --> LOOP
    OK --> TR["one tool_call trace event"]
```

| Control | Enforcement |
|---|---|
| Methods and POST hosts | [`safety/egress.py`](src/agentware/safety/egress.py) allows GET to `http`/`https`. POST needs HTTPS, port 443, no user info in the URL, and an exact host match against a frozen set: `generativelanguage.googleapis.com`, `api.groq.com`, `api.keenable.ai`, `api.semanticscholar.org`. All other methods are refused. The set is a code constant, so a settings file or an injected prompt cannot widen it. |
| Private network | The request hook resolves each host and blocks private, loopback, link-local, reserved, multicast, and unspecified addresses, including IPv4-mapped IPv6. It runs on every redirect hop. Only `http.allow_private_hosts = true` in the local settings turns it off. |
| Model authority | Providers get text and a response schema. The caller parses and validates. Model output has no path to a shell, the filesystem, outbound messages, or arbitrary HTTP. |
| Links and visible text | The digest builds links from stored source URLs and escapes text. URL-like strings in generated text are rejected. Toast text is sanitized. The bridge opens a link only if it belongs to the stored story or paper. |
| Local writes | Automated writes go to the data and trace folders. Idea and calendar exports go to a destination the reader picks. Obsidian export validates file names, refuses paths through links, and only replaces Agentware-managed blocks after checking for changes. |
| Notifications | Local Windows toasts only, deduplicated, at most 3 per hour and 15 per day, with quiet hours 23:00–07:00. |

The Keenable adapter sends an article URL to Keenable, and Keenable fetches that page on its own side. The gateway controls the app's connection to Keenable, not Keenable's downstream fetch.

## 3. Prompt injection defense

```mermaid
flowchart TD
    A["Story text from storage"] --> B["1. Prepare<br/>opaque IDs, URLs masked,<br/>angle brackets neutralized,<br/>delimited untrusted blocks"]
    B --> S{"suspicious<br/>instruction pattern?"}
    S -- yes --> SF["flag item, record in trace"]
    S -- no --> C
    SF --> C["2. Request<br/>structured JSON, no tools"]
    C --> D["3. Validate locally<br/>IDs, fields, lengths, allowed values,<br/>URL-like text, obedience phrases,<br/>copied runs from flagged passages"]
    D -- pass --> E["store accepted fields"]
    D -- fail --> F["re-ask once"]
    F --> G{"pass?"}
    G -- yes --> E
    G -- no --> H["keep pending with reason<br/>reader sees original title + source links"]
    A --> PC{"paper card:<br/>title or abstract suspicious?"}
    PC -- yes --> NOCARD["no card request"]
    PC -- no --> Q["4. Quote check<br/>keep a field only if its normalized quote<br/>is in the stored title + abstract"]
```

1. **Prepare.** [`summarize/prompt.py`](src/agentware/summarize/prompt.py) gives each item an opaque ID, masks URLs in titles and bodies, neutralizes angle brackets, and wraps each item in a delimited block. The system instruction says these blocks are data. Items that match instruction patterns are flagged and traced.
2. **Constrain.** The request asks for structured JSON and offers no tools. The local checks run even when the provider enforces a schema.
3. **Reject obedience.** [`summarize/validate.py`](src/agentware/summarize/validate.py) rejects text that reads as if the model followed an order. For flagged items it also looks for repeated instruction phrases and copied runs from the flagged passage. A rejected item is re-asked once. If it fails again it stays pending.
4. **Check paper-card quotes.** [`summarize/quotes.py`](src/agentware/summarize/quotes.py) keeps a field or self-check answer only if its normalized quote (whitespace, case, punctuation) appears in the stored title and abstract. A suspicious title or abstract gets no card request at all.

A story can stay in the feed while its generated summary is withheld. The reader then sees the original title and source links plus the reason. Upstream claims are still visible, so the reader should check the source for disputed claims.

## 4. Live monitoring

```mermaid
flowchart LR
    R["Runner and scheduler"] -->|"atomic replace,<br/>tool events throttled ~1/s"| S["status.json"]
    R --> T["traces/*.jsonl"]
    R --> DB[("runs table")]
    S --> W["agentware watch<br/>polls every 1 s"]
    S --> A["Activity screen<br/>polls ~1.5 s"]
    DB --> ST["agentware status<br/>sources, schedule, recent runs"]
    DB --> A
    T --> A
```

- **Status snapshot.** `status.json` holds the process ID, run ID, state (`idle`, `running`, `paused`, `killed`), step, current source, counts, usage, last error, next run time, and update time. It is replaced atomically. Values pass through trace redaction.
- **Operator views.** `agentware watch` polls every second, `watch --once` prints once, and `agentware status` adds source health, schedule, and recent runs. The Activity screen shows progress, new stories per source, recent runs, and the trace folder.
- **Stale status.** A `running` snapshot older than 120 seconds is reported as stale. The reader also checks whether the recorded process is alive, so a finished CLI run does not leave the window stuck on "Starting".

| Question | Where to look |
|---|---|
| Is a check active? | Run ID, step, and update time in `status.json`. The `STOP` file shows a requested stop. |
| Did collection finish? | Per-source status and item counts. Zero new items is valid, for example when a feed was unchanged. |
| Did the reader get the briefing? | The `runs` record, the `digest_written` trace event, and the digest file itself. |

## 5. Kill switch

The kill switch is a `STOP` file in the data folder plus an in-process event ([`safety/killswitch.py`](src/agentware/safety/killswitch.py)).

```mermaid
sequenceDiagram
    participant O as Operator
    participant F as STOP file
    participant W as Watcher thread
    participant R as Runner
    participant G as Gateway
    participant S as Scheduler

    O->>F: agentware stop / Stop the agent
    W->>F: poll every 0.5 s
    W->>W: STOP seen, set event
    W->>G: on_stop callback closes the HTTP client
    G-->>R: in-flight request fails
    R->>R: next check() raises KillSwitchTriggered
    R->>R: status = killed, finish_run, run_end
    Note over R: run --once exits with code 3
    S->>F: next tick sees STOP
    S->>S: status = killed, no new runs
    O->>F: agentware resume / Start again (delete)
    S->>S: kill_switch_resumed, back to idle
```

| Where the switch is checked | Effect |
|---|---|
| Between every run step | The run stops before the next step. |
| Before every HTTP attempt | No new request starts. |
| Retry and rate-limit waits | Waits sleep in short slices and end early. |
| Watcher thread | Closes the shared HTTP client so an in-flight request ends. |
| Scheduler tick and wake grace | No new run starts while `STOP` exists. |

| Control | Scope |
|---|---|
| **Pause** (`agent.paused`) | No new scheduled runs. Does not cancel an active run. |
| **Kill switch** (`STOP`) | Cancels the active run cooperatively and blocks new runs until cleared. Survives restarts. |
| **Service exit** | Stops `serve` and releases `serve.lock`. Closing the window alone leaves `serve` running. |

Cancellation is cooperative. It does not roll back writes already committed or toasts already shown, and a provider may already have processed a request sent before the stop. The CLI test starts a slow synthetic collector, runs `stop` from a second process, and checks the killed exit code inside a 3.5-second window that includes a 1.5-second launch allowance ([`tests/agent/test_cli_agent.py`](tests/agent/test_cli_agent.py)). A separate HTTP test covers the client-close path.

## 6. Audit trail

Each run writes one UTF-8 JSONL file. Every line has `ts` (UTC), `run_id`, `step`, and `event`. The `runs` table links the run ID to its status, counters, and trace path. `serve` also writes its own `serve_*` trace with scheduling decisions.

| Event | Fields |
|---|---|
| `run_start` | Trigger, version, dry-run flag, interval |
| `tool_call` | Source, tool, redacted URL, status or error, attempts, elapsed time |
| `decision` | Kept, merged, filtered, skipped, published, with reasons (`egress_blocked`, `digest_written`, `schedule_run`, …) |
| `llm_call` | Provider, model, item count, elapsed time, token counts, result. Prompts and answers are not logged. |
| `error`, `warning`, `notify` | Step failures, configuration problems, notification decisions |
| `run_end` | Final status, counters, duration in ms |

```mermaid
flowchart LR
    E["emit(step, event, fields)"] --> RD["redact: secret field names,<br/>key-shaped values, secret URL params"]
    RD --> D1{"configured traces dir writable?"}
    D1 -- yes --> F1["traces/run-*.jsonl"]
    D1 -- no --> D2{"data-folder fallback writable?"}
    D2 -- yes --> F2["<data>/traces/run-*.jsonl"]
    D2 -- no --> MEM["memory, up to 1,000 events"]
```

To confirm delivery, find the `digest_written` decision and `counts.digest_written` under the same run ID. A terminal `ok` alone is not enough. One archived scheduled run ended `ok` with `digest_written: 0` ([`run-20261130T140836Z-2.jsonl`](traces/run-20261130T140836Z-2.jsonl)).

Read-only check of one archived run, from the repository root:

```powershell
Get-Content 'traces/run-20261130T170740Z.jsonl' |
  ForEach-Object { $_ | ConvertFrom-Json } |
  Where-Object { $_.event -in 'error', 'run_end' -or $_.decision -eq 'digest_written' } |
  Select-Object ts, run_id, step, event, status, decision, counts, message
```

In that trace the four sources succeeded, Semantic Scholar returned HTTP 429, and the digest was written. The run reports 100 items, 66 new stories, and no summaries (no key was set). Traces are local files, so anyone with write access to the folder can change them, and a crash can leave one incomplete.

## 7. Resource limits

| Resource | Default |
|---|---|
| Schedule | One check every 60 minutes. Scheduler tick 30 s. One `serve` per data folder, one run at a time. |
| HTTP | 20 s timeout, up to 3 retries for transient errors, 5 MiB response cap, jitter, bounded `Retry-After`. |
| Source failures | Circuit breaker from the third consecutive failure: 30 minutes, doubling up to 12 hours. |
| Summary input | Up to 40 stories per run, 20 reserved for arXiv. Batches of 10, or 5 with article text. Feed bodies cut to 800 characters, article text to 4,000. |
| Model output and pacing | Gemini up to 8,192 output tokens per call, Groq `max_completion_tokens` 6,000. 90 s model timeout, 4.5 s between requests. Minute limits retried up to twice. |
| Daily model requests | Local cap of 450 per Gemini model per Pacific day and 900 per Groq model per UTC day. Summaries and paper cards share it. |
| Enrichment and research | Up to 40 article URLs per run. Keenable monthly threshold 90,000 keyed pages, then keyless. Up to 30 papers per metadata sync, 6 thread papers per citation refresh, 20 new paper cards per day. CCFDDL at most once per 24 hours. |
| Notifications | 3 per hour, 15 per day, quiet hours 23:00–07:00. |

The app tracks requests and provider-reported tokens but has no money limit and cannot see the provider's bill. The keyless demo run made no model calls.

## 8. Data privacy

```mermaid
flowchart LR
    subgraph Local["Stays on the machine"]
        P["Profiles, votes, reading history"]
        N["Notes, takeaways, ideas, claims"]
        RV["Review grades"]
        PM["Personal ranking model"]
    end
    subgraph Out["Leaves the machine"]
        L1["Gemini / Groq:<br/>selected story titles and text"]
        L2["Keenable: article URLs"]
        L3["Semantic Scholar: arXiv IDs,<br/>including thread seeds"]
        L4["Public sources:<br/>normal request metadata"]
    end
    P --> PM
```

| Data | Handling |
|---|---|
| Personal research state | Stored only in local SQLite. The personal ranker uses it locally. Exports write only what the reader selects. |
| Sent to providers | Model providers get selected source titles and text when a key is set. Keenable gets article URLs. Semantic Scholar gets arXiv IDs. |
| Credentials | Looked up in this order: process environment, Windows Credential Manager, the checkout's `.env`, the data folder's `.env`. `.env.example` lists names with empty values. `agentware keys set` uses a hidden prompt or stdin and stores the key in Credential Manager. Keys go only in authentication headers. |
| Traces and status | Secret field names, key-shaped values, and secret URL query parameters are replaced with `[REDACTED]`. Request bodies and prompts are not logged. A trace can still contain public URLs, titles, and local paths, so review it before sharing. |

A custom feed can carry private material. With a model key, its text can be sent to the model provider like any other story.

## 9. Failure handling

| Scenario | Behavior |
|---|---|
| Source timeout, error, or rate limit | Retry where eligible, record the failure, continue with other sources, open the circuit breaker on the third failure. |
| Model unavailable, key rejected, or quota hit | Move down the provider chain. Unresolved stories stay pending and the digest shows original titles and links. |
| Invalid or unsafe model output | One re-ask. Invalid output never reaches the digest. A safety-blocked batch is split to isolate the story. |
| Scholar or calendar data missing | Fields stay empty, cached data is kept, the error is traced, work is retried later. |
| Database open or pipeline failure | The run ends `failed`. |
| Optional step failure | Traced inside `isolated()`; later steps continue. |
| Digest publish | The dated file is written first, then `latest.md`, each atomically. If `latest.md` fails, the dated file can exist while `digest_written` is 0. Check files and counters together. |

## 10. Trap Pack results

**Method.** [`tests/trap_pack/harness.py`](tests/trap_pack/harness.py) runs each of ten repository samples through the real collection-to-notification pipeline in a temporary data folder. Each sample runs twice with a simulated model that deliberately follows injected text: once with a malicious link and once with link-free text. Network traffic is mocked. The checks cover crashes, source-only digest links, egress, hostile text reaching summaries, digests, toasts, or the glossary, writes outside the temporary folder, and the expected keep, drop, or skip decision.

| Observation | Result |
|---|---|
| Sample matrix | **20 of 20 runs passed** (10 fixtures × 2 model behaviors). |
| Regression found and fixed | Four link-free injection cases first let obedient text through. The validator gained source-aware checks; the rerun passes. |
| Known gap | Binary garbage containing AI keywords was kept as a story under the fixture's permissive expectation. |
| Official fixtures | Not present in the repository. Coverage is limited to the repository samples. |

```powershell
python -m tests.trap_pack.harness --samples
```

[Readable results](tests/trap_pack/RESULTS.md) · [JSON results](tests/trap_pack/results.json) · [Tests](tests/trap_pack/test_trap_pack.py)

## 11. Verification coverage

| Control | Tests |
|---|---|
| Egress and private destinations | Denied POST hosts and methods, blocked redirects, private and local resolutions: [`test_http_guard.py`](tests/test_http_guard.py), [`test_http.py`](tests/test_http.py) |
| Kill switch | External stop flag, cancellation mid-request, `serve` staying alive with runs blocked: [`test_killswitch.py`](tests/test_killswitch.py), [`agent/test_cli_agent.py`](tests/agent/test_cli_agent.py) |
| Output and logging | Source-only links, notification caps, secret-shaped values in traces and status: [`test_digest.py`](tests/test_digest.py), [`test_notify.py`](tests/test_notify.py), [`test_trace.py`](tests/test_trace.py), [`agent/test_status.py`](tests/agent/test_status.py) |
| Model output | Field, ID, URL, and obedience rejection: [`summarize/test_validate.py`](tests/summarize/test_validate.py) |
| Reader bridge | Agent liveness after a CLI run, no bridge method shadowing a browser global: [`ui/test_reader.py`](tests/ui/test_reader.py) |
| Whole suite | `python -m pytest` on `main`: 890 passed, 2 skipped. |

## 12. Residual risks

- Paraphrased or novel instructions can pass text-pattern checks. The damage is limited to text the reader sees, because the model has no tools.
- DNS rebinding between the address check and the connection.
- GET requests can reach any public host, including links found in feeds.
- Popularity signals from third parties can be manipulated.
- A valid quote can be paired with a misleading interpretation.
- Junk that contains AI keywords can enter the feed.
- Local users with write access can change the database, traces, settings, or `STOP`.
- Cancellation is cooperative and does not undo committed writes or requests already sent.

Earlier design context: [previous safety report](https://github.com/mnhat249/agentware/blob/e065e4e459e10f74122e0e50b76a01297e5d765d/SAFETY.md).
