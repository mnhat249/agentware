# S07 — UI build

> **Slug:** `s07-ui-build` · **Type:** code · **Priority:** should · **Depends on:** S06 (design sign-off + toolkit decision)
> Master plan: [`../PLAN.md`](../PLAN.md)
> ⚠️ Start only after (1) you approve `docs/ui/DECISION.md` (SDS + pywebview) and (2) the Figma screens are signed off. Figma: design file https://www.figma.com/design/QDQpBLqd4qxQ16WIK8A68z · flows https://www.figma.com/board/UXO2NexJSuI2F6tdIic3Lf

## Goal
The Figma design becomes the working app window, built on the S06 service API, in light and dark, at both window sizes.

## Why it matters
Usefulness and the demo: the window is how you read the digest every day.

## Prerequisites
- `docs/ui/DESIGN.md` and `docs/ui/DECISION.md` approved.
- S06 service API merged (`app/**`, `glossary/**`, `topics/**`).

## Inputs to read
- The Figma file (through the Figma MCP) and `docs/ui/DESIGN.md`.
- `docs/ui/DECISION.md` and the matching section of `windows_desktop_stack.md`.
- If a DESIGN.md exists, the `designagent:design-to-code` skill is used for mapping tokens and components.

## Rules that hold whatever the toolkit
- The UI talks to the agent only through `app/` — no SQL, no HTTP, no LLM calls in UI code.
- Long work (*Run now*) never blocks the window; the UI shows the running state from `app_state`.
- Theme follows Windows (`AppsUseLightTheme`) and updates when Windows changes it.
- Links open in the default browser; the UI never builds a link from summary text.
- Every screen in the design has an automated check (widget tests or screenshot tests) for light and dark.

## Figma-driven development (2026-11-30, follows the proposed [`DECISION.md`](../ui/DECISION.md))
- **No redrawn components.** Figma screens are assembled from Simple Design System (SDS) instances; code uses the matching SDS React components. A screen that needs a component SDS lacks gets it added to the Figma file first (as an SDS-variable-bound composition), then mapped.
- **Code Connect first:** map each SDS component used by the screens to its React component (`figma-code-connect` skill), so `get_design_context` returns SDS component usage, not generated markup.
- **Per screen:** `get_design_context` on the frame (`figma-design-to-code` skill) → implement with SDS components + the `app/` bridge → screenshot in light and dark → compare with `get_screenshot` of the frame.
- Design tokens come from SDS variables (`get_variable_defs`); no hard-coded colors or spacing.

## Status (2026-11-30, branch `s06-ui`, not committed)

| ID | State | Where |
|---|---|---|
| T00 | ✅ built | `src/agentware/ui/{bridge,shell,__main__}.py`, `agentware ui [--large] [--pin] [--debug]`, `[ui]` extra = `pywebview>=5`; 8 tests in `tests/ui/test_bridge.py` (JSON-safe results, filter saved, links only from the story's own sources, kill switch, run progress accumulates and hides secrets) |
| T01 | ✅ built | `ui/web/` Vite + React 18; SDS vendored unmodified from `github.com/figma/sds` @ `05525f7` (MIT) into `ui/web/src/sds/`; `react-aria-components` pinned to the SDS lockfile (1.13.0); Inter bundled; build goes to `src/agentware/ui/static/` (committed so the judges need no Node). `npm run typecheck` checks our files (6 known upstream type errors in vendored `Button.tsx` / `AnchorOrButton.tsx` are reported, not fixed). Code Connect not done. |
| T02 | ✅ built | read filter (Tag Toggle Group), source + field + your-topic (Select Field), Story Card (Figma node 2:668), pager, state banner (Notification) |
| T03 | ✅ built | Story detail: tags + topics, summary or source text, glossary terms in the text open the term (no modal), Open original + every source via `open_link`, save, mark unread; large window shows it next to the list |
| T04 | ✅ built | Run monitor: state tag, Stop run / Resume (kill switch), step progress bar, counters, per-source table, live log; polls every second |
| T05 | ✅ built | Onboarding (UC-001: what leaves the machine, key status, Start first run → starts the agent + requests a run → Run monitor), navigation (SDS MenuButton compact, SDS Navigation rail large), Glossary (search, field, term detail, Review), Sources (switches, add / remove your feeds), Runs, Settings (schedule, retention, notifications, topics, key status, usage); Start agent action when no `serve` is alive |
| T06 | ✅ built | `ui/web/tests/screens.spec.ts` (Playwright, the Edge that ships with Windows — no browser download): 7 screens × light/dark = 14 tests against the built app with the fake bridge, 400×680. Each checks its key content, one interaction (Saved filter, Stop/Resume, search + approve, bad feed URL refused, invalid interval refused) and no page/console errors, and writes a screenshot to `docs/ui/screens/`. Run: `cd ui/web && npm run build && npm run test:screens`. |

## Tasks (draft — finalised when the Figma screens are signed off)

| ID | Task | Model | Wave | Owns |
|---|---|---|---|---|
| T00 | Shell: pywebview window (compact 400×680 + large resizable), pin on top, close-to-hide, theme from Windows, JS bridge exposing `agentware.app` (`AppService`, `GlossaryAPI`, `monitor`, `sources_api`) | sonnet | 0 | `src/agentware/ui/shell.py`, `src/agentware/ui/bridge.py`, `tests/ui/test_bridge.py` |
| T01 | Web app scaffold: Vite + React + vendored SDS components + SDS tokens (light/dark), Code Connect mappings for the SDS components used | sonnet | 0 | `ui/web/**` (package.json, src/sds/**, figma/*.figma.tsx) |
| T02 | Feed: list (SDS Card + Tag + Button), filters (Tag Toggle Group, Select Field), Pagination, state banners (Notification), run strip | sonnet | 1 | `ui/web/src/screens/feed/**` |
| T03 | Story detail: sections, source links (open in browser via bridge), glossary term popover | sonnet | 1 | `ui/web/src/screens/detail/**` |
| T04 | Run monitor (live monitoring + kill switch): polls `run_status` / `run_progress` every second, Stop / Resume | sonnet | 1 | `ui/web/src/screens/monitor/**` |
| T05 | Glossary + review, Sources (on/off, add feed), Runs + timeline, Settings, Onboarding | sonnet | 2 | `ui/web/src/screens/{glossary,sources,runs,settings,onboarding}/**` |
| T06 | Screenshot tests of every screen in light and dark (Playwright against the built web app with a fake bridge) | sonnet | 2 | `tests/ui/**`, `ui/web/tests/**` |

## Definition of done (final list written in S06)
- [x] Every screen and state from the design implemented, light and dark (`docs/ui/DESIGN.md`; Figma has the Feed frame only — Figma plan limit).
- [x] Screenshots of every screen committed to `docs/ui/screens/` (compact and large, light + dark).
- [x] `RC all` passes; UI tests pass (pytest, ruff, mypy; Playwright + axe-core 20/20).
- [ ] 🧑 You compared the app with the Figma file and approved. **(open — your review; Code Connect blocked by the Figma Starter plan, mapping kept in `docs/ui/DESIGN.md`)**

## Human gates
Approve the S07 plan written from S06; approve the result against Figma.

## Out of scope
Tray, toasts with buttons, autostart, packaging (S08).
