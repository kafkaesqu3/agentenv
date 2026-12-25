"""Build local Docker images and prepare content-addressed v3 workload kits."""
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile


VARIANT_STAGE = b"""
FROM agentenv-base AS variant
COPY image-selection.json /opt/agentenv/image-selection.json
USER root
RUN python3 /opt/agentenv/docker/provision.py system
USER agent
RUN python3 /opt/agentenv/docker/provision.py user && rm -rf /home/agent/.codex/tmp
"""
ENV_LABEL = 'io.agentenv.environment-id'
BUILD_LABEL = 'io.agentenv.build-id'
# Docker Sandboxes starts a private dockerd for images that carry this label.
START_DOCKER_LABEL = b'LABEL com.docker.sandboxes.start-docker="true"\n'


def source_file(root, name):
    path = root / name
    # Check intermediate components too: a whitelisted directory can be a link.
    for parent in (path, *path.parents):
        if parent == root:
            break
        if parent.is_symlink():
            raise ValueError(f'Refusing symlink in build source: {parent}')
    if not path.resolve().is_relative_to(root):
        raise ValueError(f'Build source path leaves its checkout: {path}')
    if not path.is_file():
        raise ValueError(f'Expected a regular file in the build source: {path}')
    return path.read_bytes()


def source_context(source):
    """The checked-in .dockerignore lists the exact installer files to distribute."""
    ignore = source_file(source, '.dockerignore')
    rules = [line.strip() for line in ignore.decode('utf-8').splitlines()
             if line.strip() and not line.lstrip().startswith('#')]
    if not rules or rules[0] != '**':
        raise ValueError('Build source .dockerignore must start with **')
    names = {'Dockerfile', 'spec.yaml'}
    for line in rules[1:]:
        # A trailing slash only makes a directory traversable. Never recurse into it.
        if not re.fullmatch(r'!(?:[A-Za-z0-9_-][A-Za-z0-9_.-]*/)*[A-Za-z0-9_-][A-Za-z0-9_.-]*/?', line):
            raise ValueError(f'Expected an explicit relative path in .dockerignore: {line}')
        if not line.endswith('/'):
            names.add(line[1:])
    files = {name: source_file(source, name) for name in sorted(names)}
    files['.dockerignore'] = ignore
    return files


def selection_record(plan):
    # Provenance (variant parents and layer origins) may differ between requests
    # with the same environment ID. The baked record describes the effective recipe.
    record = {key: plan[key] for key in ('schemaVersion', 'target', 'harness',
                                         'capabilities', 'environmentId')}
    record['layers'] = [{key: layer[key] for key in ('id', 'version', 'settings')}
                        for layer in plan['layers']]
    return record


def context_for(plan, source):
    files = source_context(source)
    record = selection_record(plan)
    files['image-selection.json'] = (json.dumps(record, sort_keys=True, indent=2) + '\n').encode()
    files['.dockerignore'] = files['.dockerignore'].rstrip(b'\n') + b'\n!image-selection.json\n'
    files['Dockerfile'] += VARIANT_STAGE
    if any(entry['id'] == 'docker' for entry in plan['capabilities']['software']):
        files['Dockerfile'] += START_DOCKER_LABEL
    # Hash the generated context before inserting its own identity into the label.
    hashes = [(name, hashlib.sha256(data).hexdigest()) for name, data in sorted(files.items())]
    build_id = 'sha256:' + hashlib.sha256(json.dumps(hashes).encode()).hexdigest()
    files['Dockerfile'] += (f'LABEL {ENV_LABEL}="{plan["environmentId"]}"\n'
                            f'LABEL {BUILD_LABEL}="{build_id}"\n').encode()
    return files, build_id


def file_mode(data):
    # Normalize checkout and installed source permissions for the guest's agent user.
    return 0o755 if data.startswith(b'#!') else 0o644


def context_directories(files):
    return {parent.as_posix() for name in files for parent in Path(name).parents
            if parent != Path('.')}


def write_context(path, files):
    for name in sorted(context_directories(files)):
        directory = path / name
        directory.mkdir()
        directory.chmod(0o755)
    for name, data in files.items():
        dest = path / name
        dest.write_bytes(data)
        dest.chmod(file_mode(data))


