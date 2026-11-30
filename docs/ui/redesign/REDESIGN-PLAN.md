# Redesign plan — a complete flow for a new user (S07b)

> Status: **draft for your approval** (2026-11-30 13:30 UTC).
> Method, applied for real this time (the S06 pass only quoted these skills as references):
> - **impeccable** `shape`: the brief in §2, from your answers to the discovery round. `critique`: §1. `onboard`, `clarify` and `distill`: §3–§6. The impeccable launcher was **not run**, because it downloads and executes a binary; its fallback ("read the project context directly") was used.
> - **ux-flow-designer** phases 1–4: the use cases are in [`use-cases.md`](use-cases.md) (Phase 1, this approval gate). Diagrams, clickable HTML wireframes and the handoff follow once you approve (§8).
> - **ui-ux-pro-max** data (`products.csv`, `ux-guidelines.csv`; read directly, its `search.py` was not executed): the *News/Media* and *Email client* rows, plus the onboarding, empty-state, error-recovery and navigation guidelines.
> - **Vercel Web Interface Guidelines**: the copy, forms, navigation and state rules, used as a build checklist (§8, step B5).
>
> Your decisions: the primary user is a **general reader** (judges get their own path); the **app runs the agent itself**; **no key entry in the app**: the key comes from `.env` (git-ignored, already read by `keys.py`) or Windows Credential Manager (`agentware keys set gemini`); the app only shows whether summaries are on (decision 2026-11-30 13:45).
>
> This plan starts from the reader's job, not from the S07 screens. The S07 build is treated as evidence of what goes wrong, not as a base to patch.

## 1. Critique of the current build (impeccable `critique`, Nielsen heuristics 0–4)

| Heuristic | Score | Evidence in the S07 build |
|---|---|---|
| Visibility of system status | 2 | Status is precise but written for engineers: "Step 1 of 4: collect", "Run r_20261130_0900", "Items / Merged / Dropped / AI calls", "Not responding". A reader cannot tell whether today's news is ready. |
| Match with the real world | **1** | Jargon everywhere: *agent, run, serve, kill switch, trace, audit trail, source id `rss:custom:…`, short id 2–41 lowercase, field (ML/DL/CV), probation, pending*. "Summary pending: no API key set" is repeated on every card. The key help says to edit `.env`, which S08 has replaced. |
| User control and freedom | 2 | There is a Stop button, but a reader does not know what a "run" is or why they would stop it. Onboarding has Skip, but skipping leaves a feed with no summaries and no way back into setup. |
| Consistency and standards | 2 | Three words for one concept: "Run now", "Start agent", "Start first run". Topics and Fields are two filters for the same idea. Settings asks for minutes, but the header shows clock times. |
| Error prevention | 2 | A reader can switch off every source; nothing warns that the feed will then stay empty. |
| Recognition over recall | **1** | The README never mentions the window: a new user must open PowerShell, create a venv, run `agentware keys set gemini`, then `agentware serve` in a second window, then `agentware ui`. |
| Flexibility and efficiency | 2 | No keyboard shortcuts; 6 stories per page with "Page 1 of 21" instead of a reading list. |
| Aesthetic and minimal design | **1** | Six top-level destinations of equal weight. Half of them are operator tools (Run monitor, Runs, Sources, Glossary review). Every card has the same weight, so "what matters today" has no shape. |
| Help users recover from errors | 2 | Errors name the internal cause ("HTTP 404 - feed moved?", "interval_min: Input should be between 5 and 1440") rather than what the reader should do. |
| Help and documentation | 1 | Help means "see the README". |

**Cognitive-load violations** (impeccable rubric): the Jargon Barrier, the Wall of Options (6 equal destinations, 3 filters), and the Context Switch (setup lives in PowerShell, reading lives in the window).

**Verdict.** The window is a control panel for the agent with a reader bolted on. A new reader never reaches the "aha" moment: a page of clear, short AI news they understand.

## 2. Brief (impeccable `shape`)

1. **Job and audience.** A general reader on Windows who wants to keep up with AI in about 5 minutes a day, in plain English, without reading 20 sites. They are curious but not technical. Mode: **Read** for the briefing, **Operate** only for setup and settings.
2. **Outcome and proof.** The aha moment: *within 2 minutes of opening the app for the first time, the reader is reading today's top AI stories, each a few clear sentences long with links to the original sources.* Proof: no PowerShell step after install; first stories appear while the agent is still working.
3. **Direction.** A calm daily **briefing**, grouped by day, with the top stories first. The agent is a quiet background helper: one status line, plus an **Activity** page for people who want to look inside. SDS stays the component system; this changes structure, flow and copy, not the component library.
4. **Scope and anti-goals.**
   - In scope: the first-run flow, the everyday reading flow, navigation, all copy, the background agent lifecycle, a read-only summaries status.
   - Unchanged: the agent pipeline, sources, safety guarantees, data stored on this computer.
   - Anti-goals: no tutorial tour, no modals for routine actions, no dashboards on the main screen, no engineering words on reader screens.
