# Variant resolver for agentlaunch

Run the installed command from any directory, or use `./tools/agentenv` from a checkout. Resolution reads a local catalog. It works offline before an environment exists. The output describes the intended recipe. Live plugin activation, installed software versions, and MCP connectivity require separate runtime checks.

```sh
agentenv variant resolve --variant development --layer scraping --harness codex --target docker --json
agentenv variant resolve --variant development --variant web-research --harness claude --target sbx --json
agentenv variant resolve --harness opencode --target host --json
```

Repeat either selector. With no selectors the plan consists of the base variant. The harness and target are required. Omit `--json` for a short human-readable summary.

## Protocol v1

Read one JSON document from standard output. Exit 0 returns the plan. Exit 1 returns `schemaVersion` and an `error` object with a stable `code`, human-readable `message` and `sources`. Invalid command syntax exits 2 with a usage diagnostic on standard error. [Success response](examples/variants/development-scraping.json) · [Conflict response](examples/variants/conflict.json)

| Field | Meaning |
| --- | --- |
| `variantParents` | Parent of every visited variant, with `null` at base. A child can add layers and override its parent's settings. |
| `layers` | Effective layers in deterministic dependency order. Each has an ID, recipe version, effective settings, and origins. `explicit` means a layer flag, `variant:NAME` identifies a recipe that added it, and `required-by:ID` identifies a direct dependency edge. |
| `capabilities` | Software, plugins, skills, optional session MCP groups, and commands declared for this harness. Each capability lists its contributing layers. MCP group selection at launch remains a separate operation. |
| `environmentId` | SHA-256 of the protocol version, harness, target, ordered layer IDs, recipe versions, settings, and effective capabilities. Flag order, duplicate selectors, the names of equivalent variants, and provenance do not affect the ID. |
| `artifact` | The Docker target supplies a deterministic local image tag. Sandbox and host references are `null`. All targets report `availability: unchecked`. An image digest and an installed-selection record require a later provisioning step. |

Use the environment ID to compare harness-specific previews. Reusing a built artifact will also require checking its pinned parent and installed inventory. Host previews do not probe OS package availability.

## Catalog and conflicts

The bundled v1 catalog is one JSON file so the native and Docker installers can deploy it atomically using the existing file writer. Pass a complete catalog using `--catalog FILE` to try other recipes. A file error returns `invalid_catalog`. [First-party catalog](../lib/agentenv/catalog.json)

The `variants` map defines one root named `base`. Each child has one `extends` parent and can `add` layers. The `layers` map defines versioned recipes with optional `requires`, `conflicts`, `settings`, and `capabilities`. A setting's default defines its type (string, boolean, or integer). Capability declarations are scoped to `shared`, `claude`, `codex`, or `opencode`. Bump a layer's recipe version when its payload changes.

A child overrides inherited settings through `configure.<layer>.<key>`. Combining independent recipes with conflicting overrides returns `setting_conflict` with both owners. Mutually exclusive layers return `layer_conflict`. A missing layer or variant returns `unknown_layer` or `unknown_variant`, and a dependency or parent cycle returns `cycle`. Run the following command from the repo root to reproduce the checked-in conflict.

```sh
./tools/agentenv variant resolve --catalog tests/fixtures/variants/locale-catalog.json \
  --variant uk-web --variant us-web --harness codex --target docker --json
```

The first-party catalog describes the layer split under development. The existing installers still apply their current baseline plugins and instructions. [Migration and pilot checks](layer-pilots.md)
