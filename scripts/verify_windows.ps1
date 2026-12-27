<#
.SYNOPSIS
  Verifies DASOS Digitizer on this Windows PC and writes a results folder.

.DESCRIPTION
  Run from the repository root:
      powershell -ExecutionPolicy Bypass -File scripts\verify_windows.ps1
  Optional switches:
      -SkipE2E   skip the browser end-to-end tests (needs Node.js)
      -Package   also build the PyInstaller bundle and check it (needs the LGPLv3 text in place)

  Results go to verify-results\ (log, JUnit XML, screenshots). The script exits 0 only if every
  required step passes.
#>
param(
    [switch]$SkipE2E,
    [switch]$Package
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$ErrorActionPreference = "Stop"
$results = Join-Path $root "verify-results"
New-Item -ItemType Directory -Force -Path $results | Out-Null
$log = Join-Path $results "verify.log"
Set-Content -Path $log -Value ("DASOS Digitizer verification  " + (Get-Date -Format o))

$script:summary = @()
function Write-Log([string]$text) {
    Write-Host $text
    Add-Content -Path $log -Value $text
}

function Invoke-Step([string]$name, [scriptblock]$action) {
    Write-Log ""
    Write-Log "== $name"
    $start = Get-Date
    $ok = $false
    # Judge a step by its exit code. Native tools write warnings to stderr, which PowerShell
    # would otherwise turn into terminating errors under 'Stop'.
    $ErrorActionPreference = "Continue"
    $global:LASTEXITCODE = 0
    try {
        & $action 2>&1 | ForEach-Object { Write-Log ("   " + $_.ToString()) }
        $ok = ($LASTEXITCODE -eq 0)
    } catch {
        Write-Log ("   ERROR: " + $_.Exception.Message)
        $ok = $false
    }
    $ErrorActionPreference = "Stop"
    $secs = [int]((Get-Date) - $start).TotalSeconds
    $status = if ($ok) { "PASS" } else { "FAIL" }
    $script:summary += [pscustomobject]@{ Step = $name; Result = $status; Seconds = $secs }
    Write-Log "   -> $status (${secs}s)"
    return $ok
}

# 1. Python 3.11 or newer
$py = $null
foreach ($candidate in @("py -3.12", "py -3.11", "python")) {
    try {
        $v = & cmd /c "$candidate --version" 2>$null
        if ($LASTEXITCODE -eq 0 -and $v -match "Python 3\.(1[1-9]|[2-9]\d)") { $py = $candidate; break }
    } catch { }
}
if (-not $py) {
    Write-Log "Python 3.11 or newer was not found. Install it from python.org (tick 'Add to PATH')."
    $script:summary += [pscustomobject]@{ Step = "Python 3.11+"; Result = "FAIL"; Seconds = 0 }
} else {
    $script:summary += [pscustomobject]@{ Step = "Python 3.11+ ($py)"; Result = "PASS"; Seconds = 0 }
    Write-Log "Using: $py"
}

if ($py) {
    $venv = Join-Path $root ".venv-verify"
    $vpy = Join-Path $venv "Scripts\python.exe"

    Invoke-Step "Create virtual environment" { cmd /c "$py -m venv `"$venv`"" } | Out-Null
    Invoke-Step "Install DASOS with test and desktop extras" {
        & $vpy -m pip install --upgrade pip
        & $vpy -m pip install -e ".[dev,desktop]"
    } | Out-Null

    $env:QT_QPA_PLATFORM = "offscreen"
    $env:PYTHONUTF8 = "1"
    $env:DASOS_TEST_ARTIFACTS = Join-Path $results "screenshots"

    Invoke-Step "Original engine and browser-server tests (127)" {
        & $vpy -m pytest tests\unit tests\integration tests\analysis tests\webapp -q --junitxml="$results\original.xml"
    } | Out-Null
    Invoke-Step "Desktop tests (core, window, scenario, packaging)" {
        & $vpy -m pytest tests\desktop -q --junitxml="$results\desktop.xml"
    } | Out-Null
    Invoke-Step "Headless application smoke check" {
        & $vpy -m dasos_desktop --smoke --smoke-log "$results\smoke.txt"
    } | Out-Null

    if (-not $SkipE2E) {
        $node = Get-Command node -ErrorAction SilentlyContinue
        if ($node) {
            Invoke-Step "Browser preview end-to-end (both suites)" {
                Push-Location (Join-Path $root "tests\e2e")
                if (-not (Test-Path "node_modules")) { npm ci }
                Pop-Location
                & $vpy tests\e2e\run_e2e.py
            } | Out-Null
        } else {
            $script:summary += [pscustomobject]@{ Step = "Browser preview end-to-end (Node.js not installed)"; Result = "SKIP"; Seconds = 0 }
            Write-Log "Browser end-to-end skipped: Node.js is not installed."
        }
    }

    if ($Package) {
        Invoke-Step "Licence check" { & $vpy packaging\check_licences.py } | Out-Null
        Invoke-Step "PyInstaller one-folder build" {
            & $vpy -m pip install pyinstaller
            & $vpy -m PyInstaller packaging\dasos.spec --noconfirm
        } | Out-Null
        Invoke-Step "Packaged application smoke check" {
            & "$root\dist\DASOS\DASOS.exe" --smoke --smoke-log "$results\smoke-packaged.txt"
        } | Out-Null
    }
}

Write-Log ""
Write-Log "SUMMARY"
$script:summary | Format-Table -AutoSize | Out-String | ForEach-Object { Write-Log $_ }
$failed = @($script:summary | Where-Object { $_.Result -eq "FAIL" })
if ($failed.Count -eq 0) {
    Write-Log "RESULT: ALL REQUIRED STEPS PASSED"
    exit 0
} else {
    Write-Log ("RESULT: " + $failed.Count + " step(s) FAILED. See verify-results\verify.log")
    exit 1
}
