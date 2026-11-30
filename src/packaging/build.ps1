# Build dist\agentware\agentware.exe (PyInstaller one-folder) and zip it.
# Usage: powershell -ExecutionPolicy Bypass -File src\packaging\build.ps1
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Push-Location -LiteralPath $Root
try {

function Fail([string]$msg) { Write-Host "BUILD FAILED: $msg"; exit 1 }
function Check([string]$what) { if ($LASTEXITCODE -ne 0) { Fail "$what (exit $LASTEXITCODE)" } }

$Venv = Join-Path $Root ".venv-build"
$Py = Join-Path $Venv "Scripts\python.exe"
$HaveUv = [bool](Get-Command uv -ErrorAction SilentlyContinue)
if (-not (Test-Path -LiteralPath $Py)) {
    if ($HaveUv) {
        & uv venv --python 3.12 $Venv
        Check "uv venv"
    } else {
        & py -3.12 -m venv $Venv
        Check "py -3.12 -m venv"
    }
}
if ($HaveUv) {
    & uv pip install --python $Py -e ".[build,windows,ui]"
} else {
    & $Py -m ensurepip --upgrade
    Check "ensurepip"
    & $Py -m pip install -e ".[build,windows,ui]"
}
Check "dependency install"

$Dist = Join-Path $Root "dist"
$Work = Join-Path $Root "build"
$sw = [Diagnostics.Stopwatch]::StartNew()
& $Py -m PyInstaller --noconfirm --clean --distpath $Dist --workpath $Work (Join-Path $PSScriptRoot "agentware.spec")
Check "pyinstaller"

$Folder = Join-Path $Dist "agentware"
if (-not (Test-Path -LiteralPath (Join-Path $Folder "agentware.exe"))) { Fail "agentware.exe missing" }
Copy-Item -LiteralPath (Join-Path $Root "README.md") -Destination $Folder
Copy-Item -LiteralPath (Join-Path $Root "LICENSE") -Destination $Folder
$Licenses = Join-Path $Folder "licenses"
New-Item -ItemType Directory -Path $Licenses -Force | Out-Null
Copy-Item -LiteralPath (Join-Path $Root "src\ui\web\src\sds\LICENSE") -Destination (Join-Path $Licenses "SDS-MIT.txt")
Copy-Item -LiteralPath (Join-Path $Root "src\ui\web\INTER-OFL.txt") -Destination $Licenses

$initText = Get-Content -LiteralPath (Join-Path $Root "src\agentware\__init__.py") -Raw
if ($initText -notmatch '__version__\s*=\s*"([^"]+)"') { Fail "cannot read version" }
$Version = $Matches[1]

$Zip = Join-Path $Dist "agentware-$Version-win64.zip"
if (Test-Path -LiteralPath $Zip) { Remove-Item -LiteralPath $Zip -Force }
Compress-Archive -LiteralPath $Folder -DestinationPath $Zip
if (-not (Test-Path -LiteralPath $Zip)) { Fail "zip not created" }

$bytes = (Get-ChildItem -LiteralPath $Folder -Recurse -File | Measure-Object -Property Length -Sum).Sum
Write-Host ("Folder: {0} ({1:N1} MB)" -f $Folder, ($bytes / 1MB))
Write-Host ("Zip:    {0} ({1:N1} MB)" -f $Zip, ((Get-Item -LiteralPath $Zip).Length / 1MB))
Write-Host ("Built in {0:N0} s" -f $sw.Elapsed.TotalSeconds)
} finally {
    Pop-Location -ErrorAction SilentlyContinue
}
exit 0
