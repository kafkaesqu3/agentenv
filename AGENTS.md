The purpose of this repository is to act as the golden image agent harness environment, of which all other agent environments will derive from. 
This repository is responsible for the following: 

- installation of existing harness frameworks (currently supported: claude code, codex, opencode)
- installation of system tools and utilities needed
- configuration of existing harnesses to the our standards (environments, hooks, core plugins/skills)
- maintenance of Docker images of the environment
- caller script to spawn the agent in containers or sandboxes

Future environments share the base. Keep base installs, hooks, skills, and instructions useful across all workflows. For a new tool, plugin, skill, MCP, prompt, or configuration change, identify its consuming layers in the [catalog](lib/agentenv/catalog.json). Put shared prerequisites in a reusable layer. When ownership is ambiguous, name the plausible layers and ask which should receive the change.

When a layer's payload changes, update its catalog version and the files packaged by `.dockerignore`. Verify the selected harness with `agentenv variant installed --verify --json` and check that a base-only build still has the intended inventory.

When finished, commit verified changes belonging to the task without asking for
separate confirmation. Leave unrelated user changes untouched, do not create empty
commits, and do not push unless requested. Report the commit hash or any blocker.

# INSTRUCTIONS

- I'll give you instructions on how i want my agents to look, and you update the configuration of the agent installed by this project, agentenv.

# RULES:

- Configs need to be kept as standard as possible. CLAUDE.md should refer to AGENTS.md. 
- Startup needs to be kept as fast as possible. Keep config changes that rely on external request done on build-time, so that run-time is quick to launch without having to wait for things to build or be fetched. 
- You should avoid leaving work uncommitted in git repositories. When you're done with a concrete task, you should commit it with a commit message
- Create PRs when finishing a branch
- If you need to change your sister project agentlaunch, you should NOT do that yourself. Explain the problem and what needs to be changed, and an agentlaunch agent will be responsible for fixing that