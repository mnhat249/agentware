# S14 — Knowledge features: weekly digest, Q&A, local MCP server

> **Slug:** `s14-knowledge` · **Type:** roadmap · **Depends on:** S04 (S07 for screens) · Master plan: [`../PLAN.md`](../PLAN.md)

## Goal
Turn the story archive into something you can ask questions of: a weekly recap, answers with citations over your saved stories ("any new models this week?"), and a local MCP server so Claude can query your archive.

## Design
- **Weekly digest:** every Monday 08:00 local, top-k stories of the week by the no-decay score (S03), grouped by topic, one LLM call to write a short English overview; saved as `digest/weekly-<date>.md`; one toast.
- **Q&A with citations:** retrieve candidate stories with FTS + local embeddings, send ≤ 15 story summaries with opaque ids, the model answers and cites ids; the app maps ids to the stories and their original links. Answers with no valid citation are shown as "Not enough information in your saved stories".
- **Local MCP server** (idea from Oksskolten-style projects): stdio server exposing read-only tools `search_stories`, `get_story`, `list_saved`, `weekly_digest`. No write tools. Off by default; documented setup for Claude Desktop / Claude Code.

## Tasks
| ID | Task | Model | Owns |
|---|---|---|---|
| T01 | Weekly digest job + template | sonnet | `digest/weekly.py`, tests |
| T02 | Retrieval + cited answer pipeline | opus | `qa/**`, tests (citation validation, injection fixtures) |
| T03 | Read-only MCP server | sonnet | `mcp_server/**`, tests, `docs/MCP.md` |
| T04 | Q&A screen and weekly view (per Figma addendum) | sonnet | `ui/**` |

## Definition of done
- [ ] Every Q&A answer cites at least one real story id or says it cannot answer (tested).
- [ ] MCP server exposes only read tools (test lists them).
- [ ] Weekly digest is produced on a fake clock in tests.

## Human gates
Approve enabling the MCP server; Figma addendum for new screens.
