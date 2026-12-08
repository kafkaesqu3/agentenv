#!/usr/bin/env bash
set -euo pipefail
image=${1:-agentenv-base}
docker run --rm "$image" bash -ec '
  test "$(id -un)" = agent
  test "$(id -u)" = 1000
  test "$(id -g)" = 1000
  test "$HOME" = /home/agent
  test "$PWD" = /workspace
  touch "$HOME/write-test" /workspace/write-test
  test "$(sudo -n id -u)" = 0
  test ! -d "$HOME/.codex/tmp"
  for file in "$HOME/.claude/AGENTS.md" "$HOME/.codex/AGENTS.md" "$HOME/.config/opencode/AGENTS.md"; do
    cmp /opt/agentenv/instructions/AGENTS.md "$file"
  done
  test "$(cat "$HOME/.claude/CLAUDE.md")" = "@AGENTS.md"
  printf "%s\n" "{}" | node "$HOME/.claude/statusline.mjs" | grep -Fq "ctx n/a"
  test -s "$HOME/.config/opencode/statusline-plugin/package.json"
  test -s "$HOME/.config/opencode/statusline-plugin/statusline.tsx"
  test -s "$HOME/.config/opencode/statusline-plugin/statusline-format.mjs"
  claude plugin list | grep -Fq superpowers
  claude plugin list | grep -Fq code-simplifier
  codex plugin list | grep -F superpowers@superpowers-dev | grep -Fq "installed, enabled"
  test -d "$HOME/.cache/opencode/npm"
  claude --version
  codex --version
  claude-yolo --help >/dev/null
  codex-yolo --help >/dev/null
  agentenv mcp --help >/dev/null
  agentenv variant resolve --variant development --layer scraping --harness codex --target docker --json |
    jq -e ".layers | any(.id == \"browsing\")" >/dev/null
  test -f "$HOME/.agents/skills/mcpjungle/SKILL.md"
  test -f "$HOME/.claude/skills/mcpjungle/SKILL.md"
  cc-switch --show | grep -Fq "opus    (built-in default)"
  opencode --version
  bash /opt/agentenv/doctor.sh
  test -n "$(ls "$HOME/.local/state/agentenv/manifests/")"
  grep -Fq "Docker Hardened Images (Debian)" /etc/os-release
'
docker run --rm --user root "$image" bash -ec 'test "$(id -u)" = 0; codex --version'
docker run --rm "$image" bash -ec 'test "$1" = "a b"; test "$2" = ""' -- 'a b' ''
status=0
docker run --rm "$image" bash -c 'exit 37' || status=$?
test "$status" = 37
printf '%s\n' "test -n \"\$BASH_VERSION\"" | docker run --rm -i "$image"
scratch=$(mktemp -d "${PWD}/.test-mount-XXXXXX")
trap 'rmdir "$scratch"' EXIT
before=$(ls -nd "$scratch")
docker run --rm -v "$scratch:/workspace" "$image" bash -ec 'test -d /workspace'
test "$(ls -nd "$scratch")" = "$before"
echo 'Container smoke checks passed.'
