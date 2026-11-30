# Agentware — UX flows (S06 handoff)

> **Status:** draft plan, 2026-11-30. Nothing here fixes a layout or a UI toolkit: Figma decides the look (S06 Part A), and the toolkit is chosen from the signed-off design.
> **Read in this order:** [use cases](use-cases.md) → [screen map](diagrams/screen-map.md) → [flows, states, sequences](diagrams/flows.md) → [Figma plan](FIGMA_PLAN.md) → [v0 prompts](V0_PROMPTS.md).
> **Method:** ux-flow-designer (use cases → diagrams → screens → handoff), with design rules from impeccable, ui-ux-pro-max and Vercel's web-design-guidelines (see §5). The skills were read as references; none were installed.

## 1. What exists today (end of S05, branch `s05-agent-loop` @ `4088b5f`)

| Need | Status | Where |
|---|---|---|
| End-to-end UI/UX design | **This plan** — Figma/v0 next | S06 |
| Kill switch | **Built + tested** — `agentware stop` / `resume`; a run ends `killed` in < 2 s and in-flight calls are cancelled; `serve` notices an external `resume` | `safety/killswitch.py`, `agent/scheduler.py` |
| Live monitoring | **Built (CLI)** — `status.json` (`agent/status.py`, `StatusSnapshot`: `state` idle/running/paused/killed, `step`, `source`, `items`, `llm_calls`, `usage`, `last_error`, `next_run_at`, `updated_at`; stale after 120 s) + `agentware watch [--once]` | `agent/status.py`, `agent/contracts.py`, `cli.watch` |
| Background agent | **Built** — `serve` scheduler (wall-clock ticks every 30 s, wake coalescing, one run at a time, `serve.lock`); the app steers it through settings keys `agent.run_now`, `agent.paused`, `agent.next_run_at` | `agent/scheduler.py`, `agent/runner.py` |
| Digest + toasts | **Built** — Markdown digest in `<data dir>/digests/`, toast policy (3/h, 15/day, quiet hours, overflow toast) | `digest/markdown.py`, `notify/policy.py` |
| Audit trail | **Built** — `traces/run-*.jsonl`, every fetch / decision / LLM call, secrets redacted; egress allowlist blocks are traced (`decision=egress_blocked`) | `trace/writer.py`, `safety/egress.py` |

The UI makes these visible: run state in the header (from `status.json`), the Run monitor (UC-005), the kill switch banner (UC-006) and the Runs timeline (UC-011). `status.json` has no per-source rows or drop counts, so the monitor builds those by tailing the run's trace (S06 T04).

## 2. Screen inventory

| Screen | Purpose | Use cases | Needs from the app API |
|---|---|---|---|
| Onboarding | Explain, show data that leaves the machine, key status, start first run | UC-001 | `app_state`, `key_status` |
| Feed | 6 stories per page, labels, filters, run state | UC-002, UC-004 | `list_stories(filter, page, 6)`, `app_state` |
| Story detail | Summary, seen in N sources, glossary terms, save | UC-003 | `get_story`, `find_terms_in_text`, `mark_read`, `toggle_saved` |
| Run monitor | Live progress, live log, Stop | UC-005, UC-006 | `run_now`, `run_status`, `run_events`, `stop`, `resume` |
| Runs / Run timeline | History and per-run trace in plain language | UC-011 | `list_runs`, `run_events(run_id)` |
| Sources | Health, on/off, add custom RSS | UC-008 | `source_statuses`, `set_source_enabled`, `add_custom_feed` |
| Glossary / Term / Review | Search, detail, approve/edit/reject | UC-009 | `search_terms`, `get_term`, `list_terms(status)`, `approve/edit/reject_term` |
| Settings | Interval, notifications, quiet hours, autostart, key status, usage | UC-010 | `get_settings`, `update_settings`, `usage_today` |
| Tray menu (OS) | Show, Run now, Pause/Resume, Stop current run, Open digest, Open traces, Quit | UC-005, UC-006 | same verbs |
| Toast (OS) | Hot story with Open / Mark read / Save | UC-007 | deep link `story/<id>` |

## 3. Clickable prototype links

