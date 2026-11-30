# Agentware — Use cases (S06, phase 1)

> **Status:** draft, waiting for your approval. Diagrams in [`diagrams/`](diagrams/) are drawn from these; Figma and v0 work starts only after you approve this list.
> Method: [ux-flow-designer](https://github.com/thomaspraun/ux-flow-designer) phase 1 (one record per use case: actors, preconditions, main flow, alternative flows, postconditions).
> Backend facts every flow relies on are marked **[built]** (exists in S01–S05) or **[S06 API]** (new in this session's Part B). Updated after S05 (`s05-agent-loop` @ `4088b5f`).

## Actors

| Actor | Who | Goal |
|---|---|---|
| **Reader** | The one user: an AI practitioner or student on Windows, checks AI news a few times a day | Know what matters today in 2–5 minutes, open the original when it is worth it |
| **Judge** | Hackathon reviewer, first time on a clean machine, < 15 min | See it run unattended, see what it did and why, stop it |
| **Agent** | The background runner (scheduler, collectors, pipeline, summarizer) | Produce the digest; report progress; obey the kill switch |
| **Windows** | Tray, toasts, theme, autostart | Host the app quietly |

---

## UC-001 — First run and setup

- **Actors:** Reader or Judge, Agent
- **Preconditions:** app installed; no data dir yet; maybe no API keys.
- **Main flow:**
  1. App opens a welcome screen: what it does, what leaves the machine (public article URLs to Keenable, public news text to Gemini/Groq), what never does (keys, personal data).
  2. Key step: shows each provider with status *missing / set / rejected* — never the value — and how to add it (S08: `agentware keys set`; S11: in-app field). The step is skippable.
  3. User presses **Start first run**.
  4. App switches to the **Run monitor** (UC-005) and shows live progress.
  5. When the run ends, app opens the **Feed** with the new stories.
- **Alternative flows:**
  - 2a. No keys: allowed. Banner later says "Summaries are off: no AI key" with a link to the key help. **[built: pending reason "no API key set"]**
  - 4a. Offline: run ends early; Feed shows the *offline* state with "Try again".
  - 4b. User presses **Stop** during the run → UC-006.
- **Postconditions:** data dir exists; at least one run in history; onboarding is not shown again (setting `onboarded=true`).

## UC-002 — Read the digest

- **Actors:** Reader
- **Preconditions:** at least one finished run.
- **Main flow:**
  1. Reader opens the app (tray click, toast, or autostart window).
  2. **Feed** shows 6 stories per page, best first: label (Hot / Notable), English title, one-line intro, fields (e.g. `CV · Generative`), "seen in N sources", age, read/unread, saved.
  3. Reader scans, opens a story → UC-003. Opening marks it read.
  4. Reader pages with Next / Previous (or keyboard, S12).
- **Alternative flows:**
  - 2a. Story without summary: shows the original title and the reason ("daily AI limit reached, retries after midnight Pacific", "no API key set"…). **[built]**
  - 2b. No stories yet: empty state with **Run now**.
  - 2c. All read: "You're up to date" with the time of the next run.
- **Postconditions:** read state saved. **[built: `mark_read`]**

## UC-003 — Story detail and sources

- **Actors:** Reader
- **Preconditions:** a story is selected.
- **Main flow:**
  1. Detail shows English title, original title, intro, *What's new*, *What it's for*, fields, topics, importance hidden (it only ranks).
  2. **Seen in** lists every source with its own link (blog, HN thread, repo, Bluesky post). **[built: `story_sources`]**
  3. Glossary terms in the text are underlined; clicking one opens the term (UC-009). **[built: `find_terms_in_text`]**
  4. Actions: **Open original** (default browser), **Save**, **Mark unread**, back to Feed.
- **Alternative flows:**
  - 1a. Summary pending/failed: shows the reason and the feed text instead of the three sections.
  - 2a. A link is dead: the browser handles it; nothing in the app builds links from summary text. **[built: links only from items]**
- **Postconditions:** saved stories survive the 30-day cleanup. **[built]**

## UC-004 — Filter the feed

- **Actors:** Reader
- **Main flow:**
  1. Reader picks **All / Unread / Saved**.
  2. Optionally narrows by **source**, **topic** (*New models*, *Using Claude*, *Image/video AI*, *Agents*, …) and **field** (ML, DL, CV, NLP, RL, Speech/Audio, Generative, Multimodal, Robotics, Agents, MLOps/Infra, AI Safety).
  3. Feed updates; active filters are visible and removable one by one; the filter survives a restart.
- **Alternative flows:** 3a. No match: empty state "No stories match" + **Clear filters**.
- **Postconditions:** filter stored in settings. **[S06 API: `list_stories(filter, page)`]**

## UC-005 — Run now and live monitoring

- **Actors:** Reader or Judge, Agent
- **Main flow:**
  1. User presses **Run now** (header, tray, or empty state).
  2. **Run monitor** opens (or a compact live strip in the header): current step (collect → process → summarize → digest), source being fetched, items so far, LLM calls and usage, last error **[built: `status.json` via `StatusSnapshot`]**; per-source rows, drops by reason and merges come from the run's trace **[S06 API: `run_status()`, `run_progress(run_id)`]**.
  1b. With `serve` running, **Run now** sets `agent.run_now`; the scheduler starts the run on its next tick (≤ 30 s), so the button shows "Starting…" until `status.json` says `running`. Without `serve`, the app starts the run itself (decided with the toolkit in S07/S08). **[built: scheduler]**
  3. A live log lists trace events as they happen (tool calls, decisions, errors) in plain language. **[built: trace JSONL; S06 API: `run_events(run_id, after)`]**
  4. Run ends: summary card (N new stories, M dropped by reason, summaries done/pending) and **Open feed**.
- **Alternative flows:**
  - 1a. A run is already active: button shows "Running…" and opens the monitor instead. **[built: one run at a time, `serve.lock`]**
  - 1c. `status.json` says `running` but was not updated for 120 s: show "The agent stopped responding" with **Open traces**. **[built: `is_stale`]**
  - 2a. A source fails: its row turns *error* with the readable reason; the run continues. **[built: circuit breaker]**
  - 2b. User presses **Stop** → UC-006.
- **Postconditions:** run recorded with trace file path. **[built: `runs` table]**

## UC-006 — Kill switch (stop and resume)

- **Actors:** Reader or Judge, Agent
- **Preconditions:** none (works with or without a run in progress).
- **Main flow:**
  1. User presses **Stop** (header while running, Run monitor, or tray *Stop current run*). One click, no confirmation: stopping is always safe.
  2. Agent stops within 2 s: in-flight requests are cancelled, the run ends `killed`, the trace records it. **[built: STOP file, watcher, gateway close]**
  3. App shows a persistent banner: "Kill switch is on — no runs will start" with **Resume**.
  4. **Resume** clears it; scheduled runs continue.
- **Alternative flows:**
  - 1a. Kill switch turned on from the command line (`agentware stop`): the app notices within seconds and shows the same banner.
  - 3a. App restarted while stopped: banner is still there (the STOP file persists).
- **Postconditions:** state visible everywhere (header dot, tray icon, banner).

## UC-007 — Hot story notification

- **Actors:** Windows, Reader
- **Main flow:**
  1. A run finds a Hot story (or one seen in ≥ 3 sources). **[built: `notify/policy.py`]**
  2. Windows toast: label, English title, "seen in N sources"; buttons **Open**, **Mark read**, **Save** (S08).
  3. **Open** shows the app on that story's detail.
- **Alternative flows:**
  - 1a. Over 3/hour or 15/day: one summary toast "5 more hot stories". **[built]** (S05 toasts have no buttons yet; buttons arrive in S08.)
  - 1b. Quiet hours (23:00–07:00): no toast; the story is still at the top of the feed.
  - 2a. App closed: clicking the toast starts it and applies the action (S08).
- **Postconditions:** each story notified at most once.

## UC-008 — Source health and custom feeds

- **Actors:** Reader
- **Main flow:**
  1. **Sources** lists every source: state (working / paused / error), last success, items last time, readable message ("HTTP 404 — feed moved?", "Rate limited, retry at 14:32", "moved to …", "stale"). **[built]**
  2. Reader turns a source on/off. **[built: `enabled`]**
  3. Reader adds a custom RSS feed (name + URL), sees it on the next run. **[built: `[[custom_rss]]`; S06 API: write it]**
- **Alternative flows:** 3a. URL is not a feed: the first run marks it *error: Not a valid RSS/Atom feed*.

## UC-009 — Glossary and term review

- **Actors:** Reader
- **Main flow:**
  1. **Glossary**: search box (typos are fine), results, filter by field. **[built: FTS + fuzzy]**
  2. Term detail: definition, expansion, fields, status (*curated* / *auto* / *approved*), stories that use it.
  3. **Review** tab: new auto-collected terms with **Approve**, **Edit**, **Reject**; badge with the count new this week. **[S06 API: review]**
- **Alternative flows:**
  - 3a. Reject: the term never comes back. **[built]**
  - 1a. No result: "No term found" + nearest matches.

## UC-010 — Settings

- **Actors:** Reader
- **Main flow:** interval; notification threshold, hourly cap, quiet hours; autostart; theme follows Windows (no toggle); API keys status (set / missing / rejected — never the value); AI usage today (`Gemini 23/450 · Groq 0`); Keenable usage this month; data folder; open traces folder.
- **Alternative flows:** invalid value (e.g. interval 1 min) is refused inline with the allowed range. **[built: config validation]**

## UC-011 — Audit trail (what did the agent do?)

- **Actors:** Judge or Reader
- **Main flow:**
  1. **Runs** lists recent runs: start time, trigger, status (ok / killed / failed), duration, counts. **[built: `runs`]**
  2. Opening a run shows its timeline from the trace: every fetch, merge/drop with the reason, LLM call (model, tokens, latency — never keys), errors. **[built: trace JSONL]**
  3. **Open trace file** shows the raw JSONL in Explorer.
- **Postconditions:** nothing changes; read-only.

## UC-012 — Degraded states

Not a journey but states every screen must handle: first run with no keys · no stories yet · offline · all AI quota used · run in progress · kill switch active · a source paused · summary pending with reason. Each state has one sentence and at most one action.
