# S06 — UI design in Figma + UI-agnostic app API + glossary data

> **Slug:** `s06-ui-design` · **Type:** design (you + Claude) + code · **Priority:** should · **Depends on:** S05
> Master plan: [`../PLAN.md`](../PLAN.md)

## Goal
1. The reading UI is **designed in Figma** — screens, states and both themes — and you sign it off. Nothing about the look, layout or toolkit is decided before that.
2. In parallel, the code the UI will need is built **without any UI**: a Python service API over the store, and the glossary data with search.
3. At the end, the UI toolkit is chosen from the finished design, and S07's task list is written.

## Why it matters
- The UI is what you use every day; designing it first avoids building the wrong thing twice.
- The service API keeps UI code thin, so the UI toolkit can change without touching the agent.

## Prerequisites
S05 done on `s05-agent-loop` (`4088b5f`): runner, `serve` scheduler (settings keys `agent.run_now` / `agent.paused` / `agent.next_run_at`), `status.json` live status (`StatusSnapshot`), digest, toast policy, egress guardrail, Trap Pack harness. S06 works on branch `s06-ui` cut from it.

## Inputs to read
- The feature list in `PLAN.md` §3 (reading UI, glossary, status, settings rows).
- `docs/research_notes/English AI news digest research/windows_desktop_stack.md` → only the constraints (frameless always-on-top window, light/dark from Windows, tray), **not** a layout.

## Part A — Figma design (you lead, Claude assists)