| From | Element | To |
|---|---|---|
| Tray | Show · Run now · Stop current run | Feed · Run monitor · Kill switch banner |
| Toast | Open · (summary toast) Open | Story detail · Feed filtered Hot |
| Onboarding | Start first run | Run monitor |
| Feed | story card · Run now · nav items | Story detail · Run monitor · Glossary/Sources/Runs/Settings |
| Story detail | term · Open original · back | Term detail · browser · Feed |
| Run monitor | Stop · Open feed (when done) | Kill switch banner · Feed |
| Kill switch banner | Resume | (same screen, state Idle) |
| Runs | a run | Run timeline |
| Run timeline | story id in an event | Story detail |
| Glossary | result · Review tab | Term detail · Review |
| Term detail | a story that uses it | Story detail |

No dead ends: every screen has back or nav.

## 4. States every screen must design (UC-012)

| State | Message (draft, plain English) | One action |
|---|---|---|
| First run, no keys | "Summaries are off until you add a free Gemini key. Stories still arrive." | How to add a key |
| No stories yet | "No stories yet. The first run takes about a minute." | Run now |
| Offline | "Can't reach the internet. Showing what you already have." | Try again |
| AI quota used | "Today's free AI limit is used up. Summaries continue after midnight Pacific." | — |
| Run in progress | "Collecting · 12 of 20 sources" (header) | Stop |
| Kill switch on | "Stopped. No runs will start until you resume." | Resume |
| Source paused | "Paused until 14:32 — HTTP 404, feed moved?" | Open Sources |
| Summary pending | the stored reason, e.g. "no API key set" | — |
| All read | "You're up to date. Next run at 14:00." | — |
| No filter match | "No stories match these filters." | Clear filters |

Every interactive component also needs: default, hover, focus-visible, active, disabled, loading, error.

## 5. Design direction and rules

**Mode** (impeccable): *Read* and *Operate* — scannable, consistent, restrained. Personality comes from type and the live run strip, not from decoration.

**Rules the Figma file and any prototype must meet** (merged from the three skills; the review in `DESIGN_REVIEW.md` checks each):

- **Accessibility first** (ui-ux-pro-max priority order): text contrast ≥ 4.5:1 (large ≥ 3:1) in light *and* dark; focus-visible ring on every control; keyboard path for every action; icon-only buttons have labels; meaning never by color alone (labels say "Hot", status rows say "error"); targets ≥ 24×24 (44×44 for primary actions).
- **Live content**: the run log and status line are `aria-live="polite"`; counts use tabular numerals; elapsed time does not jump width.
- **Motion**: only the run strip moves; ease-out; respects reduced motion with a static alternative (no blanket kill).
- **Typography**: one family with real weights (not Inter-by-default); body 14–16 px, line height ~1.5, measure 65–75 ch in detail; headings balanced.
- **Color**: semantic tokens (surface, text, muted, accent, hot, notable, success, warning, danger) defined for light and dark; secondary text tinted, not gray-on-color; theme follows Windows.
- **Layout**: one elevation method (border *or* shadow); card radius 12–16 px; no cards inside cards; dense but breathable (tight inside a card, generous between cards).
- **Copy**: controls name their action ("Stop run", "Resume runs", "Open original"); errors say what happened and what to do; loading text ends with an ellipsis character.
- **Avoid** (impeccable's slop list): purple-to-blue gradients, glass/blur as decoration, icon tile above every heading, eyebrow/kicker text over headings, nested cards, emoji as icons, a modal for anything that does not need one, fake numbers in mockups — use the real sample data.
- **Safety UI**: Stop is always one click away while a run is active and needs no confirmation (Resume is the undo); the kill-switch state is shown in three places (header, banner, tray icon).

## 6. Open questions for you

1. Window sizes: compact floating widget (~400×680) plus a large resizable window (~1200×800) — OK?
2. Do you want a "pin on top" toggle in the compact window header (the brief lists it)?
3. ~~Should the Run monitor be its own screen, or a drawer over the Feed?~~ **Proposed after the v0 prototype:** its own screen, designed for the large window; the compact window shows the header run strip with a "Details" link (see [v0/REVIEW.md](v0/REVIEW.md)).
4. Is the Runs timeline (audit trail in the UI) in scope for the hackathon, or traces + `agentware watch` only?
5. Brand: any color or name style you want, or should Figma explore 2–3 directions?
