# Composable agentenv layers

## Resume here · 2026-12-08

The [catalog](../../../lib/agentenv/catalog.json) has since changed the layer layout described
below: Superpowers is in `base`, code review is part of `developer`, and scraping is part of
`browsing`. [Current layers](../../variants.md).

Agentenv can resolve first-party recipes, prepare local v3 workload kits for agentlaunch, build labeled Docker images, and check the selected inventory inside the guest. The launch-host contract is `variant build --target sbx ... --json` followed by `AGENTLAUNCH_KIT=<artifact.reference>`. The Docker and sandbox image installers apply the developer split. Native installs still use the existing defaults. The next acceptance check is a real TUI launch, a live inventory comparison, and reopening the same workspace on an sbx-capable host. [Resolver contract](../../variant-resolver.md) · [Agentlaunch handoff](../../agentlaunch-variants.md) · [Implementation to-do list](../../../ROADMAP.md)

The working direction is a first-party catalog in this repo, with an external catalog exercised by a downstream test. Agentenv owns portable recipes for Docker, Docker Sandboxes, and native hosts. The proposal gives fresh installs the base environment. Whether recognized existing installs should retain their developer features on upgrade is still open. The root `AGENTS.md` now directs maintainers to identify the consuming layers and ask when ownership is ambiguous. [Migration inventory and pilot checks](../../layer-pilots.md)

Base, development, and combined kit sources passed Docker's v3 descriptor validation and BuildKit's Dockerfile parser. In disposable homes the installed Claude, Codex, and OpenCode CLIs provisioned their development plugins, and Codex discovered the research skill through its app server. The available agentlaunch CLI forwarded the generated kit to a recording stand-in for `sbx` and reused its default sandbox name on a repeated selection. Live image builds, Chromium execution in the guest, and the finished TUI still need a host run.

## What a user can build

Keep a general-purpose base for Claude Code, Codex, and OpenCode. Give each optional capability a layer that can own software, plugins, skills, MCP declarations, settings, prompts, and agent instructions. A variant names a selection people want to share or publish. The same selection should be explainable and usable in a Docker image, a Docker Sandbox workload kit, or a native VPS installation.

For example, a developer can add browsing to a development image. A research team can fork that development variant and add scraping and research. Scraping brings browsing along. A maintainer should be able to tell which layer introduced every configured plugin and instruction.

## Approaches

The selected approach gives each variant one parent and any number of layers. Docker can reuse the parent's image, and capabilities such as browsing can appear on many branches. A separate Dockerfile for every combination would duplicate setup and leave native installers without a common recipe. A single image with session-time switches would ship every binary and make plain launches responsible for selecting configuration. Session-scoped MCP enrollment remains useful alongside build-time composition.

## Catalog and resolution

The base is the only root. The resolver's first release keeps variant and layer declarations in a single JSON catalog. The proposed payload layout puts named variants in `variants/<name>.yaml` and layer sources under `layers/<name>/`. Use stable IDs across target platforms and harnesses. These examples show a parent and its child.

```yaml
# variants/development.yaml
name: development
extends: base
add: [developer, code-review]
```

```yaml
# variants/research-dev.yaml
name: research-dev
extends: development
add: [research, scraping]
```

The scraping manifest declares `requires: [browsing]`. Resolving `research-dev` inherits developer and code-review from its parent, adds browsing through scraping, and adds research and scraping directly. Explicitly adding browsing again produces the same result. Resolve and validate the whole selection before running an installer. Diagnose missing IDs, parent and dependency cycles, unsupported required contributions, and conflicting contributions with their source names. Use a stable order for unrelated layers, independent of flag order. Dependencies precede their consumers.

A layer can contain shared assets and harness-specific contributions. A Claude plugin can be marked Claude-only. A portable skill may serve all three. Platform-specific installation steps declare their supported targets. A layer can declare typed settings, and a child can set them under `configure.<layer>.<setting>`. The closest explicit variant setting wins over its parent's value. Competing unrelated layers cannot silently overwrite each other's files, fields, or MCP server names. Reject incompatible contributions unless the layer exposes a setting that resolves the choice. Changing an installed binary or build-time option inherited from an image requires rebuilding from the ancestor before that choice.

For an external fork, resolve a release reference to an immutable source revision, qualify layer IDs by catalog, and record the parent image digest for image builds. Keep the downstream layer in the downstream repository. Resolve references during packaging or explicit installation. An offline config-only run uses the provisioned catalog. Publish the resolved selection, source revisions, settings, and artifact digests alongside the existing version inventory so an installed environment can explain its origin.

## Commands and delivery

These examples describe the proposed interface.

```sh
agentenv variant show research-dev
agentenv build --from base --layer browsing --layer developer
agentenv build --from development --layer scraping --layer research
./install.sh --variant research-dev
```

