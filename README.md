# Agentware

Agentware is a Windows desktop reader and background agent for AI news and research. It collects public stories and arXiv papers, merges duplicates, filters junk and writes an English briefing with links to the original sources. The app runs with or without an AI provider key.

## Quick start

Use Windows 10 or 11 with Python 3.12 and the Microsoft Edge WebView2 Runtime. On Windows PowerShell, run these commands from a fresh checkout.

```powershell
git clone --branch main https://github.com/mnhat249/agentware.git
Set-Location agentware
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[ui,windows]"
.\.venv\Scripts\agentware.exe run --once --dry-run
.\.venv\Scripts\agentware.exe ui
```

Use `ui --large` for the wider window. The checkout includes the compiled interface, so Node.js is only needed when rebuilding the UI. For command-line use, install with `python -m pip install -e .` and run `agentware run --once`. The `windows` extra enables desktop toasts.

## Reading and research

- **Today** shows ranked stories by day and has a separate list of important stories. Create interest profiles under **Settings → Reading and review**, add optional arXiv seed papers and use Like or Dislike to refine your briefing. Catch up shows unread stories from while you were away.
- **Saved** groups stories into Now, This week and Someday. Add a short note about why you saved each one.
- **Threads** organizes research by keywords and arXiv seed papers. Build a related-work board, compare two to four papers with available metadata, and export citations as BibTeX. Paper details show source links and abstract-backed quotes when available.
- **Review** combines your takeaways and the glossary terms you open, with up to five review cards per day and a weekly reflection.
- **Ideas** links notes to stories and exports them to Obsidian. **Deadlines** shows conference submission dates from CCFDDL and exports selected events as `.ics`. Both screens are under **More** in the compact window.
- **Following** manages topics, sources and the glossary. **Activity** shows what each source brought in, recent runs and the kill switch.

Bundled sources include arXiv, Hugging Face, GitHub, Hacker News, Bluesky and RSS. Add personal RSS feeds from **Following**, or edit `feeds.toml` in your data folder. [Bundled source configuration](src/agentware/collectors/feeds.toml)

## Optional summaries and API keys

The app collects, ranks and writes a digest without keys. Configure Gemini or Groq for English summaries. Agentware stores keys entered through the CLI in Windows Credential Manager.

```powershell
.\.venv\Scripts\agentware.exe keys set gemini
.\.venv\Scripts\agentware.exe keys test gemini
```

