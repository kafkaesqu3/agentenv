"""Check the public launcher contract using disposable kit caches and homes."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / 'tools/agentenv'


class VariantBuildCLI(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.env = {**os.environ, 'HOME': temp.name, 'CODEX_HOME': str(self.home / 'codex'),
                    'XDG_CACHE_HOME': str(self.home / 'cache'),
                    'AGENTENV_STATE_DIR': str(self.home / 'state')}

    def call(self, *args, cli=CLI, expected=0):
        r = subprocess.run([cli, *args, '--json'], cwd=self.home, env=self.env,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, expected, r.stderr + r.stdout)
        return json.loads(r.stdout)

    def test_sbx_reference_used_for_create_matches_prepared_kit(self):
        selection = ['--variant', 'development', '--layer', 'browsing', '--target', 'sbx',
                     '--harness', 'codex']
        preview = self.call('variant', 'resolve', *selection)
        self.assertIsInstance(preview['artifact']['reference'], str)
        kit = Path(preview['artifact']['reference'])
        self.assertTrue(kit.is_absolute())
        self.assertFalse(kit.exists())
        prepared = self.call('variant', 'build', *selection)
        self.assertEqual(prepared['artifact']['reference'], str(kit))
        self.assertEqual(prepared['artifact']['availability'], 'ready')
        self.assertEqual((kit / 'spec.yaml').read_bytes(), (ROOT / 'spec.yaml').read_bytes())
        baked = json.loads((kit / 'image-selection.json').read_text())
        self.assertEqual(baked['environmentId'], preview['environmentId'])
        self.assertEqual(baked['capabilities'], preview['capabilities'])
        self.assertEqual(self.call('variant', 'resolve', *selection)['artifact'], prepared['artifact'])

    def test_installed_launcher_builds_from_outside_checkout(self):
        subprocess.run(['bash', str(ROOT / 'install.sh'), '--codex', '--config-only'], cwd=self.home,
                       env=self.env, check=True, capture_output=True)
        r = self.call('build', '--from', 'development', '--target', 'sbx', '--harness', 'codex',
                      cli=self.home / '.local/bin/agentenv')
        self.assertTrue((Path(r['artifact']['reference']) / 'Dockerfile').is_file())

    def test_unbuildable_requests_report_errors_before_writing(self):
        for flags, code in [
            (['--target', 'host'], 'unsupported_target'),
            (['--target', 'sbx', '--catalog', str(ROOT / 'tests/fixtures/variants/locale-catalog.json')],
             'unsupported_catalog'),
            (['--target', 'sbx', '--source', str(self.home / 'missing')], 'source_unavailable')
        ]:
            with self.subTest(flags=flags):
                self.assertEqual(self.call('variant', 'build', '--harness', 'codex',
                                           *flags, expected=1)['error']['code'], code)
        self.assertFalse((self.home / 'cache').exists())

    def test_read_installed_selection_uses_configured_state_directory(self):
        err = self.call('variant', 'installed', expected=1)
        self.assertEqual(err['error']['code'], 'not_installed')
        state = self.home / 'state'
        state.mkdir()
        record = self.call('variant', 'resolve', '--harness', 'claude', '--target', 'docker')
        record['installed'] = {'software': [], 'skills': ['mcpjungle'], 'plugins': [], 'commands': []}
        (state / 'installed-selection.json').write_text(json.dumps(record))
        self.assertEqual(self.call('variant', 'installed'), record)
        (state / 'installed-selection.json').write_text('{')
        self.assertEqual(self.call('variant', 'installed', expected=1)['error']['code'], 'invalid_record')

    def test_installed_launcher_can_check_the_current_guest_config(self):
        self.env.update(CLAUDE_CONFIG_DIR=str(self.home / 'claude'),
                        OPENCODE_CONFIG_DIR=str(self.home / 'opencode'))
        self.env.pop('OPENCODE_CONFIG', None)
        plan = self.call('variant', 'build', '--target', 'sbx', '--harness', 'claude')
        kit = Path(plan['artifact']['reference'])
        payload = self.home / 'claude/plugins/cache/superpowers-marketplace/superpowers/1/.claude-plugin/plugin.json'
        payload.parent.mkdir(parents=True)
        payload.write_text('{}')
        binary = self.home / '.local/bin/claude'
        binary.parent.mkdir(parents=True, exist_ok=True)
        binary.write_text('#!/bin/sh\n')
        binary.chmod(0o755)
        subprocess.run(['python3', '-I', kit / 'docker/provision.py', 'user'], cwd=self.home,
                       env=self.env, check=True, capture_output=True)
        cli = self.home / '.local/bin/agentenv'
        result = self.call('variant', 'installed', '--verify', cli=cli)
        self.assertEqual(result['environmentId'], plan['environmentId'])
        (self.home / 'claude/settings.json').write_text('{"enabledPlugins":{"code-review@claude-plugins-official":true}}')
        error = self.call('variant', 'installed', '--verify', cli=cli, expected=1)['error']
        self.assertEqual(error['code'], 'verification_failed')
        self.assertIn('code-review', error['message'])
