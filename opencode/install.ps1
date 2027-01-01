[CmdletBinding()]
param([switch]$ConfigOnly, [string[]]$Variant, [string[]]$Layer, [switch]$Help)
if ($Help) { Write-Output 'Usage: .\opencode\install.ps1 [-ConfigOnly] [-Variant NAME] [-Layer ID]'; return }
. (Join-Path $PSScriptRoot '../lib/install.ps1')
Install-Agent -Agent opencode -ConfigOnly:$ConfigOnly -Variant $Variant -Layer $Layer
