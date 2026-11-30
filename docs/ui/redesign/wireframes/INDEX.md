# Wireframes — redesigned reader flow (ux-flow-designer Phase 3)

Clickable, no JavaScript: open [welcome.html](welcome.html) and click through. Width 375 px (the compact window is 400 px).

| Screen | File | Use cases | Key elements | Links to |
|---|---|---|---|---|
| Welcome | [welcome.html](welcome.html) | UC-R1 | value line, 3 promises, Set up / Skip | setup-topics, first-briefing |
| Pick topics | [setup-topics.html](setup-topics.html) | UC-R1 | 12 topic chips, all on | setup-summaries |
| Summaries status | [setup-summaries.html](setup-summaries.html) | UC-R1 | on / off status, no key entry | setup-background |
| Background | [setup-background.html](setup-background.html) | UC-R1 | hourly checks, start with Windows, notifications | first-briefing |
| First briefing | [first-briefing.html](first-briefing.html) | UC-R1, UC-R6 | plain progress, stories as they arrive, Stop | story, activity, today |
| Today | [today.html](today.html) | UC-R2, UC-R7 | status line, topic chips, Top stories, by day, Show more, inline states | story, activity, tabs |
| Story | [story.html](story.html) | UC-R3, UC-R4 | what's new, why it matters, term popover, Open original, Save, sources | today, saved, following |
| Saved | [saved.html](saved.html) | UC-R4 | saved stories, empty state | story, tabs |
| Following | [following.html](following.html) | UC-R5 | topics, sources with health, AI terms | tabs |
| Activity | [activity.html](activity.html) | UC-R6, UC-R9 | now, Stop the agent (kill switch), plain log, history, log folder | today |
| Settings | [settings.html](settings.html) | UC-R8 | presets, summaries status, Advanced, run setup again | activity, welcome, tabs |
