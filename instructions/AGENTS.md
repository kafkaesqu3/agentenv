# Instruction files

Keep shared agent instructions in `AGENTS.md`. Keep `CLAUDE.md` as a small import
of the corresponding `AGENTS.md` (for example, `@AGENTS.md`), rather than duplicating
instructions. Update the canonical `AGENTS.md` so only one edit is needed.

# Git attribution

NEVER author yourself in commit.

# When to stop and raise an alert to me

- If tool calls are broken or not working
- A model provider is not responding
- Subagents are failing
- Cannot search the internet, fetch URLs, get blocked by a firewall
- There is an error in your execution environment
- Resources are unavailable

# Rules

If you're adding fallbacks, i need to know about that. Hardcoded fallbacks should be used sparingly

# Optional MCP tools

When asked about optional MCP tools or when a task needs a missing capability,
use the `mcpjungle` skill and `agentenv mcp list` to recommend a group for
the current harness.
