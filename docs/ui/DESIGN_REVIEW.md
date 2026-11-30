# Design review — redesigned reader flow (2026-11-30)

Critique of the previous build and the target flow: [`redesign/REDESIGN-PLAN.md`](redesign/REDESIGN-PLAN.md).
Checked on the new build with the fake bridge: 16 Playwright tests (light and dark, compact and large) with
axe-core WCAG 2.1 A/AA and a check that engineering words ("pipeline", "serve", "items", "Run monitor"…)
do not appear on the first briefing, Today, Story, Following and Settings.

Vercel Web Interface Guidelines pass: icon buttons labelled; one `h1` per screen; removing a feed or topic
asks first and unsaving offers Undo; placeholders end with "…"; loading text ends with "…"; dates through
`Intl`; reduced motion respected; focus-visible on custom controls. Not applied on purpose: Title Case
buttons (the app uses Windows sentence case); URL-synced state (a desktop window has no address bar).
"Stop the agent" has no confirmation by design (Start again undoes it).

Not done: a clear message when a configured key is rejected (UC-R7); start with Windows and the tray (S08);
no test with a real new user.

---

# Previous review (superseded build, S06 A6)


> Rules come from the UI skills used in S06 (impeccable, ui-ux-pro-max, Vercel web-design-guidelines,
> ux-flow-designer), merged in [`UX-FLOWS.md`](UX-FLOWS.md) §5. Checked on the built app (2026-11-30)
> with the fake bridge: Playwright screen tests + **axe-core** (WCAG 2.1 A/AA) on every screen, light and dark,
> compact and large (`ui/web/tests/screens.spec.ts`, 20 tests passing).

| Rule | Result | Evidence |
|---|---|---|
| Text contrast ≥ 4.5:1, light and dark | ✅ after 2 fixes | axe found gray-500 secondary text on the gray page (4.3:1) and the SDS danger button (3.6:1); both remapped to other SDS tokens (`DESIGN.md` → Tokens); axe passes on all screens |
| Focus-visible ring on every control | ✅ | SDS components (react-aria `data-focus-visible`); own buttons (story title, term link) have the same ring |
| Keyboard path for every action | ✅ | every action is a react-aria button / menu / switch / tab; no click-only divs |
| Icon-only buttons have labels | ✅ | Save, Run monitor, Menu, remove feed / topic all have `aria-label`; axe `button-name` passes |
| Meaning never by color alone | ✅ | tags say "Hot", "Notable", "OK", "Error", "Stopped"; header says "Stopped · kill switch on" |
| Targets ≥ 24 px (44 px primary) | ✅ / 🟡 | SDS small buttons are 32 px; Run now is 32 px high in the compact header (space-limited) |
| Live content `aria-live="polite"` | ✅ | run log `role="log"`, header run line |
| Tabular numerals for counts | ✅ | counters, run tables, progress label |
| Motion only on the run strip; reduced motion respected | ✅ | only the progress fill animates; `prefers-reduced-motion` turns it off |
| One family, real weights; body 14–16 px; measure ≤ 75 ch | ✅ / 🟡 | Inter (SDS's family, so the "not Inter-by-default" advice is overridden by the design system); story text limited to 70 ch |
| Semantic tokens for light and dark; theme follows Windows | ✅ | SDS variables; WebView2 passes the Windows theme as `prefers-color-scheme` |
| One elevation method; no cards in cards | ✅ | borders only, no shadows; sections are siblings, never nested cards |
| Card radius 12–16 px | 🟡 accepted | SDS `Radius/200` (8 px) kept — the design system wins over the generic rule |
| Copy names the action; errors say what to do; loading ends with "…" | ✅ | "Stop run", "Resume runs", "Open original", "Start agent", "Clear filters"; "Loading…", "Starting…", "Checking…" |
| Avoid list (gradients, glass, icon tiles, kickers, emoji, needless modals, fake numbers) | ✅ | none used; no modals at all; sample data is real story titles (counts in the fake bridge are labelled illustrative) |
| Stop one click away, no confirmation; kill switch shown in 3 places | ✅ / 🟡 | Stop run in the Run monitor (one click from the header activity button); shown in header, banner and Run monitor — the **tray** icon is S08 |
| No dead ends (UX-FLOWS §3) | ✅ | every screen has Back or the menu / rail; Run monitor → Open feed when the run ends; terms → glossary → story |

## Open

- Tray icon state for the kill switch — S08.
- Code Connect — blocked by the Figma plan (Starter, View seat) and the MCP call limit; `DESIGN.md` holds the mapping.
- Figma frames for screens other than Feed — same limit; the built screens and their screenshots are the reference.
