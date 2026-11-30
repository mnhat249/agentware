# Offline smoke test of the built exe. Exit code = number of failed steps.
# Usage: powershell -ExecutionPolicy Bypass -File packaging\smoke.ps1 [-Exe dist\agentware\agentware.exe]
param([string]$Exe = "dist\agentware\agentware.exe")
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot
if (Test-Path -LiteralPath $Exe) { $Exe = (Resolve-Path -LiteralPath $Exe).Path }
$script:Failed = 0

# A step body returns nothing on success, or a failure reason string.
function Step([string]$name, [scriptblock]$body) {
    try {
        $err = & $body
    } catch {
        $err = "exception: $($_.Exception.Message)"
    }
    if ($err) { Write-Host "FAIL ${name}: $err"; $script:Failed++ } else { Write-Host "PASS $name" }
}

# Runs the exe; returns a hashtable with Code and Out.
function Quote-Arg([string]$a) { if ($a -match '\s') { return '"' + $a + '"' } else { return $a } }

function Run-Exe([string[]]$CliArgs) {
    $outFile = Join-Path $Tmp "stdout.txt"
    $errFile = Join-Path $Tmp "stderr.txt"
    $argLine = ($CliArgs | ForEach-Object { Quote-Arg $_ }) -join " "
    $p = Start-Process -FilePath $Exe -ArgumentList $argLine -PassThru -NoNewWindow `
        -RedirectStandardOutput $outFile -RedirectStandardError $errFile
    $null = $p.Handle  # cache the handle so ExitCode is readable after exit
    if (-not $p.WaitForExit(120000)) {
        try { $p.Kill() } catch { }
        return @{ Code = -1; Out = "timeout after 120 s" }
    }
    $p.WaitForExit()
    $out = ""
    foreach ($f in @($outFile, $errFile)) {
        if (Test-Path -LiteralPath $f) { $out += (Get-Content -LiteralPath $f -Raw) }
    }
    return @{ Code = $p.ExitCode; Out = $out }
}

# Step that just expects exit code 0.
function Step-Ok([string]$name, [string[]]$CliArgs) {
    Step $name {
        $r = Run-Exe $CliArgs
        if ($r.Code -ne 0) { return "exit $($r.Code): $($r.Out)" }
    }
}

if (-not (Test-Path -LiteralPath $Exe)) { Write-Host "FAIL exe-exists: $Exe not found"; exit 1 }

$Tmp = Join-Path ([IO.Path]::GetTempPath()) ("agentware smoke " + [Guid]::NewGuid().ToString("N").Substring(0, 8))
$DataDir = Join-Path $Tmp "data dir"
$Traces = Join-Path $Tmp "traces dir"
New-Item -ItemType Directory -Force -Path $Tmp | Out-Null
$oldHome = $env:AGENTWARE_HOME
$oldTraces = $env:AGENTWARE_TRACES_DIR
$env:AGENTWARE_HOME = $DataDir
$env:AGENTWARE_TRACES_DIR = $Traces

try {
    Step "--version" {
        $r = Run-Exe @("--version")
        if ($r.Code -ne 0) { return "exit $($r.Code)" }
        if ($r.Out -notmatch "agentware ") { return "output lacks 'agentware ': $($r.Out)" }
    }
    Step "--help" {
        $r = Run-Exe @("--help")
        if ($r.Code -ne 0) { return "exit $($r.Code)" }
        foreach ($w in @("serve", "watch", "stories")) {
            if ($r.Out -notmatch "(?m)^\s+$w\b") { return "help does not list '$w'" }
        }
    }
    Step "run --once --dry-run" {
        $r = Run-Exe @("run", "--once", "--dry-run")
        if ($r.Code -ne 0) { return "exit $($r.Code): $($r.Out)" }
        $files = @(Get-ChildItem -LiteralPath $Traces -Filter "run-*.jsonl" -ErrorAction SilentlyContinue)
        if ($files.Count -ne 1) { return "expected 1 trace file, found $($files.Count)" }
        $lines = @(Get-Content -LiteralPath $files[0].FullName)
        if ($lines.Count -lt 2) { return "trace has $($lines.Count) lines" }
        if ($lines[0] -notmatch '"run_start"') { return "first event is not run_start" }
        if ($lines[-1] -notmatch '"run_end"') { return "last event is not run_end" }
    }
    Step-Ok "status" @("status")
    Step-Ok "watch --once" @("watch", "--once")
    Step-Ok "stories" @("stories")
    Step-Ok "stop" @("stop")
    Step "run while stopped exits 3" {
        $r = Run-Exe @("run", "--once", "--dry-run")
        if ($r.Code -ne 3) { return "expected exit 3, got $($r.Code): $($r.Out)" }
    }
    Step-Ok "resume" @("resume")
    Step "data dir + database" {
        if (-not (Test-Path -LiteralPath $DataDir)) { return "data dir not created" }
        $db = @(Get-ChildItem -LiteralPath $DataDir -Recurse -File | Where-Object { $_.Extension -in ".db", ".sqlite", ".sqlite3" })
        if ($db.Count -lt 1) { return "no SQLite database in data dir" }
    }
} finally {
    if ($null -eq $oldHome) { Remove-Item Env:AGENTWARE_HOME -ErrorAction SilentlyContinue } else { $env:AGENTWARE_HOME = $oldHome }
    if ($null -eq $oldTraces) { Remove-Item Env:AGENTWARE_TRACES_DIR -ErrorAction SilentlyContinue } else { $env:AGENTWARE_TRACES_DIR = $oldTraces }
    try { [IO.Directory]::Delete($Tmp, $true) } catch { Write-Host "warning: could not delete $Tmp" }
}
Write-Host "Failed steps: $script:Failed"
exit $script:Failed
