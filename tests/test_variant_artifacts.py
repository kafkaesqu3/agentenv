"""Local workload kits and the Docker CLI boundary used to build an image."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'lib/agentenv'))
import artifacts
import variants


# Stand in for the external daemon. Persist the actual labels from the requested
# Dockerfile so the second invocation observes what the first one built.
FAKE_DOCKER = '''#!/usr/bin/env python3
import json, os, pathlib, re, sys
directory = pathlib.Path(os.environ['FAKE_DOCKER'])
state = directory / 'image.json'
args = sys.argv[1:]
if args[:2] == ['image', 'inspect']:
    if not state.exists():
        sys.exit('Error response from daemon: No such image: ' + args[-1])
    print(state.read_text())
elif args[0] == 'build':
    if (directory / 'fail').exists():
        sys.exit(19)
    context = pathlib.Path(args[-1])
    labels = dict(re.findall(r'(io\\.agentenv\\.[a-z-]+)="?(sha256:[a-f0-9]{64})', (context / 'Dockerfile').read_text()))
    if (directory / 'bad-labels').exists():
        labels = {}
    image = {'Id': 'sha256:' + '9' * 64, 'Config': {'Labels': labels}}
    state.write_text(json.dumps([image]))
    with (directory / 'builds').open('a') as log:
        print(args, file=log)
    print('build progress')
else:
    sys.exit('unexpected docker invocation: ' + str(args))
'''


class ArtifactTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.source = self.work / 'checkout'
        self.cache = self.work / 'cache'
        self.bin = self.work / 'bin'
        self.bin.mkdir()
        self.env = patch.dict(os.environ, XDG_CACHE_HOME=str(self.cache),
                              PATH=os.pathsep.join([str(self.bin), os.environ['PATH']]),
                              FAKE_DOCKER=str(self.bin))
        self.env.start()
        self.addCleanup(self.env.stop)
        (self.source / 'lib').mkdir(parents=True)
        (self.source / 'spec.yaml').write_bytes((ROOT / 'spec.yaml').read_bytes())
        (self.source / 'Dockerfile').write_text(
            'FROM debian AS agentenv-base\nCOPY lib/ /opt/agentenv/lib/\nUSER agent\n')
        (self.source / '.dockerignore').write_text('**\n!lib/\n!lib/install.sh\n')
        (self.source / 'lib/install.sh').write_text('#!/bin/sh\ntrue\n')
        self.catalog = variants.read_catalog(ROOT / 'lib/agentenv/catalog.json')

    def plan(self, target='sbx', variants_selected=(), layers=()):
        return variants.resolve(self.catalog, variants_selected, layers, 'codex', target)

    def test_offline_preview_then_prepare_canonical_workload(self):
        ordinary = self.plan(variants_selected=['development'])
        explicit = self.plan(layers=['developer'])
        preview = artifacts.artifact_for(ordinary, self.source)
        path = Path(preview['reference'])
        self.assertTrue(path.is_absolute())
        self.assertTrue(path.is_relative_to(self.cache / 'agentenv'))
        self.assertFalse(self.cache.exists())
        self.assertEqual(preview['availability'], 'unchecked')
        self.assertEqual(preview['kind'], 'sandbox-kit')
        (self.source / '.env').write_text('DO_NOT_PACKAGE=1')
        (self.source / 'lib/private.env').write_text('secret')
        first = artifacts.build(ordinary, self.source)
        self.assertEqual(first['reference'], str(path))
        self.assertEqual(first['availability'], 'ready')
        self.assertEqual(first, artifacts.artifact_for(explicit, self.source))
        inode = path.stat().st_ino
        self.assertEqual(first, artifacts.build(explicit, self.source))
        self.assertEqual(inode, path.stat().st_ino)
        self.assertEqual(sorted(p.relative_to(path).as_posix() for p in path.rglob('*') if p.is_file()),
                         ['.dockerignore', 'Dockerfile', 'image-selection.json', 'lib/install.sh', 'spec.yaml'])
        self.assertEqual((path / 'spec.yaml').read_bytes(), (self.source / 'spec.yaml').read_bytes())
        self.assertEqual((path / 'lib/install.sh').read_bytes(), (self.source / 'lib/install.sh').read_bytes())
        self.assertIn('!image-selection.json', (path / '.dockerignore').read_text().splitlines())
        record = json.loads((path / 'image-selection.json').read_text())
        self.assertEqual(record['environmentId'], ordinary['environmentId'])
        self.assertEqual([row['id'] for row in record['layers']], ['base', 'developer'])
        self.assertNotIn('variantParents', record)
        self.assertTrue(all('origins' not in row for row in record['layers']))
        self.assertNotIn('artifact', record)
        recipe = (path / 'Dockerfile').read_text()
        stage = recipe.split('FROM agentenv-base AS variant')[1]
        self.assertIn('COPY image-selection.json /opt/agentenv/image-selection.json', stage)
        self.assertIn('USER root\nRUN python3 /opt/agentenv/docker/provision.py system', stage)
        self.assertIn('USER agent\nRUN python3 /opt/agentenv/docker/provision.py user', stage)
        self.assertIn(first['buildId'], stage)
        self.assertIn(ordinary['environmentId'], stage)

    def test_only_docker_selections_ask_the_sandbox_to_start_a_daemon(self):
        label = 'LABEL com.docker.sandboxes.start-docker="true"'
        for layers, expected in (((), False), (('docker',), True)):
            with self.subTest(layers=layers):
                built = artifacts.build(self.plan(layers=layers), self.source)
                recipe = (Path(built['reference']) / 'Dockerfile').read_text()
                self.assertEqual(label in recipe, expected)

    def test_source_changes_create_independent_repeatable_snapshots(self):
        plan = self.plan()
        a = artifacts.build(plan, self.source)
        (self.source / 'lib/install.sh').write_text('#!/bin/sh\nfalse\n')
        b = artifacts.build(plan, self.source)
        self.assertNotEqual(a['reference'], b['reference'])
        self.assertNotEqual(a['buildId'], b['buildId'])
        self.assertIn('true', (Path(a['reference']) / 'lib/install.sh').read_text())
        (self.source / 'lib/install.sh').write_text('#!/bin/sh\ntrue\n')
        self.assertEqual(a, artifacts.build(plan, self.source))

    @unittest.skipIf(os.name == 'nt', 'Unix permissions in a Linux build context')
    def test_private_umask_still_produces_agent_readable_installer_directories(self):
        old_mask = os.umask(0o077)
        try:
            built = artifacts.build(self.plan(), self.source)
        finally:
            os.umask(old_mask)
        path = Path(built['reference'])
        self.assertEqual((path / 'lib').stat().st_mode & 0o777, 0o755)
        self.assertEqual((path / 'lib/install.sh').stat().st_mode & 0o777, 0o755)
        (path / 'lib').chmod(0o700)
        with self.assertRaisesRegex(ValueError, 'kit'):
            artifacts.build(self.plan(), self.source)

    def test_concurrent_builds_publish_one_complete_directory(self):
        plan = self.plan()
        with ThreadPoolExecutor(max_workers=6) as pool:
            builds = list(pool.map(lambda _: artifacts.build(plan, self.source), range(16)))
        self.assertTrue(all(item == builds[0] for item in builds))
        directory = Path(builds[0]['reference'])
        # sbx names the agent after the kit directory and only accepts built-in names.
        self.assertEqual(directory.name, 'shell')
        self.assertEqual(list(directory.parent.iterdir()), [directory])
        self.assertEqual(artifacts.artifact_for(plan, self.source), builds[0])

    def test_reject_unexpected_or_modified_files_in_prepared_snapshot(self):
        for change in ('addition', 'modification', 'deletion', 'symlink'):
            with self.subTest(change=change):
                (self.source / 'lib/install.sh').write_text('fixture for ' + change)
                result = artifacts.build(self.plan(), self.source)
                path = Path(result['reference'])
                if change == 'addition':
                    (path / 'credentials').write_text('unexpected extra file')
                elif change == 'modification':
                    (path / 'Dockerfile').write_text('altered')
                elif change == 'deletion':
                    (path / 'spec.yaml').unlink()
                else:
                    (path / 'lib/install.sh').unlink()
                    (path / 'lib/install.sh').symlink_to(self.source / 'lib/install.sh')
                for action in (artifacts.build, artifacts.artifact_for):
                    with self.assertRaisesRegex(ValueError, 'kit'):
                        action(self.plan(), self.source)

    def test_source_manifest_cannot_reach_outside_checkout(self):
        original = (self.source / '.dockerignore').read_text()
        for unsafe in ('!../private', '!/etc/passwd', '!lib/*', '**\n!lib/**', '!C:\\private'):
            with self.subTest(unsafe=unsafe):
                (self.source / '.dockerignore').write_text(original + unsafe + '\n')
                with self.assertRaises(ValueError):
                    artifacts.build(self.plan(), self.source)
        self.assertFalse(self.cache.exists())
        (self.source / '.dockerignore').write_text(original)
        (self.source / 'lib').rename(self.work / 'outside')
        (self.source / 'lib').symlink_to(self.work / 'outside', target_is_directory=True)
        with self.assertRaisesRegex(ValueError, 'symlink'):
            artifacts.build(self.plan(), self.source)
        self.assertFalse(self.cache.exists())

    def test_docker_inspects_realized_labels_and_reuses_or_rebuilds_tag(self):
        docker = self.bin / 'docker'
        docker.write_text(FAKE_DOCKER)
        docker.chmod(0o755)
        plan = self.plan('docker')
        preview = artifacts.artifact_for(plan, self.source)
        self.assertEqual(preview, {'kind': 'docker-image', 'availability': 'unchecked',
                                   'reference': 'agentenv-variant:' + plan['environmentId'].split(':')[1]})
        first = artifacts.build(plan, self.source)
        self.assertEqual(first['reference'], preview['reference'])
        self.assertEqual(first['availability'], 'ready')
        self.assertEqual(first['imageId'], 'sha256:' + '9' * 64)
        self.assertEqual(artifacts.build(plan, self.source), first)
        (self.source / 'lib/install.sh').write_text('changed')
        second = artifacts.build(plan, self.source)
        self.assertNotEqual(first['buildId'], second['buildId'])
        self.assertEqual(first['reference'], second['reference'])
        self.assertEqual(len((self.bin / 'builds').read_text().splitlines()), 2)
        state = self.bin / 'image.json'
        image = json.loads(state.read_text())
        image[0]['Config']['Labels']['io.agentenv.environment-id'] = 'wrong'
        state.write_text(json.dumps(image))
        self.assertEqual(artifacts.build(plan, self.source), second)
        self.assertEqual(len((self.bin / 'builds').read_text().splitlines()), 3)

    def test_docker_propagates_daemon_build_and_inspection_failures(self):
        docker = self.bin / 'docker'
        docker.write_text('#!/bin/sh\necho "Docker daemon unavailable" >&2\nexit 1\n')
        docker.chmod(0o755)
        with self.assertRaisesRegex(ValueError, 'daemon unavailable'):
            artifacts.build(self.plan('docker'), self.source)
        docker.write_text(FAKE_DOCKER)
        (self.bin / 'fail').touch()
        with self.assertRaisesRegex(ValueError, '19'):
            artifacts.build(self.plan('docker'), self.source)
        (self.bin / 'fail').unlink()
        (self.bin / 'bad-labels').touch()
        with self.assertRaisesRegex(ValueError, 'label'):
            artifacts.build(self.plan('docker'), self.source)