def kit_exists(path, files):
    if not os.path.lexists(path):
        return False
    dirs = context_directories(files)
    seen = set()
    error = f'Prepared kit differs from its build inputs: {path}'
    if path.is_symlink() or not path.is_dir():
        raise ValueError(error)
    # Walk explicitly to reject extra directories, dangling symlinks and special
    # files before opening their contents. os.walk by default ignores read errors.
    pending = [path]
    while pending:
        for entry in pending.pop().iterdir():
            name = entry.relative_to(path).as_posix()
            metadata = entry.lstat()
            mode = metadata.st_mode
            if stat.S_ISDIR(mode) and name in dirs:
                if os.name != 'nt' and stat.S_IMODE(mode) != 0o755:
                    raise ValueError(error)
                pending.append(entry)
            elif stat.S_ISREG(mode) and name in files:
                data = files[name]
                if (metadata.st_size != len(data)
                        or (os.name != 'nt' and stat.S_IMODE(mode) != file_mode(data))
                        or entry.read_bytes() != data):
                    raise ValueError(error)
                seen.add(name)
            else:
                raise ValueError(error)
    if seen != files.keys():
        raise ValueError(error)
    return True


def publish_kit(path, files):
    if kit_exists(path, files):
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent, prefix='.prepare-') as scratch:
        # Rename a child and leave TemporaryDirectory responsible for its own path.
        staged = Path(scratch) / 'kit'
        staged.mkdir()
        write_context(staged, files)
        try:
            staged.rename(path)
        except OSError as exc:
            # Concurrent preparers can both observe a miss. Accept the winner only
            # after validating the entire published kit against our own build inputs.
            if exc.errno not in (errno.EEXIST, errno.ENOTEMPTY, errno.EACCES) or not kit_exists(path, files):
                raise


def kit_path(environment_id, build_id):
    cache = Path(os.environ.get('XDG_CACHE_HOME') or (Path.home() / '.cache'))
    if not cache.is_absolute():
        raise ValueError('XDG_CACHE_HOME must be an absolute directory')
    # sbx takes the agent name from the last path component and accepts only built-in names.
    build = cache / 'agentenv' / 'kits' / environment_id.split(':')[1] / build_id.split(':')[1]
    return build / 'shell'


def inspect_image(tag, environment_id, build_id):
    proc = subprocess.run(['docker', 'image', 'inspect', tag], capture_output=True, text=True)
    if proc.returncode:
        if any(reason in proc.stderr.lower() for reason in ('no such image', 'no such object')):
            return None
        raise ValueError(f'Cannot inspect Docker image {tag}: {proc.stderr.strip()}')
    try:
        info, = json.loads(proc.stdout)
        labels = info['Config']['Labels'] or {}
        image_id = info['Id']
        if not re.fullmatch(r'sha256:[a-f0-9]{64}', image_id) or not isinstance(labels, dict):
            raise ValueError
    except (ValueError, TypeError, KeyError) as exc:
        raise ValueError(f'Invalid Docker image inspection for {tag}') from exc
    if labels.get(ENV_LABEL) == environment_id and labels.get(BUILD_LABEL) == build_id:
        return image_id
    return None


def docker_build(tag, environment_id, build_id, files):
    image_id = inspect_image(tag, environment_id, build_id)
    if image_id is None:
        with tempfile.TemporaryDirectory(prefix='agentenv-build-') as scratch:
            write_context(Path(scratch), files)
            # Reserve stdout for the launcher protocol; keep build progress live.
            proc = subprocess.run(['docker', 'build', '--load', '--tag', tag, scratch], stdout=sys.stderr)
            if proc.returncode:
                raise ValueError(f'Docker build of {tag} failed with exit code {proc.returncode}')
        image_id = inspect_image(tag, environment_id, build_id)
        if image_id is None:
            raise ValueError(f'Docker image {tag} is missing its expected build labels')
    return image_id


def select_artifact(plan, source, prepare):
    target = plan['target']
    environment_id = plan['environmentId']
    if not re.fullmatch(r'sha256:[a-f0-9]{64}', environment_id):
        raise ValueError('Invalid environment ID')
    if target == 'docker':
        artifact = {'kind': 'docker-image', 'reference': 'agentenv-variant:' + environment_id[7:],
                    'availability': 'unchecked'}
        if not prepare:
            return artifact
        files, build_id = context_for(plan, source)
        artifact.update(buildId=build_id, availability='ready',
                        imageId=docker_build(artifact['reference'], environment_id, build_id, files))
        return artifact
    if target != 'sbx':
        raise ValueError(f'No build artifact for target {target!r}')
    files, build_id = context_for(plan, source)
    path = kit_path(environment_id, build_id)
    if prepare:
        publish_kit(path, files)
    ready = prepare or kit_exists(path, files)
    return {'kind': 'sandbox-kit', 'reference': str(path), 'buildId': build_id,
            'availability': 'ready' if ready else 'unchecked'}


def artifact_for(plan, source):
    """Preview a bundled selection without writes, network or a Docker daemon."""
    return select_artifact(plan, source, prepare=False)


def build(plan, source):
    """Return a locally verified image or an atomically prepared workload kit."""
    return select_artifact(plan, source, prepare=True)
