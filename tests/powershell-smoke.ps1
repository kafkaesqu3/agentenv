# Run with pwsh -NoProfile -File tests/powershell-smoke.ps1
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
foreach ($file in Get-ChildItem -LiteralPath $repo -Filter '*.ps1' -Recurse | Where-Object { $_.FullName -notlike '*/.validation/*' }) {
    $tokens = $null
    $parseErrors = $null
    [void][System.Management.Automation.Language.Parser]::ParseFile($file.FullName, [ref]$tokens, [ref]$parseErrors)
    if ($parseErrors) { throw "$($file.FullName): $parseErrors" }
}
$testRoot = Join-Path $repo ('.test powershell ' + [Guid]::NewGuid().ToString())
[void](New-Item -ItemType Directory -Path $testRoot)
# Preserve the session's environment. Never change the caller's actual home/profile.
$names = @('HOME','USERPROFILE','CLAUDE_CONFIG_DIR','CODEX_HOME','OPENCODE_CONFIG_DIR','OPENCODE_CONFIG','OTEL_EXPORTER_OTLP_ENDPOINT','PATH')
$saved = @{}
foreach ($name in $names) { $saved[$name] = [Environment]::GetEnvironmentVariable($name, 'Process') }
$savedProfile = $PROFILE
try {
    $env:HOME = $testRoot
    $env:USERPROFILE = $testRoot
    $env:CLAUDE_CONFIG_DIR = Join-Path $testRoot 'claude'
    $env:CODEX_HOME = Join-Path $testRoot 'codex'
    $env:OPENCODE_CONFIG_DIR = Join-Path $testRoot 'opencode'
    Remove-Item Env:OPENCODE_CONFIG -ErrorAction SilentlyContinue
    $profileFile = Join-Path $testRoot 'profile.ps1'
    $PROFILE = [pscustomobject]@{ CurrentUserAllHosts = $profileFile }
    & (Join-Path $repo 'install.ps1') -All -ConfigOnly
    & (Join-Path $repo 'install.ps1') -All -ConfigOnly
    $settings = Get-Content -Raw -LiteralPath (Join-Path $env:CLAUDE_CONFIG_DIR 'settings.json') | ConvertFrom-Json
    if ($settings.attribution.commit -ne '') { throw 'Claude attribution mismatch' }
    $status = '{}' | & node (Join-Path $env:CLAUDE_CONFIG_DIR 'statusline.mjs')
    if ($LASTEXITCODE -ne 0 -or $status -notcontains 'ctx n/a') { throw 'Claude status renderer failed' }
    $ui = Get-Content -Raw -LiteralPath (Join-Path $env:OPENCODE_CONFIG_DIR 'cli.json') | ConvertFrom-Json
    $plugin = [uri] $ui.plugins[0]
    if (-not $plugin.IsFile -or -not (Test-Path -LiteralPath (Join-Path $plugin.LocalPath 'statusline.tsx'))) {
        throw 'OpenCode status extension missing'
    }
    if (-not (Test-Path -LiteralPath (Join-Path $env:CODEX_HOME 'config.toml'))) { throw 'Codex config missing' }
    $env:OTEL_EXPORTER_OTLP_ENDPOINT = 'https://example.invalid'
    . $profileFile
    if ($env:OTEL_EXPORTER_OTLP_ENDPOINT) { throw 'OpenCode OTLP environment not disabled' }
    $testBin = Join-Path $testRoot '.local/bin'
    if (($env:PATH -split [IO.Path]::PathSeparator) -notcontains $testBin) { throw 'Installed bin directory missing from PATH' }
    # An existing host installation may also be on PATH in this disposable-home test.
    $env:PATH = $testBin + [IO.Path]::PathSeparator + $env:PATH
    & agentenv mcp --help | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'MCP launcher failed' }
    $preview = & agentenv variant resolve --harness codex --target host --variant development --json | ConvertFrom-Json
    if ($LASTEXITCODE -ne 0 -or $preview.layers.id -notcontains 'developer') { throw 'Installed variant resolver failed' }
    if (-not (Test-Path -LiteralPath (Join-Path $env:CLAUDE_CONFIG_DIR 'skills/mcpjungle/SKILL.md'))) {
        throw 'Claude MCP discovery skill missing'
    }
    if (@(Get-ChildItem -LiteralPath $env:CLAUDE_CONFIG_DIR -Filter 'settings.json.bak.*').Count -ne 0) { throw 'Repeated run changed config' }
    & (Join-Path $repo 'install.ps1') -Claude -ConfigOnly -Variant base -Layer research
    $settings = Get-Content (Join-Path $env:CLAUDE_CONFIG_DIR 'settings.json') -Raw | ConvertFrom-Json
    if (@($settings.enabledPlugins.PSObject.Properties).Count -ne 1) { throw 'Base selection kept developer plugins' }
    if (-not (Test-Path -LiteralPath (Join-Path $env:CLAUDE_CONFIG_DIR 'skills/research/SKILL.md'))) {
        throw 'Selected layer skill missing'
    }
    . (Join-Path $repo 'lib/install.ps1')
    $fetched = @()
    function Test-Binary { $script:fetched += ($args -join ' '); $global:LASTEXITCODE = 0 }
    Install-Plugins -Agent claude -Binary Test-Binary
    if (($fetched -join ';') -ne 'plugin marketplace add obra/superpowers-marketplace;plugin install superpowers@superpowers-marketplace') {
        throw "Unexpected plugin fetch: $($fetched -join ';')"
    }
    if ($Versions.CODEX_VERSION -notmatch '^\d+\.\d+\.\d+$') { throw 'Pinned Codex version not read' }
    Write-Output 'PowerShell parse and configuration smoke tests passed.'
} finally {
    $PROFILE = $savedProfile
    foreach ($name in $names) { [Environment]::SetEnvironmentVariable($name, $saved[$name], 'Process') }
    Remove-Item -LiteralPath $testRoot -Recurse -Force
}
