# Session plans

One file per Claude Code session. The master plan is [`../PLAN.md`](../PLAN.md).

## How to use a session file

1. Start a new Claude Code session (Opus) in the repo root.
2. Say: `/orchestrate docs/sessions/SXX-<name>.md`.
3. Opus turns the file into `.claude/plans/<slug>.md`, you approve, and the workflow in `PLAN.md` §7 runs.
4. When the session ends, `progress.md` gets an entry and the session's status below is updated.

## Every session file has the same sections

| Section | What it holds |
|---|---|
| Goal | What is true when the session is done |
| Why it matters | Which scoring criterion or user need it serves |
| Prerequisites | Sessions and contracts that must exist first |
| Inputs | Research notes and files to read |
| Design | Decisions specific to this session |
| Tasks | ID, model, wave, `owns`, requirements, edge cases, verify commands |
| Definition of done | Checks that must pass, with commands |
| Demo checkpoint | What you can see or run at the end |
| Human gates | Where you must approve |
| Risks / out of scope | What can go wrong and what is deliberately left out |
| Handoff | What the next session can rely on |

## Status

| # | Session | Status |
|---|---|---|
| S01 | [Foundations](S01-foundations.md) | done, committed on `s01-foundations` (2026-11-30) |
| S02 | [Collectors](S02-collectors.md) | done, committed on `s02-collectors` (2026-11-30) |
| S03 | [Merge, filter, fields, rank, retention](S03-pipeline.md) | done, committed on `s03-pipeline` (2026-11-30) |
| S04 | [Article text (Keenable) + English summaries + glossary growth](S04-summaries.md) | done on `s04-summaries` (2026-11-30); live Gemini smoke test pending |
| S05 | [Agent loop, safety, digest, Trap Pack](S05-agent-loop.md) | code done on `s05-agent-loop` @ `4088b5f` (official Trap Pack, 2 `serve` runs + real trace still open) |
| S06 | [UI design in Figma + app API](S06-ui-design-figma.md) | done (merged into `dev`): app API, UX plan, v0 prototypes, toolkit decision (SDS + pywebview), Figma Feed frame; other Figma frames blocked by the Figma Starter MCP limit |
| S07 | [UI build](S07-ui-build.md) | built (merged into `dev`): `agentware ui`, 9 screens, compact + large, light + dark, Playwright + axe 20/20; your review open |
| S08 | [Desktop integration, packaging, submission](S08-desktop-packaging.md) | part 1 (keys, exe, docs) merged on `s08-desktop` (2026-11-30); tray/toasts/autostart wait for S06 |
| S09 | [Better summaries (source-specific text, eval)](S09-better-summaries.md) | roadmap |
| S10 | [Feedback loop](S10-feedback-loop.md) | roadmap |
| S11 | [Settings and onboarding](S11-settings-onboarding.md) | roadmap |
| S12 | [Reading power-ups](S12-reading-power-ups.md) | roadmap |
| S13 | [More sources](S13-more-sources.md) | roadmap |
| S14 | [Knowledge features](S14-knowledge.md) | roadmap |
| S15 | [Export and notes](S15-export-notes.md) | roadmap |

## Conventions

- Paths in `owns` are relative to `src/agentware/` unless they start with `tests/`, `docs/` or a root file.
- `RC` means `node "D:/study/vibe sth/Agentware/.claude/scripts/run-checks.js"` (absolute path, because worktrees have no `.claude/`).
- Models: **opus** for contracts, security-sensitive or tricky logic; **sonnet** by default; **haiku** only for checks and log reading.
- Every collector and LLM test uses recorded fixtures. No test touches the network.
