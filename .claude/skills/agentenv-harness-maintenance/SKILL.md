---
name: agentenv-harness-maintenance
description: Maintains the agentenv golden-image agent harness repo: its Docker entrypoint, installers, skill linking, and baseline configs for Claude Code, Codex, and OpenCode. Use when changing docker/entrypoint.sh, linking skills into ~/.claude or ~/.agents, editing install or config-only scripts, or adding launch-time behavior, or when the user mentions agentenv, golden image, agent harness, container entrypoint, startup time, config-only install, or skill linking.
---

# agentenv harness maintenance

Launch-time work stays shell-only and offline. `docker/entrypoint.sh` runs before every container start, so anything needing Node, the network, or a build belongs in the build-time installer.

## Rules
- Every change must apply to all harnesses and all future use cases (development, reverse engineering, CUA, scraping, data analysis). Do not add hooks, skills, or instructions that fit only one workflow.
- Only Claude needs skill links. Codex and OpenCode read `~/.agents/skills` natively; do not add link logic for them.
- `docker/link-skills.sh` must: no-op when `~/.agents/skills` is absent; skip skill directories without `SKILL.md`; never overwrite a real directory in Claude's `skills/` (warn on stderr and skip); remove only broken symlinks it created; honor `CLAUDE_CONFIG_DIR`.
- Launch never rewrites configuration. Config reaches existing volumes only through `/opt/agentenv/install.sh --config-only`.
- Keep README in sync with launch behavior. When asked to document a change after committing it, make a separate docs commit.

## Plugins
- Superpowers has native packages for all three harnesses, so install it in Claude Code, Codex, and OpenCode. Claude-format plugins (frontend-design, code-review, code-simplifier) stay Claude-only; say so rather than forcing them into other harnesses.
- Fetch plugins at build time (`lib/install.sh` and `lib/install.ps1`), never at launch, so containers start offline. Claude and Codex declare plugins in their config templates; OpenCode declares packages in `opencode.json` `plugins` and fetches them with `opencode plugin add`.
- The OpenCode fetch lands in `~/.cache/opencode`. Any Dockerfile cache cleanup must keep that directory, or OpenCode re-downloads on first launch.
- `--config-only` declares plugins but does not fetch them; a full install is required for the cache to exist.
- `opencode plugin list` does not show git-sourced plugins. Verify with `opencode run --network none --print-logs --log-level debug` and look for the `loading plugin` line.

## Verify before committing
1. `python3 -m unittest tests.test_link_skills`
2. `shellcheck docker/*.sh` with zero warnings.
3. Run the entrypoint against a throwaway home with stub `env.sh` files; see [references/entrypoint-check.md](references/entrypoint-check.md) for the exact commands.

## Commits
The repo often holds the user's uncommitted edits (for example `AGENTS.md` and `.claude/`). Run `git diff <file>` on each file you touched, then `git add <explicit paths>`. Never `git add -A`. Leave `.claude/` alone unless the task targets it.
