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

## Screens

| Screen | File | Figma frame | Use cases |
|---|---|---|---|
| Onboarding | `screens/Onboarding.tsx` | — | UC-001 |
| Feed | `screens/Feed.tsx` | `Screen/Feed/compact/light` (2:690) | UC-002, UC-004 |
| Story detail | `screens/StoryDetail.tsx` | — | UC-003 (terms open the glossary) |
| Run monitor | `screens/RunMonitor.tsx` | — (Figma limit) | UC-005, UC-006 |
| Runs | `screens/Runs.tsx` | — | UC-011 |
| Glossary / Term / Review | `screens/Glossary.tsx` | — | UC-008, UC-009 |
| Sources | `screens/Sources.tsx` | — | UC-010 |
| Settings | `screens/Settings.tsx` | — | UC-010 |

Window sizes: **compact** (< 900 px): header with Run now, Run monitor and Menu. **Large** (≥ 900 px): left
rail (SDS Navigation) and, on Stories, the list and the open story side by side, each scrolling on its own.

## States (UX-FLOWS §4)

| State | Where | Action |
|---|---|---|
| Agent not running / not responding | Feed banner (alert), header "Agent not running" | **Start agent** (starts `agentware serve` in the background, once) |
| Kill switch on | header (red), Feed banner, Run monitor alert | Resume runs |
| First run / no stories yet | Onboarding; Feed empty state | Start first run / Run now |
| No AI key | Feed banner, Onboarding, Settings | How to add a key |
| AI quota used, offline, paused | Feed banner | — / Run now / Resume schedule |
| All read | Feed (Unread, empty) | — (shows next run) |
| No filter match | Feed empty state | Clear filters |
| Summary pending / failed | Story card and detail (stored reason) | — |
| Source paused / error | Sources, Run monitor table | — |
| Run finished | Run monitor | Open feed |

## Tokens

All colors, spacing, radius and type come from SDS variables (`src/sds/theme.css`, light and dark by
`prefers-color-scheme`, which WebView2 takes from Windows). Two token remaps, both to other SDS values, fix
contrast found by axe-core (see [`DESIGN_REVIEW.md`](DESIGN_REVIEW.md)):

- inside the page, `Text/Default/Secondary` → `Text/Neutral/Secondary` (gray-500 on gray-100 was 4.3:1);
- light mode `Background/Danger/Default` → red-600, hover red-700 (text on the danger button was 3.6:1).

Fonts: Inter (bundled with `@fontsource-variable/inter`, no network); code font Cascadia Mono / Consolas.
