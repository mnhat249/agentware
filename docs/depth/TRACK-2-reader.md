# Track 2 — Reader & memory

> Part of the feature-depth plan: [`../DEPTH-PLAN.md`](../DEPTH-PLAN.md) §10 · Research: [`../reports/Deep features for paper readers.md`](../reports/Deep%20features%20for%20paper%20readers.md)
> **Owner:** your teammate · **Written:** 2026-11-30 · branch `track/reader` · levels: Triage · Retain

Read [`WAVE-0-shared.md`](WAVE-0-shared.md) first: it must be merged into `dev` before you branch.

No network and no LLM calls here (except one GitHub raw fetch a day for the deadline data), so this track never competes for the free-tier budget. The ranker reads title + feed text already stored; seed papers are arXiv ids matched with local text, not the S2 API.

## Tasks (in order, only edit files in *Owns*)
| Order | Task | Features | Owns (only these) | Size |
|---|---|---|---|---|
| 1 | 👍/👎 feedback storage + API | F1 (storage) | `app/feedback.py`, `0004_reader.sql` content, `components/StoryActions.tsx` | S |
| 2 | Personal ranker, profiles, cold start with seed papers, why-line | F1–F4 | `pipeline/personal.py`, `pipeline/rank.py`, `screens/Setup.tsx`, `components/WhyLine.tsx`, `components/StoryCard.tsx`, `screens/Today.tsx` | L |
| 3 | Importance label + daily cap + catch-up | F5 | `pipeline/importance.py` (uses metrics already in `raw_items`) | S |
| 4 | Reading queue (now / this week / someday) | F16 | `learn/queue.py`, `screens/Saved.tsx` | M |
| 5 | Takeaways + spaced review of terms and takeaways + weekly reflection | F17–F19 | `learn/review.py`, `learn/reflection.py`, `screens/Review.tsx`, `settings/LearnSettings.tsx` | M |
| 6 | Idea log | F21 | `learn/ideas.py`, `screens/Ideas.tsx` | M |
| 7 | Deadline calendar + `.ics` | F24 | `learn/deadlines.py`, `screens/Deadlines.tsx` | S |

Track 2's ranker uses title + feed text (already stored) as the paper text, so it does not wait for Track 1's abstracts. Its seed papers are stored as arXiv ids; matching uses local text, not the S2 API.

## Features
- **F1 · Thumbs up / down + personal ranker (P1).** Explicit 👍/👎 on cards (S10 feedback table gets `like`, `dislike`). Per profile, a logistic-regression model on TF-IDF (or local embeddings) of title+abstract, trained in-process (scikit-learn, < 1 s). Weak negatives: random unseen stories (Scholar Inbox method). Bounded blend with the global score so popular-but-unknown items still surface.
- **F2 · Several interest profiles (P1).** e.g. "my thesis: efficient RL", "general LLM news". Each is a tab/filter with its own model and text description (S10 interest profile becomes per-profile). Fixes the top complaint about Scholar Inbox.
- **F3 · Cold start with seed papers (P1).** Onboarding step: paste 3–10 arXiv ids/links of papers you like → positives; then a 10-card "rate these" round of the most uncertain items.
- **F4 · "Why you're seeing this" (P1).** One line per card, computed locally, never by the LLM: "Similar to *X* you liked", "Matches your profile *efficient RL* (terms: offline RL, value function)", "Trending: +240 HF upvotes".
- **F5 · Importance signals for papers (P2).** HF upvotes, GitHub stars growth of the linked repo, HN points, influential citations → "Important" label separate from "Relevant". Daily cap (e.g. 10 papers) + "catch-up" view after days away.
- **F16 · Reading queue (P1).** Save becomes triage: *Now* / *This week* / *Someday*; Someday items expire after 30 days unless promoted; "why I saved this" one-line note at save time (fixes "forgot why I saved it").
- **F17 · Takeaways (P2).** After reading, write or accept 1–3 takeaway cards (AI suggestion from the paper card, edited by you).
- **F18 · Spaced review (P2).** Daily ≤ 5 items (Readwise finding: 5/day beats 15) mixing glossary terms you opened and your takeaways; SM-2-style intervals; one toast per day at most, off by default.
- **F19 · Weekly reflection (P3).** Monday view: what you read, saved, liked per thread; prompts "What surprised you?" stored as a note.
- **F21 · Idea log (P2).** Notes not tied to one story: "idea" linked to the stories that sparked it; searchable; exported to Obsidian with backlinks (S15). Export is re-runnable: it updates the app-owned block of each note and never overwrites what you wrote below it.
- **F24 · Deadline calendar (P3).** AI conference deadlines from the MIT-licensed aideadlin.es data; `.ics` export.

### 10.4 Rules while the tracks run
- Each track edits only the files in its own "Owns" column plus its own new files; a needed change in the other track's file is a message to the other person, not an edit.
- Each track merges into `dev` through its own PR; the second to merge rebases on `dev` first and renumbers any new migration.
- Both tracks keep `RC all` green on their branch; traces must show every new network call (Track 1).
- `progress.md`: each person adds their own log entry; on conflict keep both entries (newest first).

### 10.5 Joint work after both tracks land (small, do together)
- F5 + citations: add S2 influential citations (Track 1 data) to Track 2's importance label.
- F17 + paper card: suggest takeaways from Track 1's paper card instead of writing them from scratch.
- Ranker on abstracts: Track 2's ranker reads `paper_meta.abstract` when present.
- Threads use the personal ranker to order "new since last look".

## Definition of done
- [ ] Each 👍/👎 changes the next ranking in a test; a fresh profile with 5 seed papers ranks a held-out similar paper in the top 10.
- [ ] Importance label is separate from relevance; the daily cap and catch-up view work after days away.
- [ ] Spaced review shows ≤ 5 items/day and its toast is off by default.
- [ ] Idea-log export never overwrites text written below the app-owned block.
- [ ] `RC all` passes.