5. **States and ranges.**
   - 0 stories (first launch), around 20 new stories a day, 300+ stories in the 7-day window.
   - Summaries on (key set) or off (no key).
   - Offline, AI quota used up, a source failing, the agent paused, the agent stopped (kill switch), a check in progress.
6. **Interaction and layout.**
   - Compact window: one column, a top bar (app name, status line, *Check now*) and three destinations (Today, Saved, Following) plus a settings gear.
   - Large window: a left rail with the same items, and the story opening beside the list.
   - Stories open in place. Glossary terms show their meaning inline (a popover), without leaving the story.
7. **Constraints.** Windows 10/11, pywebview + WebView2, SDS React components, works without a key, keys never shown again after entry, kill switch and audit trail still reachable (judging criteria), English UI.

## 3. New concept model and words (impeccable `clarify`, `distill`)

Three concepts only: **Briefing** (what you read), **Following** (what feeds it), **Agent** (the helper that checks for news; you can pause or stop it).

| Old (engineer) | New (reader) | Where |
|---|---|---|
| Run, run now, start agent, start first run | **Check for news** / **Check now** | top bar, empty states |
| Agent not running / serve | (gone: the app keeps the agent running) | — |
| Running · Step 2 of 4: pipeline | "Checking 20 sources…" → "Writing summaries (4 of 12)…" | status line, Activity |
| Kill switch / Stop run / Resume runs | **Stop the agent** / **Start the agent again** (the Activity page also names it "kill switch" for judges) | Activity |
| Pause schedule | **Pause automatic checks** | Settings |
| Run monitor + Runs | **Activity** (now + history + "Open the log folder") | gear menu |
| Hot / Notable | **Top stories** section / no label | Today |
| Field (ML, DL, CV…) + custom topic | **Topics you follow** (plain names for the 12 existing Fields — "Language models", "Computer vision", "Robotics", "AI safety"… — and your own keyword topics in the same list) | Following, filter chips |
| Source on/off, `rss:custom:id`, short id | **Sources**: switch + name; add a feed by URL only (the id is generated) | Following |
| Summary pending: no API key set (on every card) | One line at the top of Today: "Summaries are off. **Turn on summaries**" | Today |
| Glossary + Review tab | Term meanings as a popover in stories; **AI terms** list under Following; review queue only in Advanced | Story, Following |
| Seen in 2 sources | "2 sources" (and the source names in the story) | card |
| Settings: minutes, max per hour | "Check for news: every hour ▾"; "Notify me about: top stories only ▾" | Settings |
| .env, `agentware keys set` (shown as instructions) | **Summaries: On ✓** or **Off — titles only** (status only; how to turn them on lives in the README, not in the reader UI) | setup, Settings |

## 4. New screen map

```mermaid
graph TD
  classDef first fill:#e8f0fe,stroke:#5b7cfa
  classDef main fill:#fff,stroke:#333
  classDef side fill:#f5f5f5,stroke:#999
  W[Welcome]:::first --> I[Pick topics]:::first --> K[Summaries: add a free key or skip]:::first --> B[Background and notifications]:::first --> P[First briefing being prepared]:::first --> T
  T[Today briefing]:::main --> S[Story]:::main
  S --> G((Term popover)):::main
  T --> SV[Saved]:::main --> S
  T --> F[Following: topics, sources, AI terms]:::main
  T --> A[Activity: now, history, stop]:::side
  T --> ST[Settings: checks, notifications, summaries, privacy, advanced]:::side
  ST --> K2[Summaries key]:::side
  ST --> ADV[Advanced: review new terms, log folder, data folder]:::side
```

## 5. First-run flow (impeccable `onboard`: value first, 4 short steps, every step skippable)

1. **Welcome.** "Your daily AI briefing, in plain English." Three lines: *free* · *runs on this computer* · *you can stop it any time*. Button **Set up (1 minute)**; link *Skip setup*.
2. **Pick topics** (optional). Chips with plain names, all on by default; the reader turns off what they do not care about. "You can change this later."
3. **Summaries** (status, no input). If a key is found: "✓ Summaries are on" and the step is skipped automatically. If not: "Summaries are off — you'll get titles and source text" with **Continue**; the README explains how to add a key.
4. **Background.** "Check for news every hour" (on), "Start Agentware with Windows" (S08, on), "Notify me about top stories" (on). **Start my first briefing**.
5. **First briefing.** Plain-language progress ("Checking 20 sources… · Found 140 articles · Removed 37 duplicates · Writing summaries 3 of 12"). **Stories appear as soon as they are ranked**, and summaries fill in as they arrive: the aha moment does not wait for the whole run. **Stop** is visible.
6. **Today** opens on its own when the first stories are ready. One dismissible tip: "Tap an underlined term to see what it means."

Returning users never see setup again; *Settings → Run setup again* re-opens it.

## 6. Everyday flow

