# Install, remove or inspect the daily Task Scheduler job for this Windows user.
# The macOS equivalent is scripts/schedule.sh (launchd).
#
#   powershell -ExecutionPolicy Bypass -File scripts\schedule.ps1 install     # daily at 12:00 noon
#   powershell -ExecutionPolicy Bypass -File scripts\schedule.ps1 run-now     # trigger it immediately
#   powershell -ExecutionPolicy Bypass -File scripts\schedule.ps1 status      # installed? last result?
#   powershell -ExecutionPolicy Bypass -File scripts\schedule.ps1 uninstall   # remove it
#
# Set NPRA_HOUR / NPRA_MINUTE before "install" to pick another time.
# "Run as soon as possible after a missed start" is on, so a time missed while
# the PC was asleep or off runs once when it's next on (like launchd on wake).
# The task runs as you, only while you're signed in, so notifications can show.
param([Parameter(Position = 0)][string]$Command)

$ErrorActionPreference = 'Stop'
$TaskName = 'NPRA Monitor'   # also read by the dashboard (npra/web/app.py)
$repo = Split-Path -Parent $PSScriptRoot
$runner = Join-Path $PSScriptRoot 'run-monitor.ps1'
$hour = if ($env:NPRA_HOUR) { [int]$env:NPRA_HOUR } else { 12 }
$minute = if ($env:NPRA_MINUTE) { [int]$env:NPRA_MINUTE } else { 0 }

function Get-NpraTask { Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue }

switch ($Command) {
    'install' {
        $runArgs = "-NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$runner`""
        # A Python set in NPRA_PYTHON now is written into the task, which won't see this shell's variables.
        if ($env:NPRA_PYTHON) { $runArgs += " -Python `"$env:NPRA_PYTHON`"" }
        $action = New-ScheduledTaskAction -Execute 'powershell.exe' -WorkingDirectory $repo -Argument $runArgs
        $trigger = New-ScheduledTaskTrigger -Daily -At ([datetime]::Today.AddHours($hour).AddMinutes($minute))
        $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries `
            -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 1)
        $principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
        Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings `
            -Principal $principal -Description 'Daily check for new NPRA approval lists (npra-monitor).' -Force | Out-Null
        '{0}: installed, daily at {1:00}:{2:00}.' -f $TaskName, $hour, $minute
        "Log: $repo\data\monitor.log"
    }
    'run-now' {
        if (-not (Get-NpraTask)) { throw "$TaskName is not installed. Run: scripts\schedule.ps1 install" }
        Start-ScheduledTask -TaskName $TaskName
        "Started. Follow with: Get-Content -Wait `"$repo\data\monitor.log`""
    }
    'status' {
        $task = Get-NpraTask
        if (-not $task) { 'Not installed.'; break }
        $info = $task | Get-ScheduledTaskInfo
        "  state = $($task.State)"
        "  last run = $($info.LastRunTime)  (result $($info.LastTaskResult); 0 = OK, 267011 = never run)"
        "  next run = $($info.NextRunTime)"
    }
    'uninstall' {
        if (Get-NpraTask) { Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false }
        "Removed $TaskName."
    }
    default {
        [Console]::Error.WriteLine('usage: scripts\schedule.ps1 install | run-now | status | uninstall')
        exit 2
    }
}
