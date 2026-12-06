# Agentlaunch handoff · composable agentenv environments

## Feature request

Let me use agentlaunch flags to launch a named agentenv variant, combine existing variants or individual layers for one session, and save a combination under a name I can reuse. I want the same selection to work with Claude Code, Codex, or OpenCode on Docker, Docker Sandboxes, and a native host or VPS. Today agentlaunch selects the harness, runtime, and provider profile. Composable environments are proposed work in both projects.

A **layer** supplies a capability such as browsing, scraping, research, or developer tools. It can bring software, plugins, MCP declarations, skills, prompts, and instruction fragments. A **variant** is a named recipe with one parent and selected layers. For example, `development` includes developer tools and code review. A `web-research` recipe could include scraping and research. Scraping requires browsing. Combining those recipes should install the browser once and keep the review tools inherited from development.

## What the flags could feel like

These are sketches for the agentlaunch maintainer. The installed CLI already recognizes `launch`, the harness name, `--docker`, `--sbx`, `--host`, and the provider `--profile`. The variant commands and selection flags below are proposals.

```sh
# Add browsing to developer tools for this Docker launch.
agentlaunch launch codex --docker --layer browsing --layer developer

# Combine two named recipes for a sandbox session.
agentlaunch launch claude --sbx --variant development --variant web-research

# Save that combination, then select it by name on a provisioned VPS.
agentlaunch variant create research-dev --variant development --variant web-research
agentlaunch launch opencode --host --variant research-dev
```

## Where the two projects meet

**Agentlaunch** collects the selection and target, asks agentenv to resolve it, and launches the resulting environment with the requested harness and provider profile. Offer a way to preview the effective layers and their origins before building. Include the resolved environment identity when choosing a cached image or persistent sandbox. Reordering equivalent flags should reuse the environment. Requesting a materially different selection should preserve the earlier workspace and select a compatible environment.

**Agentenv** owns the catalog, dependency resolution, configuration, and provisioning. The proposed interface takes the catalog revision, selected variant names, extra layer IDs, target, and harness. It returns the effective parent, ordered layers with versions and settings, a stable identity, and the artifact reference or native provisioning status when available. Surface a conflict with both sources before any build or install. An immutable Docker parent digest, sandbox workload and mixins, or native installer can satisfy the same selection for its respective target.

For **combining named variants**, the proposed rule is to combine their effective layer selections and settings when they share a compatible base. Each published image still has one parent. Shared dependencies appear once. If two recipes require conflicting parent contents, versions, or settings, show the conflict regardless of flag order. A saved combination should resolve identically to its one-off equivalent at the same catalog revision.

## Decisions for agentlaunch

1. Choose the flag spelling for repeated layers and named variants, the preview command, and where a saved recipe lives so the same name can be used from another host.
2. Choose whether a launch with a missing artifact should build it, pull it, or direct the user to an explicit provisioning command. On a native host this may install OS packages. A proposed default is to launch an already provisioned selection and make machine changes explicit.
3. Decide how to represent the requested selection and resolved identity in an existing workspace. Define how reopening a persistent sandbox behaves after the catalog or a parent image changes.

The first integration test should launch the same named combination on Docker and `sbx`, inspect its resolved layers on a native host, and show that repeating or reordering inputs yields the same identity *for a given target*. The provider profile remains independently selectable. [Agentenv design](superpowers/specs/2026-12-05-composable-layers-design.md) · [Pilot fixtures](layer-pilots.md)
