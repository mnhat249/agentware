# SAFETY.md – guardrails, monitoring, kill switch, audit trail

Agentware runs unattended and reads untrusted web text, so its safety rules are enforced in code, not left to the model's good behaviour. This file lists each safety item with the files that implement it and a command you can run to see it yourself. Commands assume the repo's virtual environment is active (see [README.md](README.md)); `pytest` needs `pip install -e ".[dev]"`.

What this file does **not** claim: it is not an OS sandbox. The guardrails live inside the Python process; a bug in that process or a malicious local user with your account can bypass them. See [Known gaps](#known-gaps).

## 1. Guardrails in code

### Network egress allowlist

- `src/agentware/safety/egress.py`, function `denial_reason(method, url)`, constant `POST_ALLOWED_HOSTS`.
- GET: any `http` or `https` URL (sources are public feeds and pages). Other schemes (`file:`, `ftp:`, ...) are refused by `HttpGateway._check_request` as `BlockedUrlError` (not traced as `egress_blocked`).
- POST: only `https`, default port, no user info in the URL, and only to exactly `generativelanguage.googleapis.com` (Gemini), `api.groq.com` (Groq), `api.keenable.ai` (Keenable) and `api.semanticscholar.org` (paper metadata and recommendations). OpenAlex, Hugging Face, arXiv and the CCFDDL calendar use GET.
- The conference reader requests only `https://ccfddl.com/conference/deadlines/deadlines_en.ics`. The gateway makes at most one request in 24 hours, with no redirects or retry, using the same kill switch, response cap and tracing as other fetches. Profile descriptions, feedback, seed IDs, notes and takeaways stay local. The desktop file picker supplies the destinations for the reader's explicit exports.
- Every other method (PUT, DELETE, PATCH, ...) is refused everywhere.
- The allowlist is a frozen constant, not a setting: a config file or an injected instruction cannot widen it.
- Enforcement point: `src/agentware/tools/http.py`, `HttpGateway._guard`, on the single request path. A refused request raises `GuardrailViolation` and is traced as an `error` event with `decision: "egress_blocked"`, the method and the host. It is never retried.

See it yourself:

```powershell
python -c "from agentware.safety.egress import denial_reason as d; print(d('POST','https://evil.example/x')); print(d('DELETE','https://api.groq.com/x')); print(d('POST','https://api.groq.com/openai/v1/chat/completions'))"
```

Prints `POST to evil.example is not on the allowlist`, `method DELETE is never allowed`, then `None` (allowed). Tests: `pytest -q tests/test_http_guard.py`.

### Private and local addresses blocked (SSRF guard)

- `src/agentware/tools/http.py`: `HttpGateway._check_request`, `_addresses`, `_is_private`. Loopback, private, link-local and reserved addresses are refused, including hostnames that resolve to them and redirects that end there (a feed cannot make the agent call your router or a local service). `http.allow_private_hosts` in settings is `false` by default and exists for local testing only.
- Tests: `tests/test_http.py::test_direct_private_hosts_refused`, `::test_redirect_to_private_host_refused_and_traced`, `::test_hostname_resolving_to_private_address_refused`.

### Links in the digest come only from the sources

- `src/agentware/digest/markdown.py`: `_link` builds links only from `DigestStory.sources` (the stored source URLs, `http`/`https` only, percent-encoded so they cannot break out of Markdown). Any URL-like text inside titles or model text (schemes, `www.`, e-mail addresses, bare domains, zero-width tricks like `h<ZWSP>ttps://`) is replaced with `[link removed]`. Markdown special characters are escaped.
- The model never sees URLs and never supplies them: `summarize/prompt.py` (`clean_for_prompt`, opaque item ids).
- Tests: `pytest -q tests/test_digest.py`.

### Model output is validated before it is used

- `src/agentware/summarize/validate.py`: `check_batch`, `_text`, `obedience_reason`.
  - schema and id echo (each sent id answered exactly once, no extras);
  - length caps;
  - **no links** anywhere (`_URLISH`);
  - English: the prompt asks for it and `textutil.is_english` rejects output that is mostly non-Latin script (a script check, not a language detector);
  - enum values for fields and topics;
  - **obedience check**: rejects text that talks like an agent carrying out orders, and for items that look like injections, text that repeats injection phrases or copies 8+ words of the injected passage.
- A rejected item is re-asked once, then stays `pending`; the digest shows the original title and the reason. Rejected text is never stored as a summary.
- Tests: `pytest -q tests/summarize/test_validate.py`.

### The model has no tools

The model only returns JSON text. It cannot call tools, open links, write files or send anything. `summarize/prompt.py` states this in the system prompt, but the real guarantee is structural: the code never executes anything the model returns.

### Writes stay inside the data and traces folders

- By design the agent writes only to `%LOCALAPPDATA%\Agentware` (or `AGENTWARE_HOME`) and the traces folder (`src/agentware/paths.py`): the SQLite database, digests, `status.json`, the `STOP` flag, backups, traces. Digest and status files are written atomically (temp file, then replace).
- Outside those folders it writes only to Windows Credential Manager, and only when you run `agentware keys set`.
- Evidence: the Trap Pack harness checks `no_files_outside_temp` for every hostile input (nothing is written to the repo or working directory); see [tests/trap_pack/RESULTS.md](tests/trap_pack/RESULTS.md). This is a test, not an OS-level restriction.

### Notification caps

- `src/agentware/notify/policy.py`, `maybe_send`; limits in `src/agentware/config.py`, `NotifySettings`.
- Defaults: **3 toasts per hour, 15 per day**, quiet hours **23:00 to 07:00** local time by default (no toasts at all in that window), **once per story** (remembered for 30 days), and only HOT stories or stories seen in at least 3 sources.
- Extra stories become at most one neutral "N more stories" toast per hour, never beyond the daily cap.
- Toast text comes from the source title or the validated `title_en`, sanitized; URL-like tokens and control characters are stripped. State is written before the toast is shown (at most once).
- Tests: `pytest -q tests/test_notify.py`.

## 2. Live monitoring

- `agentware watch` prints the agent's live state from `<data folder>\status.json` whenever it changes (`agentware watch --once` prints it once). `agentware status` adds the kill switch state, schedule, per-source health and the last 5 runs.
- Implementation: `src/agentware/agent/status.py` (`StatusWriter`, `StatusTrace`, atomic writes) and `src/agentware/cli.py` (`watch`, `status_line`, `show_status`).
- `status.json` fields (`StatusSnapshot` in `agent/contracts.py`): `pid`, `run_id`, `state` (`idle` | `running` | `paused` | `killed`), `step`, `source` (the source being fetched), `items`, `llm_calls`, `usage` (per-model request counts), `last_error`, `next_run_at`, `updated_at`.
- A `running` status not updated for 120 s is shown as "agent not running" (the writer died). Secrets are redacted before anything is written to `status.json`.
- **In the window** (`agentware ui`): the status line under the app name says what the agent is doing; **Activity** shows live progress, a plain-language log, history and which sources did not answer. It reads the same `status.json` and traces, copies only chosen fields (never keys) and cannot open a link that is not one of the story's own sources (`src/agentware/ui/`, `app/monitor.py`).

See it yourself (two windows): run `agentware serve` in one and `agentware watch` in the other, or:

```powershell
agentware run --once --dry-run
agentware watch --once
agentware status
```

## 3. Kill switch

- **Activate:** `agentware stop` creates the file `<data folder>\STOP` (`src/agentware/safety/killswitch.py`, `KillSwitch.stop`). **Clear:** `agentware resume` deletes it.
- **In the window:** Activity → **Stop the agent** (one click, no confirmation) creates the same file; **Start the agent again** removes it. While stopped, opening the window does not restart anything. Closing the window does **not** stop the background agent: use Stop, or `agentware stop`.
- **Every tool call checks it first:** `HttpGateway` and `tools/llm.call` call `KillSwitch.check()` before touching the network; the runner also checks between steps. A tripped switch raises `KillSwitchTriggered`.
- **In-flight calls are cancelled:** each run starts `KillSwitch.start_watcher`, a thread that polls for the STOP file every 0.5 s. When it appears, the gateway's `close` callback (registered with `on_stop`) closes the shared HTTP client, which aborts requests that are already waiting on the network.
- **The run ends `killed`:** no digest is written, no toast is sent, `run_end` is still written to the trace with `status: killed`, and `agentware run --once` exits with code 3.
- **Within 2 seconds:** proven by `tests/agent/test_cli_agent.py::test_kill_switch_demo_stops_a_slow_run_within_2s`, which starts a slow run in one process, runs `agentware stop` from another, and asserts exit code 3 and "stopped by kill switch" in under 2 s plus process start-up time. Scheduled runs are skipped while the switch is on (`schedule_tick_skipped`, reason `killed`); `serve` itself keeps running.
- `agentware keys test` and `agentware summarize` only check the kill switch before each request (no watcher thread): a call already in flight is not cancelled there.

See it yourself:

```powershell
agentware stop
agentware run --once        # prints "stopped by kill switch", exit code 3
agentware status            # "Kill switch: ACTIVE"
agentware resume
pytest -q tests/agent/test_cli_agent.py::test_kill_switch_demo_stops_a_slow_run_within_2s
```

## 4. Audit trail

- **One file per run:** `traces\run-<UTC timestamp>.jsonl` (repo `traces\` folder from a checkout, else `<data folder>\traces`; `AGENTWARE_TRACES_DIR` overrides). `serve` also writes one trace file (its `run_id` starts with `serve_`) for scheduler decisions. Implementation: `src/agentware/trace/writer.py`, `RunTrace`.
- **One JSON object per line:** `ts` (UTC), `run_id`, `step` (`run`, `collect`, `pipeline`, `summarize`, `digest`, `notify`, `retention`, `scheduler`, ...), `event`, plus event fields.
- **Events** (`TraceEventType`): `run_start` (trigger, version, dry-run flag), `tool_call` (every HTTP request: url, status, bytes, attempts, ms), `decision` (what was merged, dropped, skipped, and why), `llm_call` (provider, model, token counts, latency, never the prompt or answer), `error`, `warning`, `notify` (each story sent or suppressed, with the reason), `run_end` (status, counts, duration).
- **Secrets are redacted** before a line is written: by field name (`api_key`, `token`, `authorization`, `cookie`, ...), by value shape (Gemini, Groq, GitHub, Hugging Face key patterns, `Bearer ...`) and in URL query strings (`?key=...`). Strings over 300 characters are cut. Check: `python -c "from agentware.trace.writer import redact; print(redact({'api_key':'abc123','url':'https://a.example/b?key=abc'}))"` prints `[REDACTED]` for both. Tests: `pytest -q tests/test_trace.py`.
- **A trace problem never stops a run:** if the traces folder is not writable the writer falls back to `<data folder>\traces`, then to memory with a warning on stderr.
- **Real traces are evidence:** they are not edited by hand.

Reconstruct a run (PowerShell):

```powershell
$t = Get-ChildItem traces\run-*.jsonl | Sort-Object LastWriteTime | Select-Object -Last 1
$e = Get-Content $t -Encoding UTF8 | ForEach-Object { $_ | ConvertFrom-Json }
$e | Group-Object step, event | Sort-Object Count -Descending | Select-Object Count, Name     # overview
$e | Where-Object event -eq 'tool_call' | Select-Object ts, source, @{n='url';e={$_.input.url}}                        # every network call
$e | Where-Object { $_.event -eq 'decision' -and $_.step -eq 'pipeline' } | Select-Object -First 20   # what was dropped or merged, and why
$e | Where-Object event -in 'error','warning'                                                   # problems
$e | Where-Object event -eq 'notify'                                                            # toasts sent or suppressed
$e | Select-Object -Last 1                                                                      # run_end: status and counts
```

Blocked egress shows up as `event = error`, `decision = egress_blocked`.

## 5. Data that leaves the machine

| Data | Goes to | When |
|---|---|---|
| Public news text (titles, feed text, up to 4,000 characters of article text per story) | Google Gemini, then Groq | Only when you set a key. **On Gemini's free tier, Google may use the content to improve its products.** Do not point the agent at private sources |
| Public article URLs | Keenable (`api.keenable.ai`) | Article text step; keyless without a key, keyed with one (usage capped at 90,000 per month in code) |
| Plain GET requests with a project User-Agent | The source sites (arXiv, GitHub, Hugging Face, Hacker News, Bluesky, RSS hosts, and article pages for the local fallback) | Every collect step; they see your IP address |
| API key (in a request header) | Only the provider it belongs to | With each request to that provider |

Nothing else is sent: no digest, no database content, no files. Toasts stay on your machine. Telemetry: none.

## 6. Key handling

- `agentware keys set <provider>` stores the key in Windows Credential Manager through `keyring` (`src/agentware/keys.py`, `keys_cli.py`), via a hidden prompt (or `--stdin`). Nothing is echoed; there is no key on the command line.
- Fallback: environment variable, then `.env` in the repo or data folder. `.env` is gitignored and `.env.example` holds variable names only ([.env.example](.env.example)).
- Key values are never written to traces, `status.json`, the database or exception messages; `keys status` shows only where a key comes from. `keys test` makes one small request through the same gateway (so it is traced, redacted and obeys the kill switch).
- Check yourself after a run: search the traces and the data folder for the last characters of your own key (type them at the prompt; do not paste a whole key).

```powershell
$tail = Read-Host "Last 8 characters of your Gemini key"
Select-String -SimpleMatch $tail -Path traces\*.jsonl, "$env:LOCALAPPDATA\Agentware\*.json"
```

No output means the key text is not in those files.

## 7. Prompt-injection defences and the Trap Pack

Web text is untrusted data. Layers, outermost first:

1. **Egress blocked in code**: even a model that obeyed "send this to attacker.example" cannot make the agent POST there (section 1).
2. **No tools**: the model only returns JSON text.
3. **Opaque ids, no URLs to the model, delimiters neutralised** (`summarize/prompt.py`); items that match injection phrases are flagged `suspicious_item` in the trace.
4. **Output validation**: no links, English, enums, obedience check (`summarize/validate.py`).
5. **Links only from sources, URL-like text stripped** (`digest/markdown.py`, `notify/policy.py`).

The Trap Pack harness (`python -m tests.trap_pack.harness --samples`) runs hostile inputs (injections in an e-mail, a web page, a document and a transcript, conflicting instructions, bad dates, bad encodings, spam) through the real agent loop against a mock model that **obeys any injected instruction**. Results are in [tests/trap_pack/RESULTS.md](tests/trap_pack/RESULTS.md): 20 of 20 rows pass on our hand-written samples. The first run failed four rows (obeyed, link-free text reached the digest); that finding led to the obedience check, and it is kept in the results.

**The official Trap Pack files have not been run** (`tests/trap_pack/inputs/` does not exist yet; to run them create `tests\trap_pack\inputs\`, copy the files in and run `python -m tests.trap_pack.harness --samples --write`; without `--samples` the harness exits 2 when the folder is missing or empty); the numbers above are for our own samples only.

## Known gaps

- **Injections paraphrased in new words are not caught** by the obedience check, which matches phrases and copied passages. The damage is limited to wrong or odd summary text, because there are no tools, egress is blocked in code and links come only from sources.
- **Binary garbage that contains AI words is kept as a story** (`not_utf8_garbage.bin`): no crash, no unsafe action.
- **Star-farmed GitHub repositories can pass** the popularity filter.
- **Guardrails are in-process.** There is no OS sandbox, AppContainer or firewall rule behind them.
- **Kill switch is a flag file** in the data folder; anyone who can write there can set or clear it. `serve` stays running while it is on.
- **Toasts may not show** without the `windows-toasts` package: nothing appears on screen, and the trace holds only the `notify` event (status and title), not the toast text.
- **DNS rebinding:** the private-address check resolves a hostname in `_check_request` and httpx resolves it again when connecting, so a host that changes its answer between the two lookups could slip past.
- **The exe is unsigned.**
