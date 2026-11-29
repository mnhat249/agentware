# S10 — Feedback loop and interest profile

> **Slug:** `s10-feedback` · **Type:** roadmap · **Depends on:** S07 · Master plan: [`../PLAN.md`](../PLAN.md)

## Goal
You can tell the app it got something wrong — *Wrong merge*, *Junk*, *Not junk* — and it gets more accurate over time. You can also describe what you care about in plain English and the ranking follows it.

## Why it matters
Dedup thresholds and junk rules from S03 are research starting values, not proven. Feedback turns them into values tuned to your feed.

## Design
- **Feedback events** table: `story_id`, `kind` (`wrong_merge`, `junk`, `not_junk`), `item_id` (for wrong merge: which item to split off), `at`.
- *Wrong merge* → split the item into its own story immediately; record the pair as a "never merge" rule; if many wrong merges come from the title or embedding layer, raise that layer's threshold by a small step (bounded).
- *Junk* → hide the story; learn a candidate rule (source + keyword) shown to you for approval in settings — never silently added.
- *Not junk* → restore a dropped item; add an exception for its pattern.
- **Interest profile** (idea from TrendRadar): a short text you write ("open-weight models, agents, Claude tooling; not crypto"). Sent with each summary batch so the model's `importance` reflects it; also turned into keyword boosts locally.
- All changes are logged as trace `decision` events and are reversible in settings.

## Tasks
| ID | Task | Model | Owns |
|---|---|---|---|
| T01 | Feedback storage + actions in the app API | sonnet | `app/feedback.py`, `store/migrations.py` (one migration), `tests/app/test_feedback.py` |
| T02 | Learning rules: never-merge pairs, bounded threshold tuning, candidate junk rules | opus | `pipeline/learn.py`, `tests/pipeline/test_learn.py` |
| T03 | Interest profile in prompt + local boosts | sonnet | `summarize/prompt.py`, `pipeline/rank.py`, tests |
| T04 | Buttons and review list in the UI (per the Figma design addendum) | sonnet | `ui/**` (screens named in the design) |

## Definition of done
- [ ] Each feedback action changes the next run's result in a test.
- [ ] Threshold tuning can never move more than ±5 points from the default.
- [ ] Every learned rule is visible and removable in settings.

## Human gates
Figma addendum for the new buttons and the review list; approval of learned junk rules.
