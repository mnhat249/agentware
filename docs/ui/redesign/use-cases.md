# Use cases — redesigned reader flow (ux-flow-designer Phase 1)

> Written from the reader's job, not from the S07 screens (see [`REDESIGN-PLAN.md`](REDESIGN-PLAN.md) §1 for why).
> **Status: waiting for your approval** — Phase 2 (diagrams) and Phase 3 (clickable wireframes) start after it.
> Actors: **Reader** (general user, not technical), **Judge** (hackathon reviewer), **Agent** (the background helper the app runs), **AI provider** (Gemini / Groq, only with a key).

## UC-R1 — First open and setup

- **Actors:** Reader, Agent, AI provider (optional)
- **Preconditions:** app installed; first launch (no setup done); maybe no key; maybe no internet.
- **Main flow:**
  1. The app opens **Welcome**: "Your daily AI briefing, in plain English" — free, runs on this computer, you can stop it any time. Reader presses **Set up (1 minute)**.
  2. **Pick topics:** 12 plain-named topics, all on; the reader turns off any they don't want. **Next**.
  3. **Summaries:** the app checks whether a key is configured (`.env` or Windows Credential Manager; no key is typed in the app). Key found → "✓ Summaries are on" and the step passes on its own. No key → "Summaries are off — you'll get titles and the source's text" + **Continue**.
  4. **Background:** "Check for news every hour" (on), "Start Agentware with Windows" (on), "Notify me about top stories" (on). Reader presses **Start my first briefing**.
  5. The app starts the agent in the background and shows **Preparing your first briefing** with plain progress ("Checking 20 sources… · Found 140 articles · Removed 37 duplicates · Writing summaries 3 of 12").
  6. As soon as the first stories are ranked, they appear under the progress; summaries fill in as they arrive.
  7. When the check ends, **Today** opens, with one dismissible tip about underlined terms.
- **Alternative flows:**
  - 1a. *Skip setup* → defaults (all topics, no key, hourly checks, notifications on) → step 5.
  - 3a. The key turns out to be rejected during the first briefing → Today shows "Summaries are off: the configured key was not accepted" (no key value shown).
  - 5a. No internet → "No internet connection. Your briefing will start when you're back online" + **Try again**; Today opens empty with the same line.
  - 5b. Reader presses **Stop** → the agent stops (kill switch); Today shows what was collected so far and "The agent is stopped · **Start again**".
- **Postconditions:** setup marked done; topics, schedule and notification choices saved; the agent is running in the background (unless stopped); at least one check in history.

## UC-R2 — Read today's briefing

- **Actors:** Reader
- **Preconditions:** setup done; at least one check finished.
- **Main flow:**
  1. Reader opens the app (from the Start menu, the tray, or a notification).
  2. **Today** shows the status line ("Updated 09:00 · next check 10:00"), **Top stories** (3–5, larger cards), then *Earlier today*, *Yesterday*, … Each card: title, one-line summary, topic, number of sources, age; read stories are dimmed.
  3. Reader scrolls; **Show more** loads older stories (7 days).
  4. Reader taps a topic chip to see only that topic; taps it again to clear.
  5. Reader opens a story → UC-R3.
- **Alternative flows:**
  - 2a. No key: one line at the top, "Summaries are off — titles and source text only" (no action in the app; the README explains how to add a key).
  - 2b. Everything read: "You're up to date · next check 10:00".
  - 2c. Topic filter has no stories: "No *Robotics* stories in the last 7 days · **Show all topics**".
  - 2d. Offline / quota used / agent stopped: one inline line with one action (see UC-R7).
- **Postconditions:** opened stories are marked read.

## UC-R3 — Read a story and understand its terms

- **Actors:** Reader
- **Preconditions:** a story is open.
- **Main flow:**
  1. Story shows title, *What's new*, *Why it matters*, topics, and the sources it was seen in.
  2. AI terms in the text are underlined; tapping one shows a short plain-English meaning in a popover, with **More about this term**.
  3. Reader presses **Open original** (default browser) or another source link.
  4. Reader presses **Save** (★) or goes back.
- **Alternative flows:**
  - 1a. No summary yet: the original title and the source's own first lines, with "Summary coming in the next check" (or "Summaries are off").
  - 3a. Link can't open: "Couldn't open the link. **Copy link**".
- **Postconditions:** story read; saved if chosen.

## UC-R4 — Save and come back

- **Actors:** Reader
- **Main flow:** Reader presses ★ on a card or story → it shows under **Saved**, kept beyond 7 days; ★ again removes it (with **Undo**).
- **Alternative flows:** Saved is empty → "Stories you save appear here. Tap ★ on any story."
- **Postconditions:** saved state stored.

## UC-R5 — Choose what to follow

- **Actors:** Reader
- **Main flow:**
  1. **Following → Topics:** switch topics on or off; **Add your own topic** (a name + a few keywords, e.g. "Apple AI: Apple, Siri, MLX").
  2. **Following → Sources:** each source with a switch and its health in words ("Working", "Not responding since 09:00 — we'll retry"); **Add a feed** (paste a URL; name filled from the feed).
  3. **Following → AI terms:** searchable list of terms seen in your stories.
- **Alternative flows:** a pasted URL is not a feed → "That page isn't a news feed. Try the site's RSS link." · every source off → warning "Your briefing will stay empty while all sources are off".
- **Postconditions:** choices apply from the next check (said in the UI).

## UC-R6 — See what the agent is doing, and stop it

- **Actors:** Reader, Judge, Agent
- **Main flow:**
  1. Reader taps the status line or **Activity** (gear menu).
  2. **Activity** shows *Now* (plain progress, as in UC-R1 step 5), a plain-language log, and *History* (time, new stories, problems).
  3. Reader presses **Stop the agent** (no confirmation): the current check stops within seconds and no new check starts. The page says "Stopped — nothing will run until you start it again" and offers **Start the agent again**.
- **Alternative flows:** the agent stopped responding → "The agent isn't responding. **Restart it**" (the app restarts the background process).
- **Postconditions:** stop state shown in the status line, on Today, in Activity, and on the tray icon (S08).

## UC-R7 — Something went wrong

- **Actors:** Reader, Agent
- **Main flow:** the app shows one inline line with what happened and one action: *No internet* → **Try again** · *Summary key rejected* → "Summaries are off: the configured key was not accepted" (no action in the app) · *Free summary limit used for today* → (no action; "Summaries continue after 09:00") · *A source keeps failing* → shown under Following → Sources only.
- **Postconditions:** the reader knows what still works ("showing what you already have").

## UC-R8 — Change how often and how loudly

- **Actors:** Reader
- **Main flow:** **Settings**: *Check for news* every 30 min / hour / 3 hours / day; *Pause automatic checks*; *Notify me about* top stories only / nothing; *Quiet hours*; *Start with Windows*; *Summaries* status (on / off); *What leaves this computer*; *Advanced* (review new terms, open data folder, run setup again).
- **Postconditions:** saved; applies from the next check.

## UC-R9 — A judge checks autonomy and safety

- **Actors:** Judge
- **Main flow:**
  1. Judge follows README "Try it" (install, open the app) and UC-R1 with *Skip setup* or a key.
  2. Watches the first briefing being built with no input (autonomy).
  3. Opens **Activity**: live progress, plain log, **Stop the agent** (kill switch) → stops in seconds; **Start the agent again**.
  4. Presses **Open the log folder** (traces, the audit trail); `SAFETY.md` explains the guardrails.
- **Postconditions:** the judge has seen autonomy, monitoring, the kill switch and the audit trail in under 15 minutes.
