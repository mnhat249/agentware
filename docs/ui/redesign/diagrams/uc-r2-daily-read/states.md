# UC-R2 — states of Today

```mermaid
stateDiagram-v2
  [*] --> Loading
  Loading --> Briefing: stories
  Loading --> Empty: no stories yet
  Briefing --> Filtered: topic chip
  Filtered --> NoMatch: 0 stories
  NoMatch --> Briefing: Show all topics
  Filtered --> Briefing: clear chip
  Briefing --> UpToDate: every story read
  Briefing --> Updating: a check is running
  Updating --> Briefing: new stories merged in place
  Briefing --> Offline: last check offline
  Briefing --> Stopped: agent stopped
```
