#!/usr/bin/env bash
# Shared mechanics only; agent-specific assets live beside their installers.
set -euo pipefail
agentenv_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)

# shellcheck source=lib/versions.sh
. "$agentenv_root/lib/versions.sh"

# Images use their baked selection for fetching and config-only rendering. Native
# installs use the recorded request, which defaults to the development variant.
plugin_selection() {
  local agent=$1
  shift
  if [[ -e "$agentenv_root/image-selection.json" || -L "$agentenv_root/image-selection.json" ]]; then
    python3 -I "$agentenv_root/docker/provision.py" plugins "$agent" "$@"
    return
  fi
  python3 -I "$agentenv_root/lib/agentenv/native.py" plugins "$agent"
}

install_plugins() {
  local agent=$1 binary=$2 selected=$3 plugin repo markets=' '
  while IFS= read -r plugin; do
    [[ -n "$plugin" ]] || continue
    case "$agent" in
      claude)
        case "${plugin#*@}" in
          claude-plugins-official) repo=anthropics/claude-plugins-official ;;
          superpowers-marketplace) repo=obra/superpowers-marketplace ;;
          *) echo "Unknown Claude plugin marketplace for $plugin" >&2; return 1 ;;
        esac
        if [[ "$markets" != *" $repo "* ]]; then
          "$binary" plugin marketplace add "$repo"
          markets+="$repo "
        fi
        "$binary" plugin install "$plugin"
        ;;
      codex)
        "$binary" plugin marketplace add obra/superpowers
        "$binary" plugin add "$plugin"
        ;;
      opencode) "$binary" plugin add "$plugin" ;;
    esac
  done <<< "$selected"
}

npm_install_works() (
  command -v npm >/dev/null || return 1
  local scratch
  scratch=$(mktemp -d) || return 1
  trap 'rm -rf "$scratch"' EXIT
  cd "$scratch" || return 1
  mkdir -p prefix/lib/node_modules || return 1
  printf '%s\n' '{"name":"agentenv-npm-probe","version":"1.0.0"}' > package.json || return 1
  npm install --global --prefix "$scratch/prefix" --cache "$scratch/cache" \
    --offline --dry-run --ignore-scripts --no-audit --no-fund "$scratch" >/dev/null 2>&1
)

install_bundled_node() (
  local version=$1 archive=$2 checksum=$3 directory=$4 scratch
  mkdir -p "$directory" || return 1
  scratch=$(mktemp -d "$directory/.node-download.XXXXXXXX") || return 1
  trap 'rm -rf "$scratch"' EXIT
  cd "$scratch" || return 1
  curl --fail --silent --show-error --location \
    "https://nodejs.org/dist/$version/$archive" -o "$archive" || return 1
  printf '%s  %s\n' "$checksum" "$archive" | sha256sum --check --status || {
    echo "Checksum verification failed for $archive." >&2
    return 1
  }
  tar -xzf "$archive" || return 1
  # Publish the complete directory in one rename, including during concurrent installs.
  mv -T "${archive%.tar.gz}" "$directory/${archive%.tar.gz}" 2>/dev/null ||
    [[ -x "$directory/${archive%.tar.gz}/bin/npm" ]]
)

ensure_linux_npm() {
  local version=v24.23.0 arch checksum archive directory runtime
  if npm_install_works; then return 0; fi
  case "$(uname -m)" in
    x86_64)
      arch=x64
      checksum=87245483164e626bcc267117435d5642609c53df37a26cc51d9545cc9956b49a ;;
    aarch64|arm64)
      arch=arm64
      checksum=bf65da170e4379961830989f2ae8e56cc537797ff836568da955ea66a267a7fd ;;
    *)
      echo 'npm failed its install check. Install a working Node.js 22+ and npm pair for this architecture.' >&2
      return 1 ;;
  esac
  archive="node-$version-linux-$arch.tar.gz"
  directory="$HOME/.local/opt/agentenv"
  runtime="$directory/${archive%.tar.gz}"
  if [[ ! -x "$runtime/bin/node" || ! -x "$runtime/bin/npm" ]]; then
    echo 'npm failed its install check. Downloading Node.js with bundled npm.' >&2
    install_bundled_node "$version" "$archive" "$checksum" "$directory" || return 1
  fi
  export PATH="$runtime/bin:$PATH"
  npm_install_works || { echo "Bundled npm failed its install check in $runtime/bin." >&2; return 1; }
}

