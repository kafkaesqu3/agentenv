# Variant resolver for agentlaunch

Run the installed command from any directory, or use `./tools/agentenv` from a checkout. Resolution reads a local catalog. It works offline before an environment exists. The output describes the intended recipe. Live plugin activation, installed software versions, and MCP connectivity require separate runtime checks.

```sh
agentenv variant resolve --variant development --layer browsing --harness codex --target docker --json
agentenv variant resolve --variant development --variant web-research --harness claude --target sbx --json
agentenv variant resolve --harness opencode --target host --json
```

Repeat either selector. With no selectors the plan consists of the base variant. The harness and target are required. Omit `--json` for a short human-readable summary.

## Protocol v1

Read one JSON document from standard output. Exit 0 returns the plan. Exit 1 returns `schemaVersion` and an `error` object with a stable `code`, human-readable `message` and `sources`. Invalid command syntax exits 2 with a usage diagnostic on standard error. [Success response](examples/variants/development-browsing.json) · [Conflict response](examples/variants/conflict.json)

| Field | Meaning |
| --- | --- |
| `variantParents` | Parent of every visited variant, with `null` at base. A child can add layers and override its parent's settings. |
| `layers` | Effective layers in deterministic dependency order. Each has an ID, recipe version, effective settings, and origins. `explicit` means a layer flag, `variant:NAME` identifies a recipe that added it, and `required-by:ID` identifies a direct dependency edge. |
| `capabilities` | Software, plugins, skills, optional session MCP groups, and commands declared for this harness. Each capability lists its contributing layers. MCP group selection at launch remains a separate operation. |
| `environmentId` | SHA-256 of the protocol version, harness, target, ordered layer IDs, recipe versions, settings, and effective capabilities. Flag order, duplicate selectors, the names of equivalent variants, and provenance do not affect the ID. |
| `artifact` | The Docker target supplies a deterministic local image tag. The sbx target supplies an absolute kit directory and build ID when its sources are available. An existing validated kit reports `ready`. New sbx selections and all Docker previews report `unchecked`. Host previews have a null reference. |

Use the environment ID to compare harness-specific previews. Use the build ID to tell whether two artifacts used the same build inputs. Host previews do not probe OS package availability.

## Catalog and conflicts

The bundled v1 catalog is one JSON file so the native and Docker installers can deploy it atomically using the existing file writer. Pass a complete catalog using `--catalog FILE` to try other recipes. A file error returns `invalid_catalog`. [First-party catalog](../lib/agentenv/catalog.json)

The `variants` map defines one root named `base`. Each child has one `extends` parent and can `add` layers. The `layers` map defines versioned recipes with optional `requires`, `conflicts`, `settings`, and `capabilities`. A setting's default defines its type (string, boolean, or integer). Capability declarations are scoped to `shared`, `claude`, `codex`, or `opencode`. Bump a layer's recipe version when its payload changes.

A child overrides inherited settings through `configure.<layer>.<key>`. Combining independent recipes with conflicting overrides returns `setting_conflict` with both owners. Mutually exclusive layers return `layer_conflict`. A missing layer or variant returns `unknown_layer` or `unknown_variant`, and a dependency or parent cycle returns `cycle`. Run the following command from the repo root to reproduce the checked-in conflict.

```sh
./tools/agentenv variant resolve --catalog tests/fixtures/variants/locale-catalog.json \
  --variant uk-web --variant us-web --harness codex --target docker --json
```

## Saved variants

`agentenv variant save NAME` records a selection that `resolve`, `build` and the native
installers accept as `--variant NAME`. It resolves to the same `environmentId` as the one-off
selectors. The bundled `catalog.json` does not list saved variants. [Details](variants.md#saved-variants)

## Building and inspection

```sh
agentenv variant build --variant development --layer browsing --harness codex --target sbx --json
agentenv build --from development --layer browsing --harness codex --target docker --json
agentenv variant installed --json
agentenv variant installed --verify --json
```

`build` accepts the same repeated selectors as `resolve`. Both return the plan. On success `build` also sets `artifact.availability` to `ready`. Read stdout as JSON and send stderr to the build log.

| Target | Meaning of a ready artifact | Use from the launcher |
| --- | --- | --- |
| `sbx` | `reference` is a complete local v3 workload kit. Agentenv checks the source tree before reuse. | Pass the directory as the primary workload to `sbx create`, or set `AGENTLAUNCH_KIT` for the launch. The host sandbox builder builds the image on creation. |
| `docker` | `reference` is a local tag and `imageId` is the inspected Docker image ID. A matching environment label and build label allow reuse. | Launch the returned `imageId` to use the exact image from this build. |
| `host` | There is no artifact to build. A build request exits 1 with `unsupported_target`. | The native installers apply a selection. [Native installs](variants.md#native-installs) |

The build ID hashes the effective selection and packaged inputs, including the Dockerfile and its pinned parent. Changing an installer produces a new kit directory even when the logical environment ID stays the same. Upstream packages fetched at build time follow the installer versions, which include latest releases. `buildId` identifies the recipe inputs. Docker's `imageId` identifies the realized image.

Local kits live under `$XDG_CACHE_HOME/agentenv/kits/` (by default `~/.cache/agentenv/kits/`), at `<environment-id>/<build-id>/shell`. sbx takes the agent name from the last path component, so it must be `shell`. Kit preparation writes into a temporary directory, then publishes the complete directory by rename. Changed files in an existing kit cause `artifact_error`. Keep the kit directory available for agentlaunch to reopen the sandbox by its default name.

A plain `docker build .` or the repository's root workload kit installs the shared base for all three harnesses. Its build record uses Codex as the reference harness. Use `variant build --harness ...` for the inventory of a specific harness.

A native config-only install records the source checkout location. Supply `--source /path/to/agentenv` if the checkout moves. A missing checkout or different catalog leaves the sbx preview usable with a null reference and availability `source_unavailable` or `unsupported_catalog`. An explicit build requires the matching source catalog and payloads.

Inside a variant image, `installed` reads the build's verified record from `$AGENTENV_STATE_DIR/installed-selection.json` (normally `~/.local/state/agentenv/`). The record describes the effective layers and selected harness. Equivalent named recipes share this record. `--verify` checks the current files, plugin declarations and payloads, commands, and software against that record, including configuration visible through mounts. Drift returns exit 1 with `verification_failed`. Session MCP groups remain available for explicit enrollment. [Layer inventory and pilot checks](layer-pilots.md)
