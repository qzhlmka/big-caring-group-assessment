# Start the combined site on Windows: Part 1 (HealthLink) and Part 2 (NPRA Monitor)
# as tabs at http://127.0.0.1:8080. The Windows version of run.sh. Safe to re-run;
# it only does what is missing.
#
#   run                    # from cmd or PowerShell, via run.cmd
#   run -Port 9000         # another port
#   powershell -ExecutionPolicy Bypass -File run.ps1   # without run.cmd
#
# Works in Windows PowerShell 5.1 and PowerShell 7.
param([int]$Port = $(if ($env:PORT) { [int]$env:PORT } else { 8080 }))

$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

function Step([string]$text) { Write-Host ''; Write-Host $text -ForegroundColor Cyan }
function Fail([string]$text) { [Console]::Error.WriteLine($text); exit 1 }
function Check([string]$what) { if ($LASTEXITCODE -ne 0) { Fail "$what failed (exit code $LASTEXITCODE)." } }

# 1. Python environment (shared by both backends)
$py = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) {
    # Prefer a recent Python the packages have wheels for (3.14 may need a compiler).
    # Probe quietly: in Windows PowerShell 5.1, redirected stderr from a program
    # counts as an error, so don't let 'Stop' turn a missing version into a crash.
    function Test-Python([string[]]$cmd) {
        $ErrorActionPreference = 'Continue'
        $exe = $cmd[0]; $rest = @($cmd | Select-Object -Skip 1)
        & $exe @rest -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" 2>$null | Out-Null
        return $LASTEXITCODE -eq 0
    }
    $base = $null
    if (Get-Command py -ErrorAction SilentlyContinue) {
        foreach ($v in '3.13', '3.12', '3.11', '3.10', '3.9') {
            if (Test-Python @('py', "-$v")) { $base = @('py', "-$v"); break }
        }
    }
    if (-not $base -and (Get-Command python -ErrorAction SilentlyContinue) -and (Test-Python @('python'))) {
        $base = @('python')
    }
    if (-not $base) { Fail 'Python 3.9 or newer is needed (3.10+ for the AI features): https://www.python.org/downloads/' }
    Step "Creating Python environment (.venv) with $($base -join ' ')"
    $exe = $base[0]; $rest = @($base | Select-Object -Skip 1)
    & $exe @rest -m venv .venv
    Check 'Creating the Python environment'
}

$marker = '.venv\.installed'
$reqs = 'requirements.txt', 'npra-monitor\requirements.txt', 'healthlink\backend\requirements.txt'
$stale = -not (Test-Path $marker)
if (-not $stale) {
    $done = (Get-Item $marker).LastWriteTime
    $stale = [bool]($reqs | Where-Object { (Get-Item $_).LastWriteTime -gt $done })
}
if ($stale) {
    Step 'Installing Python packages'
    & $py -m pip install -q --disable-pip-version-check -r requirements.txt
    Check 'Installing Python packages'
    Set-Content -Path $marker -Value (Get-Date -Format o)
}

# 2. HealthLink frontend: build once, and again whenever its source changes
$index = 'healthlink\frontend\dist\frontend\browser\index.html'
$build = -not (Test-Path $index)
if (-not $build) {
    $built = (Get-Item $index).LastWriteTime
    $build = [bool](Get-ChildItem 'healthlink\frontend\src' -Recurse -File | Where-Object { $_.LastWriteTime -gt $built } | Select-Object -First 1)
}
if ($build) {
    if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { Fail 'Node.js (npm) is needed to build the HealthLink frontend: https://nodejs.org' }
    Step 'Building HealthLink frontend'
    Push-Location 'healthlink\frontend'
    try {
        if (-not (Test-Path 'node_modules')) { & npm ci --no-audit --no-fund; Check 'npm ci' }
        & npx ng build --base-href /healthlink/
        Check 'Building the frontend'
    } finally { Pop-Location }
}

# 3. NPRA data: start from the committed snapshot if there is no local database yet
$db = 'npra-monitor\data\npra.sqlite3'
if (-not (Test-Path $db)) {
    Step 'Restoring NPRA database snapshot (12,214 rows, DCA404-DCA426)'
    & $py -c "import gzip, shutil, sys; shutil.copyfileobj(gzip.open(sys.argv[1]), open(sys.argv[2], 'wb'))" 'npra-monitor\data\seed\npra-seed.sqlite3.gz' $db
    Check 'Restoring the NPRA database'
    Write-Host 'To fetch anything newer from NPRA: cd npra-monitor; ..\.venv\Scripts\python -m playwright install chromium; ..\.venv\Scripts\python -m npra run'
}

if (-not (Test-Path '.env')) {
    Write-Host ''
    Write-Host 'Tip: for the AI features, copy .env.example to .env and set ANTHROPIC_API_KEY (or paste a key in the site''s AI settings).'
}

Step "Serving on http://127.0.0.1:$Port (Ctrl+C to stop)"
& $py -m portal --port $Port
exit $LASTEXITCODE
