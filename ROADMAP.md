# Roadmap

## Composable environments

- [ ] Design the agentlaunch TUI for configuring a launch, combining layers and variants, inspecting effective skills, plugins, and session MCPs, and saving a variant. Use the same agentenv resolver for the TUI and CLI. Settle where saved recipes live and what happens when provisioning is needed. [Launcher handoff](docs/agentlaunch-variants.md)
- [ ] Settle the upgrade default for existing installs. The proposed migration preserves their current developer features. [Design checkpoint](docs/superpowers/specs/2026-12-05-composable-layers-design.md)
- [x] Ship the first-party catalog, read-only resolver, and success and conflict fixtures for agentlaunch. [Resolver contract](docs/variant-resolver.md)
- [ ] Build a Docker image from a resolution, record the installed selection, and compare the built inventory with the preview.
- [ ] Split today's developer plugins and instructions out of base. Use the same resolved selection for plugin installation, config-only refresh, and updates across Claude Code, Codex, and OpenCode. [Migration inventory](docs/layer-pilots.md)
- [ ] Build and exercise browsing + developer and scraping + research + developer on plain Docker, a Docker Sandbox, and a native Debian host. Verify selection reuse, refresh of a persistent volume, and a downstream recipe pinned to a released parent.
- [x] Add layer ownership and routing guidance to the repository instructions.
