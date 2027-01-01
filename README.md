# agentenv

Agentenv installs and configures Claude Code, Codex, and OpenCode for Docker images, Docker Sandboxes, and native hosts. Docker and sandbox builds can add task-specific layers to a shared base.

## Features

- Combine named variants and layers and preview the effective plugins, skills, commands, software, and optional MCP groups for one harness.
- Build a local Docker image or prepare a local v3 workload kit for agentlaunch.
- Read the installed selection and check its payloads inside the resulting environment.
- Select MCP groups per session; the browsing and research layers add the MCPJungle discovery skill.

## Launch a sandbox variant

On the **launcher host**, run the following from the project you want mounted. Put the variant-capable agentenv checkout first on PATH so the TUI and CLI find the same executable.

```sh
export PATH="/absolute/path/to/agentenv/tools:$PATH"
kit=$(agentenv variant build --variant development --layer browsing \
  --harness codex --target sbx --json | jq -er '.artifact.reference') &&
  AGENTLAUNCH_KIT="$kit" agentlaunch launch codex --sbx
```

Kit preparation works offline. Agentlaunch supplies the resulting directory to `sbx create`. The first creation builds the image and fetches its dependencies. The default sandbox name includes the kit path, so repeating the selection can reopen the same VM. A native config-only install also deploys the `agentenv` command and records its source checkout. [Agentlaunch handoff](docs/agentlaunch-variants.md)

For a plain Docker image, change the target and run the image directly. The same flags work with `variant resolve` for an offline preview.

```sh
image=$(agentenv variant build --variant development --layer browsing \
  --harness codex --target docker --json | jq -er '.artifact.imageId') &&
  docker run --rm "$image" agentenv variant installed --verify --json
```

## Layer configuration

The image base includes all three harnesses, their status displays, shared instructions, and the `agentenv mcp` command. Base also includes Superpowers for all three harnesses. `development` adds the `developer` layer. The selected harness receives its plugins, skills, and instruction fragments. Image-wide software such as Chromium is shared. [Variants and layers](docs/variants.md) · [Resolver protocol](docs/variant-resolver.md)

| Layer | Claude Code | Codex | OpenCode |
| --- | --- | --- | --- |
| Developer | frontend-design, code-simplifier, code-review, developer instructions | Developer instructions (built-in `codex review` is in base) | Developer instructions |
| Browsing | Chromium, scraping skill | Chromium, scraping skill | Chromium, scraping skill |
| Research | research skill | research skill | research skill |
| Docker (`--layer docker`) | Docker Engine, buildx, compose | Same | Same |

Full image builds fetch the selected plugins. An explicit `install.sh --config-only` refresh reapplies the baked configuration offline. Existing native Bash and PowerShell installs retain their development defaults. The developer instruction fragment carries the repository and commit workflow. Claude loads the rendered instructions through its `@AGENTS.md` import. [Base instructions](instructions/AGENTS.md) · [Developer instructions](instructions/developer.md)

Claude's config step merges `hasCompletedOnboarding: true` into `~/.claude.json` (or `$CLAUDE_CONFIG_DIR/.claude.json` when set). It preserves other keys and leaves an unparseable file untouched. Use `cc-switch` to choose Claude model tiers.

## Select MCP tools for one launch

The installers provide `agentenv mcp`. Native installs and the `browsing` and `research`
layers also provide the `mcpjungle` discovery skill.
Plain `claude`, `codex`, and `opencode` launches make no agentenv request to
MCPJungle. List the live catalog or inspect the tools in one group on demand:

```sh
agentenv mcp list
agentenv mcp show research
agentenv mcp run --group search -- codex
agentenv mcp run --group research --group memory -- claude --resume
agentenv mcp run --group browsing -- opencode --continue
agentenv mcp run --all -- codex
```

Selections apply to the launched process. Additional client arguments follow
the client name. The Docker image also supports `claude-yolo` and `codex-yolo`.
With launchers that skip shared instructions, use `agentenv mcp list` directly.
Each selected group has its own client name, so overlapping groups can expose
the same tool twice. `--all` uses the gateway's aggregate endpoint, including
tools outside any group. OpenCode uses a standalone server for this launch.

