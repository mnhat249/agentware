# S15 — Export, notes, tags, phone push

> **Slug:** `s15-export` · **Type:** roadmap · **Depends on:** S07 · Master plan: [`../PLAN.md`](../PLAN.md)

## Goal
Saved stories can leave the app: export to Markdown, Obsidian or Notion; add personal notes and tags; optionally push Hot stories to your phone.

## Design
- **Notes and tags:** `notes` (story_id, text, updated_at) and `tags` (story_id, tag); tags filterable in the API.
- **Markdown export:** one file per saved story or a single file, with summary, your note, tags and every source link.
- **Obsidian:** Markdown with YAML front matter (`title`, `sources`, `tags`, `saved`) written into a vault folder you choose.
- **Notion:** opt-in; uses your own Notion integration token (stored with keyring) and a database you pick; one page per story. 🧑 Needs your approval because it sends data to an external service.
- **Auto-tagging** (research idea): reuse the S04 `topics` output as suggested tags you confirm.
- **Phone push** (research idea, opt-in): ntfy topic you configure; Hot stories only; same rate limits as toasts. 🧑 Off by default — it sends data off the machine.

## Tasks
| ID | Task | Model | Owns |
|---|---|---|---|
| T01 | Notes + tags storage and API | sonnet | `app/notes.py`, `store/migrations.py` (one migration), tests |
| T02 | Markdown + Obsidian exporters | sonnet | `export/markdown.py`, `export/obsidian.py`, tests |
| T03 | Notion exporter (opt-in) | sonnet | `export/notion.py`, tests with mocked API |
| T04 | ntfy push (opt-in) | sonnet | `notify/ntfy.py`, tests |
| T05 | Notes, tags and export screens (per Figma addendum) | sonnet | `ui/**` |

## Definition of done
- [ ] Exported Markdown opens cleanly in Obsidian with working links and tags.
- [ ] Notion and ntfy are off by default and refuse to run without an explicit setting.
- [ ] No token appears in any file, trace or log.

## Human gates
Turning on Notion export or phone push; Figma addendum for new screens.
