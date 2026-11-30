# UX flows — Agentware reader (redesign handoff, ux-flow-designer Phase 4)

> Approved by you on 2026-11-30 ("Duyệt, làm tiếp"). Plan: [`REDESIGN-PLAN.md`](REDESIGN-PLAN.md) · Use cases: [`use-cases.md`](use-cases.md).
> Defaults taken for the open decisions (not answered): the 12 topic names as listed in the plan · **3** top stories a day · notifications **on for top stories only** (at most 3 a day).

## Master screen map
[diagrams/screen-map.md](diagrams/screen-map.md) — index of all diagrams: [diagrams/INDEX.md](diagrams/INDEX.md).

## Screen inventory
See [wireframes/INDEX.md](wireframes/INDEX.md) (11 screens, clickable from [wireframes/welcome.html](wireframes/welcome.html)).

## Use-case diagrams
- UC-R1 first open and setup: [flow](diagrams/uc-r1-first-run/flow.md) · [states](diagrams/uc-r1-first-run/states.md) · [sequence](diagrams/uc-r1-first-run/sequence.md)
- UC-R2/R3/R4 reading: [flow](diagrams/uc-r2-daily-read/flow.md) · [states](diagrams/uc-r2-daily-read/states.md) · [sequence](diagrams/uc-r2-daily-read/sequence.md)
- UC-R6/R9 activity and stop: [flow](diagrams/uc-r6-stop-agent/flow.md) · [states](diagrams/uc-r6-stop-agent/states.md) · [sequence](diagrams/uc-r6-stop-agent/sequence.md)

## Clickable prototype links

| From | Element | To |
|---|---|---|
| Welcome | Set up (1 minute) · Skip setup | Pick topics · First briefing |
| Pick topics → Summaries → Background | Next · Start my first briefing | next step · First briefing |
| First briefing | a story · Stop the agent · Open my briefing (and on its own when done) | Story · Activity · Today |
| Today | status line · story · tabs | Activity · Story · Saved / Following / Settings |
| Story | Back · term · Save · Open original | Today (or where it came from) · popover · Saved · browser |
| Settings | Activity · Run setup again | Activity · Welcome |

## Navigation patterns
- Compact window: top bar (name + status line + **Check now**), content, bottom tab bar **Today · Saved · Following · Settings**. The status line opens Activity.
- Large window (≥ 900 px): the same four items in a left rail; a story opens beside the list.
- Back returns to where the reader came from. No modals; the term popover is the only overlay.

## Copy deck (every reader-facing string)

| Place | Text |
|---|---|
| Welcome | **Your daily AI briefing, in plain English** · "Agentware reads about 20 AI news sources for you, removes duplicates and junk, and keeps the stories that matter, with links to every source." · Free: public sources and a free AI key · Runs on this computer: your reading stays here · You're in control: stop it any time · [Set up (1 minute)] · [Skip setup] |
| Pick topics | Step 1 of 3 · **What do you want to follow?** · "All topics are on. Turn off the ones you don't care about. You can change this later." · [Next] |
| Summaries | Step 2 of 3 · **Short summaries** · on: "✓ Summaries are on — each story gets a few plain-English sentences: what's new and why it matters." · off: "Summaries are off — you'll get titles and the source's own text. The README explains how to turn summaries on." · [Next] |
| Background | Step 3 of 3 · **Let it work in the background** · Check for news every hour · Start Agentware with Windows · Notify me about top stories (at most 3 a day) · "Close the window and Agentware keeps checking from the tray." · [Start my first briefing] |
| First briefing | **Preparing your first briefing…** · "Checking 20 sources…" → "Checked 20 sources · found 140 articles" · "Removed 37 duplicates and 18 off-topic posts" · "Writing summaries… 3 of 12" · Ready so far · [Stop the agent] · [Open my briefing] |
| Top bar | Agentware · "Updated 09:00 · next check 10:00" · "Checking for news…" · "Paused — automatic checks are off" · "Stopped" · [Check now] |
| Today | Top stories today · Earlier today · Yesterday · {weekday} · [Show more] · All topics |
| Today states | "Summaries are off — titles and source text only." · "No internet. Showing what you already have. [Try again]" · "The agent is stopped. Nothing new will arrive. [Start again]" · "You're up to date · next check 10:00" · "No {topic} stories in the last 7 days. [Show all topics]" · first use: "Your first briefing is on its way. [See progress]" |
| Card | {title} · {one-line summary or source text} · {topic} · "{n} source(s)" · {age} · ☆ Save / ★ Saved |
| Story | {topic} · "Seen in {n} source(s)" · {age} · What's new · Why it matters · From the source (no summary) · "Summary coming with the next check" · [Open original] · [☆ Save] · Seen in · term popover: {term} — {meaning} · [More about this term] |
| Saved | Saved · empty: "Stories you save appear here. Tap ☆ on any story." |
| Following | Topics · [Add your own topic] (name + keywords: "e.g. Apple AI: Apple, Siri, MLX") · Sources · "Working" / "Not responding since {time} — we'll retry" / "Off" · [Add a feed] ("Paste the feed's link") · warning: "Your briefing will stay empty while all sources are off." · AI terms · "Search terms, e.g. “mixture of experts”…" |
| Activity | Activity · Now: {plain progress} / "Waiting · next check {time}" · [Stop the agent] · "This is the kill switch: the current check stops within seconds and nothing runs until you start it again." · stopped: "Stopped — nothing will run until you start it again." [Start the agent again] · not responding: "The agent isn't responding. [Restart it]" · What it did · History · [Open the log folder] · "Every check leaves a log file there (audit trail)." |
| Settings | Check for news: Every 30 minutes / Every hour / Every 3 hours / Once a day · Pause automatic checks · Notify me about: Top stories only / Nothing · Quiet hours · Start with Windows · Summaries: ✓ On / Off · Activity · What leaves this computer · Advanced: Review new AI terms ({n}) · Open data folder · Run setup again |
| Errors (one line, one action) | feed link not a feed: "That page isn't a news feed. Try the site's RSS link." · settings saved: "Saved. Applies from the next check." |

**Words never shown to readers:** run, serve, agent process, kill switch (except the one explanatory sentence in Activity), trace, pipeline, step n of 4, items, merged, dropped, probation, field, source id, short id, `.env`, API key value, minutes as a number field.

## Open questions → resolved
- Topic names, top-story count, notification default: defaults above (change any time in a later pass).
- Start with Windows and the tray depend on S08 T01–T02, so **setup and Settings do not show a start-with-Windows switch yet**.