### What the design must cover (requirements, not layout)
| Area | Must show |
|---|---|
| Story list | 6 stories per page, label (Hot / Notable), metric, age, number of sources, read/unread, saved, summary-pending state with reason |
| Filters | All / Unread / Saved; by source; by topic (*New models*, *Using Claude*, *Image/video AI*, *Agents*, custom topics); **by field** (ML, DL, CV, NLP, RL, Speech/Audio, Generative, Multimodal, Robotics, Agents, MLOps/Infra, AI Safety) |
| Story detail | English title, original title, intro, *What's new*, *What it's for*, every source with its own link, read/save actions, glossary terms clickable |
| Actions | *Run now* with running state; pin on top; close to tray |
| Source status | each source: state (working / paused / error), last success, item count, readable error |
| Settings | toggle each source, interval, notification threshold and hourly cap, quiet hours, autostart, API key status (set / missing / rejected — never the key) |
| Glossary | search box, results, term detail (definition, fields, stories that use it); filter by field; reached from a term in a story; **review list of new auto-collected terms** with approve / edit / reject; badge for terms new this week |
| System states | first run with no keys, no stories yet, offline, all AI quota used, run in progress, kill switch active |
| Themes | light and dark variants of every screen (follows Windows) |
| Window sizes | the compact floating size and a larger resizable size |
| Toast | the content and buttons of a notification (layout is the OS's) |

### Plan written before the design (2026-11-30)
The end-to-end UX plan is in [`docs/ui/`](../ui/UX-FLOWS.md): [use cases](../ui/use-cases.md) (UC-001…UC-012, waiting for approval), [screen map](../ui/diagrams/screen-map.md), [flows, state and sequence diagrams](../ui/diagrams/flows.md), [Figma file plan](../ui/FIGMA_PLAN.md) and [v0 prototype prompts](../ui/V0_PROMPTS.md). Method: ux-flow-designer; rules: impeccable, ui-ux-pro-max, Vercel web-design-guidelines (used as references, not installed). Requires the **Figma** and **v0** connectors (not connected yet).

### Steps (detail in FIGMA_PLAN.md)
1. 🧑 **You** approve `use-cases.md` and answer the open questions in UX-FLOWS §6.
2. **You** create the Figma file and share its URL.
3. Claude draws the screen map and flows into FigJam with the Figma MCP `generate_diagram` (on your OK).
4. Claude builds three throwaway v0 prototypes (Feed, Run monitor, Story detail) from `V0_PROMPTS.md` to compare directions (on your OK; only public sample data is sent).
5. You build (or ask Claude to draft) Foundations → Components → Screens in Figma, light and dark, compact and large.
6. Claude reads the file (`get_design_context`, `get_screenshot`, `get_metadata`, `get_variable_defs`) and checks it against the table above and UX-FLOWS §5, listing anything missing in `docs/ui/DESIGN_REVIEW.md` (impeccable's critique heuristics + Vercel's checklist).
7. Export the spec `docs/ui/DESIGN.md` (screens, components, tokens, states).
8. 🧑 **You sign off** the design.

### Toolkit decision (end of S06)
Opus compares the signed-off design against the candidates, using the stack research (PySide6 6.12: one Qt loop for tray/window/theme, more custom widget code; pywebview 6.2.1: HTML/CSS UI, main-thread and `set_on_top` caveats). Output: `docs/ui/DECISION.md` with the choice and why. 🧑 You approve.

## Part B — Code that does not depend on the UI

| ID | Task | Model | Wave | Owns |
|---|---|---|---|---|
| T01 | App service API: `list_stories(filter, page, page_size=6)` where filter covers read state, source, topic and **field**, `get_story(id)`, `mark_read`, `mark_unread`, `toggle_saved`, `run_now` (sets S05's `agent.run_now`; `already_running` when `status.json` says running), `pause` / `resume_schedule` (`agent.paused`), `source_statuses`, `get_settings`/`update_settings` (validated), `usage_today`, `app_state` (first_run, no_stories, running, paused, killed, stale, quota_used, no_ai_key) | sonnet | 1 | `app/__init__.py`, `app/service.py`, `tests/app/test_service.py` |
| T02 | Curated glossary seed + review API: 100+ AI terms in plain English (`glossary/terms.toml`: term, optional expansion, one-to-three-sentence explanation, aliases, fields) loaded as `curated` through S04's `glossary.store`; API `list_terms(status, field)`, `approve_term`, `edit_term`, `reject_term` (rejected terms are remembered so they are not re-added) | sonnet | 1 | `glossary/terms.toml`, `glossary/seed.py`, `app/glossary_api.py`, `tests/test_glossary_seed.py`, `tests/app/test_glossary_api.py` |
| T03 | Custom topics: user-defined topics as keyword rules applied to stories, exposed through the API | sonnet | 1 | `topics/**`, `tests/test_topics.py` |
| T04 | Live monitoring + audit API for the Run monitor and Runs screens, on top of S05: `run_status()` (S05 `read_status` + `is_stale`), `run_progress(run_id, after)` (tails the run's trace JSONL → per-source rows, drops by reason, merges, summaries, and plain-language log lines; never secrets), `list_runs()`, `stop()` / `resume()` (kill switch), `key_status()` (set / missing, never values), `add_custom_feed()` (writes `[[custom_rss]]` to the user feeds file), `set_source_enabled()` | sonnet | 1 | `app/monitor.py`, `app/sources_api.py`, `tests/app/test_monitor.py`, `tests/app/test_sources_api.py` |

### Edge cases
- **T01:** page beyond the end returns the last page; filters combined (Unread + source + topic); settings update with an invalid interval is rejected with a message; `run_now` while running returns `already_running`.
- **T02:** seeding twice creates no duplicates; a seed term that already exists as `auto` is upgraded to `curated` (definition replaced, mentions kept); a rejected auto term is not re-added by the next run; edit keeps the term's mentions; search "lora", "LoRA", "low rank" all find LoRA.
- **T03:** topic with no keywords rejected; story matching several topics.

## Definition of done
- [ ] Figma design covers every row of the requirements table, in light and dark; `docs/ui/DESIGN_REVIEW.md` has no open items.
- [ ] `docs/ui/DESIGN.md` and `docs/ui/DECISION.md` committed; you approved both.
- [ ] `RC all` passes on `main`; API covered by tests on a seeded DB.
- [ ] Glossary has ≥ 100 curated terms plus the auto terms collected since S04; `pytest -q tests/test_glossary_seed.py tests/app/test_glossary_api.py` passes.
- [ ] `list_stories` filters by field; tested with a seeded DB.
- [ ] `docs/sessions/S07-ui-build.md` updated with concrete tasks from the design.

## Demo checkpoint
The Figma file itself, plus `python -m agentware api-demo` printing page 1 of stories, a story detail and a glossary lookup as JSON.

## Human gates
- You own the Figma file and the design sign-off.
- You approve the toolkit decision.
- Claude writes to Figma only when you ask, in the page you name.

## Risks
| Risk | Mitigation |
|---|---|
| Design takes longer than the hackathon allows | the headless agent from S05 is already a full submission; UI can ship after the freeze |
| Figma MCP needs the file shared / bridge running | you share the URL; read-only access is enough for review |

## Out of scope
Any UI code. Tray, toasts with buttons, autostart (S08).

## Handoff
Signed-off Figma design + `docs/ui/DESIGN.md` + toolkit decision + tested service API → S07.
