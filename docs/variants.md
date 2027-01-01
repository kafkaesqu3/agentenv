# Variants and layers

A **layer** is a building block that adds capabilities to an environment. A **variant** is a
named list of layers. Layers hold the contents; variants only choose which layers you get.

The source of truth is [the catalog](../lib/agentenv/catalog.json). Update this page when it
changes.

## How they combine

- A variant `extends` one parent and can `add` layers and `configure` their settings.
- A layer declares software, plugins, skills, commands and MCP groups. It can also `require`
  or `conflict` with other layers and define settings.
- `base` is both the root variant and a layer. Every selection includes it.
- You can repeat `--variant` and `--layer`. The result is the union of all selected layers.
- The layers, settings, harness and target define the environment. Variant names do not.

## Variants

| Variant | Extends | Adds | Resulting layers |
| --- | --- | --- | --- |
| `base` | | `base` | base |
| `development` | `base` | `developer` | base, developer |
| `web-research` | `base` | `browsing`, `research` | base, browsing, research |
| `research-dev` | `development` | `browsing`, `research` | base, developer, browsing, research |

- **`base`**: a general-purpose agent with no task-specific tools.
- **`development`**: writing, reviewing and committing code.
- **`web-research`**: reading the web and answering questions with sources.
- **`research-dev`**: development work that also needs web research.

## Layers

### `base`

The image itself provides Claude Code, Codex, OpenCode, the shared command-line tools, the
harness settings, the `agentenv` command and the [base instructions](../instructions/AGENTS.md).
The layer adds:

| Harness | Adds |
| --- | --- |
| Claude Code | Superpowers plugin |
| Codex | Superpowers plugin, `codex review` command |
| OpenCode | Superpowers plugin, statusline plugin |

It has no skills and no MCP servers.

### `developer`

| Harness | Adds |
| --- | --- |
| All | [developer instructions](../instructions/developer.md) |
| Claude Code | `frontend-design`, `code-simplifier` and `code-review` plugins |

### `browsing`

Covers browsing and scraping, for all harnesses.

| Kind | Adds |
| --- | --- |
| Software | Chromium |
| Skills | `scraping`, `mcpjungle` |
| MCP groups | `browsing`, `firecrawl` |

Chromium's sandbox works in a Docker Sandbox. A plain `docker run` with default security settings
blocks the namespaces it needs, and Chromium exits at startup unless given `--no-sandbox`.

### `docker`

For all harnesses. No variant includes it; add it with `--layer docker`.

| Kind | Adds |
| --- | --- |
| Software | Docker Engine, CLI, buildx and compose; `agent` joins the `docker` group |

In a Docker Sandbox (`--target sbx`) the sandbox starts its own `dockerd`, private to that
microVM. A `--target docker` image has the CLI but no running daemon. Do not mount the host
socket or use `--privileged` without accepting that either one gives the agent root on the host.

### `research`

For all harnesses.

| Kind | Adds |
| --- | --- |
| Skills | `research`, `mcpjungle` |
| MCP groups | `research` |

## MCP groups

A layer only lists the groups that suit it. It does not configure an MCP server. Attach a group
when you launch a harness:

```sh
agentenv mcp run --group research -- claude
```

The `mcpjungle` skill tells the agent how to find and recommend groups.

## Usage

```sh
# Preview a selection
agentenv variant resolve --variant development --layer research --harness claude --target docker

# Build a Docker image (use --target sbx for a sandbox kit)
agentenv variant build --variant research-dev --harness codex --target docker --json

# Inside a built environment, check what is installed
agentenv variant installed --verify
```

A plain `docker build .` or the root sandbox kit gives you `base`.

## Native installs

The installers take the same selectors. The request is remembered per harness, so `update.sh`,
`update.ps1` and `--config-only` keep it.

```sh
./install.sh --variant base
./install.sh --claude --variant development --layer research
```

```powershell
.\install.ps1 -Variant development -Layer research
```

- A native install with no recorded request uses `development`, whether it is new or predates
  selections. `base` is opt-in.
- The request is stored in `agentenv-selection.json` in each harness's config directory.
- Deselected plugins are disabled and deselected layer skills are unlinked. Installed software
  and plugin files stay on disk.
- The `mcpjungle` discovery skill is installed for every native selection.
- `browsing` installs Chromium on Debian only. Elsewhere, install `chromium` first. `docker`
  is never installed natively; install Docker first. A config-only run installs no software.

## Saved variants

```sh
agentenv variant save my-blend --variant development --layer research
agentenv variant resolve --variant my-blend --harness codex --target sbx
```

Saved variants go to `$XDG_CONFIG_HOME/agentenv/variants.json` (`~/.config` by default) on that
machine. A selection with one `--variant` keeps following it. Several are flattened to their
current layers. `save` never replaces a name; edit the file to change or remove one.
`--catalog` ignores saved variants.

See [the resolver protocol](variant-resolver.md) for output fields, errors and artifacts.

## Changing the catalog

Add a layer for a new capability. Add a variant for a combination you keep selecting. Bump a
layer's `version` when its contents change.
