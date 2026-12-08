"""Exercise image provisioning with a disposable checkout, home, and package managers."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ImageProvisionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name) / 'checkout'
        self.root.mkdir()
        for name in ('docker', 'lib', 'opencode', 'codex', 'claude', 'skills', 'instructions', 'tools'):
            shutil.copytree(ROOT / name, self.root / name)
        shutil.copy(ROOT / 'install.sh', self.root)
        self.home = Path(directory.name) / 'agent'
        self.bin = self.home / '.local/bin'
        self.bin.mkdir(parents=True)
        self.env = {**os.environ, 'HOME': str(self.home), 'PATH': f"{self.bin}:{os.environ['PATH']}",
                    'CODEX_HOME': str(self.home / 'codex'), 'CLAUDE_CONFIG_DIR': str(self.home / 'claude'),
                    'OPENCODE_CONFIG_DIR': str(self.home / 'opencode'), 'XDG_CACHE_HOME': str(self.home / 'cache'),
                    'AGENTENV_STATE_DIR': str(self.home / 'state')}
        self.env.pop('OPENCODE_CONFIG', None)
        self.calls = self.home / 'calls'
        self.record = self.home / 'state/installed-selection.json'
        for name in ('claude', 'codex', 'opencode', 'apt-get', 'chromium'):
            self.stub(name, 'echo "${0##*/} $*" >> "$HOME/calls"\n')

    def stub(self, name, body):
        path = self.bin / name
        path.write_text('#!/bin/sh\nset -eu\n' + body)
        path.chmod(0o755)

    def invoke(self, *args, ok=True):
        result = subprocess.run(args, cwd=self.root, env=self.env, capture_output=True, text=True)
        if ok:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout)
        return result

    def select(self, harness, *selectors, target='docker'):
        result = self.invoke(sys.executable, 'tools/agentenv', 'variant', 'resolve', '--json',
                             '--harness', harness, '--target', target, *selectors)
        (self.root / 'image-selection.json').write_text(result.stdout)
        return json.loads(result.stdout)

    def provision(self, phase, **kwargs):
        return self.invoke(sys.executable, 'docker/provision.py', phase, **kwargs)

    def test_plain_base_build_records_its_runtime_before_any_selection_exists(self):
        for target in ('docker', 'sbx'):
            with self.subTest(target=target):
                record = json.loads(self.invoke(sys.executable, 'docker/provision.py', 'base', target).stdout)
                expected = json.loads(self.invoke('tools/agentenv', 'variant', 'resolve', '--harness',
                                                  'codex', '--target', target, '--json').stdout)
                self.assertEqual(record['environmentId'], expected['environmentId'])
                self.assertEqual(record['target'], target)
                self.assertNotIn('artifact', record)

    def test_base_refresh_removes_development_declarations_from_all_harnesses(self):
        self.select('claude')
        self.invoke('bash', 'install.sh', '--config-only')
        for agent in ('claude', 'codex', 'opencode'):
            self.assertNotIn('automatically\ncommit', (self.home / agent / 'AGENTS.md').read_text())
        settings = json.loads((self.home / 'claude/settings.json').read_text())
        self.assertFalse(settings.get('enabledPlugins'))
        self.assertFalse(settings.get('extraKnownMarketplaces'))
        self.assertNotIn('[marketplaces.', (self.home / 'codex/config.toml').read_text())
        self.assertFalse(json.loads((self.home / 'opencode/opencode.json').read_text()).get('plugins'))
        self.assertTrue((self.home / 'opencode/statusline-plugin/statusline.tsx').is_file())
        self.assertFalse(self.calls.exists())

    def test_base_full_install_bootstraps_all_harnesses_without_plugin_fetches(self):
        self.select('codex')
        self.stub('npm', 'echo "npm $*" >> "$HOME/calls"\n')
        self.stub('curl', 'if [ "$1" = --version ]; then echo mock; exit; fi\n'
                  'while [ "$1" != "-o" ]; do shift; done\n'
                  'echo "exit 0" > "$2"\n')
        self.invoke('bash', 'install.sh', '--skip-tools')
        calls = self.calls.read_text().splitlines()
        for agent in ('claude', 'codex', 'opencode'):
            self.assertIn(f'{agent} --version', calls)
        self.assertFalse([call for call in calls if ' plugin ' in call], calls)

    def test_config_refresh_uses_selected_harness_and_local_payloads(self):
        self.select('codex', '--variant', 'research-dev', target='sbx')
        self.invoke('bash', 'install.sh', '--config-only')
        self.assertIn('superpowers@superpowers-dev', (self.home / 'codex/config.toml').read_text())
        self.assertIn('automatically\ncommit', (self.home / 'codex/AGENTS.md').read_text())
        self.assertNotIn('automatically\ncommit', (self.home / 'claude/AGENTS.md').read_text())
        for skill in ('research', 'scraping'):
            self.assertTrue((self.home / f'codex/skills/{skill}/SKILL.md').is_file())
            self.assertFalse((self.home / f'.agents/skills/{skill}').exists())
        self.assertTrue((self.home / 'claude/skills/mcpjungle/SKILL.md').is_file())
        self.assertFalse(self.calls.exists())

    def test_refresh_drops_only_links_owned_by_previous_image_selection(self):
        self.select('opencode', '--variant', 'web-research')
        self.invoke('bash', 'opencode/install.sh', '--config-only')
        skills = self.home / 'opencode/skills'
        unrelated = skills / 'custom'
        unrelated.mkdir()
        (unrelated / 'SKILL.md').write_text('personal')
        self.select('opencode')
        self.invoke('bash', 'opencode/install.sh', '--config-only')
        self.assertFalse((skills / 'research').exists())
        self.assertFalse((skills / 'scraping').exists())
        self.assertEqual((unrelated / 'SKILL.md').read_text(), 'personal')
        self.assertFalse(self.calls.exists())

    def test_sbx_refresh_preserves_bound_proxy_config_across_harnesses(self):
        self.env['CODEX_HOME'] = str(self.home / '.codex')
        self.env['CLAUDE_CONFIG_DIR'] = str(self.home / '.claude')
        self.env.update(SBX_CRED_OPENAI_MODE='oauth', SBX_CRED_ANTHROPIC_MODE='apikey')
        self.select('opencode', target='sbx')
        self.provision('user')
        self.invoke(sys.executable, 'docker/sbx-auth.py')
        codex = self.home / '.codex/config.toml'
        claude = self.home / '.claude/settings.json'
        bound = codex.read_text()
        self.assertIn('model_provider = "sandboxd"', bound)
        self.env.pop('SBX_CRED_OPENAI_MODE')
        self.env.pop('SBX_CRED_ANTHROPIC_MODE')
        self.invoke('bash', 'install.sh', '--config-only')
        self.assertEqual(codex.read_text(), bound)
        self.assertEqual(json.loads(claude.read_text())['apiKeyHelper'], 'echo proxy-managed')
        self.provision('verify')
        self.select('opencode', target='docker')
        self.invoke('bash', 'install.sh', '--config-only')
        self.assertNotIn('model_provider = "sandboxd"', codex.read_text())
        self.assertNotIn('apiKeyHelper', json.loads(claude.read_text()))

    def test_claude_review_installs_only_its_marketplace_and_plugin(self):
        self.select('claude', '--layer', 'code-review')
        self.stub('claude', 'echo "claude $*" >> "$HOME/calls"\n'
                  'if [ "$1 $2" = "plugin install" ]; then\n'
                  '  p="$CLAUDE_CONFIG_DIR/plugins/cache/claude-plugins-official/code-review/1/.claude-plugin"\n'
                  '  mkdir -p "$p" && echo \'{"name":"code-review"}\' > "$p/plugin.json"\nfi\n')
        self.provision('user')
        self.assertEqual([line for line in self.calls.read_text().splitlines() if ' plugin ' in line],
                         ['claude plugin marketplace add anthropics/claude-plugins-official',
                          'claude plugin install code-review@claude-plugins-official'])
        enabled = json.loads((self.home / 'claude/settings.json').read_text())['enabledPlugins']
        self.assertEqual(enabled, {'code-review@claude-plugins-official': True})
        self.assertEqual(json.loads(self.record.read_text())['installed']['plugins'], list(enabled))
        (self.home / 'claude/skills/mcpjungle').unlink()
        self.assertIn('mcpjungle', self.provision('verify', ok=False).stderr)

    def test_development_image_installs_native_plugins_for_selected_harness(self):
        fixtures = {
            'codex': ('superpowers@superpowers-dev',
                      '$CODEX_HOME/plugins/cache/superpowers-dev/superpowers/1/.codex-plugin/plugin.json'),
            'opencode': ('superpowers@git+https://github.com/obra/superpowers.git',
                         '$XDG_CACHE_HOME/opencode/npm/git-superpowers-abc/1/node_modules/superpowers/package.json')
        }
        for agent, (plugin, manifest) in fixtures.items():
            with self.subTest(agent=agent):
                self.select(agent, '--variant', 'development')
                self.stub(agent, 'echo "${0##*/} $*" >> "$HOME/calls"\n'
                          'if [ "$1 $2" = "plugin add" ]; then\n'
                          f'  p="{manifest}"\n'
                          '  mkdir -p "${p%/*}" && echo "{}" > "$p"\nfi\n')
                self.provision('user')
                installed = json.loads(self.provision('verify').stdout)['installed']['plugins']
                self.assertIn(plugin, installed)
                self.assertEqual(self.calls.read_text().splitlines().count(f'{agent} plugin add {plugin}'), 1)

    def test_user_stage_verifies_payload_before_recording_success(self):
        self.select('codex', '--layer', 'developer')
        result = self.provision('user', ok=False)
        self.assertIn('superpowers@superpowers-dev', result.stderr)
        self.assertFalse(self.record.exists())
        self.assertIn('codex plugin add superpowers@superpowers-dev', self.calls.read_text())

    def test_browser_build_uses_apt_only_for_selected_software(self):
        self.select('opencode')
        self.provision('system')
        self.assertFalse(self.calls.exists())
        plan = self.select('opencode', '--variant', 'web-research')
        self.provision('system')
        self.assertEqual(self.calls.read_text().splitlines(),
                         ['apt-get update', 'apt-get install -y --no-install-recommends chromium chromium-sandbox'])
        self.provision('user')
        record = json.loads(self.record.read_text())
        self.assertEqual(record['environmentId'], plan['environmentId'])
        self.assertEqual(record['installed']['software'], ['chromium'])
        self.assertEqual(record['installed']['plugins'], ['statusline-plugin'])
        self.assertNotIn('mcpGroups', record['installed'])

    def test_verify_detects_local_config_drift_and_leaves_record_untouched(self):
        self.select('opencode')
        self.provision('user')
        saved = self.record.read_bytes()
        result = self.provision('verify')
        self.assertEqual(json.loads(result.stdout)['installed']['plugins'], ['statusline-plugin'])
        settings = self.home / 'claude/settings.json'
        config = json.loads(settings.read_text())
        config['enabledPlugins'] = {'code-review@claude-plugins-official': True}
        settings.write_text(json.dumps(config))
        result = self.provision('verify', ok=False)
        self.assertIn('code-review@claude-plugins-official', result.stderr)
        self.assertEqual(self.record.read_bytes(), saved)

    def test_tampered_capability_is_rejected_before_config_or_package_work(self):
        plan = self.select('claude')
        plan['capabilities']['software'] = [{'id': '--option', 'layers': ['base']}]
        (self.root / 'image-selection.json').write_text(json.dumps(plan))
        self.provision('system', ok=False)
        self.invoke('bash', 'install.sh', '--config-only', ok=False)
        self.assertFalse((self.home / 'claude').exists())
        self.assertFalse(self.calls.exists())
