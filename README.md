# Agentware

Agentware is a Windows desktop reader and background agent for AI news and research. It collects public stories and arXiv papers, merges duplicates, filters low-quality items, and writes a ranked English briefing with links to the original sources. The desktop reader connects that briefing to research threads, a reading queue, spaced review, notes, and conference deadlines.

Agentware is submitted in the **Research & Study** track.

## Install and run

Use Windows 10 or 11, Python 3.12 or newer, and Microsoft Edge WebView2 Runtime. Run these commands in PowerShell.

```powershell
git clone --branch main https://github.com/mnhat249/agentware.git
Set-Location agentware
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[ui,windows]"
.\.venv\Scripts\agentware.exe run --once
.\.venv\Scripts\agentware.exe ui
```

`run --once` fetches public data and writes the digest. For an offline installation check, use `run --once --dry-run`. The desktop app starts scheduled checks when needed and can stay open alongside the command line. Add `--large` to `ui` for the wider layout. The compiled interface is included in the checkout, so Node.js is only needed for UI development. Install without extras for CLI use. The `windows` extra enables Windows notifications.

## What it does

- **Collect and brief.** The agent reads sources such as arXiv, Hugging Face, GitHub, Hacker News, Bluesky, and RSS. It produces a local digest and shows source counts and run history in Activity. Add an RSS feed in Following or in the user feed configuration.
- **Read and personalize.** Today shows ranked stories and important items. Interest profiles, Like and Dislike, and arXiv seed papers shape the briefing. Save stories with a reason and group them under Now, This week, or Someday. Catch up groups unread items from when the reader was away.
- **Organize research.** Create threads with keywords and seed papers. Inspect available paper details and source links, record claims on a related-work board, compare two to four papers, and export BibTeX. Generated paper claims appear with supporting abstract quotes when available.
- **Review and plan.** Record takeaways, review due cards, and write a weekly reflection. Link ideas to stories and export Markdown to Obsidian. Select conference dates from CCFDDL and export them as `.ics`.
- **Control the agent.** Activity shows the outcome of checks. Use its stop control or run `agentware stop` to set the kill switch, and `agentware resume` to clear it. Closing the reader leaves the background process running.

[Bundled source configuration](src/agentware/collectors/feeds.toml)

## Keys and local data

Public collection and digest writing work without keys. Configure Gemini or Groq for generated summaries and paper analysis. Semantic Scholar, GitHub, Hugging Face, and Keenable credentials are optional. The CLI stores supported credentials in Windows Credential Manager.

```powershell
.\.venv\Scripts\agentware.exe keys set gemini
.\.venv\Scripts\agentware.exe keys status
```

See [the environment template](.env.example) for the variable names and lookup order. Store secrets in the process environment, Credential Manager, or a private `.env`. For an installed package or packaged executable, put the `.env` in the data folder.

| Command | Use |
|---|---|
| `agentware run --once` | Fetch sources and write the latest digest |
| `agentware run --once --dry-run` | Check setup and trace output offline |
| `agentware serve` | Run scheduled checks in the background |
| `agentware status` or `agentware watch` | Inspect agent state |
| `agentware stop` or `agentware resume` | Set or clear the kill switch |
| `agentware stories` | List ranked stories in the terminal |

The data folder defaults to `%LOCALAPPDATA%\Agentware`. Set `AGENTWARE_HOME` to use another folder. SQLite, settings, backups, and `digests\latest.md` stay there. Traces are stored in `traces\` for a source checkout and in the data folder for an installed build, with `AGENTWARE_TRACES_DIR` as an override.

## Limitations

- The desktop window, notifications, and Credential Manager integration target Windows. The packaged executable is unsigned.
- Public feeds and APIs can return fewer results, fail, or impose rate limits. Paper details, comparisons, and reference exports depend on the metadata available for each paper. Conference dates should be checked against the organizers' websites.
- Agentware writes its briefing in English. Generated summaries and paper analysis depend on model access and send public source text to the configured model provider.
- Data and user preferences are stored locally for one user. The app does not synchronize reading history or notes across devices.

## Development and verification

Run the Python tests from the repository root.

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dev,ui,windows]"
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m tests.trap_pack.harness --samples
```

The Trap Pack report covers the repository's sample inputs. Official inputs must be supplied separately in `tests/trap_pack/inputs/`. Live run logs include the end-to-end demo from an empty sandbox. [Trap Pack results](tests/trap_pack/RESULTS.md) · [Run traces](traces/README.md)

Rebuild the desktop interface and run browser checks with Node.js, npm, and Microsoft Edge.

```powershell
npm --prefix src/ui/web ci
npm --prefix src/ui/web run typecheck
npm --prefix src/ui/web run build
npm --prefix tests/web ci
npm --prefix tests/web test
```

Build and verify the standalone Windows package.

```powershell
.\src\packaging\build.ps1
.\src\packaging\smoke.ps1 -Exe .\dist\agentware\agentware.exe
```

The build writes `dist\agentware-<version>-win64.zip`. Extract the whole folder and run `.\agentware.exe ui` inside it.

## License

Agentware is licensed under the [MIT License](LICENSE). The vendored Simple Design System uses the [MIT License](src/ui/web/src/sds/LICENSE). The bundled Inter font uses the [SIL Open Font License 1.1](src/ui/web/INTER-OFL.txt).
