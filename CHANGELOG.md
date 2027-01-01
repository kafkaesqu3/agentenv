# Changelog

## Unreleased

- Fix `browsing` image builds failing on a `util-linux` config-file prompt.
- Native installers accept `--variant`/`--layer` (`-Variant`/`-Layer`) and remember them per
  harness. Installs without a request keep the developer features; `base` is opt-in.
- Add `agentenv variant save NAME` to record a selection as a named variant.
- Pin Codex 0.180.0 and OpenCode 2.7.0 in `lib/versions.sh` instead of installing `@latest`.
- Fix Codex variant builds failing with `Cross-device link`: the variant stage now installs
  only the plugins the base image lacks.
- Remove the unused JDK from the base image. This frees about 290 MB in the container; the
  image download is unchanged because the files remain in the parent template's layer.
- Add the `docker` layer: Docker Engine, buildx and compose, with a private daemon in Docker
  Sandboxes (`--layer docker`).
