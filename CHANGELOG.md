# Changelog

## Unreleased

- Fix Codex variant builds failing with `Cross-device link`: the variant stage now installs
  only the plugins the base image lacks.
- Remove the unused JDK from the base image. This frees about 290 MB in the container; the
  image download is unchanged because the files remain in the parent template's layer.
- Add the `docker` layer: Docker Engine, buildx and compose, with a private daemon in Docker
  Sandboxes (`--layer docker`).
