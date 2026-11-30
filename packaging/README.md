# Windows exe build (PyInstaller)

Builds `dist\agentware\agentware.exe`, a one-folder build of the `agentware` CLI for judges
and users who do not have Python 3.12. The main install route stays `pip install -e .`
(see the top-level README); the exe is a convenience.

## Prerequisites

- Windows 10/11, PowerShell 5.1
- `uv` (preferred) or the Python launcher with Python 3.12 (`py -3.12`)
- Internet access for the first build only (installs dependencies into `.venv-build`)

## Build and smoke test

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build.ps1
powershell -ExecutionPolicy Bypass -File packaging\smoke.ps1
```

`build.ps1` creates `.venv-build`, installs `.[build,windows]`, runs PyInstaller with
`packaging\agentware.spec`, and zips the folder to `dist\agentware-<version>-win64.zip`
(version read from `src\agentware\__init__.py`). It exits non-zero on any failure.

`smoke.ps1 [-Exe path]` runs the built exe offline (no network, no keys) against a temp
folder with a space in its name and prints `PASS <step>` / `FAIL <step>: <reason>`. Its exit
code is the number of failed steps. It covers `--version`, `--help`, a dry run with trace
checks, `status`, `watch --once`, `stories`, the `stop` / `resume` kill switch, and the
data dir plus SQLite database.

## Using the exe

1. Unzip `agentware-<version>-win64.zip` anywhere (the whole folder is needed).
2. Open a console in the unzipped `agentware` folder.
3. Run `.\agentware.exe --help`, then for example `.\agentware.exe run --once`.

API keys go in environment variables, in `%LOCALAPPDATA%\Agentware\.env`, or (once the keys
command lands) Windows Credential Manager via `agentware keys set gemini`. Do NOT put a
`.env` next to the exe: the frozen exe does not read it. Data, digests and traces live under
`%LOCALAPPDATA%\Agentware`.

## Design notes

- **One-folder, no UPX.** One-file exes unpack to a temp dir on every start (slow) and
  UPX-packed binaries are a common antivirus false-positive trigger. A plain folder avoids both.
- **Frozen paths.** Inside the exe `repo_root()` is `None`, so traces default to
  `%LOCALAPPDATA%\Agentware\traces`. `AGENTWARE_HOME` and `AGENTWARE_TRACES_DIR` still override.
- `fastembed` / `onnxruntime` are excluded (large, optional); dedup falls back to the
  non-embedding layers.
- **SmartScreen.** The exe is unsigned, so Windows may show "Windows protected your PC /
  unknown publisher". Choose "More info" then "Run anyway", or use `pip install -e .`.
- `build/`, `dist/` and `.venv-build/` are never committed.
