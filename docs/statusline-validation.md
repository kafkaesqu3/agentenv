# Validate the agent status displays

Run the Bash commands from the agentenv repository. Use a Linux or macOS
filesystem for the offline suites, which create symlinks. Run the PowerShell
check on Windows as well if you use the native installer.

## 1. Check the diff and the offline suites

```bash
git -c core.filemode=false status --short
git -c core.filemode=false diff --check
node --test tests/*.test.mjs
python3 -B -m unittest discover -s tests -p 'test_*.py'
```

If the checkout is mounted on a filesystem that disallows symlinks, copy the
current files, including the uncommitted changes, and run the suites there.

```bash
(
  copy=$(mktemp -d)
  trap 'rm -rf "$copy"' EXIT
  tar --exclude=.git --exclude=.validation --exclude=__pycache__ -cf - . | tar -xf - -C "$copy"
  cd "$copy"
  node --test tests/*.test.mjs
  python3 -B -m unittest discover -s tests -p 'test_*.py'
)
```

```powershell
pwsh -NoProfile -File tests/powershell-smoke.ps1
```

## 2. Install into a disposable home and make workspace fixtures

Keep this Bash shell open for the next three steps. The Git commit in this step
creates a disposable fixture separately from the agentenv checkout.

```bash
review=$(mktemp -d)
mkdir -p "$review/home" "$review/status-demo/docs" "$review/scratch"
git -C "$review/status-demo" init -qb main
git -C "$review/status-demo" -c user.name=Fixture -c user.email=fixture@example.invalid -c commit.gpgsign=false \
  commit -qm Initial --allow-empty
git -C "$review/status-demo" worktree add -qb acceptance "$review/linked"
mkdir "$review/linked/docs"

env -u OPENCODE_CONFIG HOME="$review/home" CLAUDE_CONFIG_DIR="$review/claude" \
  CODEX_HOME="$review/codex" OPENCODE_CONFIG_DIR="$review/open config" \
  bash install.sh --all --config-only
```

## 3. Check Codex's native fields

```bash
python3 - "$review/codex/config.toml" <<'PY'
import sys, tomllib
with open(sys.argv[1], 'rb') as config:
    print(tomllib.load(config)['tui']['status_line'])
PY
CODEX_HOME="$review/codex" codex -C "$review/status-demo/docs"
```

In Codex, open `/statusline` to inspect the selected fields. The footer starts
with model/effort, context used, and input/output/total token counters. Send a short
prompt to populate the counters. `in` includes cached input, and `used` counts
uncached input plus output. Project, branch, and hostname follow when available.
The native estimated cost
field displays only when an eligible Enterprise thread supplies it. Repeat with
`-C "$review/scratch"` to check the working-directory fallback. The disposable
Codex home may require sign-in for an interactive session.

## 4. Check Claude's rendered output without a provider call

```bash
claude_status() {
  WORKSPACE="$1" node -e 'console.log(JSON.stringify({
    workspace: {current_dir: process.env.WORKSPACE},
    model: {display_name: "Opus"}, effort: {level: "high"},
    context_window: {used_percentage: 25, remaining_percentage: 75},
    cost: {total_cost_usd: 0.42, total_duration_ms: 125000}
  }))' | COLUMNS="${2:-120}" AGENTENV_CLAUDE_PROVIDER=Anthropic \
    node "$review/claude/statusline.mjs"
}
claude_status "$review/status-demo/docs"
claude_status "$review/linked/docs"
claude_status "$review/linked/docs" 60
claude_status "$review/scratch"
printf '%s\n' '{}' | node "$review/claude/statusline.mjs"
```

Expect a blue `status-demo/docs` and cyan `main` or `acceptance` for the two
checkouts, and a blue `scratch` outside Git. Each fixture shows a green context
bar, `ctx 25% used / 75% left`, and a yellow `est. $0.42`. At 60 columns, the
bar shortens and optional labels may be omitted.
The empty payload should report `ctx n/a` with no dollar value.

