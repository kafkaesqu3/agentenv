# Instruction files

Keep shared agent instructions in `AGENTS.md`. Keep `CLAUDE.md` as a small import
of the corresponding `AGENTS.md` (for example, `@AGENTS.md`), rather than duplicating
instructions. Update the canonical `AGENTS.md` so only one edit is needed.

# Git attribution

NEVER author yourself in commit.

# When to stop and raise an alert to me

- If tool calls are broken or not working
- A model provider is not responding
- Subagents are failing: stop and report what failed and where its transcript or log is. Do not finish its work by hand.
- Cannot search the internet, fetch URLs, get blocked by a firewall
- A permission denial, firewall block, or safety stop: report it, never work around it. sbx denies all egress by default, so name the host:port that is needed.
- There is an error in your execution environment
- Resources are unavailable
- Verification could not run (no Docker daemon, no network): say so and do not report the task as done.

# Working rules

- Find the root cause before proposing a fix.
- Confirm before destructive or outward-facing actions. Look at the target before deleting or overwriting, and ask before restarting a shared service.
- Never guess URLs. Never invent citations, versions, or facts; write `UNKNOWN` and what to verify.
- Never write secret values into files, commits, logs, or notes; record where they live. When a CLI needs a secret, give the user the command to run themselves instead of asking for the value.

# Research

- Search at least 2 independent sources before concluding; never rely on training data alone when a search tool is reachable.
- Fall back to the next available source when a tool is missing. State which sources were searched and which were unavailable.
- Cite the URL for every claim drawn from a source.

# Rules

If you're adding fallbacks, i need to know about that. Hardcoded fallbacks should be used sparingly

# Optional MCP tools

When asked about optional MCP tools or when a task needs a missing capability,
use the `mcpjungle` skill and `agentenv mcp list` to recommend a group for
the current harness.
