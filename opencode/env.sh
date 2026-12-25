# Source before launching OpenCode, including its background service.
# v2 enables OTLP export when an endpoint is present, independent of SDK flags.
unset OTEL_EXPORTER_OTLP_ENDPOINT OTEL_EXPORTER_OTLP_HEADERS
export OPENCODE_LOG_LEVEL=INFO
# Render in the main screen so the buffer stays in terminal scrollback on exit.
export OTUI_USE_ALTERNATE_SCREEN=false
# Keep OpenCode scratch (and child processes) off /tmp, on persistent storage.
mkdir -p "$HOME/.local/share/opencode/tmp"
export TMPDIR="$HOME/.local/share/opencode/tmp"
