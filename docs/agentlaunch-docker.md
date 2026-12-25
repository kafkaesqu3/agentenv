# agentlaunch request: pass Docker to `--docker` runs

The `docker` layer works in sbx with no launcher change: `--sbx --layer docker` selects a kit
whose image asks the sandbox to start a private daemon.

A `--docker` run has the CLI but no daemon. Requested change, for an agentlaunch agent:

- Add an opt-in launch flag, off by default, for the Docker runtime only.
- With it, mount `/var/run/docker.sock` into the container and add `--group-add` with the
  socket's group ID, so the `agent` user can use it.
- Reject the flag when the selection lacks the `docker` layer.
- Say in the help text that the flag gives the agent root on the host.
- Bind mounts the agent requests resolve against host paths, not container paths.
