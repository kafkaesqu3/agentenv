"""Native install selection, saved recipes and CLI pins. No real installers run."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
DEVELOPER = 'frontend-design@claude-plugins-official'


class Home(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=ROOT, prefix='.test native ')
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.env = dict(os.environ, HOME=str(self.home), XDG_CONFIG_HOME=str(self.home / 'config'),
                        CODEX_HOME=str(self.home / 'codex'),
                        CLAUDE_CONFIG_DIR=str(self.home / 'claude'))
        for name in ('OPENCODE_CONFIG_DIR', 'OPENCODE_CONFIG'):
            self.env.pop(name, None)

    def run_command(self, *command, ok=True):
        result = subprocess.run([str(c) for c in command], env=self.env, text=True,
                                capture_output=True)
        self.assertEqual(result.returncode == 0, ok, result.stdout + result.stderr)
        return result


class NativeSelectionTests(Home):
    def configure(self, *args, **kwargs):
        return self.run_command('bash', ROOT / 'install.sh', '--claude', '--config-only',
                                *args, **kwargs)

    def plugins(self):
        settings = json.loads((self.home / 'claude/settings.json').read_text())
        return set(settings['enabledPlugins'])

    def instructions(self):
        return (self.home / 'claude/AGENTS.md').read_text()

    def test_install_without_flags_keeps_developer_features(self):
        self.configure()
        self.assertIn(DEVELOPER, self.plugins())
        self.assertIn((ROOT / 'instructions/developer.md').read_text(), self.instructions())

    def test_base_is_opt_in_and_survives_a_refresh(self):
        self.configure()
        self.configure('--variant', 'base')
        self.configure()
        self.assertEqual(self.plugins(), {'superpowers@superpowers-marketplace'})
        self.assertEqual(self.instructions(), (ROOT / 'instructions/AGENTS.md').read_text())

    def test_layer_skills_follow_the_selection(self):
        skill = self.home / 'claude/skills/research'
        self.configure('--variant', 'development', '--layer', 'research')
        self.assertTrue((skill / 'SKILL.md').is_file())
        self.configure('--variant', 'development')
        self.assertFalse(os.path.lexists(skill))
        self.assertTrue((self.home / 'claude/skills/mcpjungle/SKILL.md').is_file())

    def test_unknown_layer_changes_nothing(self):
        result = self.configure('--layer', 'nope', ok=False)
        self.assertIn("Unknown layer 'nope'", result.stderr)
        self.assertFalse((self.home / 'claude/settings.json').exists())
        self.assertFalse((self.home / 'claude/agentenv-selection.json').exists())

    def test_selection_is_rejected_with_tools_only(self):
        self.run_command('bash', ROOT / 'install.sh', '--tools-only', '--variant', 'base', ok=False)

    def test_missing_value_is_rejected(self):
        self.configure('--variant', ok=False)


class SavedVariantTests(Home):
    def variant(self, *args, **kwargs):
        return self.run_command(sys.executable, '-I', ROOT / 'lib/agentenv/variants.py',
                                *args, **kwargs)

    def resolve(self, *selectors):
        return json.loads(self.variant('resolve', *selectors, '--harness', 'claude',
                                       '--target', 'docker', '--json').stdout)

    def test_saved_blend_reopens_with_the_same_environment(self):
        for selectors in (['--variant', 'development', '--layer', 'research'],
                          ['--variant', 'development', '--variant', 'web-research']):
            name = 'blend-' + str(len(selectors[-1]))
            self.variant('save', name, *selectors)
            self.assertEqual(self.resolve('--variant', name)['environmentId'],
                             self.resolve(*selectors)['environmentId'])

    def test_save_refuses_to_replace_a_variant(self):
        self.variant('save', 'mine', '--layer', 'research')
        for name in ('mine', 'development', 'Bad Name'):
            self.variant('save', name, '--layer', 'browsing', ok=False)

    def test_save_validates_the_selection(self):
        self.variant('save', 'broken', '--layer', 'nope', ok=False)
        self.assertFalse((self.home / 'config/agentenv/variants.json').exists())

    def test_saved_variant_can_be_built_for_sbx(self):
        self.env['XDG_CACHE_HOME'] = str(self.home / 'cache')
        self.variant('save', 'mine', '--layer', 'research')
        plan = json.loads(self.variant('build', '--variant', 'mine', '--harness', 'codex',
                                       '--target', 'sbx', '--json').stdout)
        self.assertEqual(plan['artifact']['availability'], 'ready')


class PinTests(unittest.TestCase):
    def test_installers_request_the_pinned_versions(self):
        pins = dict(line.split('=') for line in (ROOT / 'lib/versions.sh').read_text().splitlines()
                    if line[:1].isupper())
        self.assertEqual(set(pins), {'CODEX_VERSION', 'OPENCODE_VERSION'})
        for installer in ('lib/install.sh', 'lib/install.ps1'):
            self.assertNotRegex((ROOT / installer).read_text(), r'@(openai/codex|opencode/cli)@latest')


if __name__ == '__main__':
    unittest.main()