For summaries, obtain a Gemini or Groq key. Optional Keenable, GitHub and Hugging Face credentials use the provider names `keenable`, `github` and `hf`. [Google AI Studio](https://aistudio.google.com/apikey) · [Groq Console](https://console.groq.com/keys)

If Credential Manager is unavailable, use an environment variable or a private `.env` file in the checkout or data folder. The recognized variables are `GEMINI_API_KEY`, `GROQ_API_KEY`, `KEENABLE_API_KEY`, `GITHUB_TOKEN`, `HF_TOKEN` and `SEMANTIC_SCHOLAR_API_KEY`. The Semantic Scholar key is optional and helps when the public API limits access to paper metadata. Keep that file out of Git. Packaged executables read the data folder’s `.env`.

## Commands and data

| Command | Use |
|---|---|
| `agentware run --once` | Collect, summarize and write a digest |
| `agentware run --once --dry-run` | Check install and tracing without network access |
| `agentware serve` | Run checks in the background at the configured interval |
| `agentware status` or `agentware watch` | Inspect agent and source status |
| `agentware stop` or `agentware resume` | Activate or clear the kill switch |
| `agentware stories` | List ranked stories in the terminal |
| `agentware --help` | List commands and options |

The desktop app starts the background agent when needed. Closing the reader leaves checks running. Use **Activity → Stop the agent** or `agentware stop` to stop them.

Data lives in `%LOCALAPPDATA%\Agentware` by default. Override it with `AGENTWARE_HOME`. The folder contains `agentware.db`, backups, optional `settings.toml` and `feeds.toml`, and `digests\latest.md`. JSONL traces go to `traces\` in a source checkout or to the data folder for an installed build. Set `AGENTWARE_TRACES_DIR` to choose another location.

Profiles, reading history, takeaways and ideas stay local. Enabling summaries sends public story text to the configured model provider. Exporting ideas or calendar events opens a desktop picker for the destination.

## Build and package

After changing the React source, rebuild the compiled desktop assets with Node.js and npm.

```powershell
Push-Location ui\web
npm ci
npm run typecheck
npm run build
Pop-Location
```

On Windows, build and smoke-test a standalone PyInstaller distribution from the repository root.

```powershell
.\packaging\build.ps1
.\packaging\smoke.ps1 -Exe .\dist\agentware\agentware.exe
```

The ZIP is written to `dist\agentware-<version>-win64.zip`. Extract the entire folder and run `.\agentware.exe ui` inside it.

## Licenses

Agentware is released under the MIT License. The vendored Simple Design System is also MIT licensed. The bundled Inter font uses the SIL Open Font License 1.1.

### Agentware

```text
MIT License

Copyright (c) 2026 mnhat249

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

### Simple Design System

```text
MIT License

Copyright (c) 2024 Figma

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

### Inter font

```text
Copyright 2016 The Inter Project Authors (https://github.com/rsms/inter) Inter-Italic[opsz,wght].ttf: Copyright 2016 The Inter Project Authors (https://github.com/rsms/inter)

This Font Software is licensed under the SIL Open Font License, Version 1.1.
This license is copied below, and is also available with a FAQ at:
http://scripts.sil.org/OFL


-----------------------------------------------------------
SIL OPEN FONT LICENSE Version 1.1 - 26 February 2007
-----------------------------------------------------------

PREAMBLE
The goals of the Open Font License (OFL) are to stimulate worldwide
development of collaborative font projects, to support the font creation
efforts of academic and linguistic communities, and to provide a free and
open framework in which fonts may be shared and improved in partnership
with others.

The OFL allows the licensed fonts to be used, studied, modified and
redistributed freely as long as they are not sold by themselves. The
fonts, including any derivative works, can be bundled, embedded,
redistributed and/or sold with any software provided that any reserved
names are not used by derivative works. The fonts and derivatives,
however, cannot be released under any other type of license. The
requirement for fonts to remain under this license does not apply
to any document created using the fonts or their derivatives.

DEFINITIONS
"Font Software" refers to the set of files released by the Copyright
Holder(s) under this license and clearly marked as such. This may
include source files, build scripts and documentation.

"Reserved Font Name" refers to any names specified as such after the
copyright statement(s).

"Original Version" refers to the collection of Font Software components as
distributed by the Copyright Holder(s).

"Modified Version" refers to any derivative made by adding to, deleting,
or substituting -- in part or in whole -- any of the components of the
Original Version, by changing formats or by porting the Font Software to a
new environment.

"Author" refers to any designer, engineer, programmer, technical
writer or other person who contributed to the Font Software.

PERMISSION & CONDITIONS
Permission is hereby granted, free of charge, to any person obtaining
a copy of the Font Software, to use, study, copy, merge, embed, modify,
redistribute, and sell modified and unmodified copies of the Font
Software, subject to the following conditions:

1) Neither the Font Software nor any of its individual components,
in Original or Modified Versions, may be sold by itself.

2) Original or Modified Versions of the Font Software may be bundled,
redistributed and/or sold with any software, provided that each copy
contains the above copyright notice and this license. These can be
included either as stand-alone text files, human-readable headers or
in the appropriate machine-readable metadata fields within text or
binary files as long as those fields can be easily viewed by the user.

3) No Modified Version of the Font Software may use the Reserved Font
Name(s) unless explicit written permission is granted by the corresponding
Copyright Holder. This restriction only applies to the primary font name as
presented to the users.

4) The name(s) of the Copyright Holder(s) or the Author(s) of the Font
Software shall not be used to promote, endorse or advertise any
Modified Version, except to acknowledge the contribution(s) of the
Copyright Holder(s) and the Author(s) or with their explicit written
permission.

5) The Font Software, modified or unmodified, in part or in whole,
must be distributed entirely under this license, and must not be
distributed under any other license. The requirement for fonts to
remain under this license does not apply to any document created
using the Font Software.

TERMINATION
This license becomes null and void if any of the above conditions are
not met.

DISCLAIMER
THE FONT SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,
EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO ANY WARRANTIES OF
MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT
OF COPYRIGHT, PATENT, TRADEMARK, OR OTHER RIGHT. IN NO EVENT SHALL THE
COPYRIGHT HOLDER BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY,
INCLUDING ANY GENERAL, SPECIAL, INDIRECT, INCIDENTAL, OR CONSEQUENTIAL
DAMAGES, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING
FROM, OUT OF THE USE OR INABILITY TO USE THE FONT SOFTWARE OR FROM
OTHER DEALINGS IN THE FONT SOFTWARE.
```
