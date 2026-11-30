# UC-R1 — states of the first briefing

```mermaid
stateDiagram-v2
  [*] --> Starting: Start my first briefing
  Starting --> Checking: agent alive
  Starting --> AgentFailed: not alive after 15 s
  AgentFailed --> Starting: Try again
  Checking --> Merging: step pipeline
  Merging --> StoriesVisible: ranked stories readable
  StoriesVisible --> Summarizing: key on
  StoriesVisible --> Done: no key
  Summarizing --> Done: check finished
  Checking --> Offline: every source failed
  Offline --> Checking: Try again
  Checking --> Stopped: Stop (kill switch)
  Summarizing --> Stopped: Stop (kill switch)
  Stopped --> Checking: Start the agent again
  Done --> [*]: open Today
```
