# Wave 0 — shared seams (both people, before splitting)

> Part of the feature-depth plan: [`../DEPTH-PLAN.md`](../DEPTH-PLAN.md) §10 · Research: [`../reports/Deep features for paper readers.md`](../reports/Deep%20features%20for%20paper%20readers.md)
> **Owner:** both · **Written:** 2026-11-30 · ~1–2 h, one commit on `dev`

Do this together **once**, merge into `dev`, then each person branches. It removes every file both tracks would otherwise edit.

These are the only files both tracks would otherwise edit. Fix them once, then nobody edits another track's file.
1. **Migrations:** add both files now with the agreed tables — `store/0003_paper.sql` (Track 1: `paper_meta`, `paper_authors`, `threads`, `thread_papers`, `followed_authors`) and `store/0004_reader.sql` (Track 2: `feedback`, `profiles`, `profile_seeds`, `queue`, `takeaways`, `review_cards`, `ideas`, `idea_links`, `deadlines`) — and register both in `MIGRATIONS`. Later schema changes: a new file numbered at **merge time** by whoever merges second (the runner applies numbers in order, so two tracks must never both pick the same next number).
2. **Python API:** `ui/reader.py` gets two empty mixins it inherits from — `ui/reader_paper.py` (Track 1) and `ui/reader_learn.py` (Track 2). Each track adds its bridge methods only in its own mixin.
3. **TypeScript:** `types.ts` re-exports from new `types/paper.ts` and `types/learn.ts`; `fake.ts` spreads `fake/paper.ts` and `fake/learn.ts`; `api.ts` interface extends `PaperApi & LearnApi`.
4. **Screens and slots:** `App.tsx` gets nav entries + empty screens `screens/Threads.tsx` (T1) and `screens/Review.tsx` (T2). `Story.tsx` (T1-owned) renders three slot components that start empty: `components/PaperCard.tsx` (T1), `components/StoryActions.tsx` and `components/WhyLine.tsx` (T2). `SettingsPage.tsx` renders `settings/ScholarSettings.tsx` (T1) and `settings/LearnSettings.tsx` (T2).
5. **Egress:** add `api.semanticscholar.org`, `api.openalex.org`, and the aideadlin.es raw GitHub path to `safety/egress.py` + SAFETY.md in one go.

## Definition of done
- [ ] `RC all` passes on `dev` with both migrations applied to an empty and to an existing database.
- [ ] Both nav entries open an empty screen; the three Story slots render nothing.
- [ ] `fake.ts` still drives the UI without the backend.
- [ ] Both people have pulled `dev` before creating `track/paper` and `track/reader`.