- **Today**: the status line ("Updated 09:00 · next check 10:00"); *Top stories* (3–5, larger); then *Earlier today*, *Yesterday*, and so on, as a scrolling list with **Show more** (no pages); topic chips filter it; read stories fade; a ★ Save button on each card.
- **Story**: title, short summary (*What's new*, *Why it matters*), underlined terms with popovers, every source as a link, **Save**, **Open original**.
- **Saved**: the same list, saved stories only, kept beyond 7 days.
- **Following**: topics (on/off plus your own keyword topics), sources (on/off plus *Add a feed by URL*), AI terms (a searchable list).
- **Activity** (gear menu, or a tap on the status line): what the agent is doing now in plain words, a log in plain words, history (time, new stories, problems), **Stop the agent** (kill switch, one click, no confirmation), **Open the log folder** (traces = audit trail, for judges).
- **Settings**: check frequency, pause automatic checks, notifications, summaries status (on / off), privacy ("what leaves this computer"), start with Windows, Advanced (term review queue, data folder, run setup again).
- **Problems** surface as one inline line with one action: "No internet: showing what you already have · *Try again*"; "Your summary key was rejected · *Update key*"; "Free summary limit reached for today: summaries continue after 09:00".

**Removed or moved** (distill): the *Run monitor* icon in the header; the separate *Runs* page (now in Activity); the *Glossary* top-level page (now inline + under Following); the *Review* tab (now in Advanced); "Start agent" (the app manages the agent); the 6-per-page pager; the repeated "Summary pending" line; source ids; minutes and max-per-hour fields (presets instead); `.env` instructions.

**Judge path:** README → "Try it" (install, `agentware ui`) → setup → first briefing → Activity shows live progress, **Stop the agent** (kill switch), history, **Open the log folder** (traces). `SAFETY.md` links the same steps.

## 7. Backend changes the flow needs

| Need | Change | Owner area |
|---|---|---|
| The app keeps the agent alive | On window start (and from the tray in S08), start `agentware serve` in the background if none is alive; one instance only (S08 T01 single-instance lock); stop it on Quit, not on close-to-tray | `ui/shell.py`, `ui/bridge.py`, S08 `desktop/` |
| Summaries status | Bridge returns only *on / off / rejected* from `keys.key_status` (+ the last summarize error); no key value or entry | `ui/bridge.py` |
| Topics picker | Map Fields to plain topic names; follow / unfollow stored in settings; filters use it | `app/service.py`, `topics/` |
| Briefing by day + top stories | `briefing(day_groups, top_n, cursor)` replaces `list_stories(page)` | `app/service.py` |
| Stories appear during the first check | Already true: `runner.py` runs `pipeline` (merge + rank) before `summarize`, and the store is in autocommit mode, so ranked stories are readable while summaries are written. Only the UI changes: it polls the briefing during a check | UI only |
| Plain-language progress | Map `status.json` step and counts to reader sentences in one place (`app/monitor.py`) | `app/monitor.py` |
| Add a feed by URL only | Generate the id from the host name | `app/sources_api.py` |

## 8. Plan and timeline (code freeze 18:00 UTC; now 13:30)

| Step | What | Skill / phase | Time |
|---|---|---|---|
| **A0** | You approve this plan and the use cases | ux-flow-designer gate | — |
| A1 | Mermaid diagrams: screen map + flow / states / sequence for UC-R1 (first run), UC-R2 (daily read), UC-R6 (stop the agent) → `docs/ui/redesign/diagrams/` | ux-flow-designer P2 | 20 min |
| A2 | Clickable HTML wireframes of every screen (375 px, no JS) → `docs/ui/redesign/wireframes/`, published as a page you can click through | ux-flow-designer P3 | 30 min |
| A3 | Handoff `docs/ui/redesign/UX-FLOWS.md` + copy deck (every string) | ux-flow-designer P4, impeccable `clarify` | 15 min |
| B1 | Backend: agent lifecycle in the shell, summaries status, briefing API, topics, plain progress, feed-by-URL (+ tests) | — | 50 min |
| B2 | Screens: setup (4 steps + first briefing), Today, Story + term popover, Saved, Following, Activity, Settings | SDS components | 75 min |
| B3 | Screen tests (Playwright + axe, light / dark, compact / large) rewritten for the new flow | — | 25 min |
| B4 | README "Try it" section for the window, `SAFETY.md` judge path | — | 10 min |
| B5 | Review pass: Vercel Web Interface Guidelines checklist + impeccable `polish` floor; fix what it finds | — | 15 min |

**Cut line if time runs short** (must ship before the freeze): A1–A2 for UC-R1/R2 only; B1 (lifecycle, briefing); B2 (setup, Today, Story, Activity); B3 for those screens. Saved, Following, Settings and Advanced can keep their S07 screens with only the copy changed.

## Open decisions for you

1. Topic names — one per existing `Field` (the agent already tags stories with these, so no pipeline change): ML → *Machine learning* · DL → *Deep learning* · CV → *Computer vision* · NLP → *Language models* · RL → *Reinforcement learning* · Speech/Audio → *Speech & audio* · Generative → *Image & video generation* · Multimodal → *Multimodal AI* · Robotics → *Robotics* · Agents → *AI agents* · MLOps/Infra → *Tools & infrastructure* · AI Safety → *AI safety*. OK?
2. Top stories: how many per day: **3** or **5**?
3. Notifications by default: **top stories only** (at most 3 a day), or off?
