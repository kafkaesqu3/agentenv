# Agentlaunch handoff · composable agentenv environments

The TUI brief and CLI sketches below predate the current catalog: `scraping` is now part of
`browsing`, and `code-review` is part of `developer`. See [variants and layers](variants.md).

## Running a selection with `--sbx`

Run the TUI on a host where `agentenv variant build --help` succeeds. During development, prepend the variant-capable checkout's `tools/` directory to PATH before starting agentlaunch.

The TUI can use the same command for one named variant, a combination of variants, or a list of layers. On every edit, run `agentenv variant resolve` with the harness, target, and repeated selectors. At launch, call `agentenv variant build` with the same arguments and check its exit status. For example, from the project to mount on the launcher host:

```sh
kit=$(agentenv variant build --variant development --layer browsing \
  --harness codex --target sbx --json | jq -er '.artifact.reference') &&
  AGENTLAUNCH_KIT="$kit" agentlaunch launch codex --sbx
```

Pass `artifact.reference` as the **primary workload** argument to `sbx create`. It is a local directory containing the workload descriptor, Dockerfile, selection, and the files needed to build it. Its path incorporates the effective selection and build inputs. Agentlaunch's default sandbox naming includes the kit path. A changed selection or changed kit source therefore creates a separate sandbox for the same workspace. Equivalent selections reuse the same path. A launcher with custom sandbox names must also check the selected kit before reopening one.

For sbx, `ready` means the kit directory is prepared. The host still needs a working sandbox builder and VM runtime. The generated descriptor carries the existing credential and runtime network declarations. Selecting browsing installs Chromium. Access to a specific site depends on the sandbox's network policy. Session MCP enrollment and provider selection remain launcher choices.

Inside the guest, compare `agentenv variant installed --verify --json` to the preview's `environmentId`. The `installed` object reports the selected harness's software, plugins, skills, and commands. For plain Docker, request `--target docker` and launch `artifact.imageId`. [Protocol and error behavior](variant-resolver.md)

## Original TUI brief

Give me a terminal UI in agentlaunch where I can configure a launch, see which capabilities the agent will have, and start it. I want to pick a saved variant, combine variants, or add individual layers for one session. The same selection should work with Claude Code, Codex, or OpenCode on Docker, Docker Sandboxes, and a native host or VPS. Agentlaunch owns the launch screen, harness, runtime, and provider profile. Agentenv supplies the recipes and build artifacts.

A **layer** supplies a capability such as browsing, scraping, research, or developer tools. It can bring software, plugins, MCP declarations, skills, prompts, and instruction fragments. A **variant** is a named recipe with one parent and selected layers. For example, `development` includes developer tools and code review. A `web-research` recipe could include scraping and research. Scraping requires browsing. Combining those recipes should install the browser once and keep the review tools inherited from development.

## Terminal launch screen

Start with a saved variant or an empty selection on base. Let me change the harness, runtime, provider profile, and model on the same screen. As I select variants or toggle layers, ask agentenv to resolve the draft. Show what I selected, what it brings in, and why. For example, removing scraping should also remove browsing when scraping was its only consumer. An explicitly selected browsing layer stays selected.

```text
Launch agent
Harness          Codex          Runtime          Docker
Provider profile work           Model            Profile default
Variants         development
Extra layers     scraping

Effective layers
  developer      from development
  code-review    from development
  scraping       selected
  browsing       required by scraping

Session MCPs     browsing
Environment      Local image needs a build

[Inspect capabilities]   [Save variant…]   [Build and launch]
```

**Inspect capabilities** shows what the selected harness can use. For Docker, show the image inventory first, then check the effective config when a container and its mounts are available. A plugin can be present in the image and disabled by a mounted config or by the selected launcher. Report that reason. For a skill, show where the harness discovers it. For an MCP group, distinguish selection for the upcoming session from a verified connection. Picking the browsing layer and enrolling the browsing MCP group are independent choices.

**Launch** uses the draft once. Label the action with the actual work, such as **Build and launch** for a missing image. Editing the selection only previews that work. **Save variant** records the reusable environment recipe. The provider profile, model override, and session MCP choices belong to the launch. A settings conflict should name both sources and let me resolve it before provisioning. The TUI and the scriptable CLI should pass the same selection to agentenv.

## Agentlaunch CLI design sketches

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

The checked-in success and conflict responses are fixtures for the TUI. The resolve, build, and installed commands share a versioned JSON protocol. [Resolver contract](variant-resolver.md)

**Agentlaunch** collects the selection and target, asks agentenv to resolve it, and launches the resulting environment with the requested harness and provider profile. Offer a way to preview the effective layers and their origins before building. Include the resolved environment identity when choosing a cached image or persistent sandbox. Reordering equivalent flags should reuse the environment. Requesting a materially different selection should preserve the earlier workspace and select a compatible environment.

**Agentenv** owns the catalog, dependency resolution, configuration, and provisioning. The CLI accepts a catalog file, selected variant names, extra layer IDs, target, and harness. It returns the effective parent, ordered layers with versions and settings, a stable identity, and the artifact reference or native provisioning status when available. Surface a conflict with both sources before any build or install. An immutable Docker parent digest, sandbox workload and mixins, or native installer can satisfy the same selection for its respective target.

For **combining named variants**, the proposed rule is to combine their effective layer selections and settings when they share a compatible base. Each published image still has one parent. Shared dependencies appear once. If two recipes require conflicting parent contents, versions, or settings, show the conflict regardless of flag order. A saved combination should resolve identically to its one-off equivalent at the same catalog revision.

## Decisions for agentlaunch

1. Choose how to open the TUI alongside existing direct launches, the equivalent flags for automation, and where saved variants live so the same name can be used from another host.
2. Choose whether a launch with a missing artifact should build it, pull it, or direct the user to an explicit provisioning command. On a native host this may install OS packages. A proposed default is to launch an already provisioned selection and make machine changes explicit.
3. Decide how to represent the requested selection and resolved identity in an existing workspace. Define how reopening a persistent sandbox behaves after the catalog or a parent image changes.

The first integration test should select development plus scraping in the TUI, see browsing added once, save the variant, and reopen it through the CLI. Both paths should resolve to the same identity for a given target. Launch the selection on Docker and `sbx`, and inspect it on a native host. [Agentenv design](superpowers/specs/2026-12-05-composable-layers-design.md) · [Pilot fixtures](layer-pilots.md)
