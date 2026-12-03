---
name: mcpjungle
description: Discover optional MCPJungle tool groups when the user asks what is available or the current task needs a capability missing from this session.
---

Run `agentenv mcp list` for the live group names, counts, and descriptions.
Inspect promising groups with `agentenv mcp show GROUP`. Choose the smallest
group or combination that covers the task. Name the specific tool that would
help and give the user a command for their current harness and working directory.

For a new session, use `agentenv mcp run --group GROUP -- CLIENT`. Repeat
`--group` for each group the next session needs, including any already in use.
Use `--all` when the user requests the full gateway.

To continue existing work, include the current session ID when known:

```sh
agentenv mcp run --group GROUP -- codex resume SESSION_ID
agentenv mcp run --group GROUP -- claude --resume SESSION_ID
agentenv mcp run --group GROUP -- opencode --session SESSION_ID
```

If the ID is unavailable, Codex and Claude support a session picker with
`resume` and `--resume` respectively. OpenCode supports `--continue` for the
last session. Preserve the user's launcher, including `codex-yolo` or
`claude-yolo` when applicable. Selection applies to the new process. Let
the user decide when to leave their current session.
