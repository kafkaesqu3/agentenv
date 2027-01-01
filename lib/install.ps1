$ErrorActionPreference = 'Stop'
$AgentEnvRoot = Split-Path -Parent $PSScriptRoot

$Versions = ConvertFrom-StringData ((Get-Content (Join-Path $PSScriptRoot 'versions.sh')) -match '^\w+=' -join "`n")
$Native = Join-Path $PSScriptRoot 'agentenv/native.py'

function Invoke-Native {
    $output = & python -I $Native @args
    if ($LASTEXITCODE -ne 0) { throw "agentenv selection failed: $($args -join ' ')" }
    return $output
}

# Fetch the selected plugins (build time only).
function Install-Plugins {
    param([string]$Agent, [string]$Binary)
    $repositories = @{ 'claude-plugins-official' = 'anthropics/claude-plugins-official'
                       'superpowers-marketplace' = 'obra/superpowers-marketplace' }
    $added = @{}
    $commands = foreach ($plugin in @(Invoke-Native plugins $Agent | Where-Object { $_ })) {
        if ($Agent -eq 'claude') {
            $repository = $repositories[$plugin.Split('@')[1]]
            if (-not $repository) { throw "Unknown Claude plugin marketplace for $plugin" }
            if (-not $added[$repository]) {
                ,@('plugin','marketplace','add',$repository)
                $added[$repository] = $true
            }
            ,@('plugin','install',$plugin)
        } else {
            if ($Agent -eq 'codex') { ,@('plugin','marketplace','add','obra/superpowers') }
            ,@('plugin','add',$plugin)
        }
    }
    foreach ($arguments in $commands) {
        & $Binary @arguments
        if ($LASTEXITCODE -ne 0) { throw "$Agent plugin command failed: $($arguments -join ' ')" }
    }
}

function Install-Agent {
    param([ValidateSet('claude','codex','opencode')][string]$Agent, [switch]$ConfigOnly,
          [string[]]$Variant = @(), [string[]]$Layer = @())
    if (-not (Get-Command node -ErrorAction SilentlyContinue)) { throw 'Node.js 22+ is required.' }
    $nodeVersion = & node --version
    if ($LASTEXITCODE -ne 0 -or [int](($nodeVersion -replace '^v','').Split('.')[0]) -lt 22) { throw 'Node.js 22+ is required.' }
    $selection = @()
    foreach ($name in $Variant) { if ($name) { $selection += @('--variant', $name) } }
    foreach ($name in $Layer) { if ($name) { $selection += @('--layer', $name) } }
    if ($selection) { Invoke-Native select $Agent @selection }
    $binPath = ''
    if (-not $ConfigOnly) {
        Invoke-Native software $Agent
        if ($Agent -eq 'claude') {
            $tempFile = [System.IO.Path]::GetTempFileName() + '.ps1'
            try {
                Invoke-WebRequest -Uri 'https://claude.ai/install.ps1' -OutFile $tempFile -UseBasicParsing
                # Run in a child process: vendor exit statements cannot terminate this installer.
                $shellExe = (Get-Process -Id $PID).Path
                & $shellExe -NoProfile -ExecutionPolicy Bypass -File $tempFile latest
                if ($LASTEXITCODE -ne 0) { throw "Claude installer failed: $LASTEXITCODE" }
            } finally {
                Remove-Item -LiteralPath $tempFile -ErrorAction SilentlyContinue
                Remove-Item -LiteralPath ($tempFile -replace '\.ps1$','') -ErrorAction SilentlyContinue
            }
            $binPath = Join-Path ([Environment]::GetFolderPath('UserProfile')) '.local/bin'
            $binary = Join-Path $binPath 'claude.exe'
        } else {
            if (-not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) { throw 'npm is required.' }
            $package = if ($Agent -eq 'codex') { "@openai/codex@$($Versions.CODEX_VERSION)" } else { "@opencode/cli@$($Versions.OPENCODE_VERSION)" }
            & npm.cmd install --global $package
            if ($LASTEXITCODE -ne 0) { throw "npm installation failed: $LASTEXITCODE" }
            $binPath = (& npm.cmd prefix --global | Out-String).Trim()
            if ($LASTEXITCODE -ne 0) { throw 'Could not determine npm global prefix.' }
            $binary = Join-Path $binPath "$Agent.cmd"
        }
        if (-not (Test-Path -LiteralPath $binary)) { throw "Installed binary not found: $binary" }
        & $binary --version
        if ($LASTEXITCODE -ne 0) { throw "$Agent version check failed." }
        $env:PATH = $binPath + [IO.Path]::PathSeparator + $env:PATH
    }
    $configArgs = @((Join-Path $AgentEnvRoot 'lib/configure.mjs'), $Agent, '--profile', $PROFILE.CurrentUserAllHosts)
    if ($binPath) { $configArgs += @('--bin', $binPath) }
    & node @configArgs
    if ($LASTEXITCODE -ne 0) { throw "$Agent configuration failed." }
    # After configure: it rewrites the config files that declare the plugins.
    if (-not $ConfigOnly) { Install-Plugins -Agent $Agent -Binary $binary }
    Write-Output "$Agent baseline installed. Open a new PowerShell session to load PATH and environment changes."
}
