# S08 — Desktop integration, packaging, docs, submission

> **Slug:** `s08-desktop` · **Type:** code + docs + you · **Priority:** must (T03–T05 at minimum) · **Depends on:** S05 (S07 optional)
> Master plan: [`../PLAN.md`](../PLAN.md)

## Goal
The agent behaves like a proper Windows background app — tray icon, notifications with buttons, start with Windows, one instance only, API keys in Windows Credential Manager — and a stranger can install and run it from the README in under 15 minutes. The hackathon submission is ready.

## Why it matters
- **Engineering (15%)**: permissions scoped, secrets out of files, docs a stranger can follow.
- **Demo (10%)**: a believable unattended run on a real Windows desktop.
- Hard rule: committed secrets disqualify; the judge must run it in < 15 minutes.

## Prerequisites
S05 merged. If S07 is merged, the tray's *Show* opens the window; otherwise *Show* opens `latest.md`.

## Inputs to read
- `docs/research_notes/English AI news digest research/windows_desktop_stack.md` (tray, toasts, AUMID, autostart, single instance, keyring, PyInstaller).
- `solution.txt` → "What to submit" (local).

## Design
| Area | Decision | Caveat |
|---|---|---|
| Tray | Depends on the S06 toolkit decision: `QSystemTrayIcon` (PySide6) or `pystray` in a daemon thread (pywebview). Menu: Show, Run now, Pause/Resume, Stop current run (kill switch), Open digest, Open traces folder, Quit | pystray has had no release since 2023 |
| Close to tray | window close hides; Quit exits | — |
| Toasts | Windows-Toasts 1.4 with a registered AUMID (`Agentware.AINewsDigest`) and activator; buttons *Open*, *Mark read*, *Save*; win11toast as fallback | activator untested in a frozen exe — test first |
| Autostart | HKCU `Software\Microsoft\Windows\CurrentVersion\Run` value with the quoted exe path; setting toggles it; respect `StartupApproved` | unsigned exe may trigger SmartScreen |
| Single instance | named mutex + local socket (or `QLocalServer`); a second launch tells the first to show its window and exits | — |
| Secrets | `keyring` with `WinVaultKeyring` set explicitly; one credential per provider (`gemini`, `groq`, `keenable`); `agentware keys set <provider>` / `test` / `clear` CLI (input hidden); env vars only as a dev fallback | ~1,280 chars per secret |
| Packaging | PyInstaller 6.22 one-folder, `--windowed`, no UPX, zipped release; plus `pip install -e .` path | AV false positives on one-file builds |

## Tasks

| ID | Task | Model | Wave | Owns |
|---|---|---|---|---|
| T01 | Tray + close-to-tray + single instance | sonnet | 1 | `desktop/tray.py`, `desktop/single_instance.py`, `tests/desktop/test_single_instance.py` |
| T02 | Toasts with buttons + AUMID registration + autostart | sonnet | 1 | `desktop/toasts.py`, `desktop/autostart.py`, `notify/toast.py`, `tests/desktop/test_autostart.py` |
| T03 | Keyring secrets + `keys` CLI; summarizer reads keys through it | sonnet | 1 | `secrets/**`, `tests/test_secrets.py` (and a one-line change in `summarize/router.py` agreed in the prompt) |
| T04 | PyInstaller spec + build script + smoke test of the built exe | sonnet | 2 | `packaging/**` |
| T05 | README (< 15 min), AGENT.md, SAFETY.md, `.env.example`, honest limits | sonnet (`docs-writer`) | 2 | `README.md`, `AGENT.md`, `SAFETY.md`, `.env.example` |
| T06 | 🧑 Demo video (≤ 3 min, one unattended run from trigger to result, kill switch shown) + submission form | you | 3 | — |

### Edge cases
- **T01:** Explorer restarts → tray icon comes back; second launch while the first is hung → after 5 s, the second shows an error instead of hanging.
- **T02:** toast button clicked after the app exited → app starts and applies the action; autostart toggled off removes the Run value; path with spaces quoted.
- **T03:** keyring unavailable (e.g. locked-down machine) → clear message, env-var fallback documented; `keys test` distinguishes invalid key, no network and quota used up.
- **T04:** built exe starts with no `.env`; data dir created on first run; exe path with spaces.
- **T05:** every command in the README is run on a clean user account and works as written.

### What SAFETY.md must cover (for the safety bonus)
- **Guardrails in code**: HTTP method allowlist, no links from model text, data dir write scope, notification caps.
- **Live monitoring**: `agentware watch` (and the UI status, if S07 shipped).
- **Kill switch**: tray *Stop current run* / `agentware stop`; cancels in-flight calls.
- **Audit trail**: `traces/*.jsonl` format and how to replay a run from it.
- Data sent off the machine: only public news text to Gemini/Groq (Gemini free-tier data may be used by Google) and public article URLs to Keenable. Keenable keyed usage is capped in code below the free 100,000 requests/month.
- README key table: Gemini (required for summaries, free), Groq (optional fallback, free), Keenable (optional — keyless mode works; key gives 100,000 free requests/month), GitHub and HF tokens (optional, higher limits).

## Definition of done
- [ ] On a clean Windows user account: README steps → running app in < 15 minutes (timed by you).
- [ ] Keys never appear in any file, trace or log (`grep` over `traces/`, data dir and repo).
- [ ] Toast button works in the built exe (or the fallback is documented).
- [ ] `RC all` passes; `git log -p` contains no secrets (guard hook + one manual check).
- [ ] Submission checklist in `solution.txt` "What to submit" all ticked.

## Demo checkpoint
Reboot → app starts in the tray → a scheduled run fires → a Hot toast appears → click *Open* → story shows → tray *Stop current run* during a run stops it.

## Human gates
- You create the Gemini/Groq keys and enter them with `agentware keys set` (Claude never sees them).
- Approve merge and the push of the release commit.
- You record the demo video and submit the form.

## Risks
| Risk | Mitigation |
|---|---|
| Windows-Toasts activator fails in the exe | test in T04 first; fall back to toasts without buttons |
| Antivirus flags the exe | one-folder, no UPX; `pip install` path in README |

## Out of scope
In-app key entry and first-run wizard (S11).

## Handoff
Submitted hackathon build. Roadmap sessions S09–S15 start from here.
