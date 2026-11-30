# UC-R1 First open and setup — flow

```mermaid
graph TD
  classDef decision fill:#fff7e0,stroke:#c90
  A[Open app] --> B{Setup done?}:::decision
  B -->|yes| T[Today]
  B -->|no| W[Welcome]
  W -->|Set up| P[Pick topics]
  W -->|Skip setup| D[Defaults: all topics, hourly, notify top stories]
  P --> S{Key configured?}:::decision
  S -->|yes| S1[Summaries are on, next]
  S -->|no| S2[Summaries are off, Continue]
  S1 --> G[Background and notifications]
  S2 --> G
  D --> F
  G -->|Start my first briefing| F[First briefing: agent starts, plain progress]
  F --> N{Online?}:::decision
  N -->|no| O[No internet, Try again; Today empty with the same line]
  N -->|yes| R[Stories appear as soon as ranked]
  R -->|check finished| T
  F -->|Stop| K[Agent stopped, Today shows what was collected]
```
