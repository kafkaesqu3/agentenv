#!/usr/bin/env bash
set -euo pipefail
image=${1:-agentenv-base}
docker run --rm -i "$image" bash -se <<'GUEST'
  set -o pipefail
  test "$(id -un)" = agent
  test "$(id -u)" = 1000
  test "$(id -g)" = 1000
  test "$HOME" = /home/agent
  test "$PWD" = /workspace
  touch "$HOME/write-test" /workspace/write-test
  test "$(sudo -n id -u)" = 0
  test ! -d "$HOME/.codex/tmp"
  test ! -e /usr/lib/jvm
  record=$(agentenv variant installed --verify --json)
  harness=$(jq -er .harness <<<"$record")
  for agent in claude codex opencode; do
    dir="$HOME/.$agent"
    if [[ $agent == opencode ]]; then dir="$HOME/.config/opencode"; fi
    {
      cat /opt/agentenv/instructions/AGENTS.md
      if [[ $agent == "$harness" ]] && jq -e '.layers | any(.id == "developer")' <<<"$record" >/dev/null; then
        printf '\n'
        cat /opt/agentenv/instructions/developer.md
      fi
    } | cmp - "$dir/AGENTS.md"
  done
  test "$(cat "$HOME/.claude/CLAUDE.md")" = "@AGENTS.md"
  printf "%s\n" "{}" | node "$HOME/.claude/statusline.mjs" | grep -Fq "ctx n/a"
  test -s "$HOME/.config/opencode/statusline-plugin/package.json"
  test -s "$HOME/.config/opencode/statusline-plugin/statusline.tsx"
  test -s "$HOME/.config/opencode/statusline-plugin/statusline-format.mjs"
  if [[ $harness == claude || $harness == codex ]]; then
    plugins=$(jq -r '.installed.plugins[]' <<<"$record")
    if [[ -n $plugins ]]; then
      listing=$("$harness" plugin list)
      while read -r plugin; do grep -Fq "$plugin" <<<"$listing"; done <<<"$plugins"
    fi
  fi
  if jq -e '.installed.software | index("chromium") != null' <<<"$record" >/dev/null; then
    fixture=$(mktemp --suffix=.html)
    cat > "$fixture" <<'HTML'
<table><tbody id="items"></tbody></table>
<script>for (const id of [301, 502]) document.querySelector("#items").insertRow().insertCell().textContent = id;</script>
HTML
    rendered=$(timeout 30s chromium --headless --disable-gpu --dump-dom "file://$fixture")
    grep -Fq '<td>301</td>' <<<"$rendered"
    grep -Fq '<td>502</td>' <<<"$rendered"
  fi
  if jq -e '.installed.software | index("docker") != null' <<<"$record" >/dev/null; then
    id -nG | grep -qw docker
    docker compose version
    docker buildx version
  fi
  claude --version
  codex --version
  claude-yolo --help >/dev/null
  codex-yolo --help >/dev/null
  agentenv mcp --help >/dev/null
  agentenv variant resolve --variant development --layer browsing --harness codex --target docker --json |
    jq -e ".layers | any(.id == \"browsing\")" >/dev/null
  # Base ships no MCP discovery skill; the browsing and research layers add it.
  if ! jq -e '.installed.skills | index("mcpjungle") != null' <<<"$record" >/dev/null; then
    test ! -e "$HOME/.agents/skills/mcpjungle"
    test ! -e "$HOME/.claude/skills/mcpjungle"
  fi
  cc-switch --show | grep -Fq "opus    (built-in default)"
  opencode --version
  bash /opt/agentenv/doctor.sh
  test -n "$(ls "$HOME/.local/state/agentenv/manifests/")"
  grep -Fq "Docker Hardened Images (Debian)" /etc/os-release
GUEST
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
