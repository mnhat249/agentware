# Figma file plan (S06 Part A)

> You own the Figma file. Claude reads it through the **Figma MCP** (`get_design_context`, `get_screenshot`, `get_metadata`, `get_variable_defs`) and can draw the flow diagrams into FigJam with `generate_diagram`. Claude writes to Figma only when you ask, in the page you name.
> Inputs: [UX-FLOWS.md](UX-FLOWS.md), [use-cases.md](use-cases.md), [diagrams/](diagrams/), and the v0 prototypes from [V0_PROMPTS.md](V0_PROMPTS.md) as reference only.

## Steps

| # | Step | Who | Output |
|---|---|---|---|
| A1 | Approve the use cases and open questions in UX-FLOWS §6 | you | `use-cases.md` marked approved |
| A2 | Create the file "Agentware — Desktop reader" and share its URL in the session | you | URL |
| A3 | Draw the screen map and the flows of `diagrams/` in FigJam (`generate_diagram` from the Mermaid blocks) | Claude, on your OK | ✅ 2026-11-30: board https://www.figma.com/board/UXO2NexJSuI2F6tdIic3Lf — screen map, UC-005/006 run monitor + kill switch, run lifecycle states, Run now/Stop sequence, UC-001 first run, UC-002/003 read, UC-007 toast + UC-009 glossary review |
| A4 | Generate 3 quick v0 prototypes of Feed, Run monitor and Story detail to compare directions (§V0) | Claude via v0 MCP, on your OK | ✅ chats + review in [`v0/REVIEW.md`](v0/REVIEW.md) (Feed generation stalled) |
| A5 | Build Screens by **assembling Simple Design System instances** (no redrawn components) in the design file https://www.figma.com/design/QDQpBLqd4qxQ16WIK8A68z — Foundations = SDS variables (light/dark modes), Components page only for app-level compositions (story card = SDS Card + Tags + Buttons) | Claude drafts on your OK (`use_figma` + figma-generate-design), you adjust | 🟡 2026-11-30: `Screen/Feed/compact/light` (node 2:690) + `Story Card` composition (node 2:668) on page "Screens"; 3 copy fixes pending (header line, select placeholders, banner text); Run monitor not started — Figma Starter MCP call limit reached |
| A6 | Review against the requirements table (S06) and the rules in UX-FLOWS §5 | Claude | `docs/ui/DESIGN_REVIEW.md` (no open items) |
| A7 | Sign-off | you | ✅ |
| A8 | Export spec | Claude | `docs/ui/DESIGN.md` (screens, components, tokens, states) |
| A9 | Toolkit decision | Claude proposes, you approve | **Proposed early** (your constraint: existing components + Figma-driven dev): SDS in Figma and code + pywebview — [`DECISION.md`](DECISION.md) |

## Pages

| Page | Contents |
|---|---|
| **00 Brief** | Product in one paragraph, mode (*Read / Operate*), personas (Reader, Judge), the "avoid" list, link to UX-FLOWS |
| **01 Foundations** | Variables: color (light + dark modes) for surface, surface-raised, text, text-muted, border, accent, hot, notable, success, warning, danger, focus; type scale (12 / 14 / 16 / 20 / 24); spacing 4-based (4, 8, 12, 16, 24, 32); radius (6 controls, 12 cards, full pills); one elevation style |
| **02 Components** | Story card (default, unread, read, saved, pending-summary, hot, notable, focus) · Label chip (Hot, Notable) · Field chip · Source badge with count · Button (primary, secondary, ghost, danger "Stop run") × states · Run strip (idle / running step n of 4 / stopped / failed) · Banner (info, warning, danger + action) · Empty state · Log row (tool_call, decision, error, llm_call) · Source row (ok, paused, error) · Term chip and term card · Text field, select, toggle, time range · Toast content mock |
| **03 Flows** | FigJam: screen map + UC flows + state diagrams from `diagrams/` |
| **04 Screens — compact** (≈ 400 × 680) | Onboarding (3 steps) · Feed · Story detail · Run monitor · Glossary · Term · Review · Sources · Runs · Run timeline · Settings — each in light and dark |
| **05 Screens — large** (≈ 1200 × 800) | Same screens with left rail; Feed + detail side by side |
| **06 States** | Every row of UX-FLOWS §4 on the Feed, plus kill switch on, offline, quota used, run in progress |
| **07 Prototype** | Links from UX-FLOWS §3; start frame = Feed, second flow = Onboarding |

## Naming (so the MCP can map frames to code)

- Frames: `Screen/<Name>/<size>/<theme>` — e.g. `Screen/Feed/compact/dark`.
- Components: `Cmp/<Name>` with variants `state=…, theme=…`.
- Variables collection `agentware` with modes `light`, `dark`.

## Sample content to use (real data from a run on 2026-11-30, no placeholders)

| Label | Title | Seen in | Fields |
|---|---|---|---|
| Hot | Claude and I found a dwarf planet candidate | Hacker News | — |
| Hot | The End of Robot Learning and the Last Research Agenda | Hacker News | Robotics |
| Hot | TrojanMaxxing: One-shotting VLM backdoors with weight-space programming | Hacker News | Multimodal |
| Notable | Supercharging transformer residual connections | Google Research, Bluesky | — |
| — | Inkling-2-Mini (6 quantized uploads merged into one story) | Hugging Face | NLP |
| — | Crowdsourcing AI Agents to Solve P Equals NP | Hacker News | Agents |
| Pending | (original title shown) — "no API key set" | | |

Source rows: 20 real sources from `collectors/feeds.toml`; one in *paused — HTTP 404, feed moved?*; one *moved to …*.
Usage line: `Gemini 23/450 today · Groq 0` (format from the app; numbers illustrative and labelled so).
