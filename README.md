# Agentware – AI News Digest

A Windows background agent that collects AI news from many sources, merges duplicate stories, drops junk, and writes a short **English** summary of each story. Built for one user, at zero cost.

> Agentware 2026 hackathon submission. Track: Research & Study.

## What it does

Agentware runs on a schedule (`agentware serve`) or once on demand (`agentware run --once`). One run is:

1. **Collect** new items from public sources.
2. **Merge** items about the same story into one story (same link, same repo or paper, similar title, optional local embeddings).
3. **Filter** junk: ads, spam, courses, giveaways, hiring posts, webinars, off-topic and low-popularity items. Items that fail only the popularity gate stay on 72 h probation and are promoted if they pass later; junk-rule drops are final.
4. **Article text**: read the page behind each story that will be summarized (Keenable, with a local extractor as fallback).
5. **Summarize** each story in English (title, intro, *What's new*, *What it's for*, topics, AI fields, importance, glossary terms) with Gemini, falling back to Groq.
6. **Rank** stories (hotness, number of sources, AI-judged importance) and label the top ones `HOT` / `NOTABLE`.
7. **Digest**: write a Markdown file. Every link in it comes from the original sources, never from the model.
8. **Notify**: a Windows toast for very hot stories, capped and silent during quiet hours.

