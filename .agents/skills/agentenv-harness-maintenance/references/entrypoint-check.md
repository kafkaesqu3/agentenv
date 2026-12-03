# Entrypoint check against a throwaway home

Run from the repo root. Stub every environment file the entrypoint sources.

```bash
H=$(mktemp -d)
mkdir -p $H/.agents/skills/demo $H/.claude $H/.codex $H/.config/opencode $H/.local/state/agentenv
touch $H/.agents/skills/demo/SKILL.md
for d in .claude .codex .config/opencode .local/state/agentenv; do echo : > $H/$d/env.sh; done
env -u CLAUDE_CONFIG_DIR -u CODEX_HOME -u OPENCODE_CONFIG_DIR HOME=$H bash docker/entrypoint.sh ls -l $H/.claude/skills
```

Expected: `demo -> .../.agents/skills/demo` is listed under `.claude/skills`. Invoke with `bash` because the committed mode of the script may not be executable.