- **Docker.** Build the base once. Build a child from its pinned parent, fetch the additional plugin and software payloads, and materialize the complete configuration for the resulting environment. Keep the entrypoint local and fast.
- **Sandbox.** The first implementation prepares the complete resolved selection as one local v3 workload. Future registry distribution can package suitable shared payloads as mixins and a named combination as a kit set. The workload and mixins declare their credential requests and network requirements. Local trials can supply a mixin directory through `--kit`. A set descriptor references published components. Docker and native installation use the same agentenv selection independently of `sbx`. [Docker kit sets](https://docs.docker.com/ai/sandboxes/customize/author/kit-sets/) · [Local mixin trials](https://docs.docker.com/ai/sandboxes/customize/author/tool-mixins/)
- **VPS.** The Bash installer applies the same resolved recipe for the selected agents and operating system. Keep equivalent selection on the existing PowerShell path. System packages use the platform installer. User configuration goes into the target user's harness directories.
- **Updates and existing volumes.** Record the requested variant, extra layers, resolved versions and managed assets per selected harness in its config directory. Keep the baked selection separately in the image. Native updates refresh the agentenv release and re-resolve the saved selection against that release. External parents remain pinned until the recipe changes. Config-only replays the locally available resolution, performs no fetches, and reports missing payloads. A mounted volume with a selection that differs from the image keeps its record. An explicit refresh identifies the mismatch and the selection the operator can apply. Refresh a single harness without changing the selection of others. Shared skills needed by multiple harnesses must remain available to their owners without exposing unselected skills through a global discovery path.
- **Proposed migration, pending owner decision.** A fresh install defaults to base. When updating an existing agentenv installation with the old managed plugin declarations and no layer record, preserve its feature set by mapping it to development and report the mapping. An explicit `--variant base` selects the new base. An unfamiliar config or vendor cache alone is insufficient evidence to adopt those assets. Re-render managed configuration with the existing backups, disable previously managed plugins when deselected and remove only unchanged assets recorded as agentenv-owned. Leave modified files, unrelated plugins, credentials, sessions, and installed system packages intact. Surface any name collision that prevents activating the requested configuration.

## First migration and routing

| Owner | Initial contents |
| --- | --- |
| Base | Harness binaries, shared runtime tools, telemetry and history preferences, terminal/status displays, Claude onboarding, the generic MCPJungle launcher and discovery skill, and shared operational instructions such as reporting tool or provider failures. Preserve the user's no-attribution policy everywhere a harness can create commits or PRs. |
| Developer | Superpowers for all three harnesses, Claude frontend-design and code-simplifier, repository documentation conventions, Git maintenance and commit workflows, and the development-specific Docker preference. Start with the current native plugin identities for each harness. |
| Code review | Claude's code-review plugin. The named development variant includes this layer alongside developer to preserve the earlier plugin selection. A custom build can select either capability alone. Codex already supplies a native review command. |
| Browsing, scraping, research | Pilot these independently and in combination. Browsing owns browser tooling and usage instructions. Scraping owns extraction behavior and requires browsing. Research owns source-gathering and citation prompts. Each pilot should have a local fixture and an observable result. |

Use a single canonical source for each instruction fragment. Render the base and selected fragments once, in dependency order, into the harness-level `AGENTS.md`. Keep Claude's `CLAUDE.md` as its short import and keep OpenCode's explicit instruction-file registration. Apply the same resolution to plugin declarations and full-install fetches in Bash and PowerShell. Keep OpenCode's local status display independently of its Superpowers package.

Exercise the first browser payload on the project's Debian image, its sandbox kit, and a Debian VPS. Use a fixture that fills a table through local JavaScript. Browsing must see the rendered values, scraping must return both normalized rows, and the research prompt must cite each supplied source and mark an unsupported claim as unknown. Run the shared prompt fixtures with the normal Claude, Codex, and OpenCode launchers. Exercise native config selection on Bash and PowerShell. Mark the browser payload's other platforms as unsupported until their browser provisioning is verified. [Harness inventory and pilot prompts](../../layer-pilots.md)

After the implementation is verified, update the **repository root** `AGENTS.md` with a short routing rule. For each new software package, prompt, plugin, skill, MCP, agent, or config change, identify the consuming layer or layers. Put shared prerequisites in the narrowest reusable layer. Reserve base for requirements shared by all environments. When the request leaves ownership ambiguous, name the plausible layers and ask the author which should receive it before changing defaults. Keep this maintainer rule out of the instructions installed into end users' environments.

## Acceptance checks

1. Inspect a fresh base and a development install for each harness. Confirm the selected plugin declarations, recorded fetch commands, rendered instructions, and preserved status displays. Use normal harness entry points for plugin tests. The stripped-down launchers intentionally suppress features.
2. Resolve both example combinations with permuted and duplicate layer flags. Check identical results, ownership explanations, a single browser installation, and actionable conflict and cycle errors before mutation.
3. Use a disposable home for native install, update, config-only, failure/retry, and migration checks. Exercise a mounted configuration directory. Repeat configuration offline and confirm it preserves the selection.
4. Build and inspect a child image and a sandbox kit from the same resolved selection. Start each without fetching install payloads. Exercise scraping against a local HTML fixture and research against supplied sources. Scope any live browser access to the kit's declared network policy.
5. Fork a released parent into a second catalog and add a local instruction layer. Verify the pinned parent, downstream source identity, and composed instructions on the resulting artifact.

The file parser, build orchestration, and exact registry and tag names are implementation choices. Publication is a separate explicit operation.
