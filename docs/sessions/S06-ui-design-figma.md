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
S05 merged (stories, summaries, sources and settings exist in the store).

## Inputs to read
- The feature list in `PLAN.md` §3 (reading UI, glossary, status, settings rows).
- `docs/research_notes/English AI news digest research/windows_desktop_stack.md` → only the constraints (frameless always-on-top window, light/dark from Windows, tray), **not** a layout.

## Part A — Figma design (you lead, Claude assists)

### What the design must cover (requirements, not layout)
| Area | Must show |
|---|---|
| Story list | 6 stories per page, label (Hot / Notable), metric, age, number of sources, read/unread, saved, summary-pending state with reason |
| Filters | All / Unread / Saved; by source; by topic (*New models*, *Using Claude*, *Image/video AI*, *Agents*, custom topics) |
| Story detail | English title, original title, intro, *What's new*, *What it's for*, every source with its own link, read/save actions, glossary terms clickable |
| Actions | *Run now* with running state; pin on top; close to tray |
| Source status | each source: state (working / paused / error), last success, item count, readable error |
| Settings | toggle each source, interval, notification threshold and hourly cap, quiet hours, autostart, API key status (set / missing / rejected — never the key) |
| Glossary | search box, results, term detail; reached from a term in a story |
| System states | first run with no keys, no stories yet, offline, all AI quota used, run in progress, kill switch active |
| Themes | light and dark variants of every screen (follows Windows) |
| Window sizes | the compact floating size and a larger resizable size |
| Toast | the content and buttons of a notification (layout is the OS's) |

### Steps
1. **You** create or pick a Figma file and share its URL in the session.
2. Claude reads the file through the Figma MCP (`get_design_context`, `get_screenshot`, `get_metadata`) and checks the design against the table above, listing anything missing as a checklist in `docs/ui/DESIGN_REVIEW.md`.
3. Optional: Claude drafts frames in Figma (`use_figma`) only when you ask, and only in a page you name.
4. When the design is complete, export the spec (`docs/ui/DESIGN.md`: screens, components, tokens, states) — via the DesignAgent plugin's DESIGN.md export if you use it, otherwise written by Claude from the Figma context.
5. 🧑 **You sign off** the design.

### Toolkit decision (end of S06)
Opus compares the signed-off design against the candidates, using the stack research (PySide6 6.12: one Qt loop for tray/window/theme, more custom widget code; pywebview 6.2.1: HTML/CSS UI, main-thread and `set_on_top` caveats). Output: `docs/ui/DECISION.md` with the choice and why. 🧑 You approve.

## Part B — Code that does not depend on the UI

| ID | Task | Model | Wave | Owns |
|---|---|---|---|---|
| T01 | App service API: `list_stories(filter, page, page_size=6)`, `get_story(id)`, `mark_read`, `mark_unread`, `toggle_saved`, `run_now`, `pause`, `resume`, `source_statuses`, `get_settings`/`update_settings` (validated), `usage_today`, `app_state` (first-run, offline, quota, running, killed) | sonnet | 1 | `app/**`, `tests/app/**` |
| T02 | Glossary: 100+ AI terms in plain English (`glossary/terms.toml`: term, expansion, one-to-three-sentence explanation, aliases), loader into `glossary` + FTS5 (`unicode61 remove_diacritics 2`) + trigram/RapidFuzz typo fallback; `find_terms_in_text(text)` for clickable terms | sonnet | 1 | `glossary/**`, `tests/test_glossary.py` |
| T03 | Custom topics: user-defined topics as keyword rules applied to stories, exposed through the API | sonnet | 1 | `topics/**`, `tests/test_topics.py` |

### Edge cases
- **T01:** page beyond the end returns the last page; filters combined (Unread + source + topic); settings update with an invalid interval is rejected with a message; `run_now` while running returns `already_running`.
- **T02:** search "lora", "LoRA", "low rank" all find LoRA; one-letter typo ("mixtrue of experts") still finds MoE; terms inside words are not matched ("rag" in "fragment").
- **T03:** topic with no keywords rejected; story matching several topics.

## Definition of done
- [ ] Figma design covers every row of the requirements table, in light and dark; `docs/ui/DESIGN_REVIEW.md` has no open items.
- [ ] `docs/ui/DESIGN.md` and `docs/ui/DECISION.md` committed; you approved both.
- [ ] `RC all` passes on `main`; API covered by tests on a seeded DB.
- [ ] Glossary has ≥ 100 terms; `pytest -q tests/test_glossary.py` passes.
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