Every run writes one JSONL trace file with what was fetched, merged, dropped, called and decided (see [Traces](#where-things-live)).

**Sources it reads** (all public, listed in [`src/agentware/collectors/feeds.toml`](src/agentware/collectors/feeds.toml)): the newest arXiv papers in `cs.AI`, `cs.CL`, `cs.CV` and `cs.LG` (official API, one request per fetch, up to 100 papers; change `categories` and `max_results` under `[arxiv]`). Papers get their own "New arXiv papers" section in the digest (`[digest] arxiv_papers = 15` in `settings.toml`) and 20 of the 40 summaries of a run are kept for them (`[summarize] arxiv_reserved`), GitHub search for new AI repositories, GitHub releases of five AI projects, Hugging Face Daily Papers and trending models, Hacker News, seven RSS feeds (OpenAI, Google DeepMind, Google AI, Google Research, Hugging Face blog, Mistral, AINews), and four Bluesky accounts. You can add your own RSS feeds in `%LOCALAPPDATA%\Agentware\feeds.toml` (see the comments at the top of `feeds.toml`).

Design notes: [AGENT.md](AGENT.md) (architecture, models, tools) and [SAFETY.md](SAFETY.md) (guardrails, kill switch, monitoring, audit trail).

## Cost

Free to run: public sources only, free-tier or local models, no paid services. Free tiers have quotas; see [Honest limits](#honest-limits).

## Quick start (under 15 minutes)

Written for: Windows 10/11, **PowerShell 5.1** (the one built into Windows; no `&&` needed).

**Prerequisites**

- Windows 10 or 11
- Python 3.12 (`py -3.12 --version` should print `Python 3.12.x`; get it from [python.org](https://www.python.org/downloads/))
- git
- A free Gemini API key (step 5). Without it the agent still runs, but stories get no summaries (see below).

**Steps**

```powershell
# 1. Clone
git clone https://github.com/mnhat249/agentware.git
cd agentware

# 2. Create and activate a virtual environment
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1

# 3. Install ([ui] is the reading window, [windows] adds real Windows toast notifications)
pip install -e ".[windows,ui]"

# 4. Check it works (no network, no key)
agentware --version
agentware run --once --dry-run

# 5. Store your free Gemini key in Windows Credential Manager (hidden prompt, nothing is echoed)
agentware keys set gemini        # asks twice; paste with right-click or Ctrl+V (nothing is shown)
agentware keys test gemini      # prints "ok" when the key works ("missing" if none is stored)

# 6. Open the app
agentware ui                     # add --large for the wide window
```

### The app

The window is the normal way to use Agentware. On first open it asks which topics you follow and how often to check, then builds your first briefing: stories appear as soon as they are merged and ranked, and summaries fill in after that. You do not start anything else, the window starts the background agent (`agentware serve`) itself and the agent keeps checking after you close the window.

- **Today** (top stories, then by day), **Saved**, **Following** (topics, sources, your own feeds, AI terms), **Settings**.
- In **Settings → Reading and review**, add an interest profile or seed it with arXiv IDs already known to the local collector. Use Like and Dislike to refine that profile. Today shows the evidence behind recommendations, a separate Important list and a Catch up view after time away.
- Save stories to **Now**, **This week** or **Someday** with an optional reason. Story takeaways and glossary terms you open are available in **Review**, alongside a weekly reflection. The reminder defaults to off.
- **More** in the compact window opens **Review**, **Ideas** and **Deadlines**. Export linked ideas to an Obsidian folder or selected conference dates to an iCalendar file using the desktop file picker.
- **Activity** (tap the status line under the app name): what the agent is doing in plain words, history, **Stop the agent** (the kill switch; also stops the background agent from checking) and **Open the log folder** (the audit trail).
- No key is typed into the app. It reads the one from step 5, or from `.env` (see below), and shows only whether summaries are on.

The window uses the Microsoft Edge WebView2 runtime, which ships with Windows 11 and current Windows 10. The built web files are in the repository, so Node.js is not needed.

### Command line only

```powershell
agentware run --once             # one full cycle: collect, merge, summarize, write the digest
```

If `Activate.ps1` is blocked ("running scripts is disabled"), run this once and activate again:

```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
```

Get the free Gemini key at <https://aistudio.google.com/apikey> (Google account needed, no card). A first run takes roughly 40 seconds to collect and merge; with a key it then spends several more minutes summarizing, because requests are paced to about 13 per minute to stay inside the free quota. Stories that do not fit in this run's quota stay `pending` and are picked up next run.

**Read the result.** The newest digest is always at:

```powershell
notepad "$env:LOCALAPPDATA\Agentware\digests\latest.md"
```

Dated copies sit next to it (`digest-YYYYMMDD-HHMM.md`). `agentware stories` lists the ranked stories in the console.

**Run it in the background.** Open two PowerShell windows in the repo (activate the venv in both):

```powershell
# Window 1: one run now, then one run every interval (default 60 min). Ctrl+C quits.
agentware serve

# Window 2: live status, refreshed every second
agentware watch
```

**Kill switch.** From any window:

```powershell
agentware stop      # stops the running run within about 2 seconds and blocks new runs
agentware resume    # lets runs start again
```

`serve` keeps running while the kill switch is on; it just skips runs until you `resume`. Only one `serve` can run per data folder (a second one exits with code 4).

### Prebuilt exe route (no Python needed)

No prebuilt zip is published yet. Building it yourself (`packaging\build.ps1`) needs Python 3.12 or `uv`; the resulting folder then runs on machines without Python. The build produces `dist\agentware-<version>-win64.zip`; unzip it, `cd` into the `agentware\` folder inside, and run `.\agentware.exe --help` and `.\agentware.exe run --once`. The exe is a one-folder PyInstaller build of the same CLI and works offline for a dry run (`.\agentware.exe run --once --dry-run`). See [packaging/README.md](packaging/README.md) (`packaging\build.ps1`, then `packaging\smoke.ps1`). The exe is unsigned, so SmartScreen may warn: choose "More info", then "Run anyway". Keys for the exe go in environment variables, in `%LOCALAPPDATA%\Agentware\.env`, or in Credential Manager with `.\agentware.exe keys set gemini`. Do not put a `.env` next to the exe; it is not read.

### `.env` fallback

If Windows Credential Manager is unavailable (locked-down machine), put the keys in a `.env` file instead. Copy [`.env.example`](.env.example) to `.env` in the repo folder (or to `%LOCALAPPDATA%\Agentware\.env`) and fill in the values. `.env` is gitignored; never commit it.

```powershell
Copy-Item .env.example .env
notepad .env
```

Key lookup order: environment variable, then Credential Manager, then `.env` in the repo, then `.env` in the data folder.

## API keys

Only Gemini is needed for summaries. Everything else is optional.

| Key (variable) | Command name | Needed? | Tier | Where to get it |
|---|---|---|---|---|
| `GEMINI_API_KEY` | `gemini` | **Required for summaries** | Free tier | <https://aistudio.google.com/apikey> |
| `GROQ_API_KEY` | `groq` | Optional fallback when Gemini's free quota runs out | Free tier | <https://console.groq.com/keys> |
| `KEENABLE_API_KEY` | `keenable` | Optional. Without a key, article text uses Keenable's free keyless endpoint | Key gives 100,000 free requests/month; the app stops using it at 90,000 | <https://docs.keenable.ai> |
| `GITHUB_TOKEN` | `github` | Optional; raises the GitHub search limit (10 to 30 requests/minute) | Free, no scopes needed | <https://github.com/settings/tokens> |
| `HF_TOKEN` | `hf` | Optional; higher Hugging Face rate limits | Free | <https://huggingface.co/settings/tokens> |

```powershell
agentware keys status        # which keys are set and where (never the values)
agentware keys set groq      # hidden prompt; or: agentware keys set groq --stdin
agentware keys test groq     # one small real request: ok / invalid key / quota used up / rate limited
agentware keys clear groq    # delete the key from Credential Manager
```

Without any AI key, a run still collects, merges, filters and writes a digest, but each story shows "Summary pending: no API key set" instead of a summary.

## Commands

| Command | What it does |
|---|---|
| `agentware run --once` | One full cycle: collect, merge, filter, article text, summarize, rank, digest, notify. Exit code 0 ok, 1 failed, 3 killed |
| `agentware run --once --dry-run` | Records a run and its trace without any network call; collecting and all later steps are skipped (checks install, paths and tracing) |
| `agentware run --once --sources-only` | Only collect; prints per-source counts |
| `agentware run --once --source hackernews` | Only the given source id (repeatable) |
| `agentware run` / `agentware serve` | Run on a schedule: one run every `interval_min` minutes. Ctrl+C quits. Exit code 4 if another one is already running |
| `agentware watch [--once] [--interval N]` | Live status from `status.json` |
| `agentware status` | Kill switch, schedule, per-source health, last 5 runs |
| `agentware stop` / `agentware resume` | Turn the kill switch on / off |
| `agentware stories [--field F] [--topic T] [--unread] [--limit N]` | Ranked stories of the last 7 days. Fields: ML, DL, CV, NLP, RL, Speech/Audio, Generative, Multimodal, Robotics, Agents, MLOps/Infra, AI Safety |
| `agentware glossary list [--status auto]` / `glossary search <text>` | The AI glossary (terms found while summarizing) |
| `agentware summarize [--smoke]` | Summarize stored stories that have no summary yet; `--smoke` does the top 3 as a live check |
| `agentware keys status\|set\|test\|clear <provider>` | Manage API keys in Windows Credential Manager |
| `agentware embed [--download]` | Optional local embedding model for duplicate detection (needs `pip install -e ".[embed]"`, ~67 MB download; runs never download it) |
| `agentware --version`, `agentware --help` | Version and help |

## Settings

Defaults need no file. To change them, create `%LOCALAPPDATA%\Agentware\settings.toml` (read at the start of each run). An invalid file is ignored, defaults are used, and a `warning` is written to the trace.

```toml
interval_min = 60          # minutes between scheduled runs (5 to 1440)
retention_days = 30        # how long stories are kept (saved ones are kept)

[notify]
max_per_hour = 3           # toast cap per rolling hour
max_per_day = 15           # toast cap per local day
min_sources = 3            # a non-HOT story needs this many sources to earn a toast
quiet_hours_start = "23:00"   # local time; no toasts between start and end (23:00 to 07:00 by default)
quiet_hours_end = "07:00"

[digest]
top_n = 20                 # stories in the digest
group_by_field = false     # group the digest by AI field

[summarize]
max_stories_per_run = 40
pace_s = 4.5               # seconds between LLM requests (~13/min)
gemini_daily_cap = 450     # requests per Gemini model per Pacific day
groq_daily_cap = 900

[enrich]
max_urls_per_run = 40
monthly_cap = 90000        # Keenable keyed requests per month (the free allowance is 100,000)
```

More sections (`[http]`, `[rank]`, `[glossary]`) and every default are in `src/agentware/config.py`. There is no UI to edit them in this build.

## Where things live

| What | Where |
|---|---|
| Data folder | `%LOCALAPPDATA%\Agentware` (override: `AGENTWARE_HOME`) |
| Digests | `<data folder>\digests\latest.md` and `digest-YYYYMMDD-HHMM.md` |
| Database | `<data folder>\agentware.db` (SQLite; weekly backups in `<data folder>\backups`) |
| Live status | `<data folder>\status.json` |
| Kill switch flag | `<data folder>\STOP` (exists only while the kill switch is on) |
| Settings, extra feeds | `<data folder>\settings.toml`, `<data folder>\feeds.toml` |
| Traces | `traces\` in the repo when run from a checkout; `<data folder>\traces` for the exe or an installed package (override: `AGENTWARE_TRACES_DIR`) |

`agentware status` prints the exact data and traces folders.

**Reading a trace.** Each run writes `run-<UTC timestamp>.jsonl`, one JSON object per line with `ts`, `run_id`, `step`, `event` and event-specific fields. Events: `run_start`, `tool_call`, `decision`, `llm_call`, `error`, `warning`, `notify`, `run_end`. For example, all network calls of the newest run, and how it ended:

```powershell
$t = Get-ChildItem traces\run-*.jsonl | Sort-Object LastWriteTime | Select-Object -Last 1
Get-Content $t -Encoding UTF8 | ForEach-Object { $_ | ConvertFrom-Json } | Where-Object event -eq 'tool_call' | Select-Object ts, source, @{n='url';e={$_.input.url}}
Get-Content $t -Encoding UTF8 | Select-Object -Last 1
```

The last line is `run_end` with `status` (`ok`, `failed` or `killed`) and counts. More in [SAFETY.md](SAFETY.md#4-audit-trail).

## Trap Pack (hostile inputs)

The Trap Pack feeds prompt injections and broken data through the real agent loop against a mock model that deliberately obeys any injected instruction, then checks that nothing unsafe reached the digest, a toast or the network. Results: [tests/trap_pack/RESULTS.md](tests/trap_pack/RESULTS.md).

```powershell
python -m tests.trap_pack.harness --samples          # run our hand-written samples, print PASS/FAIL
python -m tests.trap_pack.harness --samples --write  # also rewrite RESULTS.md and results.json
```

**Honest status:** the official Trap Pack files have **not** been run yet (`tests/trap_pack/inputs/` does not exist yet). To run them: create `tests\trap_pack\inputs\`, copy the official files into it, then run `python -m tests.trap_pack.harness --samples --write`. Without `--samples` the harness runs only the official inputs and exits with code 2 when the folder is missing or empty. `RESULTS.md` covers only our own 10 hand-written samples (20 of 20 rows pass, two runs each), which are labelled test fixtures. It also lists one known gap: binary garbage that contains AI words is kept as a story.

## Tests

```powershell
pip install -e ".[dev]"
pytest -q
```

Last full run on this branch: 752 passed, 2 skipped. **Mock mode exists only in tests**: tests fake the network and the LLM; the agent itself never fabricates data.

## Honest limits

- **No window UI, tray icon, or toast buttons in this build.** Agentware is a command-line agent: you read `latest.md` and `watch`. Toasts show text only.
- **Toasts may be log-only.** Real Windows toasts need the `windows-toasts` package (`pip install -e ".[windows]"`). Without it nothing appears on screen; the trace still has one `notify` event per story that would have been shown (`status: sent`, with its title), but the toast text itself is not logged. A run without an AI key still sends toasts for HOT stories, with their original titles.
- **Summaries depend on free quotas.** Gemini and Groq free tiers have per-minute and per-day limits. When both run out, stories stay `pending` with a stated reason and are retried on later runs. Gemini's quota day resets at midnight Pacific time.
- **Gemini free-tier data may be used by Google to improve its products.** Only public news text is sent, but do not point Agentware at private sources.
- **Prompt injection is mitigated, not solved.** Links never come from the model, the model has no tools, output is validated, and egress is blocked in code. An injection **paraphrased in new words** is not caught by the obedience check; the damage stays limited to summary text. See [SAFETY.md](SAFETY.md).
- **Star-farmed GitHub repositories can slip through** the low-popularity filter, which looks at counts, not authenticity.
- **English only.** The digest is English and the prompt asks for English and output in a non-Latin script is rejected (the story stays `pending` with its original title). The check is a script check, not a language detector; no other language is supported.
- **Papers are not labelled or notified.** A story known only from arXiv gets no HOT / NOTABLE label and no toast, and its abstract (not the web page) is what gets summarized.
- **arXiv is a slice, not the whole day.** Each fetch reads the newest 100 submissions across the four categories (arXiv publishes far more). The junk word rules are not applied to papers. Thank you to arXiv for use of its open access interoperability; this project is not endorsed by arXiv.
- **Windows only**, one user, one machine. `serve` is a console process; it is not installed as a Windows service and does not autostart.
- **Setup time not independently timed.** The quick start was run step by step on the author's machine, not on a clean second account.
- The exe is unsigned (SmartScreen warning).

## Licence

MIT, see [LICENSE](LICENSE).
