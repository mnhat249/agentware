# UC-R6 — sequence

```mermaid
sequenceDiagram
  participant UI as Window
  participant BR as Bridge
  participant KS as Kill switch (STOP file)
  participant SV as Agent
  UI->>BR: stop_agent()
  BR->>KS: stop
  SV->>KS: checked between steps and inside tools
  SV-->>SV: run ends as killed, trace written
  BR-->>UI: state stopped
  UI->>BR: start_agent_again()
  BR->>KS: resume
  BR->>SV: ensure_agent()
  BR-->>UI: state waiting
```
