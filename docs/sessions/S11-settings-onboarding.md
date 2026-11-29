# S11 — Live settings, in-app keys, first-run wizard

> **Slug:** `s11-onboarding` · **Type:** roadmap · **Depends on:** S07, S08 · Master plan: [`../PLAN.md`](../PLAN.md)

## Goal
Settings take effect immediately, API keys are entered and tested inside the app (no command line), today's AI usage is visible, and a first-run wizard gets a new user from install to first digest.

## Design
- **Live settings:** the app API publishes a `settings_changed` event; scheduler, collectors, notification policy and summarizer subscribe and reload. No restart.
- **Key entry:** a masked field per provider → stored with `keyring` (S08) → *Test key* makes one tiny request and reports `valid`, `invalid`, `no network`, `quota used up`, or `region not supported`. The key is never shown again, logged or traced.
- **Usage today:** from `llm_usage` — requests per provider and model, and when each resets (midnight Pacific for Gemini).
- **First-run wizard:** 1) what the app does and what data leaves the machine; 2) add keys (skippable — the app works without them); 3) optional download of the local embedding model with a progress bar (~67 MB, cancellable, resumable); 4) pick favourite topics and sources; 5) autostart on/off; 6) first run with live progress.

## Tasks
| ID | Task | Model | Owns |
|---|---|---|---|
| T01 | Settings event bus + subscribers reload | sonnet | `app/events.py`, subscriber hooks in `agent/`, `notify/`, `collectors/registry.py` (agreed lines), tests |
| T02 | Key entry + test + usage API | sonnet | `app/keys.py`, `secrets/**`, tests |
| T03 | Model download manager with progress | sonnet | `pipeline/embed_download.py`, tests |
| T04 | Wizard + key/usage screens (per Figma addendum) | sonnet | `ui/**` (screens named in the design) |

## Edge cases
Change interval during a run (applies to the next one); key pasted with spaces/newline (trimmed); download interrupted (resume); wizard closed half-way (resumes next launch).

## Definition of done
- [ ] Changing every setting takes effect without restart (test per setting).
- [ ] A new Windows user completes the wizard and sees a first digest with no command line.

## Human gates
Figma addendum for wizard and key screens.
