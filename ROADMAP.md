# Roadmap

## Composable environments

- [x] Pin the Codex and OpenCode versions in `lib/versions.sh`.
- [ ] Decide whether to flatten the base image so removing the JDK also shrinks the download.
- [ ] agentlaunch: opt-in flag to pass Docker to `--docker` runs. [Request](docs/agentlaunch-docker.md)
- [ ] Check that sandboxes launched through agentlaunch can still pull from Docker Hub.
- [ ] On a sandbox-capable host, launch Codex development plus browsing from the finished agentlaunch TUI. Compare the guest's verified inventory to the preview, reopen it, then select base and check that it opens a distinct VM. [Launcher handoff](docs/agentlaunch-variants.md)
- [x] Settle the upgrade default: existing and fresh native installs use development. [Design checkpoint](docs/superpowers/specs/2026-12-05-composable-layers-design.md)
- [x] Ship the first-party catalog, read-only resolver, and success and conflict fixtures for agentlaunch. [Resolver contract](docs/variant-resolver.md)
- [x] Prepare and validate content-addressed local sbx workload kit sources. Expose build, artifact reuse, and guest inventory checks to agentlaunch. [Build contract](docs/variant-resolver.md)
- [x] Split developer plugins and instructions out of the Docker and sandbox base. Use the baked selection for image provisioning and offline config refresh for all three harnesses.
- [x] Run live Docker builds for base and development on a host with a daemon. Compare the selected harness's installed inventory against the preview, run the container smoke test, and check reuse on a second build. Passed on 2027-01-01 with the Claude harness.
- [x] Add native variant selection to the Bash and PowerShell installers and updaters. Existing installs keep the developer features. [Native installs](docs/variants.md#native-installs)
- [x] Add `agentenv variant save` for named recipes.
- [ ] Run the PowerShell installer with a variant on a real Windows host.
- [ ] `tests/container-smoke.sh` fails for browsing images under plain `docker run`: Chromium's sandbox cannot start there. Decide between a seccomp profile and `--no-sandbox`.
- [ ] `tools/install.sh` stops on stock Debian 13, which ships Node 20. Native installs there need Node 22+ first.
- [x] Build browsing + developer and research-dev on plain Docker, research-dev on a Docker Sandbox, and research-dev natively in a Debian 13 container (2027-01-01).
- [ ] Still unexercised: a real Debian host, and a downstream recipe pinned to a released parent.
- [x] Add layer ownership and routing guidance to the repository instructions.
