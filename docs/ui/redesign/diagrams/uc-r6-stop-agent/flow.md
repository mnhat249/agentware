# UC-R6 See what the agent is doing, and stop it — flow

```mermaid
graph TD
  T[Today status line] --> A[Activity]
  G[Gear menu] --> A
  A --> N[Now: plain progress]
  A --> L[Plain log]
  A --> H[History: time, new stories, problems]
  A --> S[Stop the agent, no confirmation]
  S --> X[Stopped: nothing runs until you start it again]
  X --> R[Start the agent again] --> A
  A --> F[Open the log folder: traces, audit trail]
  A --> Q{Agent responding?}
  Q -->|no| RS[The agent is not responding, Restart it] --> A
```
