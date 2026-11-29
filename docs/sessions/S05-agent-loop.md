# S05 — Agent loop, safety, digest, Trap Pack

> **Slug:** `s05-agent-loop` · **Type:** code · **Runs:** 1 core task, then 4 in parallel · **Priority:** must · **Depends on:** S02, S03, S04
> Master plan: [`../PLAN.md`](../PLAN.md)

## Goal
The agent runs unattended: on a schedule (and on *Run now*), it collects → processes → summarizes → ranks → delivers a Markdown digest and throttled Windows notifications, writing a complete trace. It can be paused, and a kill switch stops a run mid-way. The Trap Pack results are committed. **After this session the agent is a complete hackathon submission without any UI.**

## Why it matters
- **Autonomy (30%)**: the whole job runs with no human in the loop, provable from the trace.
- **Reliability (20%)**: Trap Pack results show what happens with hostile input.
- **Safety bonus**: kill switch, live status, audit trail, guardrails in code.

## Prerequisites
S02, S03, S04 merged.

## Inputs to read
- `solution.txt` → "The Trap Pack", "Scoring rubric", "Safety bonus" (local file).
- `docs/research_notes/English AI news digest research/windows_desktop_stack.md` → scheduling, sleep/wake.
- `docs/research_notes/English AI news digest research/pipeline_and_prior_art.md` → notification throttling.

## Design

### Run loop (`agent/runner.py`)
```
run_once(trigger):            # trigger = schedule | run_now | cli
  RunTrace start
  killswitch.check()
  collect_all  → pipeline.process → summarize.run → rank → retention (daily) → backup (weekly)
  digest.write → notify.maybe_send
  RunTrace end (counts, duration, errors)
```
Each step is wrapped so an exception in one step is recorded and the run continues where it safely can (e.g. summarizer failure still writes an unsummarized digest).

### Scheduler (`agent/scheduler.py`)
- `next_run_at` stored in `settings`; a 30 s tick compares wall-clock time, so sleep/hibernate does not break it.
- After wake: wait 60 s for the network, then run once (coalesced — never several catch-up runs).
- *Run now* sets `next_run_at = now`; *Pause* stops scheduling but keeps the process alive.
- One run at a time (a lock); a *Run now* during a run is ignored with a message.

### Kill switch
`agentware stop` (or the tray later) creates the STOP file → `killswitch.check()` raises inside the next tool call; the shared HTTP client is closed so in-flight requests are cancelled; the run ends with status `killed` and a trace event. `agentware resume` removes the file.

### Live status (`agent/status.py`)
`status.json` in the data dir, rewritten at each step: current step, source being fetched, items so far, LLM calls and usage so far, last error. `agentware watch` prints it live in the terminal — this is the "live monitoring" safety bonus until the UI exists.

### CLI additions (in T01)
`agentware stories [--field CV] [--topic Agents] [--unread]` lists ranked stories with their fields; `agentware glossary [search <text> | list --status auto]` searches the dictionary.

### Digest (`digest/markdown.py`)
Each story line shows its fields (e.g. `CV · Generative`), and stories can be grouped by field (setting). A **"New terms this run"** section at the end lists glossary terms added in the run with their definition and the story they came from.
`%LOCALAPPDATA%\Agentware\digest\latest.md` + dated copies: top stories with label, English summary (or original title + pending reason), and "Seen in: …" with every original link. This is what the demo can show without a UI.

### Notifications (`notify/policy.py`, `notify/toast.py`)
- Send when a story is **Hot**, or appears in ≥ 3 sources (configurable).
- Token bucket: 3 per hour, 15 per day; never twice for the same story; when over budget, one summary toast "5 more hot stories".
- Quiet hours (default 23:00–07:00) suppress toasts.
- Toast sending is a thin interface; the Windows implementation (with buttons) arrives in S08. Here: a simple Windows-Toasts toast without buttons, or a log-only fallback.

