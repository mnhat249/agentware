# UC-R2 — sequence

```mermaid
sequenceDiagram
  participant UI as Window
  participant BR as Bridge
  participant DB as Store
  UI->>BR: briefing(topic, before)
  BR->>DB: stories of the last 7 days by day, top 3 of today first
  BR-->>UI: status, top, days, next cursor
  UI->>BR: open_story(id)
  BR->>DB: story, summary, sources, term spans; mark read
  BR-->>UI: story
  UI->>BR: term(id)
  BR-->>UI: short meaning
  UI->>BR: open_link(id, url)
  BR->>BR: only a link of this story opens in the browser
```
