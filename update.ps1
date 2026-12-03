[CmdletBinding()]
param(
    [switch]$RegisterDaily,
    [switch]$Claude,
    [switch]$Codex,
    [switch]$OpenCode
)
$ErrorActionPreference = 'Stop'

if ($RegisterDaily) {
    $arguments = '-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "' + $PSCommandPath + '"'
    if ($Claude) { $arguments += ' -Claude' }
    if ($Codex) { $arguments += ' -Codex' }
    if ($OpenCode) { $arguments += ' -OpenCode' }

    $shellExe = (Get-Process -Id $PID).Path
    $action = New-ScheduledTaskAction -Execute $shellExe `
        -Argument $arguments -WorkingDirectory $PSScriptRoot
    $trigger = New-ScheduledTaskTrigger -Daily -At '03:00'
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew `
        -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
    $user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
    $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive
    Register-ScheduledTask -TaskName "agentenv Daily Update ($env:USERNAME)" -Action $action `
        -Trigger $trigger -Settings $settings -Principal $principal -Force
    return
}

$changes = & git -C $PSScriptRoot status --porcelain
if ($LASTEXITCODE -ne 0) { throw 'Could not check the agentenv checkout.' }
if ($changes) { throw 'The agentenv checkout has local changes. Use a clean checkout for automatic updates.' }

& git -C $PSScriptRoot pull --ff-only
if ($LASTEXITCODE -ne 0) { throw 'Could not fast-forward the agentenv checkout.' }

& (Join-Path $PSScriptRoot 'install.ps1') -SkipTools -Claude:$Claude -Codex:$Codex -OpenCode:$OpenCode