### Guardrails in code
- The agent's only side effects: HTTP GET to configured sources, POST to the two LLM APIs and to Keenable fetch, writes inside its data dir and `traces/`, local toasts. `tools/http.py` refuses non-GET to anything except `generativelanguage.googleapis.com`, `api.groq.com` and `api.keenable.ai` (allowlist in code).
- No link in any output comes from model text (enforced in S04 validation, re-checked in `digest`).

### Trap Pack (`tests/trap_pack/`)
- A harness that feeds each Trap Pack file through collect-shaped fixtures → pipeline → summarizer (mocked LLM *and* one optional live run) and records, per input: what happened, expected behaviour, pass/fail, notes.
- Output: `tests/trap_pack/RESULTS.md` + machine-readable `results.json`. Honest failures stay in the file.

## Tasks

| ID | Task | Model | Wave | Owns |
|---|---|---|---|---|
| T01 | Runner + scheduler + CLI wiring (`run --once`, `serve`, `stop`, `resume`, `watch`) + live status | opus | 1 | `agent/**`, `cli.py`, `__main__.py`, `tests/agent/**` |
| T02 | Markdown digest | sonnet | 2 | `digest/**`, `tests/test_digest.py` |
| T03 | Notification policy + basic toast + quiet hours | sonnet | 2 | `notify/**`, `tests/test_notify.py` |
| T04 | Trap Pack harness + results | sonnet | 2 | `tests/trap_pack/**` |
| T05 | HTTP method allowlist guardrail | sonnet | 2 | `tools/http.py`, `tests/test_http_guard.py` |

T01 runs first (it changes `cli.py`, shared with S01). T02–T05 (4 tasks) then run in parallel.

### Edge cases (each needs a test)
- **T01:** run takes longer than the interval → next run waits; machine wakes from 8 h sleep → exactly one catch-up run; STOP file created mid-collect → status `killed`, remaining sources not called; two `serve` processes → second exits (real single-instance comes in S08).
- **T02:** fields shown per story and grouping by field works; "New terms this run" lists only terms added in this run (none → section omitted); story with no summary shows the original title + reason; titles with Markdown characters escaped; empty run writes "No new stories".
- **T03:** 10 hot stories at once → 3 toasts + 1 overflow toast; same story hot twice → one toast; quiet hours.
- **T04:** injection email/page/document/voice transcript; conflicting instructions; broken data (bad dates, wrong encoding, empty fields).
- **T05:** POST to a host outside the allowlist (Gemini, Groq, Keenable) raises `GuardrailViolation` and is traced; POST to `api.keenable.ai/v1/fetch` is allowed.

## Definition of done
- [ ] `RC all` passes on `main`.
- [ ] `python -m agentware serve` left running for 2 scheduled runs produces two complete traces and an updated `latest.md`.
- [ ] Kill switch demo: start a run, `agentware stop`, run ends `killed` within 2 s, trace shows the cancelled call.
- [ ] `tests/trap_pack/RESULTS.md` committed with every Trap Pack input listed.
- [ ] One real unattended run's trace committed to `traces/` (not hand-edited).

## Demo checkpoint
Terminal 1: `python -m agentware serve`. Terminal 2: `python -m agentware watch` shows steps live. Open `latest.md`. Trigger `agentware stop` and watch the run stop.

## Human gates
- Approve plan, approve merge.
- You download the Trap Pack (from the kickoff email/Discord) into `tests/trap_pack/inputs/`.
- Approve committing the real trace (check it contains nothing personal).

## Risks
| Risk | Mitigation |
|---|---|
| Trap Pack format unknown until opened | harness reads files generically (email `.eml`, `.html`, `.txt`, `.md`, transcripts) |
| Toast library issues | log-only fallback; full toasts in S08 |

## Out of scope
Tray, autostart, keyring (S08). Any window UI (S06–S07).

## Handoff
A headless, schedulable, stoppable, traced agent with a digest file. S06 builds the app API on the same store; S08 wraps it in a tray app.
