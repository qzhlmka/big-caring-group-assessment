# One scheduled check on Windows: run the monitor, refresh exports if something
# new was stored, and show a Windows notification for new data or failure.
# Called daily by Task Scheduler (see scripts/schedule.ps1); safe to run by hand:
#
#   powershell -ExecutionPolicy Bypass -File scripts\run-monitor.ps1
#
# The macOS equivalent is scripts/run-monitor.sh; both append to data\monitor.log.
param([string]$Python)
$ErrorActionPreference = 'Continue'
$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo
$log = Join-Path $repo 'data\monitor.log'
New-Item -ItemType Directory -Force (Join-Path $repo 'data') | Out-Null

# Python: -Python if given (schedule.ps1 passes it), else $env:NPRA_PYTHON,
# else this project's .venv, else the combined site's .venv one level up.
$py = if ($Python) { $Python } else { $env:NPRA_PYTHON }
if (-not $py) {
    $py = Join-Path $repo '.venv\Scripts\python.exe'
    $parent = Join-Path (Split-Path -Parent $repo) '.venv\Scripts\python.exe'
    if (-not (Test-Path $py) -and (Test-Path $parent)) { $py = $parent }
}

function Write-Log([string]$text) { Add-Content -Path $log -Value $text -Encoding utf8 }

function Show-Notification([string]$title, [string]$message) {
    # A Windows toast, shown as Windows PowerShell. Never fails the run.
    try {
        $null = [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]
        $null = [Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime]
        $esc = { param($s) [Security.SecurityElement]::Escape($s) }
        $xml = New-Object Windows.Data.Xml.Dom.XmlDocument
        $xml.LoadXml("<toast><visual><binding template='ToastGeneric'><text>$(& $esc $title)</text><text>$(& $esc $message)</text></binding></visual></toast>")
        $appId = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
        [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($appId).Show(
            [Windows.UI.Notifications.ToastNotification]::new($xml))
    } catch { Write-Log "(notification not shown: $($_.Exception.Message))" }
}

# Run Python with its output appended to the log; returns the exit code.
function Invoke-Npra([string[]]$npraArgs) {
    # Collect stdout and stderr as text and append as UTF-8 (PowerShell 5.1's
    # >> would write UTF-16 into a log the macOS script writes as UTF-8).
    $out = & $py -m npra @npraArgs 2>&1 | ForEach-Object { "$_" }
    $code = $LASTEXITCODE
    if ($out) { Add-Content -Path $log -Value $out -Encoding utf8 }
    return $code
}

Write-Log ''
Write-Log "===== $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss zzz') ====="

if (-not (Test-Path $py)) {
    Write-Log "Missing $py. Create the virtualenv first (see README)."
    Show-Notification 'NPRA monitor failed' 'Python environment missing. See README setup.'
    exit 1
}

$env:PYTHONIOENCODING = 'utf-8'
$runStatus = Invoke-Npra @('run', '--trigger', 'scheduled')

$kv = [IO.Path]::GetTempFileName()
$null = Invoke-Npra @('report', '--kv', $kv)
$report = @{}
foreach ($line in Get-Content $kv -Encoding utf8) {
    $k, $v = $line -split '=', 2
    if ($k) { $report[$k] = $v }
}
Remove-Item $kv -Force -ErrorAction SilentlyContinue

if ($report['new_docs'] -and $report['new_docs'] -ne '0') {
    $null = Invoke-Npra @('export')
    $null = Invoke-Npra @('snapshot')
    Show-Notification 'New NPRA list to review' "$($report['dca_list']): $($report['rows']) products waiting for review in the dashboard."
}

if ($runStatus -ne 0) {
    Show-Notification 'NPRA monitor failed' 'See data\monitor.log for details.'
}
exit $runStatus
