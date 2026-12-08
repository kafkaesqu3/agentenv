# Roadmap

## Composable environments

- [ ] Design the agentlaunch TUI for configuring a launch, combining layers and variants, inspecting effective skills, plugins, and session MCPs, and saving a variant. Use the same agentenv resolver for the TUI and CLI. Settle where saved recipes live and what happens when provisioning is needed. [Launcher handoff](docs/agentlaunch-variants.md)
- [ ] Settle the upgrade default for existing installs. The proposed migration preserves their current developer features. [Design checkpoint](docs/superpowers/specs/2026-12-05-composable-layers-design.md)
- [ ] Implement the agentenv catalog and resolver. Cover single-parent inheritance, combining named selections and individual layers, dependency deduplication, setting conflicts, and an inspectable resolution consumable by agentlaunch.
- [ ] Split today's developer plugins and instructions out of base. Use the same resolved selection for plugin installation, config-only refresh, and updates across Claude Code, Codex, and OpenCode. [Migration inventory](docs/layer-pilots.md)
- [ ] Build and exercise browsing + developer and scraping + research + developer on plain Docker, a Docker Sandbox, and a native Debian host. Verify selection reuse, refresh of a persistent volume, and a downstream recipe pinned to a released parent.
- [ ] After verification, update the repository root `AGENTS.md` to route each change to its consuming layers and ask the owner when placement is ambiguous.