The default gateway is `http://100.85.107.118:8080`. Set
`AGENTENV_MCPJUNGLE_URL` to use another base URL reachable from the agent's
environment. Group discovery reads `/api/dashboard/tool-groups` and uses the
advertised Streamable HTTP endpoints. Groups without descriptions display
their contributing servers. The launcher uses Python 3 from the shared
toolchain. Existing installations can pick it up with `--config-only` (or
`-ConfigOnly` on Windows).

## Docker image: agentenv-base

The shared image uses Docker Hardened Images' Debian 13 shell sandbox template
(`docker.io/dhi/sbx-templates:shell`, pinned by digest), includes all three agents,
and runs as `agent` (UID/GID 1000) with passwordless sudo. Its home is
`/home/agent`, working directory is `/workspace`, and default command is Bash.

```bash
docker build -t agentenv-base .
docker run --rm -it agentenv-base
project="/workspace/$(basename "$PWD")"
docker run --rm -it -v "$PWD:$project" -w "$project" agentenv-base codex
docker run --rm -it -v "$PWD:$project" -w "$project" agentenv-base claude
docker run --rm -it -v "$PWD:$project" -w "$project" agentenv-base opencode
docker run --rm agentenv-base bash /opt/agentenv/doctor.sh
docker run --rm --user root agentenv-base bash -c 'id'
bash tests/container-smoke.sh agentenv-base
```

Use `docker build --no-cache -t agentenv-base .` to refresh system packages and
agents. Update the parent digest in the Dockerfile to refresh the hardened
template. The template supplies the `agent` account, sudo, Node/npm and shared
tools. The build adds fd, installs the three agents, applies configuration and
runs doctor. Installed versions are recorded under
`/home/agent/.local/state/agentenv/manifests/`.

The entrypoint loads shared and agent environment files before executing commands.
`docker exec` and downstream Dockerfile `RUN` instructions bypass it; invoke
`/opt/agentenv/docker/entrypoint.sh COMMAND...` when those environments are needed.
Core executable paths are also set in image metadata.

Run `claude-yolo` or `codex-yolo` inside the container, or pass either command
directly to `docker run`. Both forward CLI arguments and skip agent permission
prompts. Claude uses bare mode, which uses API-key authentication for Anthropic.
Codex disables its internal sandbox, hooks, plugins, and configured developer
and project instructions.

Mount workspaces explicitly. A named mount directory preserves the checkout
name for status displays. Startup preserves mount ownership; on Linux the
mounted files must be accessible to UID/GID 1000, or you can explicitly run as
root. Root execution keeps the image's `/home/agent` environment. No credentials
are included. Authenticate at runtime and persist selected configuration/state
directories as needed. For example, a fresh Docker named volume initializes from
the image's existing directory:

```bash
docker run --rm -it -v agentenv-codex:/home/agent/.codex \
  -v "$PWD:/workspace" agentenv-base codex
```

Existing volumes and bind mounts hide the image's files at their mount points.
Do not replace the entire `/home/agent`: it contains installed executables as well
as configuration. Mounts over configuration directories must retain or provision
their generated `env.sh` and baseline assets. The entrypoint fails clearly if an
environment file is missing. Configuration-directory overrides follow the native
installer conventions and require provisioning first; startup never rewrites
configuration. Persistent configurations do not automatically receive later image
updates; apply `/opt/agentenv/install.sh --config-only` deliberately when needed.
At launch the entrypoint only symlinks skills from `~/.agents/skills/<name>` into Claude's `skills/` directory (Codex and OpenCode read `~/.agents/skills` natively).

Downstream images add their own task-specific dependencies:

```dockerfile
FROM agentenv-base
USER root
RUN apt-get update && apt-get install -y --no-install-recommends YOUR_PACKAGES \
    && rm -rf /var/lib/apt/lists/*
USER agent
```

## Docker Sandboxes microVM

The repository root is a v3 workload kit for local Docker Sandboxes. It uses the
same Dockerfile and starts Bash. From the agentenv checkout, run the following
with the project directory you want available inside the VM:

```bash
# Once on the host, for a ChatGPT subscription (skip if already stored)
sbx secret set openai --oauth

# Create the sandbox and open its shell
sbx run --name my-project "$PWD" /absolute/path/to/project

# Inside the shell, start codex, claude or opencode. Exit the CLI to return to Bash.
codex
```

