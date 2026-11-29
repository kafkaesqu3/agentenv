#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
register_daily=false
agents=()
for arg in "$@"; do
  case "$arg" in
    --register-daily) register_daily=true ;;
    --claude|--codex|--opencode) agents+=("$arg") ;;
    -h|--help)
      echo 'Usage: ./update.sh [--register-daily] [--claude] [--codex] [--opencode]'
      exit 0 ;;
    *) echo "Unknown option: $arg" >&2; exit 2 ;;
  esac
done

if $register_daily; then
  if ! command -v crontab >/dev/null; then
    echo 'Install and enable cron before registering daily updates.' >&2
    exit 1
  fi

  # Cron runs a POSIX shell with a minimal PATH. Keep the provisioned tool paths.
  quote() { printf "'%s'" "${1//\'/\'\\\'\'}"; }
  command_line="PATH=$(quote "$PATH") GIT_TERMINAL_PROMPT=0 $(quote "$BASH") $(quote "$root/update.sh")"
  for agent in ${agents[@]+"${agents[@]}"}; do
    command_line+=" $agent"
  done
  if [[ $command_line == *$'\n'* || $command_line == *$'\r'* ]]; then
    echo 'Cron paths must fit on one line.' >&2
    exit 1
  fi
  command_line=${command_line//%/\\%}

  marker='# agentenv daily update'
  if ! existing=$(LC_ALL=C crontab -l 2>&1); then
    case "$existing" in
      *'no crontab for '*) existing='' ;;
      *) printf '%s\n' "$existing" >&2; exit 1 ;;
    esac
  fi
  {
    while IFS= read -r line; do
      if [[ -n $existing && $line != *" $marker" ]]; then
        printf '%s\n' "$line"
      fi
    done <<< "$existing"
    printf '0 3 * * * %s %s\n' "$command_line" "$marker"
  } | crontab -
  echo 'Registered agentenv daily update at 3:00 a.m. local time.'
  exit 0
fi

changes=$(git -C "$root" status --porcelain)
if [[ -n $changes ]]; then
  echo 'The agentenv checkout has local changes. Use a clean checkout for automatic updates.' >&2
  exit 1
fi
git -C "$root" pull --ff-only
exec bash "$root/install.sh" --skip-tools ${agents[@]+"${agents[@]}"}
