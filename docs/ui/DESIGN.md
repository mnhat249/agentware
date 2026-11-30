# Agentware window — design spec (S06 A8 / S07)

> Source of truth: **Simple Design System (SDS)** — in Figma (library in the design file
> https://www.figma.com/design/QDQpBLqd4qxQ16WIK8A68z) and in code (`ui/web/src/sds/`, vendored
> unmodified from `github.com/figma/sds` @ `05525f7`, MIT). Decision: [`DECISION.md`](DECISION.md).
> Screenshots of every screen: [`screens/`](screens/) (compact 400×680 and large 1200×800, light and dark).

## Figma → code map (stands in for Code Connect)

Code Connect could not be set up: the Figma account is on the **Starter** plan with a **View** seat and
the Figma MCP call limit was reached. This table is the same mapping, kept by hand.

| Figma (SDS library) | React (`primitives` / `layout` / `icons`) | Used in |
|---|---|---|
| Button (Primary / Neutral / Subtle, Small / Medium) | `Button variant size` | everywhere |
| Button Danger (Primary / Subtle) | `ButtonDanger`, `DestructiveIconButton` | Run monitor "Stop run", Glossary "Reject", remove feed / topic |
| Icon Button | `IconButton` (+ `aria-label`) | Save (bookmark), Run monitor, Menu |
| Tag (Brand / Neutral / Positive / Danger / Warning, Secondary) | `Tag scheme variant="secondary"` | Hot, Notable, fields, states |
| Tag Toggle / Tag Toggle Group | `TagToggleGroup` + `TagToggleList` + `TagToggle` | Feed All / Unread / Saved |
| Select Field | `SelectField` + `SelectItem` | Feed source / field / topic, Glossary field |
| Input Field | `InputField` | Glossary search, add feed, Settings |
| Switch | `SwitchField` | Sources on/off, Settings schedule |
| Notification (Message / Alert) | `Notification variant` | state banners, kill switch, errors |
| Tabs / Tab | `Tabs` + `TabList` + `Tab` + `TabPanel` | Glossary Terms / Review |
| Table | `Table dense striped` + `TableHead/Column/Body/Row/Cell` | Run monitor sources, Runs |
| Menu | `MenuButton` + `MenuItem` | compact navigation |
| Navigation Button | `Navigation direction="column"` + `NavigationButton` | large-window left rail |
| Pagination Previous / Next | `Button variant="subtle"` + `IconArrowLeft/Right` (same composition as SDS `PaginationPrevious/Next`, which only take links) | Feed pager |
| Text styles (Heading, Body, Body Strong, Body Small, Code) | `TextHeading`, `Text`, `TextStrong`, `TextSmall`, `TextSmallStrong`, `TextCode`, `TextList` | everywhere |
| Icons (Menu, Bookmark, Activity, Stop circle, Play, …) | `icons` (`IconMenu`, `IconBookmark`, …) | everywhere |
| — (SDS has no progress bar) | `ProgressBar` from `react-aria-components` (the library SDS is built on) + SDS tokens | Run monitor step bar |

App-level compositions (no new primitives): **Story Card** (Figma node `2:668` = SDS Tags + Icon Button +
tokens → `components/StoryCard.tsx`), **BackBar** (Button + TextHeading), **Counter** (TextHeading + TextSmall).

## Screens (redesigned reader flow, [`redesign/`](redesign/))

| Screen | File | Use cases |
|---|---|---|
| Setup: welcome, topics, summaries status, background | `screens/Setup.tsx` | UC-R1 |
| Today (also the first briefing: progress + stories as they arrive) | `screens/Today.tsx` | UC-R1, UC-R2, UC-R7 |
| Story + term popover | `screens/Story.tsx`, `components/TermPopover.tsx` | UC-R3, UC-R4 |
| Saved | `screens/Saved.tsx` | UC-R4 |
| Following: topics, sources, AI terms | `screens/Following.tsx` | UC-R5 |
| Activity: now, stop (kill switch), log, history, log folder | `screens/Activity.tsx` | UC-R6, UC-R9 |
| Settings (presets; privacy and Advanced in accordions) | `screens/SettingsPage.tsx` | UC-R8 |

Window sizes: **compact** (< 900 px): top bar (name, status line, Check now) and bottom tabs Today / Saved /
Following / Settings; the status line opens Activity. **Large** (≥ 900 px): the same items plus Activity in a
left rail, and the story opens beside the list.

SDS components added for this flow: `Accordion` (Settings), `NavigationButton` in a row (tabs). From
react-aria-components (SDS's own base) with SDS tokens: the term popover and the progress bar.
Reader words live in `copy.ts`; the bridge is `src/agentware/ui/reader.py`.

## States

| State | Where | Action |
|---|---|---|
| First check | Today: "Preparing your first briefing…" + stories as they are ranked | Stop the agent · See details |
| Agent stopped | status line (red), Today, Activity | Start again |
| Agent not responding | status line, Today, Activity (the process id in `status.json` is checked) | Restart it |
| Offline | Today | Try again |
| Automatic checks paused | status line; Check now explains | Settings |
| Summaries off | Today, setup, Settings (status only) | — (README) |
| Up to date, empty, empty topic | Today | Check now · Show all topics |
| Removing a feed, topic | Following | Remove / Keep |
| Unsaving on Saved | Saved | Undo |

## Tokens

All colors, spacing, radius and type come from SDS variables (`src/sds/theme.css`, light and dark by
`prefers-color-scheme`, which WebView2 takes from Windows). Two token remaps, both to other SDS values, fix
contrast found by axe-core (see [`DESIGN_REVIEW.md`](DESIGN_REVIEW.md)):

- inside the page, `Text/Default/Secondary` → `Text/Neutral/Secondary` (gray-500 on gray-100 was 4.3:1);
- light mode `Background/Danger/Default` → red-600, hover red-700 (text on the danger button was 3.6:1).

Fonts: Inter (bundled with `@fontsource-variable/inter`, no network); code font Cascadia Mono / Consolas.