For a live Claude check, pass the generated settings to an authenticated CLI
and send a short prompt. This starts a normal session in your existing Claude
home and can consume usage.

```bash
(cd "$review/status-demo/docs" && claude --settings "$review/claude/settings.json")
```

## 5. Check OpenCode in an interactive terminal

These commands create an empty session through the local OpenCode server. They
use a fresh data directory and make no inference request.

```bash
review_open() {
  env -u OPENCODE_CONFIG -u OPENCODE_CLI_CONFIG_CONTENT HOME="$review/home" \
    XDG_DATA_HOME="$review/data" XDG_CACHE_HOME="$review/cache" \
    XDG_STATE_HOME="$review/state" OPENCODE_CONFIG_DIR="$review/open config" \
    opencode "$@"
}
session=$(
  cd "$review/status-demo/docs" &&
  review_open api --standalone session.create --data '{"title":"Status display review"}' |
    python3 -c 'import json, sys; print(json.load(sys.stdin)["data"]["id"])'
)
review_open --standalone --session "$session" "$review/status-demo/docs"
```

Expect a row above the prompt with hostname, `status-demo`, `[main]`, and the
selected provider, model, and effort. With an empty session, it should show
`ctx n/a` and no estimate. Narrow the terminal to check that the row splits
and fits. Press `Ctrl+C` to exit, then run Mini from the same folder and check
its native footer. With an authenticated provider and a short completed prompt,
the full TUI should show both context percentages when capacity is known, and a
positive cost when OpenCode records one.

```bash
(cd "$review/status-demo/docs" && review_open mini --standalone --session "$session")
```

To check a positive estimate without a provider call, import a synthetic message
into the disposable OpenCode data directory. Choose a model from the first
command whose context capacity is known. The example uses OpenCode's Seaglass
model. The expected cost is `est. $0.42` and the percentages should add to 100.

```bash
review_open models --standalone
model=opencode/seaglass-alpha-free
(
  cd "$review/status-demo/docs"
  review_open session export --standalone "$session" > "$review/export.json"
  python3 - "$review" "$model" <<'PY'
import json, sys
from pathlib import Path
root = Path(sys.argv[1])
provider, model = sys.argv[2].split('/', 1)
fixture = json.loads((root / 'export.json').read_text())
info = fixture['info']
info['id'] = info['id'][:-1] + ('A' if not info['id'].endswith('A') else 'B')
tokens = {'input': 12000, 'output': 1000, 'reasoning': 1000, 'cache': {'read': 3000, 'write': 1000}}
info.update(title='Estimated cost fixture', cost=0.42, tokens=tokens)
fixture['messages'] = [{
    'id': 'msg_status_fixture', 'type': 'assistant', 'agent': 'build',
    'model': {'providerID': provider, 'id': model}, 'cost': 0.42, 'tokens': tokens,
    'content': [{'type': 'text', 'text': 'Offline status fixture'}],
    'time': {'created': 1, 'completed': 2},
}]
(root / 'estimate.json').write_text(json.dumps(fixture))
PY
  metered=$(review_open api --standalone POST /api/experimental/session/import \
    --data "$(cat "$review/estimate.json")" |
    python3 -c 'import json, sys; print(json.load(sys.stdin)["data"]["id"])')
  review_open --standalone --session "$metered"
)
```

## 6. Check the image and the named workspace mount

```bash
docker build -t agentenv-status-review .
bash tests/container-smoke.sh agentenv-status-review
docker run --rm -v "$review/status-demo:/workspace/status-demo:ro" \
  -w /workspace/status-demo/docs agentenv-status-review bash -ec '
    test "$(basename "$(git rev-parse --show-toplevel)")" = status-demo
    test "$(git branch --show-current)" = main
    printf "{\"cwd\":\"%s\"}\n" "$PWD" | node "$HOME/.claude/statusline.mjs"
  '
```

Expect the container hostname, `status-demo`, and `main`. On Linux, the files must
be readable by the image's UID 1000 and match Git's repository ownership check.
After exiting the review sessions, remove the disposable home and fixtures.

```bash
rm -rf "$review"
```
