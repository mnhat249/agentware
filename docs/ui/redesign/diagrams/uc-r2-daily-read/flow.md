# UC-R2 Read today's briefing — flow

```mermaid
graph TD
  classDef decision fill:#fff7e0,stroke:#c90
  O[Open app, tray or notification] --> T[Today: status line, Top stories, Earlier today, Yesterday]
  T --> K{Summaries on?}:::decision
  K -->|no| L[One line: Summaries are off]
  T --> C[Tap a topic chip] --> E{Stories?}:::decision
  E -->|none| NE[No stories in this topic, Show all topics]
  E -->|yes| T
  T --> M[Show more: older days]
  T --> S[Open story] --> P[Story: what is new, why it matters, terms, sources]
  P --> TP((Tap a term: popover))
  P --> OO[Open original in the browser]
  P --> SV[Save]
  P -->|back| T
  T --> U{All read?}:::decision
  U -->|yes| UP[You are up to date, next check time]
```