Use `sbx secret set openai` for an OpenAI API key. Claude Code supports
`sbx secret set anthropic --oauth` and `sbx secret set anthropic` for an
Anthropic API key. Both services are optional. OpenCode uses the OpenAI
credential through its own provider configuration. All agents in one VM share
its network access and can use its authorized providers.

On first interactive creation, approve the credential mechanism and domains
you intend to use. Docker records this approval per service and domain in
`~/.config/sbx/credentials.yaml`. Storing a credential alone is insufficient
for a custom kit. With unattended creation, sbx can start the VM while
withholding unapproved credentials. Approve bindings before creating that VM.
The sandbox proxy holds the real credentials. The guest receives placeholders
and auth-specific configuration. The host's agent home directories are never
required as mounts. [Docker credential bindings](https://docs.docker.com/ai/sandboxes/configuration/credentials/#credential-bindings)

Reopen the same VM with `sbx run --name my-project`. Kit installation runs at
creation. Regular shell startup loads the baked configuration. A new VM picks up
image updates and a changed host authentication mode. To invoke an agent directly
with the same environment, use
`sbx exec -it my-project /opt/agentenv/docker/entrypoint.sh codex`.

Local kit sources build on first use. To distribute a prebuilt kit, build **the
descriptor** from the repository root and publish it under your own registry name:

```bash
docker buildx build -f spec.yaml -t "$KIT_REF" --push .
sbx run --name my-project "$KIT_REF" /absolute/path/to/project
```

Set `KIT_REF` to your full registry reference. For private registry pulls, use
the host-side `sbx secret set --registry` flow. The Dockerfile build by itself
produces a regular Docker image. Building the descriptor also packages the
network, credential and lifecycle declarations read by sbx.
[Build and distribute kits](https://docs.docker.com/ai/sandboxes/customize/author/distribute/)

## Native installation

Root installers provision the shared tools before installing agents. Supported
package managers are **Homebrew on macOS**, **apt on Debian/Ubuntu (including
WSL)**, and **WinGet on native Windows**. Install the package manager first.
Linux system-package installation requires root or sudo; Windows packages may
request elevation. Individual agent installers and `--skip-tools` require
**Node.js 22+ and npm**. Bash agent installers use `~/.local` as an explicit
npm prefix, so agent installation needs no sudo and leaves npm configuration
unchanged. Native PowerShell installs use the configured npm global prefix,
which must be writable.

### One-line host install

Installs agentenv directly on the host (no Docker or sandbox): clones the repo to
`~/.agentenv` (`AGENTENV_HOME` overrides; rerun to update) and runs `install.sh`,
which installs the tools, Claude Code, Codex and OpenCode with the baseline
configuration. Arguments after `--` go to `install.sh`.

```bash
curl -fsSL https://raw.githubusercontent.com/kafkaesqu3/agentenv/main/get.sh | bash
curl -fsSL https://raw.githubusercontent.com/kafkaesqu3/agentenv/main/get.sh | bash -s -- --claude
```

```bash
./install.sh                         # install/update all three
./install.sh --claude --codex         # selected agents
./install.sh --variant base           # opt out of the developer features
./opencode/install.sh                # one independent installer
./install.sh --all --config-only      # apply configuration without downloads
./install.sh --tools-only             # shared tools and inventory, no agents
./install.sh --skip-tools             # agents on an already provisioned system
./tools/install.sh --dry-run          # print package operations
```

```powershell
.\install.ps1                        # install/update all three
.\install.ps1 -Claude -Codex
.\opencode\install.ps1
.\install.ps1 -All -ConfigOnly
.\install.ps1 -ToolsOnly
.\install.ps1 -SkipTools
.\tools\install.ps1 -DryRun
```

Every normal run invokes Claude's official native installer with `latest`, or
`npm install --global` with the Codex and OpenCode releases pinned in
[`lib/versions.sh`](lib/versions.sh). Change a pin there to upgrade; `update.sh` picks it up
with its `git pull`. The selected [variant](docs/variants.md#native-installs) is remembered, and
defaults to `development`. Existing
executables do not cause upgrades to be skipped. Versions are resolved at run
time rather than pinned here. Each installed executable is checked with
`--version`; download, installation, and configuration failures return nonzero.

### Daily updates

After provisioning the agents you want, register the daily update from your
agentenv checkout. On Windows, use the PowerShell version you installed with:

```powershell
.\update.ps1 -RegisterDaily                 # all three agents
.\update.ps1 -RegisterDaily -Claude -Codex   # only Claude and Codex
.\update.ps1 -Claude -Codex                  # run the same update now
```

On macOS or Linux, use a shell where Git, Node.js, and npm are available on
`PATH`. Registration uses your user crontab and requires cron to be enabled:

```bash
./update.sh --register-daily                  # all three agents
./update.sh --register-daily --claude --codex  # only Claude and Codex
./update.sh --claude --codex                   # run the same update now
```

Both schedules run at 3:00 a.m. local time regardless of agent usage. Windows
can catch up on a missed run when the machine is available and your account is
signed in. Cron runs while the host is available at the scheduled time. Register
again if the checkout moves or the agent selection changes.

The updater requires a clean checkout with a configured upstream. It pulls
with `--ff-only`, then refreshes the selected agent CLIs and reapplies the
baseline even when Git is already current. Shared system packages and Docker
images are outside the scheduled update. On Windows, manage **agentenv Daily
Update (your username)** in Task Scheduler. On macOS or Linux, use `crontab -e`
to remove the line ending with `# agentenv daily update`.

**Configuration files are replaced with this bare baseline.** Changed files are
backed up alongside the original as `.bak.<timestamp>.<unique-id>`; identical files
are untouched. This deliberately does not import old plugins, hooks, MCP entries,
models, or custom policies. Review backups before restoring personal settings.
Credentials and session/history directories are not removed. Symlinked target
files are rejected rather than replaced. Run installers serially.

Open a new shell after installation. Managed blocks load PATH and environment
files from each agent's configuration directory. Bash installation updates
`.bashrc`, `.zshrc`, `.profile`, and an existing `.bash_profile` or `.bash_login`;
PowerShell installation updates `$PROFILE.CurrentUserAllHosts`. Existing profile
content is preserved and backed up. Agent commands still resolve to native CLIs;
no command wrappers or permission-bypass aliases are installed.
Existing installations from other package managers are not uninstalled. Check
`type -a claude codex opencode` (PowerShell: `Get-Command -All claude,codex,opencode`)
if an older executable still shadows the freshly installed one on your PATH.

For containers and other noninteractive launchers, explicitly source each selected
agent's generated `env.sh` (or dot-source `env.ps1`) before starting the agent.
Profiles do not automatically run in every noninteractive environment. Generated
PATH entries include the installer’s Node executable directory; rerun configuration
after removing or relocating that Node installation.

## Shared tools and environment checks

The baseline supplies Git, curl and certificate trust, ripgrep, fd, jq, Node/npm,
Python 3, uv, shells, and archive utilities. macOS uses Node 24 LTS; Windows uses
WinGet's Node LTS package and Python 3.13; apt uses distribution packages. Package
versions follow those channels. An apt distribution providing Node below 22
requires a supported Node LTS installation before agents can be installed. The
installer does not add third-party apt repositories. Apt preserves an existing
working Node 22+ and npm installation instead of installing a redundant runtime.
Linux installs uv through
its official installer without changing system Python. Debian's fd command is
`fdfind`. Windows supplies CA trust and tar; Git supplies Bash and 7-Zip supplies
archive operations. Browsers, compilers, Docker and cloud CLIs remain out of scope.

```bash
./doctor.sh                          # all tools and all agents
./doctor.sh --agents codex --json     # structured report for selected agents
./doctor.sh --agents none             # shared tools only
./doctor.sh --manifest auto           # explicitly save a new inventory
```

PowerShell equivalents use `./doctor.ps1` with the same double-dash arguments.
Doctor checks versions with bounded local subprocesses, lists duplicate PATH
candidates, verifies configuration-file presence, and checks filesystem access
for temporary, configuration, state and log directories. It does not parse or
certify configuration contents, contact providers, inspect credentials, or test
certificate trust over the network. Directory checks inspect access to the
nearest existing ancestor; they do not create probe files and cannot guarantee
future writes under quotas or changed ACLs. Exit codes: 0 healthy, 1 incomplete,
2 invalid arguments. Manifest mode returns 0 when recording succeeds, even if
the recorded `healthy` field is false; use normal doctor mode as a build gate.

Normal root installs save a new manifest under
`~/.local/state/agentenv/manifests/` (override with `AGENTENV_STATE_DIR`). Each
records timestamp, OS/architecture, executable paths, versions, missing items,
and configuration/access checks. Records never overwrite existing files.
Configuration-only runs create no manifest. These inventories explain what was
resolved; they are not lockfiles or reproducible-build guarantees. Keep them
with exported image artifacts. Manifests contain local paths but no credentials.

Installers generate shell assets for the invoking installer only: Bash writes
`.sh` files and PowerShell writes `.ps1` files. Older generated files for the
other shell are left untouched.

Tool installation writes shared `env.sh`/`env.ps1` files in the state directory
and managed profile blocks, independently of agent installation. Existing profile
content is preserved with backups; symlinked files are rejected. Reopen the shell
after installation. Noninteractive launchers should source the shared environment
explicitly. Subsequent agent-only/configuration-only runs preserve tool PATH
assets. An incomplete manifest explicitly reports unresolved executables.

References: [Homebrew Node 24](https://formulae.brew.sh/formula/node@24),
[uv installation](https://docs.astral.sh/uv/getting-started/installation/),
[WinGet installation options](https://learn.microsoft.com/windows/package-manager/winget/install).

## Configuration locations

| Agent | Default destination | Override |
| --- | --- | --- |
| Claude | `~/.claude/` | `CLAUDE_CONFIG_DIR` |
| Codex | `~/.codex/` | `CODEX_HOME` |
| OpenCode | `~/.config/opencode/` | `OPENCODE_CONFIG_DIR`, then `XDG_CONFIG_HOME/opencode` |

OpenCode's `OPENCODE_CONFIG` can select its main JSON file; the UI configuration
and environment assets still live in the directory above. Custom directory
variables must also be present when launching the corresponding agent.

## Claude model tiers

Claude Code resolves its `haiku`, `sonnet`, and `opus` aliases (used by `/model`,
`--model`, and subagents that declare `model: haiku|sonnet|opus`) through the
`ANTHROPIC_DEFAULT_{HAIKU,SONNET,OPUS}_MODEL` entries in the `env` block of
Claude's `settings.json`. The baseline sets none, so Claude (or the
`agentlaunch` profile that starts it) chooses the models. `settings.json` env
entries override the launching environment, so only set them deliberately:

```bash
AGENTENV_CLAUDE_OPUS_MODEL=claude-opus-5 ./install.sh --claude --config-only
docker build --build-arg AGENTENV_CLAUDE_SONNET_MODEL=claude-sonnet-5 -t agentenv-base .
```

Inside a running container or sandbox, `cc-switch` reassigns tiers in place. It
edits only those three entries in `$CLAUDE_CONFIG_DIR/settings.json` (default
`~/.claude`), keeping every other setting:

```bash
cc-switch                                   # arrow-key menu: pick a tier, then a model (type to filter)
cc-switch --show                            # print current mappings
cc-switch opus=claude-opus-5 haiku=default  # scripted; "default" removes the override
cc-switch --providers                       # model sources; --list [SOURCE] prints one
```

The model list comes from the provider catalogs `agentlaunch` stores in the
guest (`~/.config/agentlaunch/config.json`), the same models Claude's picker
shows after `agentlaunch --profile NAME`. OpenRouter-routed models that
agentlaunch hides are hidden here too. Pick the `model source` row in the menu to switch source
(for example `rdsec-ccug`); the choice is remembered under
`~/.local/state/agentenv/`. Models matching the tier name are listed first; use the
arrow keys, type to filter, and press Enter or Space to select (Esc goes back). Without a
terminal, or with `CC_SWITCH_PLAIN=1`, numbered prompts are used instead, where
`/text` filters the list. With no catalog, a built-in Claude list is used;
`CC_SWITCH_SOURCE` and `CC_SWITCH_MODELS="id id ..."` override the source and
list. Changes are staged until you save and apply to Claude sessions started
afterward. A later `--config-only` run leaves the mappings alone unless
`AGENTENV_CLAUDE_*_MODEL` is set.

## Environment and status display

| Preference | Claude | Codex | OpenCode v2 |
| --- | --- | --- | --- |
| Git/PR attribution | Empty native attribution settings | Additional developer instruction | Small attribution-only instruction file |
| Telemetry/error/feedback | Native opt-out environment settings; feedback command disabled | Analytics and feedback disabled; all OTel exporters disabled | OTLP endpoint/headers removed by environment setup; sharing disabled |
| Terminal history | Classic renderer; alternate screen disabled | `alternate_screen = "never"` | `OTUI_USE_ALTERNATE_SCREEN=false` in the generated environment (OpenTUI main-screen mode) |
| Scratch and worktrees | Unchanged | Unchanged | `TMPDIR` moved to `~/.local/share/opencode/tmp` in the generated environment; native worktrees created in `<repo>/.worktrees` (`worktree.directory`) |
| Local history | 3,650-day transcript retention | Save all history; explicit local log directory | Native local sessions and logs retained, subject to upstream log trimming |
| Status | Colored two-line display with model, project/folder, branch, a context progress bar, estimated session cost and duration | Native footer prioritizing model/effort, context used, input/output/total tokens, project and branch | Local status extension in the default session TUI with hostname, project, branch, provider, model, effort, context used/left and native session cost |

The hostname is where the CLI runs, including the container or VM when applicable.
Claude derives the project from the main Git checkout and the branch from the active
worktree. It uses the launch folder or current folder outside Git. Codex uses its
native project root and working-directory fields. OpenCode uses the session's
configured project name, canonical checkout name, or folder name.

Claude uses its stdin payload, known provider routing flags, and one bounded local
Git lookup. Set `AGENTENV_CLAUDE_PROVIDER` before launching to label custom routing.
Claude prefers its reported remaining context and falls back to input and cache
usage when needed. The bar is green below 50%, yellow at 50–79%, and red at
80% or higher. The display also uses Claude's cost, duration, and cache data.
Set `NO_COLOR=1` for plain output. Codex's native thread cost is
available when its Enterprise backend supplies it. OpenCode uses its own session
cost, based on endpoint reporting or catalog pricing, and derives remaining context
from the last assistant usage and the model's capacity. Subscription allowances
and gateway quota remain separate from estimated dollar cost.

The OpenCode extension is copied locally during configuration and uses the CLI's
bundled TUI runtime. OpenCode Mini keeps its native footer. Launch `opencode mini`
to see its built-in model, effort, provider, usage, and cost fields as space allows.
[Status display acceptance commands](docs/statusline-validation.md)

Attribution instructions in Codex and OpenCode are behavioral requests, not Git
enforcement. There is no attribution-blocking hook. Upstream/organization/project
settings can override user-level settings. This installation does not erase
previously installed integration directories or disable bundled agent features.

OpenCode v2 enables OTLP export when `OTEL_EXPORTER_OTLP_ENDPOINT` is set. Its
generated environment files unset that variable and headers for the **entire
shell and child processes**, including other tools launched there. Already-running
background servers retain their old environment; restart them after activating
the environment, and review any separately persisted service environment or
remote-server configuration. A remote server must be configured separately.
No global “disable every network request” claim is made: authentication,
inference, updates, and model metadata still require network access.

OpenCode v2.2.5 trims its diagnostic log when it exceeds 50 MiB, retaining roughly
25 MiB. No supported retention override was found. Claude's 3,650-day setting is
long retention, not infinite retention. These installers never prune logs; an
indefinite archive would require a separate backup facility.

## Differences from agent-shell

See [the explicit deviation record](docs/agent-shell-deviations.md) for retained
behavior, removed scope, compatibility gaps, and source links.

## Checks

```bash
python3 -m unittest discover -s tests -p 'test_*.py'
node --test tests/*.test.mjs
pwsh -NoProfile -File tests/powershell-smoke.ps1
```

Tests run in disposable homes inside this repository with mocked installers.
They do not install agents, authenticate accounts, or modify host agent settings.
The suite covers installer contracts, status rendering and shared diagnostics.
The initial agent baseline was also checked with PowerShell 7 on macOS.
The encoding fixtures cover UTF-16 profiles and Unicode paths for PS5 compatibility;
an actual Windows/PowerShell 5.1 installation and live authenticated agent TUIs
have not been exercised.

## Layout

```text
install.sh / install.ps1
doctor.sh / doctor.ps1
tools/       platform package installers
claude/      installers, settings.json
codex/       installers, config.toml
opencode/    installers, opencode.json, cli.json, attribution.md, env.sh/ps1
lib/         shared installation and file-deployment mechanics, status display sources
tests/       offline verification
docs/        design, plan, and deviations
```
