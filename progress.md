# Progress — Agentware AI News Digest

> Updated at the end of every prompt (CLAUDE.md §9). Newest entry at the top of "Log".
> Code freeze: **2026-11-30 18:00 UTC** (01:00 on Dec 1, Vietnam time).

## Overall status
| Item | Status | Notes |
|---|---|---|
| Claude Code team setup (CLAUDE.md, agents, skills, hooks) | ✅ done | 2026-11-29, `.claude/` is local only |
| Collect (RSS/arXiv/HN/GitHub) | ⏳ not started | |
| Dedupe | ⏳ not started | |
| Junk filter | ⏳ not started | |
| Vietnamese summary | ⏳ not started | |
| Deliver + scheduler/tray | ⏳ not started | |
| Trace + audit + kill switch + monitoring | ⏳ not started | Safety bonus |
| Trap Pack results in `tests/` | ⏳ not started | |
| README / AGENT.md / SAFETY.md | 🟡 README draft | |
| Demo video ≤ 3 min | ⏳ not started | |
| Submission form | ⏳ not started | |

## Log

<!-- Entry template:
### YYYY-MM-DD HH:MM — <request summary>
- **Models/agents:** Opus (plan) / Sonnet (implementer T01, T02) / Haiku (log-reader)
- **Done:** ...
- **Files changed:** ...
- **Tests run:** `<command>` → <real result>
- **Open issues:** ...
- **Next:** ...
-->

### 2026-11-29 — Translate every file to English and push
- **Models/agents:** Opus (main session)
- **Done:** rewrote `CLAUDE.md`, `progress.md` and every local `.claude/` file (agents, commands, templates, workflow skills, hook and script messages) in English. `README.md`, `.env.example`, `.agentware.toml` were already in English.
- **Files changed:** `CLAUDE.md`, `progress.md` (+ local `.claude/**`)
- **Tests run:** `node --check` on all hooks + check script → ok; `guard-bash` test cases → 12/12 correct; `run-checks.js all` → all SKIP, English summary; `settings.json` parses; grep for Vietnamese characters across the repo (excluding `.git`) → no files left.
- **Open issues:** none. Pushed `main` to GitHub.
- **Next:** `/orchestrate` for the MVP pipeline.

### 2026-11-29 — Do not commit the `.claude/` folder
- **Models/agents:** Opus (main session)
- **Done:** added `.claude/` to `.gitignore`; hooks and the check script use absolute paths into the main checkout (worktrees have no `.claude/`); removed the "commit plan/prompts" steps from `/orchestrate` and `/dispatch-tasks`; `guard-bash` now also blocks force-adding `.claude/` and committing files inside it; rule recorded in CLAUDE.md §3, §6.
- **Files changed:** `.gitignore`, `CLAUDE.md`, `progress.md` (+ local `.claude/` files)
- **Tests run:** `node --check guard-bash.js` ok; 12/12 earlier cases still correct; force-adding `.claude/agents` → blocked (exit 2), `git add CLAUDE.md` → allowed; `git check-ignore .claude/agents/planner.md` → ignored.
- **Open issues:** not pushed yet.
- **Next:** `/orchestrate` MVP pipeline.

### 2026-11-29 — Set up Claude Code to work as a team
- **Models/agents:** Opus (main session)
- **Done:** connected the local folder to `github.com/mnhat249/agentware` (branch `main`); wrote `CLAUDE.md`; created role agents (Opus planner/reviewer, Sonnet implementer/docs-writer, Haiku log-reader/test-runner); adapted the workflow skills to this project; added commands `/test` `/lint` `/status` `/logs`; added hooks (dangerous-command guard, auto-format, progress.md reminder); added plan/prompt templates.
- **Files changed:** `CLAUDE.md`, `progress.md`, `.gitignore`, `.claude/**`
- **Tests run:** 12/12 simulated cases for `guard-bash.js` correct (blocks force push, remote branch delete, `rm -rf src`, reading `.env`, `reset --hard`, `clean -fd`; allows normal commands); in a temp repo it blocked committing an API-key-like string and a `.env.local` file (exit 2); `progress-reminder.js` fires when progress.md is older than changed files and stays quiet when `stop_hook_active`; `run-checks.js all` → every step SKIP (no code yet), exit 0; `settings.json` parses.
- **Open issues:** no product code yet; `format-on-edit` not exercised yet (ruff not installed, no .py files).
- **Next:** `/orchestrate` for the MVP pipeline: collect → dedupe → filter → summarize → deliver + trace.
