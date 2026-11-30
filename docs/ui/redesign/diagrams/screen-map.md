# Screen map — redesigned reader app

```mermaid
graph TD
  classDef setup fill:#e8f0fe,stroke:#5b7cfa
  classDef main fill:#ffffff,stroke:#333
  classDef side fill:#f5f5f5,stroke:#999
  Welcome[Welcome]:::setup --> Topics[Pick topics]:::setup
  Welcome -->|Skip setup| First
  Topics --> Summ[Summaries status]:::setup --> Bg[Background and notifications]:::setup --> First[First briefing being prepared]:::setup
  First -->|first stories ranked| Today
  Today[Today]:::main --> Story[Story]:::main
  Story --> Term((Term popover)):::main
  Today --> Saved[Saved]:::main --> Story
  Today --> Following[Following: topics, sources, AI terms]:::main
  Today -->|status line| Activity[Activity: now, log, history, stop]:::side
  Today --> Settings[Settings]:::side
  Settings --> Advanced[Advanced: review terms, folders, run setup again]:::side
  Advanced -->|Run setup again| Welcome
```

Navigation: tab bar **Today · Saved · Following** + gear (**Activity**, **Settings**). Large window: the same items in a left rail; the story opens beside the list.
