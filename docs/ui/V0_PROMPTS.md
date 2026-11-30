# v0 prototypes (S06 step A4)

> **Done 2026-11-30:** three private chats generated — results, links, costs and review in [`v0/REVIEW.md`](v0/REVIEW.md). The Run monitor prompt actually sent was updated to S05's real `status.json` fields and states (starting, stale).

> **Purpose:** three quick, throwaway prototypes to compare directions before the Figma work. They are **not product code**: the toolkit is chosen after the Figma sign-off. (Note for DECISION.md: v0 output is web/React, which would make pywebview look easier — judge the design, not the code.)
> **How:** with the v0 MCP connected, Claude sends the shared context + one screen prompt per chat (`createChat`), then shares the preview links (`getPreview`). Without the connector, paste the same prompts into v0.app yourself.
> **Data sent to v0:** only the public sample stories below — no keys, no personal data.

## Shared context (first message of every chat)

```
You are prototyping one screen of "Agentware", a Windows desktop AI-news reader.
One user reads a digest a few times a day; a background agent collects AI news from
Hacker News, GitHub, Hugging Face, lab blogs and Bluesky, merges duplicates, drops junk
and writes short English summaries.

Mode: reading and operating. Scannable, calm, restrained. No marketing look.
Window: compact floating window 400x680 (design this size first), light and dark theme
(provide a toggle in the prototype only; the real app follows Windows).

Hard rules:
- Text contrast >= 4.5:1 in both themes; visible focus ring on every control; keyboard
  reachable; icon-only buttons have aria-labels; never use color alone for meaning.
- One elevation style (border OR shadow), card radius 12px, no cards inside cards.
- No gradients, no glassmorphism, no emoji icons, no eyebrow text above headings,
  no icon tile above every heading. Use a real icon set (lucide).
- Numbers use tabular figures. Live text regions use aria-live="polite".
- Respect prefers-reduced-motion. Only the run progress strip animates.
- Use the sample data exactly; do not invent numbers.
Stack for the prototype: React + Tailwind + shadcn/ui, mock data in a local array.
```

## Sample data (paste as JSON)

```json
{
  "runState": {"state": "idle", "nextRunAt": "14:00", "lastRun": "13:00 · 362 items · 111 stories"},
  "stories": [
    {"id": 1, "label": "hot", "title": "Claude and I found a dwarf planet candidate", "intro": null,
     "pendingReason": "no API key set", "sources": ["Hacker News"], "fields": [], "ageHours": 5, "read": false, "saved": false},
    {"id": 2, "label": "hot", "title": "The End of Robot Learning and the Last Research Agenda", "intro": null,
     "pendingReason": "no API key set", "sources": ["Hacker News"], "fields": ["Robotics"], "ageHours": 7, "read": false, "saved": false},
    {"id": 3, "label": "hot", "title": "TrojanMaxxing: One-shotting VLM backdoors with weight-space programming", "intro": null,
     "pendingReason": "no API key set", "sources": ["Hacker News"], "fields": ["Multimodal"], "ageHours": 9, "read": true, "saved": false},
    {"id": 4, "label": "notable", "title": "Supercharging transformer residual connections", "intro": null,
     "pendingReason": "no API key set", "sources": ["Google Research", "Bluesky"], "fields": [], "ageHours": 30, "read": false, "saved": true},
    {"id": 5, "label": "notable", "title": "Crowdsourcing AI Agents to Solve P Equals NP", "intro": null,
     "pendingReason": "no API key set", "sources": ["Hacker News"], "fields": ["Agents"], "ageHours": 11, "read": false, "saved": false},
    {"id": 6, "label": "none", "title": "Inkling-2-Mini (6 quantized uploads merged)", "intro": null,
     "pendingReason": "no API key set", "sources": ["Hugging Face"], "fields": ["NLP"], "ageHours": 20, "read": false, "saved": false}
  ],
  "usage": "Gemini 0/450 today · Groq 0"
}
```

The summaries are pending in this sample on purpose: the pending state is the first thing a judge without keys sees, so it must look intentional, not broken.

## Prompt 1 — Feed

```
Screen: Feed (home). Header: app name, run state ("Next run 14:00" / while running a thin
progress strip with the step name and a "Stop run" button), "Run now" button, nav menu
(Feed, Glossary, Sources, Runs, Settings). Filter row: All / Unread / Saved, plus
Source, Topic and Field dropdowns; active filters as removable chips.
List: 6 story cards per page with label (Hot / Notable as text chips), title, intro or
the pending reason in muted text ("Summary pending: no API key set"), field chips,
"Seen in N sources", age, read/unread dot, saved icon. Pager at the bottom.
States to include via a dev toggle: no stories yet, all read, offline, kill switch on
(red banner "Stopped. No runs will start until you resume." + Resume).
```

## Prompt 2 — Run monitor (live monitoring + kill switch)

```
Screen: Run monitor. Shows one run live. Top: steps Collect → Process → Summarize →
Digest with the current one highlighted, elapsed time (tabular), a big "Stop run" button
(danger style, one click, no confirmation).
Collect section: rows for 20 sources with state ok / error / skipped, item count and a
readable message (e.g. "HTTP 404 - feed moved?", "Rate limited, retry at 14:32").
Process section: dropped by reason (off_topic 15, spam 4, hiring 1, course 1, ad 1),
merged 8, probation 221, stories 111.
Summarize section: done / pending, AI usage line.
Live log (aria-live polite): plain-language events like "Fetched Hacker News · 29 items ·
3.5 s", "Dropped 'Free course on LLMs' · course", "Merged GGUF upload into
org/Base-7B · entity key".
Simulate progress with a timer. After Stop: run ends "killed", banner with Resume.
```

## Prompt 3 — Story detail

```
Screen: Story detail for story 4 ("Supercharging transformer residual connections",
seen in Google Research and Bluesky). Show: label, English title, original title,
three sections Intro / What's new / What it's for (use this sample text, marked as
sample: "Sample summary — the real one comes from the summarizer."), field chips,
"Seen in 2 sources" list where each source has its own "Open" link, Save / Mark unread,
back button (Esc). Underline the glossary term "residual connections" and show a small
term card on click: "A shortcut that adds a layer's input to its output, which helps
very deep networks train." (status: auto).
Also show the pending variant: the reason instead of the three sections.
```

## After the prototypes

Claude screenshots each preview into `docs/ui/v0/` and writes a short comparison (what worked, what breaks the rules in UX-FLOWS §5). You pick the direction for Figma.
