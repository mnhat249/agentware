# Flows, states and sequences for the key use cases

Mermaid; about 15 nodes per diagram. Use-case ids refer to [`../use-cases.md`](../use-cases.md).

## UC-001 First run — flow

```mermaid
graph TD
    A[App starts] --> B{Data dir exists<br/>and onboarded?}
    B -->|yes| F[Feed]
    B -->|no| W[Welcome: what it does]
    W --> D[What leaves this machine]
    D --> K{Keys}
    K -->|Gemini set| R[Start first run]
    K -->|missing| H[How to add a key] --> K
    K -->|Skip| R
    R --> M[Run monitor - live]
    M --> E{Run result}
    E -->|ok| F
    E -->|offline| O[Feed: offline state<br/>Try again] --> M
    E -->|killed| S[Kill switch banner] --> F
```

## UC-002 / UC-003 Read — flow

```mermaid
graph TD
    F[Feed page 1] --> C{Story has summary?}
    C -->|yes| T[English title + intro + fields]
    C -->|no| P[Original title + reason]
    T --> O[Open story]
    P --> O
    O --> D[Detail: intro · What's new · What it's for]
    D --> S[Seen in N sources]
    S --> L[Open original - browser]
    D --> G[Term link] --> TD[Term detail]
    D --> SV[Save / Mark unread]
    D -->|Esc / back| F
    F --> N[Next page]
    F --> E{Nothing left?}
    E -->|all read| U[You're up to date<br/>next run at 14:00]
```

## UC-005 / UC-006 Run monitor and kill switch — flow

```mermaid
graph TD
    RN[Run now] --> Q{Run active?}
    Q -->|yes| MON
    Q -->|no| ST[Start run] --> MON[Run monitor]
    MON --> C1[Collect: source rows<br/>ok / error / skipped]
    C1 --> C2[Process: dropped by reason · merged]
    C2 --> C3[Summarize: done / pending · AI usage]
    C3 --> C4[Digest + toasts]
    C4 --> END[Summary card → Open feed]
    MON -->|Stop| KS[Kill switch on]
    KS --> X[Cancel in-flight calls<br/>run = killed within 2 s]
    X --> BAN[Banner: no runs will start]
    BAN -->|Resume| IDLE[Idle: next run time]
    CLI[agentware stop - CLI] --> KS
    TR[Tray: Stop current run] --> KS
```

## Run lifecycle — states (drives the header, tray icon and monitor)

```mermaid
stateDiagram-v2
    [*] --> Idle
    Idle --> Running: Run now / schedule
    Running --> Running: step changes (collect, process, summarize, digest)
    Running --> Idle: finished ok
    Running --> Failed: unhandled error
    Failed --> Idle: next schedule
    Running --> Stopped: Stop (kill switch)
    Idle --> Stopped: Stop
    Stopped --> Idle: Resume
    Idle --> Paused: Pause schedule
    Paused --> Idle: Resume schedule
```

## Story summary — states (drives the card and the detail)

```mermaid
stateDiagram-v2
    [*] --> NoSummary: new story
    NoSummary --> Pending: queued (reason shown)
    Pending --> Done: summary passed checks
    Pending --> Pending: no key / daily limit / rate limit
    Pending --> Failed: blocked by safety filter
    Done --> [*]
    Failed --> [*]
```

## UC-005 Run now and Stop — sequence (UI ↔ app API ↔ agent)

```mermaid
sequenceDiagram
    participant UI
    participant API as app/ (S06 service API)
    participant DB as store (settings table)
    participant S as serve scheduler (S05)
    participant R as runner (S05)
    participant FS as data dir (status.json, STOP)
    participant T as traces/*.jsonl
    UI->>API: run_now()
    API->>DB: agent.run_now = 1
    S->>DB: tick (every 30 s) reads run_now
    S->>R: run("run_now") - one at a time
    R->>FS: StatusTrace writes status.json
    R->>T: append events
    loop every 1 s while running
        UI->>API: run_status()
        API->>FS: read status.json (stale after 120 s)
        UI->>API: run_progress(run_id, after=n)
        API->>T: read new lines → source rows, drops, merges, log
    end
    UI->>API: stop()
    API->>FS: create STOP
    R-->>R: watcher sees STOP, closes HTTP client
    R->>T: error KillSwitchTriggered, run_end killed
    UI->>API: run_status() → state killed
    UI->>API: resume() → remove STOP
    S-->>S: next tick clears its in-process event
```

## UC-007 Hot story toast — flow

```mermaid
graph TD
    H[Run finds a Hot story<br/>or ≥ 3 sources] --> N{Notified before?}
    N -->|yes| Z[No toast]
    N -->|no| Q{Quiet hours?}
    Q -->|yes| Z
    Q -->|no| B{Under 3/h and 15/day?}
    B -->|no| SUM[One summary toast: N more hot stories]
    B -->|yes| TO[Toast: label · title · seen in N]
    TO -->|Open| D[Story detail]
    TO -->|Mark read| MR[Read, no window]
    TO -->|Save| SV[Saved, no window]
    SUM -->|Open| F[Feed filtered: Hot]
```

## UC-009 Glossary review — flow

```mermaid
graph TD
    G[Glossary] --> S[Search - typos ok]
    S --> R{Results?}
    R -->|yes| TD[Term detail: definition · fields · stories]
    R -->|no| NM[No term found + nearest]
    G --> RV[Review tab · badge: new this week]
    RV --> A[Approve] --> CUR[status approved]
    RV --> E[Edit definition] --> CUR
    RV --> X[Reject] --> GONE[never re-added]
    TD --> ST[Story that uses it] --> D[Story detail]
```
