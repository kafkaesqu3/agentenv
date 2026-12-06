# Roadmap

## Composable environments

- [ ] Agree with agentlaunch on the flags for selecting, combining, inspecting, and saving variants. Settle where saved recipes live and what happens when an environment needs provisioning. [Launcher handoff](docs/agentlaunch-variants.md)
- [ ] Settle the upgrade default for existing installs. The proposed migration preserves their current developer features. [Design checkpoint](docs/superpowers/specs/2026-12-05-composable-layers-design.md)
- [ ] Implement the agentenv catalog and resolver. Cover single-parent inheritance, combining named selections and individual layers, dependency deduplication, setting conflicts, and an inspectable resolution consumable by agentlaunch.
- [ ] Split today's developer plugins and instructions out of base. Use the same resolved selection for plugin installation, config-only refresh, and updates across Claude Code, Codex, and OpenCode. [Migration inventory](docs/layer-pilots.md)
- [ ] Build and exercise browsing + developer and scraping + research + developer on plain Docker, a Docker Sandbox, and a native Debian host. Verify selection reuse, refresh of a persistent volume, and a downstream recipe pinned to a released parent.
- [ ] After verification, update the repository root `AGENTS.md` to route each change to its consuming layers and ask the owner when placement is ambiguous.
