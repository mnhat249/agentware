# S12 — Reading power-ups

> **Slug:** `s12-reading` · **Type:** roadmap · **Depends on:** S07 · Master plan: [`../PLAN.md`](../PLAN.md)

## Goal
Faster reading: search across stories, keyboard shortcuts, action buttons on toasts and a *Mark page as read* action, and a ranking that learns from what you read and save.

## Design
- **Search:** FTS5 over English title, intro, original title and source names (`unicode61 remove_diacritics 2`), RapidFuzz fallback for typos; filters still apply.
- **Shortcuts** (configurable): `J/K` next/previous story, `Enter` open detail, `O` open first original link, `R` toggle read, `S` toggle save, `←/→` page, `/` search, `Esc` back.
- **Toast buttons:** *Mark read* and *Save* act without opening the window (uses the S08 activator).
- **Mark page as read** — the 6 visible stories.
- **Personal ranking:** a small per-topic and per-source affinity from reads, saves and opens (exponential decay, 14-day half-life) multiplies the S03 score by at most ×1.3 / at least ×0.8, so it nudges, never hides.

## Tasks
| ID | Task | Model | Owns |
|---|---|---|---|
| T01 | Story search API + FTS triggers | sonnet | `app/search.py`, `store/migrations.py` (one migration), tests |
| T02 | Affinity model + rank multiplier | sonnet | `pipeline/affinity.py`, `pipeline/rank.py`, tests |
| T03 | Toast actions wiring | sonnet | `desktop/toasts.py`, tests |
| T04 | Search box, shortcuts, page action in the UI (per Figma addendum) | sonnet | `ui/**` |

## Definition of done
- [ ] Search returns a known story for title words, typos and source names.
- [ ] Affinity multiplier stays within bounds (property test).
- [ ] Every shortcut has a test and is listed in a help overlay.
