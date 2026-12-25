# syntax=docker/dockerfile:1
ARG BASE_IMAGE=docker.io/dhi/sbx-templates:shell@sha256:41e7871fbea57dedcac15353f983b93d5fc584684577466e8eae4da160e3189e
FROM ${BASE_IMAGE} AS agentenv-base

USER root
# The parent template ships a JDK that no layer uses.
RUN apt-get purge -y default-jdk-headless default-jre-headless openjdk-21-jdk-headless \
       openjdk-21-jre-headless ca-certificates-java java-common \
    && apt-get update \
    && apt-get install -y --no-install-recommends fd-find vim \
    && install -d -o agent -g agent /workspace \
    && rm -rf /var/lib/apt/lists/*

# The child stage copies its selection separately so layer changes reuse the base installation.
COPY install.sh doctor.sh /opt/agentenv/
COPY claude/ /opt/agentenv/claude/
COPY codex/ /opt/agentenv/codex/
COPY opencode/ /opt/agentenv/opencode/
COPY docker/ /opt/agentenv/docker/
COPY instructions/ /opt/agentenv/instructions/
COPY lib/ /opt/agentenv/lib/
COPY skills/ /opt/agentenv/skills/
COPY tools/ /opt/agentenv/tools/
ARG AGENTENV_BUILD_TARGET=docker
RUN chmod 0755 /opt/agentenv/docker/entrypoint.sh \
    && install -m 0755 /opt/agentenv/docker/claude-yolo /opt/agentenv/docker/codex-yolo \
       /opt/agentenv/docker/cc-switch /usr/local/bin/ \
    && python3 -IB /opt/agentenv/docker/provision.py base "$AGENTENV_BUILD_TARGET" \
       > /opt/agentenv/image-selection.json

ENV HOME=/home/agent \
    NPM_CONFIG_PREFIX=/home/agent/.local \
    PATH=/home/agent/.local/bin:${PATH}
ARG AGENTENV_CLAUDE_HAIKU_MODEL= \
    AGENTENV_CLAUDE_SONNET_MODEL= \
    AGENTENV_CLAUDE_OPUS_MODEL=
USER agent
WORKDIR /workspace
RUN node /opt/agentenv/lib/tools-env.mjs \
    && npm_config_allow_scripts=@opencode/cli bash /opt/agentenv/install.sh --skip-tools \
    && python3 -B /opt/agentenv/docker/provision.py user \
    && /opt/agentenv/docker/entrypoint.sh bash /opt/agentenv/doctor.sh \
    && rm -rf /home/agent/.npm/_cacache /home/agent/.codex/tmp \
    && if [ -d /home/agent/.cache ]; then \
         find /home/agent/.cache -mindepth 1 -maxdepth 1 ! -name opencode -exec rm -rf {} +; \
       fi

ENTRYPOINT ["/opt/agentenv/docker/entrypoint.sh"]
CMD ["bash"]
