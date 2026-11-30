# Screen map (whole app)

Every screen and how you get between them. Paste the block into Figma's FigJam (or let the Figma MCP `generate_diagram` draw it) to start the flow page.

```mermaid
graph TD
    classDef os fill:#eef,stroke:#88a
    classDef screen fill:#f5f5f5,stroke:#666
    classDef overlay fill:#fff7e6,stroke:#c90

    Tray[Tray menu]:::os
    Toast[Hot story toast]:::os
    Onb[Onboarding<br/>welcome · data · keys]:::screen
    Feed[Feed<br/>6 stories per page]:::screen
    Detail[Story detail<br/>summary · seen in · terms]:::screen
    Mon[Run monitor<br/>live steps · log · Stop]:::screen
    Runs[Runs<br/>history]:::screen
    Trace[Run timeline<br/>trace events]:::screen
    Src[Sources<br/>health · add feed]:::screen
    Glos[Glossary<br/>search · review]:::screen
    Term[Term detail]:::screen
    Set[Settings]:::screen
    Kill[[Kill switch banner<br/>Resume]]:::overlay

    Tray -->|Show| Feed
    Tray -->|Run now| Mon
    Tray -->|Stop current run| Kill
    Toast -->|Open| Detail

    Onb -->|Start first run| Mon
    Mon -->|Run finished: Open feed| Feed
    Mon -->|Stop| Kill
    Kill -->|Resume| Feed

    Feed -->|open story| Detail
    Detail -->|back| Feed
    Detail -->|term link| Term
    Feed -->|Run now| Mon
    Feed -->|nav| Glos
    Feed -->|nav| Src
    Feed -->|nav| Runs
    Feed -->|nav| Set

    Glos --> Term
    Term -->|story that uses it| Detail
    Runs --> Trace
    Trace -->|story id| Detail
    Src -->|nav| Feed
    Set -->|key help| Onb
```

## Navigation model (proposal for Figma, not a layout decision)

| Element | Where | Notes |
|---|---|---|
| Primary nav | 5 destinations: **Feed**, **Glossary**, **Sources**, **Runs**, **Settings** | Compact window: icon menu in the header. Large window: left rail. Feed is home. |
| Run state | Always visible in the header | Idle: next run time · Running: step + progress + **Stop** · Stopped: red dot + **Resume** |
| Back | Detail and Term have a back button and `Esc` | Deep links: `story/<id>`, `term/<id>`, `run/<id>` (for toasts) |
| Overlays | Kill switch banner, inline system-state banners | No modal for anything that does not need an interruption |
| OS surfaces | Tray menu, toast | Same verbs as in the app (Run now, Stop current run, Open) |
