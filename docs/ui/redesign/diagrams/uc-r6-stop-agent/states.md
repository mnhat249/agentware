# UC-R6 — agent states as the reader sees them

```mermaid
stateDiagram-v2
  [*] --> Waiting: agent alive, idle
  Waiting --> Checking: schedule or Check now
  Checking --> Waiting: check finished
  Waiting --> Paused: Pause automatic checks
  Paused --> Waiting: Resume
  Waiting --> Stopped: Stop the agent (kill switch)
  Checking --> Stopped: Stop the agent, within about 2 s
  Stopped --> Waiting: Start the agent again
  Waiting --> NotResponding: no heartbeat for 2 min
  Checking --> NotResponding: no heartbeat for 2 min
  NotResponding --> Waiting: Restart it
```
