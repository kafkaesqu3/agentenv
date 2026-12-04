# Instruction files

Keep shared agent instructions in `AGENTS.md`. Keep `CLAUDE.md` as a small import
of the corresponding `AGENTS.md` (for example, `@AGENTS.md`), rather than duplicating
instructions. Update the canonical `AGENTS.md` so only one edit is needed.

# When to stop and raise an alert to me

- If tool calls are broken or not working
- A model provider is not responding
- Subagents are failing
- Cannot search the internet, fetch URLs, get blocked by a firewall
- There is an error in your execution environment
- Resources are unavailable



# Git maintenance

Be sure to note when you arent operating in a git repository and cannot run commits. 

If you are running in a git repository, maintain .gitignore to exclude environment files, build artifacts, etc, to leave the repository in a clean state

### Verify fixes before closing or removing branches or worktrees

- Before claiming a fix landed, identify its commit or exact patch, inspect the  
diff, and verify the change exists in the destination. A branch name,  
ancestry, or `Already up to date` alone proves nothing about the fix.
- Before recommending branch or worktree cleanup, check for unmerged commits  
and uncommitted work. If the fix cannot be verified, say so and preserve the  
source branch and worktree.
- 

# Task completion

When the current working directory is inside a Git repository, automatically
commit your completed task changes after the relevant verification passes, before
reporting completion. Do not ask for separate commit confirmation.

Commit only changes belonging to the task; leave unrelated user changes untouched.
If there are no task changes, do not create an empty commit. Report the commit hash,
or explain any blocker that prevents committing. Do not push unless requested.

Outside a Git repository, complete the task without creating a repository just to
make a commit.

# Git operations

NEVER author yourself in commit. 

# Rules

If you're adding fallbacks, i need to know about that. Hardcoded fallbacks should be used sparingly

# Optional MCP tools

When asked about optional MCP tools or when a task needs a missing capability,
use the `mcpjungle` skill and `agentenv mcp list` to recommend a group for
the current harness.
