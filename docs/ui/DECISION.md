# UI toolkit decision (S06 → S07)

> **Status:** ✅ APPROVED by you on 2026-11-30 ("Duyệt, dựng màn").
> Constraint from you: **use existing components, do not redraw them, and use Figma to drive development.**

## Decision

| Layer | Choice | Why |
|---|---|---|
| Design system (Figma) | **Simple Design System (SDS)** — Figma's official community kit, already subscribed in the design file | Has what the screens need: Button, Card, Tag / Tag Toggle Group, Select Field, Tabs, Notification, Navigation Pill/Button lists, Pagination, and semantic color variables (Background/Brand, Danger, Warning, Positive, Neutral). Screens are assembled from its **instances**; nothing is redrawn. |
| Design system (code) | **SDS React components** (open-source repo `figma/sds`, React + CSS variables) with **Code Connect** | The same components exist in Figma and in code, so `get_design_context` returns code that uses them instead of generated look-alikes. Verify the repo's license before vendoring it. |
| Gaps | Linear progress bar (run strip): a 4 px bar built from SDS color variables (`Background/Brand/Default` on `Background/Default/Secondary`), or Material 3's *Linear-determinate progress indicator* in Figma only | SDS has no progress component; one small bar is cheaper than a second design system. |
| Window / toolkit | **pywebview** (Edge WebView2 on Windows) hosting a React build of the UI; Python side exposes the S06 `app/` API through pywebview's JS bridge | A web UI is the only way to reuse SDS components as-is. PySide6 would mean rebuilding every component in Qt — exactly the "redraw" you ruled out. |
| Tray, toasts, autostart | unchanged from S08 (`pystray` in a thread + Windows-Toasts) | pywebview has no tray of its own. |

## Consequences

- S07 adds a small `ui/web/` React app (Vite) — dependencies: `react`, `react-dom`, SDS components (vendored or as a package), no other UI kit.
- Data flow: React → `window.pywebview.api.*` → `agentware.app` (`AppService`, `GlossaryAPI`, `monitor`, `sources_api`). No HTTP server, no network from the UI; links open in the default browser via the bridge.
- Known pywebview caveats (from `windows_desktop_stack.md`): calls from the GUI thread only; `on_top` toggling works on Windows via `window.on_top`.
- The v0 prototypes used shadcn/ui; they stay as layout references only. Their styling is not carried over — SDS is the source of truth.

## SDS code repo check (2026-11-30)

- Repo `github.com/figma/sds`: **MIT license** (Copyright 2024 Figma) — vendoring is allowed; the license file is kept next to the vendored code in `ui/web/src/sds/LICENSE`.
- Stack: React 18 + `react-aria-components` + `clsx`, Vite, CSS variables in `theme.css`. Dark mode is `@media (prefers-color-scheme: dark)`, so WebView2 follows the Windows theme with no extra code.
- The repo's `index.html` loads Inter from Google Fonts; we do **not** copy that (no network from the UI) — Inter is bundled locally with `@fontsource-variable/inter`.

## Run monitor from existing components (no Figma frame needed to start)

| Part of the screen | Existing component |
|---|---|
| Title + run state chip (Running / Idle / Stopped / Not responding) | SDS `TextHeading`, `Tag` (scheme brand / neutral / danger / warning) |
| Kill switch "Stop run" / "Resume" | SDS `ButtonDanger` + `IconStopCircle`, SDS `Button` + `IconPlay` |
| Step n of 4 progress | `ProgressBar` from `react-aria-components` (the library SDS is built on) styled with SDS tokens — SDS itself has no progress component |
| Counters (items, merged, new stories, LLM calls) | SDS `Text` / `TextSmall` in an SDS `Flex` |
| Per-source rows | SDS `Table` (`dense`, `striped`) |
| Live log | SDS `TextCode` lines in a scroll area |
| Stale / killed / error banner | SDS `Notification` (`alert` variant) |

## Rejected

- **PySide6** — strong native tray/theme, but no ready component set matching a Figma library; every widget would be hand-built.
- **Material 3** — complete, but heavy and Android-flavoured for a calm reading app; its web code (Material Web / MUI) is not Code-Connected in this file.
- **shadcn/ui (v0's choice)** — good code components, but no shadcn library is available in your Figma account, so Figma → code would not map 1:1.
