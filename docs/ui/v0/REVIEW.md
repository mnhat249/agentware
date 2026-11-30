# v0 prototypes — review (S06 step A4)

> Generated 2026-11-30 08:03 UTC from [`../V0_PROMPTS.md`](../V0_PROMPTS.md) (Run monitor prompt updated to S05's real `status.json` fields). Private v0 chats on the user's account; only public sample data was sent.
> **Not verified visually by Claude:** the previews are private and need your v0 sign-in. This review is based on the generated code and v0's own notes. Open the chat links while signed in to see them.

| Screen | v0 chat | Output | Cost (v0 credits) | Status |
|---|---|---|---|---|
| Feed | https://v0.app/chat/jmy5YaUQPOP | Next.js project (shadcn base-nova) | pending | still generating at 08:20 UTC |
| Run monitor (live monitoring + kill switch) | https://v0.app/chat/ltgSux5BdaB | standalone HTML artifact "Agentware run monitor" | ≈ $0.71 | done |
| Story detail | https://v0.app/chat/c8Tm9N7IZjL | standalone HTML artifact "Agentware: Story detail" | ≈ $0.23 | done |

## What the prototypes settled (to carry into Figma)

- **Palette:** neutrals + one accent (blue/teal) + danger red + warning amber; no green — "ok" is a neutral check icon. Fits UX-FLOWS §5 (restraint, meaning not by color alone).
- **Type:** Geist (UI) and Geist Mono (log, elapsed time); 14–15 px body, 13 px secondary; tabular numerals for counts and timers.
- **Elevation:** borders only, 12 px card radius, no nested cards; the term card is the only floating element (non-modal popover, Esc closes).
- **Run monitor layout:** header (title, elapsed, one-click **Stop run**) → four-step indicator with done/current/upcoming text for screen readers → status line mirroring `status.json` → collapsible Collect / Process / Summarize cards (Collect auto-collapses after the step) → live log pinned at the bottom with "Jump to latest" when the user scrolls up. Stop → Killed with focus moved to **Resume runs**; Resume → Starting ("picked up within 30 s") → Running.
- **Story detail:** Save and Mark unread are toggles that change label and icon, not just color; each source row has its own "Open" link with a descriptive label; pending variant shows the reason + feed text.

## Problems found (fix in Figma, check again in DESIGN_REVIEW.md)

1. **Run monitor is cramped in the compact window:** with the killed banner showing, the scrolling area is ~210 px. → Answers UX-FLOWS open question 3: the Run monitor gets **its own screen**, designed first for the large window; the compact window shows only the header run strip + a "Details" link.
2. **Unverified accessibility:** neither prototype was rendered by v0 (its test browser could not reach the artifact), so contrast, focus order and both themes are unchecked. → DESIGN_REVIEW.md must check them on the Figma frames.
3. **Placeholder text:** Story detail invented feed text for the pending variant (v0 says so). → Figma uses real feed text from the store (see FIGMA_PLAN sample content).
4. **Stop disabled after finish:** the Run monitor keeps a disabled Stop button when idle. → Prefer hiding Stop when nothing runs and showing the run state instead (fewer disabled controls).
5. **Feed:** review pending until the generation finishes.

## Next

You open the three chats (signed in) and pick the direction to take into Figma. No further v0 generations without your OK: each one spends credits on your account.