install_agent() {
  local agent=$1 config_only=false arg package prefix binary scratch
  local selected
  local selection=()
  shift
  if [[ $# == 1 && "$1" == --image-plugins-only ]]; then
    [[ -f "$agentenv_root/image-selection.json" ]] || { echo 'Missing image selection.' >&2; return 2; }
    # Base plugins are already in a lower image layer, where Codex cannot replace them.
    selected=$(plugin_selection "$agent" --missing)
    install_plugins "$agent" "$HOME/.local/bin/$agent" "$selected"
    return
  fi
  while [[ $# -gt 0 ]]; do
    arg=$1
    shift
    case "$arg" in
      --config-only) config_only=true ;;
      --variant|--layer)
        [[ $# -gt 0 ]] || { echo "$arg needs a name." >&2; return 2; }
        selection+=("$arg" "$1")
        shift ;;
      -h|--help)
        echo "Usage: $agent/install.sh [--config-only] [--variant NAME]... [--layer ID]..."
        return 0 ;;
      *) echo "Unknown option: $arg" >&2; return 2 ;;
    esac
  done
  command -v node >/dev/null || { echo 'Node.js 22+ is required.' >&2; return 1; }
  node -e 'if (Number(process.versions.node.split(".")[0]) < 22) { console.error("Node.js 22+ is required"); process.exit(1); }'
  if [[ -f "$agentenv_root/image-selection.json" ]]; then
    [[ ${#selection[@]} -eq 0 ]] || { echo 'This image has a baked selection.' >&2; return 2; }
  elif [[ ${#selection[@]} -gt 0 ]]; then
    python3 -I "$agentenv_root/lib/agentenv/native.py" select "$agent" "${selection[@]}" || return 1
  fi
  prefix=''
  if [[ "$config_only" == false ]]; then
    if [[ ! -f "$agentenv_root/image-selection.json" ]]; then
      python3 -I "$agentenv_root/lib/agentenv/native.py" software "$agent" || return 1
    fi
    selected=$(plugin_selection "$agent")
    case "$agent" in
      claude)
        command -v curl >/dev/null || { echo 'curl is required.' >&2; return 1; }
        scratch=$(mktemp -d)
        # Download fully before execution; propagate download and vendor failures.
        if ! curl --fail --silent --show-error --location https://claude.ai/install.sh -o "$scratch/install.sh"; then
          rm -f "$scratch/install.sh"; rmdir "$scratch"; return 1
        fi
        if ! DISABLE_TELEMETRY=1 DISABLE_ERROR_REPORTING=1 bash "$scratch/install.sh" latest; then
          rm -f "$scratch/install.sh"; rmdir "$scratch"; return 1
        fi
        rm -f "$scratch/install.sh"; rmdir "$scratch"
        prefix="$HOME/.local/bin"
        binary="$prefix/claude"
        ;;
      codex|opencode)
        if [[ "$(uname -s)" == Linux ]]; then ensure_linux_npm || return 1; fi
        command -v npm >/dev/null || { echo 'npm is required.' >&2; return 1; }
        if [[ "$agent" == codex ]]; then package="@openai/codex@$CODEX_VERSION"; else package="@opencode/cli@$OPENCODE_VERSION"; fi
        # Keep native installs writable without sudo or changing npm configuration.
        npm install --global --prefix "$HOME/.local" "$package"
        prefix="$HOME/.local/bin"
        binary="$prefix/$agent"
        ;;
    esac
    [[ -x "$binary" ]] || { echo "Installed binary not found: $binary" >&2; return 1; }
    "$binary" --version
  fi
  node "$agentenv_root/lib/configure.mjs" "$agent" --bin "$prefix"
  # After configure: it rewrites the config files that declare the plugins.
  [[ "$config_only" == true ]] || install_plugins "$agent" "$binary" "$selected"
  echo "$agent baseline installed. Open a new shell to load PATH and environment changes."
}
