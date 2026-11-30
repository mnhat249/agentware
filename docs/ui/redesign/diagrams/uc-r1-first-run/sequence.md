# UC-R1 — sequence (window, bridge, agent)

```mermaid
sequenceDiagram
  participant UI as Window (React)
  participant BR as Bridge (pywebview js_api)
  participant SV as Agent (agentware serve)
  participant DB as Store (SQLite) + status.json
  UI->>BR: setup_state()
  BR-->>UI: done false, summaries on or off
  UI->>BR: finish_setup(topics, schedule, notify)
  BR->>DB: save settings, mark setup done
  BR->>SV: ensure_agent() starts serve if none alive
  BR->>DB: request a check (agent.run_now)
  loop every second
    UI->>BR: progress()
    BR->>DB: read status.json and trace
    BR-->>UI: plain sentence and counts
    UI->>BR: briefing()
    BR->>DB: ranked stories, summaries may be pending
    BR-->>UI: stories so far
  end
  SV->>DB: summaries written, run_end
  UI->>UI: open Today
```
