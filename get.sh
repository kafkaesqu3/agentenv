#!/usr/bin/env bash
# Host bootstrap: clone/update agentenv, then run install.sh (no containers or sandboxes).
# Usage: curl -fsSL https://raw.githubusercontent.com/kafkaesqu3/agentenv/main/get.sh | bash -s -- [install.sh args]
set -euo pipefail
repo="${AGENTENV_REPO:-https://github.com/kafkaesqu3/agentenv}"
dest="${AGENTENV_HOME:-$HOME/.agentenv}"
command -v git >/dev/null || { echo 'git is required; install it and rerun.' >&2; exit 1; }
if [[ -d "$dest/.git" ]]; then
  git -C "$dest" pull --ff-only
else
  git clone --depth 1 "$repo" "$dest"
fi
exec bash "$dest/install.sh" "$@"
