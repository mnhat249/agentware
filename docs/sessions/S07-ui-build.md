# S07 — UI build

> **Slug:** `s07-ui-build` · **Type:** code · **Priority:** should · **Depends on:** S06 (design sign-off + toolkit decision)
> Master plan: [`../PLAN.md`](../PLAN.md)
> ⚠️ **This file is a frame.** Its task list is written at the end of S06 from the signed-off Figma design and `docs/ui/DECISION.md`. Do not start S07 before that.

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

## Task template (filled in at the end of S06)

| ID | Task | Model | Wave | Owns |
|---|---|---|---|---|
| T00 | Window shell for the chosen toolkit: frameless always-on-top window, pin, close-to-hide, theme, bridge to `app/` | sonnet | 0 | `ui/shell/**` |
| T01… | One task per screen group from the design (e.g. list + filters, detail, status, settings, glossary, system states) | sonnet | 1 | `ui/<screen>/**` |
| Tn | Screenshot / widget tests for every screen, both themes | sonnet | 2 | `tests/ui/**` |

## Definition of done (final list written in S06)
- [ ] Every screen and state from the design implemented, light and dark.
- [ ] Screenshots of every screen committed to `docs/ui/screens/`.
- [ ] `RC all` passes; UI tests pass.
- [ ] 🧑 You compared the app with the Figma file and approved.

## Human gates
Approve the S07 plan written from S06; approve the result against Figma.

## Out of scope
Tray, toasts with buttons, autostart, packaging (S08).
