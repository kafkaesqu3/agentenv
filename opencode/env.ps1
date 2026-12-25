# Apply before launching OpenCode, including its background service.
Remove-Item Env:OTEL_EXPORTER_OTLP_ENDPOINT -ErrorAction SilentlyContinue
Remove-Item Env:OTEL_EXPORTER_OTLP_HEADERS -ErrorAction SilentlyContinue
$env:OPENCODE_LOG_LEVEL = 'INFO'
# Render in the main screen so the buffer stays in terminal scrollback on exit.
$env:OTUI_USE_ALTERNATE_SCREEN = 'false'
# Keep OpenCode scratch (and child processes) on persistent storage.
$opencodeTmp = Join-Path $HOME '.local/share/opencode/tmp'
New-Item -ItemType Directory -Force -Path $opencodeTmp | Out-Null
$env:TMPDIR = $opencodeTmp
