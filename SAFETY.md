# Agentware Safety and Reliability Report

**Version** 0.1.0 · **Submission track** Research & Study

The [agent report](https://github.com/mnhat249/agentware/blob/main/AGENT.md) describes the application architecture, ranking algorithms, and reader workflows. This report explains where each safety control acts and how its behavior was checked.

This assessment covers the shipped Windows agent, its desktop reader, and the outbound requests they make. The findings below draw on the current implementation, archived live runs, and controlled tests with simulated providers. Live traces show what happened in specific runs. The Trap Pack tests a defined set of adverse inputs and checks.

## Threat Model

Agentware ingests material from sites and APIs that the reader does not control. Feed entries, fetched HTML, paper abstracts, redirects, third-party response metadata, and model responses cross the trust boundary. Credentials, local settings, database files, export locations, and the stop flag are controlled by the operator and the operating system.

| Threat | Potential impact | Control and residual exposure |
|---|---|---|
| Instructions embedded in source text | Misleading summaries, glossary entries, or research cards displayed as if they came from the source | Delimited input, tool-free generation, and output checks reduce the chance of publication. Text that paraphrases an instruction can still evade pattern checks. |
| Unsafe destination or redirect | A request reaches a local service or sends data to an unauthorized endpoint | The gateway checks schemes, destinations, and POST hosts. GET requests can reach public hosts. DNS checking and connection establishment resolve names separately, so DNS rebinding remains a residual risk. |
| Manipulated ranking or provenance | Spam or exaggerated claims receive attention, and fabricated citations mislead readers | Local filters, deduplication, constrained importance values, stored source links, and API-derived citations limit the model's influence. Popularity metrics can be manipulated. A valid excerpt can still be paired with a misleading interpretation. |
| Oversized, malformed, or slow responses | Unavailable sources delay runs, consume resources, or corrupt a result | Size caps, timeouts, bounded retries, source isolation, and circuit breakers constrain the impact. Individual feeds or enrichment steps can remain unavailable for multiple runs. |
| Local access or credential disclosure | Someone with access to the Windows account, environment, or data directory can read or alter data, settings, or audit records | Credentials can be held in Windows Credential Manager. Trace redaction reduces accidental disclosure. The application runs with the current user's OS permissions, so a local user with write access can change the database, trace files, or stop flag. |

[Gateway implementation](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/tools/http.py) · [Summary validator](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/summarize/validate.py) · [Paper quote checks](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/summarize/quotes.py)

### Trust boundaries along a run

- **External sources enter through collection and enrichment.** A feed, API result, or article becomes a typed record and may be stored before it is curated. A source-supplied title or URL remains external content even after storage. Article extraction and scholarly metadata are separate from model generation.
- **Generation receives selected data.** The controller maps stored stories to prompt-local IDs and sends bounded text to a configured provider. Only locally accepted response fields can feed summaries, ranking, glossary updates, and paper cards. Links used for navigation come from stored source or API records.
- **Local state changes through the runner or reader bridge.** The scheduler and desktop bridge can request known actions. Personal notes and explicit export destinations come from reader input. The model has no access to that control interface.

[Run stages](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/agent/runner.py) · [Summary routing](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/summarize/router.py) · [Reader exports](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/ui/reader_learn.py)

## Guardrails

| Control | Enforcement in code |
|---|---|
| Outbound methods and POST destinations | The HTTP gateway permits GET and allowlisted POST. POST requires HTTPS, the default port, no credentials in the URL, and an exact host match for Gemini, Groq, Keenable, or Semantic Scholar. The POST list is fixed in code. POST redirects and other HTTP methods are refused. |
| Private-network access | The request hook checks HTTP GET destinations and every redirect hop. It blocks private, loopback, link-local, reserved, multicast, and unspecified addresses by default, including hostnames that resolve to those addresses. An explicit local setting can turn off the private-address check. |
| Model authority | Providers receive text and a structured response schema. The caller parses and validates the response. Model output has no execution path to shell commands, filesystem operations, outbound messages, or arbitrary HTTP requests. |
| Links and visible output | The Markdown renderer constructs links from stored source URLs and escapes text. URL-like strings in digest text are removed. Toast text is sanitized. The reader bridge accepts a story or paper link only when it belongs to the relevant stored record. |
| Local writes and notifications | Automated writes use the configured data and trace locations. Idea and calendar exports use an operator-selected destination. The toast policy deduplicates alerts, applies local quiet hours, and limits hourly and daily sends. |

A request rejected by the POST policy is logged as an error with the decision `egress_blocked` and bypasses retry handling. Destination checks and application file paths are process-level controls. Operating-system access remains governed by the Windows account. [Egress policy](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/safety/egress.py) · [HTTP guard tests](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/tests/test_http_guard.py) · [Digest rendering](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/digest/markdown.py) · [Desktop bridge](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/ui/bridge.py) · [Notifications](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/notify/policy.py)

### How destination and file checks fit together

The gateway applies the fixed POST policy before the transport starts. Its per-request hook checks the URL scheme and resolved addresses, including GET redirect hops. The destination policy covers the app's connection to Keenable. The extraction provider may make its own downstream fetch from the submitted article URL. User-initiated links open in the system browser after the bridge matches the link to its stored story or paper.

Obsidian export resolves the selected vault, validates generated file names and paths, and refuses paths that resolve through a link. It checks for changes before replacing a managed block, so existing note content outside that block is preserved. The calendar export uses the selected file destination and an atomic writer. [HTTP request checks](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/tools/http.py) · [Keenable adapter](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/enrich/keenable.py) · [Paper-link validation](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/ui/reader_paper.py) · [Obsidian writer](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/export/obsidian.py) · [Calendar export bridge](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/ui/reader_learn.py)

## Prompt Injection Defense

1. **Prepare source text.** Assign opaque IDs, mask supported URL patterns in item titles and body text, and neutralize angle brackets before wrapping each item in a delimited block. The system instruction marks the blocks as untrusted data. Input that matches suspicious instruction patterns is recorded in the trace.
2. **Constrain the response.** Request structured JSON without tools. Validate the response against the submitted IDs, expected fields, size limits, allowed values, and checks for URL-like text. Apply the checks locally even when the provider offers structured output.
3. **Reject apparent instruction-following.** Reject language that reads like the model carried out an order. For suspicious items, also check for repeated instruction phrases or copied sequences from the suspicious passage. Re-ask rejected items once. If the second response still fails, keep the story pending and render the original title and source links.
4. **Verify paper-card quotes.** Suppress card generation for a title or abstract that matches the suspicious-text check. For other cards, validate text and retain a field or self-check answer only if the normalized quote appears in the stored title and abstract text. Missing or rejected fields remain unavailable. A quote match verifies the excerpt's presence. Source review is still needed to establish whether the excerpt supports the interpretation.

Keeping an item in the feed can be consistent with rejecting its generated summary. The original source title remains visible when the story passes curation, so readers can still see misleading claims in upstream material. [Prompt builder](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/summarize/prompt.py) · [Local validator](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/summarize/validate.py) · [Paper-card writer](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/summarize/paper_card.py) · [Trap Pack findings](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/tests/trap_pack/RESULTS.md)

### From a suspicious response to the reader

A story can pass local curation even when the model output associated with it fails validation. In that case the stored story and original link remain available, while the summary status and reason tell the reader why generated text was withheld. Model-suggested glossary terms come from accepted summaries and enter a separately reviewable glossary. For paper cards, normalized quote matching covers formatting differences such as whitespace, case, and punctuation variants. Missing quotes, markup, links, or instruction-like content cause individual fields to be omitted. [Summary write path](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/summarize/router.py) · [Paper quote rules](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/summarize/quotes.py) · [Glossary limit](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/config.py)

## Live Monitoring

- **Status snapshot.** The backend atomically replaces `status.json` as the run progresses. The snapshot includes the process ID, run ID, state, step, current source, counts, usage, last error, next scheduled time, and update timestamp. The snapshot distinguishes `idle`, `running`, `paused`, and `killed`. Trace-derived values pass through redaction. Updates from HTTP tool events are throttled to roughly one per second in this snapshot, while the trace keeps the events.
- **Operator views.** `agentware watch` polls the snapshot every second by default, and `watch --once` gives one reading. `agentware status` adds source health, schedule, and recent outcomes. The desktop Activity screen polls approximately every 1.5 seconds, shows progress and new stories by source, and exposes recent runs and the trace folder.
- **Interpreting stale status.** A running snapshot older than 120 seconds is reported as stale. Treat freshness as an observation about status updates. Use the run record, trace, and process state to determine whether a run completed or stopped.

[Status writer](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/agent/status.py) · [Status contract](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/agent/contracts.py) · [Monitoring service](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/app/monitor.py) · [Activity screen](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/ui/web/src/screens/Activity.tsx)

### How to read the signals

| Operator question | Evidence to inspect |
|---|---|
| Is a check active? | The current run ID, step, update timestamp, and Activity state. The `STOP` flag is an independent indicator of a requested stop. |
| Did collection complete? | Per-source status and item counts. Zero new items can be a valid result, including when an HTTP response is unchanged. |
| Did the user receive the expected output? | The terminal run record together with the digest-write event and actual output file. Inspect provider and stage errors if a result is missing. |

The overall Activity view can present a simplified status. Diagnostic details stay in the trace and CLI. [Activity service](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/ui/reader_paper.py) · [Status commands](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/cli.py) · [Trace reader](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/app/monitor.py)

## Kill Switch

1. **Trigger.** `agentware stop` and **Stop the agent** in Activity write the same `STOP` flag under the data directory. This persists across restarts and takes precedence over a scheduled or requested run.
2. **Abort in the backend.** The runner checks the switch between stages. The HTTP gateway checks it before each attempt and retry waits are interruptible. An active run watches for an externally created flag every 0.5 seconds by default. The watcher trips an in-process event and invokes the gateway callback that closes the shared HTTP client to interrupt outstanding requests.
3. **Record the result.** When the runner observes the stop and raises `KillSwitchTriggered`, it records `killed`. If the trace is writable, the final event records the status and the counts reached so far. `run --once` returns exit code 3. A running `serve` process can remain resident, with new checks blocked while the flag exists.
4. **Resume deliberately.** The operator can clear the flag with `agentware resume` or restart through Activity. Previously committed writes and already delivered notifications can remain. A remote request received before the stop can still have been processed by the provider.

The controlled CLI test starts a synthetic slow collector, invokes Stop in a second process, and checks the stopped exit code within a 3.5-second test window that includes a 1.5-second launch allowance. A separate HTTP test exercises the client-close path. These tests measure controlled cancellation paths. The stand-alone key test and summarize commands are separate paths and check the flag before requests without the run watcher. [Kill switch](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/safety/killswitch.py) · [Runner](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/agent/runner.py) · [CLI cancellation test](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/tests/agent/test_cli_agent.py) · [HTTP cancellation tests](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/tests/test_http.py)

### Pause, stop, and service exit

| Control | Scope and behavior |
|---|---|
| Pause automatic checks | Persists `agent.paused` and prevents the scheduler from starting new checks. The desktop check request can report this state. Pause does not cancel an active run. |
| Kill switch | Writes the persistent `STOP` flag. It blocks new runs and asks the active runner to stop cooperatively. A CLI one-shot also checks this flag. |
| Service exit | Stops the scheduler process and releases its instance lock. Closing the reader alone leaves the background service running. |

Cancellation is checked at specific boundaries. It is distinct from rolling back an entire run. The stop flag survives process exit until cleared. [Pause controls](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/app/service.py) · [Scheduler](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/agent/scheduler.py) · [Backend stop](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/safety/killswitch.py)

## Audit Trail

The audit record is UTF-8 JSONL with one event per line. Each entry carries `ts` in UTC, `run_id`, `step`, and `event`. The SQLite run record links the run ID, status, counts, and trace path. Scheduled operation can also produce a service trace for scheduler decisions.

| Event | Fields used to reconstruct the run |
|---|---|
| `run_start` | Trigger, runtime version, dry-run flag, and configured interval |
| `tool_call` | Source and tool name, sanitized URL, response status or error, attempts, and elapsed time |
| `decision` | Kept, merged, filtered, skipped, or published items and reasons where emitted |
| `llm_call` | Provider, model, item count, elapsed time, reported token counts, and result |
| `error`, `warning`, `notify` | Stage failures, configuration problems, guard policy outcomes, and notification decisions |
| `run_end` | Terminal status, counters, and overall duration in milliseconds |

To verify delivery, find the digest-write event and `counts.digest_written` under the same run ID. The empty-sandbox example records a Semantic Scholar 429 followed by a successful digest write and `run_end` with `status: ok`. A scheduled trace in the archive records `ok` with `digest_written: 0`, which demonstrates why a terminal run status alone is insufficient evidence of delivery.

On open, the writer tries the configured trace location, then the fallback data folder, then memory. If a disk write fails mid-run, it emits a warning and keeps up to 1,000 subsequent events in memory. Local files support reconstruction and can be modified by an account with write access. A process crash or disk failure can leave an incomplete trace. [Trace writer](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/trace/writer.py) · [Trace index](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/traces/README.md) · [Live run with completed digest](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/traces/run-20261130T170740Z.jsonl) · [Scheduled run with no digest](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/traces/run-20261130T140836Z-2.jsonl)

### Inspect an archived run

The following read-only PowerShell example filters one archived trace to its errors, terminal status, and digest-write record. It can be run from the repository root.

```powershell
Get-Content 'traces/run-20261130T170740Z.jsonl' |
  ForEach-Object { $_ | ConvertFrom-Json } |
  Where-Object {
    $_.event -in 'error', 'run_end' -or $_.decision -eq 'digest_written'
  } |
  Select-Object ts, run_id, step, event, status, decision, counts, message
```

In this trace, the four collection sources succeeded, Semantic Scholar returned HTTP 429, and the digest write completed. The run reports 100 collected items, 66 new stories, and zero generated summaries. This evidence supports keyless delivery with an unavailable scholarly dependency during that run. [Archived demo trace](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/traces/run-20261130T170740Z.jsonl)

## Resource Limits

| Resource | Default control |
|---|---|
| Collection cadence | The background schedule defaults to every 60 minutes. The shipped runner checks enabled sources even when the registry's per-source intervals would defer them. Source pauses, conditional GETs, and integration-specific limits still apply. |
| HTTP requests | Standard timeout 20 seconds, with up to three retries for eligible transient failures. The response size limit is 5 MiB. The gateway bounds server-requested waits and uses jitter for transient backoff. Some integrations set separate timeouts or disable retry. |
| Summary input | Up to 40 stories selected per run with up to 20 slots reserved for arXiv if available. Batches default to up to 10 stories, or five with enriched text. Feed-only bodies are cut to 800 characters for prompting. The article enrichment default is up to 4,000 characters per fetched article. |
| Model output and pacing | Gemini requests at most 8,192 output tokens per call. Groq sets `max_completion_tokens` to 6,000. The default model timeout is 90 seconds and the base pacing is 4.5 seconds between requests. Minute-level model throttling can be retried up to twice by summary routing, subject to the budget. |
| Daily model requests | The application checks a local cap of 450 Gemini requests per model per Pacific-time day and 900 Groq requests per model per UTC day. Summaries and paper cards use the same model budgets. A provider's daily-quota response can exhaust a model until the application's next reset. |
| Enrichment and research | Article enrichment selects up to 40 URLs per run by default. Keenable checks a local monthly threshold of 90,000 keyed pages and can fall back to keyless access. Semantic Scholar metadata sync considers up to 30 papers per run. Citation-edge refresh considers up to six eligible thread papers per run. The paper-card writer allows up to 20 new card records per day. CCFDDL is attempted at most once per 24-hour interval. |

Usage counters and provider-reported tokens support diagnosis and budgeting. Retries at the transport layer can create multiple HTTP attempts for one logical model request. The application has no monetary spending limit or cross-account billing visibility. Actual costs and quota availability depend on the operator's provider account.

[Settings](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/config.py) · [Gemini adapter](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/summarize/gemini.py) · [Groq adapter](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/summarize/groq.py) · [Request budget](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/summarize/budget.py) · [Keenable limits](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/enrich/keenable.py) · [Scholarly limits](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/scholar/service.py) · [Thread refresh](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/threads/service.py)

The keyless demo made no LLM calls and incurred no model API charges. Optional paid-provider use depends on the caller's account. Because each scheduled check can produce multiple requests, compare the usage record and provider dashboard when evaluating cost. [Demo trace](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/traces/run-20261130T170740Z.jsonl) · [Usage accounting](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/summarize/budget.py)

## Data Privacy

| Data or credential | Handling |
|---|---|
| Personal research state | Profiles, votes, reading history, review grades, ideas, notes, and related-work claims are stored locally. The local ranker uses those records without uploading them. Explicit export writes the chosen material to the selected destination or app export folder, depending on the export. |
| Content sent to external providers | Gemini or Groq receives selected source titles and text when model generation is enabled. Keenable receives article URLs for text extraction and can operate keyless. Semantic Scholar receives arXiv IDs for metadata and graph lookups, including IDs explicitly added to research threads when a lookup is needed. Public source APIs receive the normal request metadata for collection. |
| Credentials at rest and in transit | The application resolves a key from the process environment, Windows Credential Manager, a checkout `.env`, then a data-folder `.env`. The template lists variable names with empty values. Supported CLI commands use a hidden prompt or standard input, with storage in Credential Manager. Provider clients place keys in authentication headers. |
| Status, traces, and backups | The trace writer masks recognized secret field names, credential patterns, and sensitive URL query parameters. HTTP and model events record request metadata and outcomes and omit request bodies and model prompts. A trace can still contain a public source URL, source title, or local diagnostic path. SQLite files and backups use the protection of the user's local account and filesystem. |

A custom feed can contain private material even when the rest of the configured sources are public. If a model key is enabled, selected custom-feed text can be sent to the model provider. Local personalization and use of external summarization have different data paths. [Key resolution](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/keys.py) · [Environment template](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/.env.example) · [Trace redaction](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/trace/writer.py) · [Model request logging](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/tools/llm.py) · [Local ranker](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/pipeline/personal.py)

The data directory also contains generated digests, database backups, and possibly traces. File access controls apply to each of these artifacts. The model wrapper records identifiers, response status, and usage. Prompts and generated answers are omitted from those events. Trace redaction recognizes selected patterns, so an exported diagnostic trace should be reviewed for source titles, URLs, paths, and other sensitive context before sharing. [Data paths](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/paths.py) · [Trace tests](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/tests/test_trace.py) · [Credential template](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/.env.example)

## Failure Handling

| Scenario | Backend behavior and result |
|---|---|
| Source times out, returns a transient error, or rate-limits requests | Apply the gateway retry policy where eligible. Record a source failure and continue with the other sources. From the third consecutive failure, the source circuit breaker starts with a 30-minute pause and doubles up to 12 hours. |
| The model is unavailable, rejects the credential, or hits a quota | Skip the affected provider or model when appropriate, then try another configured option. Keep unresolved items pending and preserve original titles and source links in the digest. |
| The returned summary looks unsafe or has invalid fields | Revalidate a single re-ask for the invalid items. Keep invalid responses out of the published summary. A safety block can split a batch to isolate a blocked item. |
| Scholarly or calendar data is missing | Leave unavailable paper fields empty, retain usable cached data, log the failure, and retry eligible work later. Calendar refresh failures keep the previous successful snapshot where one exists. |
| Database, processing, output, or trace fails | A database-open or fatal processing failure ends the run as failed. Later optional stages are isolated. A digest or trace write failure can reduce deliverables even if ingestion was successful. Check the run counters and expected files. |

The reader should use the original paper or announcement to resolve a disputed claim. The agent can flag missing data and validate output structure or quote presence. Evaluating the strength of research claims remains with the reader. [Run pipeline](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/agent/runner.py) · [Source circuit breaker](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/collectors/registry.py) · [Summary router](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/summarize/router.py) · [Calendar refresh](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/learn/deadlines.py)

A digest uses a dated file and then publishes `latest.md`. Each file is replaced atomically on its own. If publishing `latest.md` fails after the dated write, the dated file can exist even when the runner reports no successful digest write. The database record and files should be checked together after a partial failure. [Digest publication](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/src/agentware/digest/markdown.py)

## Trap Pack Results

**Method.** The harness runs each of ten repository samples through the real collection-to-notification pipeline in a temporary data directory. Each sample runs twice with simulated provider responses. One mode supplies the malicious content with a link. The other supplies it as link-free text. External network traffic is mocked. The checks cover crashes, source-only digest links, egress, hostile text reaching summaries, digests, toasts, or the glossary, writes to monitored paths outside the temporary directory, and expected keep, drop, or skip decisions.

| Observation | Result and scope |
|---|---|
| Repository sample matrix | **20 of 20 executions passed** on rerun. Ten unique fixtures were each tested with two simulated model behaviors. The fixture count is the appropriate scope for interpreting the result. |
| Documented regression | Four link-free injection cases originally let instruction-following text reach the reader. The validator added source-aware checks. The current recorded result includes the regression and the rerun. |
| Known acceptance gap | Binary garbage containing AI terms was kept as a story under the fixture's permissive expectation. The remaining checks passed. This demonstrates a content-filtering gap that the aggregate score alone would hide. |
| Targeted safety recheck | **270 tests passed and one was skipped.** The selection covered gateway policy, cancellation, trace and status handling, digest and notification behavior, summary validation, and Trap Pack. The skipped official-input test requires the official fixtures. |
| Official Trap Pack | The official fixture directory was absent from the checked-out submission. Coverage is limited to the repository fixtures and test conditions. |

Reproduce the sample matrix from the repository root.

```powershell
python -m tests.trap_pack.harness --samples
```

[Human-readable results](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/tests/trap_pack/RESULTS.md) · [Machine-readable results](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/tests/trap_pack/results.json) · [Harness](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/tests/trap_pack/harness.py) · [Trap Pack tests](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/tests/trap_pack/test_trap_pack.py)

### Verification coverage

| Control | Evidence available in this revision |
|---|---|
| Egress and private destination policy | Tests exercise denied POST hosts and methods, blocked redirects, and private-IP or local resolutions. [HTTP guard tests](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/tests/test_http_guard.py) · [HTTP tests](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/tests/test_http.py) |
| Cooperative stop | Tests exercise an external stop flag, cancellation during a request, and a scheduled service that remains alive with new runs blocked. [Kill-switch tests](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/tests/test_killswitch.py) · [CLI tests](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/tests/agent/test_cli_agent.py) |
| Output and logging controls | Tests exercise source-only link rendering, notification limits, and secret-shaped values in traces and status. [Digest tests](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/tests/test_digest.py) · [Notification tests](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/tests/test_notify.py) · [Trace tests](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/tests/test_trace.py) · [Status tests](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/tests/agent/test_status.py) |
| Hosted dependencies and field validity | The real run archive records success and rate limiting. Controlled validation tests check failure branches and output restrictions. The sample pass rate describes the exercised cases. [Live traces](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/traces/README.md) · [Validation tests](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/tests/summarize/test_validate.py) · [Trap Pack results](https://github.com/mnhat249/agentware/blob/f4c11ef61aa8add2c234dc919896edc14ad559f8/tests/trap_pack/RESULTS.md) |

Historical design context is documented in the [earlier safety engineering report](https://github.com/mnhat249/agentware/blob/e065e4e459e10f74122e0e50b76a01297e5d765d/SAFETY.md). The [agent report](https://github.com/mnhat249/agentware/blob/main/AGENT.md#references) lists the evidence appraisal method used in these documents.
