"""Exercise the resolver protocol agentlaunch consumes, through the public CLI."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / 'tools/agentenv'
EXAMPLES = ROOT / 'docs/examples/variants'
LOCALES = ROOT / 'tests/fixtures/variants/locale-catalog.json'


class ResolveTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.env = {**os.environ, 'HOME': temp.name, 'CODEX_HOME': str(self.home / 'codex'),
                    'AGENTENV_MCPJUNGLE_URL': 'invalid-on-purpose'}

    def resolve(self, *selection, cli=CLI, harness='codex', target='docker', status=0):
        proc = subprocess.run([cli, 'variant', 'resolve', '--json', '--harness', harness,
                               '--target', target, *selection], cwd=self.home, env=self.env,
                              text=True, capture_output=True)
        self.assertEqual(proc.returncode, status, proc.stderr + proc.stdout)
        return json.loads(proc.stdout)

    def test_launch_preview_matches_public_example(self):
        plan = self.resolve('--variant', 'development', '--layer', 'scraping')
        layers = {row['id']: row for row in plan['layers']}
        self.assertEqual(set(layers), {'base', 'code-review', 'developer', 'browsing', 'scraping'})
        self.assertEqual(layers['developer']['origins'], ['variant:development'])
        self.assertEqual(layers['scraping']['origins'], ['explicit'])
        self.assertEqual(layers['browsing']['origins'], ['required-by:scraping'])
        self.assertLess(list(layers).index('browsing'), list(layers).index('scraping'))
        caps = plan['capabilities']
        self.assertIn({'id': 'superpowers@superpowers-dev', 'layers': ['developer']}, caps['plugins'])
        self.assertIn({'id': 'mcpjungle', 'layers': ['base']}, caps['skills'])
        self.assertIn({'id': 'browsing', 'layers': ['browsing']}, caps['mcpGroups'])
        self.assertEqual(plan['artifact']['availability'], 'unchecked')
        self.assertEqual(list(self.home.iterdir()), [])
        self.assertEqual(plan, json.loads((EXAMPLES / 'development-scraping.json').read_text()))

    def test_identity_follows_effective_selection(self):
        a = self.resolve('--variant', 'development', '--variant', 'web-research')
        b = self.resolve('--layer', 'browsing', '--variant', 'web-research',
                         '--variant', 'development', '--layer', 'scraping', '--layer', 'browsing')
        child = self.resolve('--variant', 'research-dev')
        self.assertEqual(a['environmentId'], b['environmentId'])
        self.assertEqual(a['environmentId'], child['environmentId'])
        self.assertEqual(child['variantParents'], {
            'base': None, 'development': 'base', 'research-dev': 'development'})
        self.assertEqual(a['artifact'], b['artifact'])
        for harness, target in [('claude', 'docker'), ('codex', 'sbx'), ('opencode', 'host')]:
            different = self.resolve('--variant', 'research-dev', harness=harness, target=target)
            self.assertNotEqual(a['environmentId'], different['environmentId'])
        base = self.resolve()
        self.assertEqual([layer['id'] for layer in base['layers']], ['base'])
        self.assertEqual(base['capabilities']['plugins'], [])
        self.assertIn({'id': 'codex review', 'layers': ['base']}, base['capabilities']['commands'])

    def test_conflict_identifies_both_sources_in_either_order(self):
        for names in [('uk-web', 'us-web'), ('us-web', 'uk-web')]:
            err = self.resolve('--catalog', LOCALES, '--variant', names[0], '--variant', names[1],
                               status=1)
            self.assertEqual(err['error']['code'], 'setting_conflict')
            self.assertEqual(err['error']['sources'], ['uk-web', 'us-web'])
            self.assertEqual(err, json.loads((EXAMPLES / 'conflict.json').read_text()))
        uk = self.resolve('--catalog', LOCALES, '--variant', 'uk-web')
        us = self.resolve('--catalog', LOCALES, '--variant', 'us-web')
        self.assertNotEqual(uk['environmentId'], us['environmentId'])

    def test_child_overrides_ancestor_without_conflicting_with_redundant_parent(self):
        catalog = json.loads(LOCALES.read_text())
        catalog['variants']['custom'] = {'extends': 'uk-web',
                                         'configure': {'browsing': {'locale': 'fr-CA'}}}
        custom = self.home / 'custom.json'
        custom.write_text(json.dumps(catalog))
        result = self.resolve('--catalog', custom, '--variant', 'custom', '--variant', 'uk-web')
        browsing = next(layer for layer in result['layers'] if layer['id'] == 'browsing')
        self.assertEqual(browsing['settings'], {'locale': 'fr-CA'})
        catalog['layers']['browsing']['version'] = '2'
        custom.write_text(json.dumps(catalog))
        self.assertNotEqual(result['environmentId'],
                            self.resolve('--catalog', custom, '--variant', 'custom')['environmentId'])

    def test_incompatible_ad_hoc_layers_report_both_owners(self):
        catalog = json.loads(LOCALES.read_text())
        catalog['layers']['offline'] = {'version': '1', 'conflicts': ['browsing']}
        custom = self.home / 'custom.json'
        custom.write_text(json.dumps(catalog))
        err = self.resolve('--catalog', custom, '--layer', 'offline', '--variant', 'web',
                           status=1)['error']
        self.assertEqual((err['code'], err['sources']), ('layer_conflict', ['browsing', 'offline']))

    def test_unknown_or_cyclic_inputs_are_structured_failures(self):
        catalog = json.loads(LOCALES.read_text())
        catalog['layers']['browsing']['requires'] = ['browsing']
        catalog['variants']['loop'] = {'extends': 'loop'}
        custom = self.home / 'test.json'
        custom.write_text(json.dumps(catalog))
        for flag, name, code in [('--layer', 'missing', 'unknown_layer'),
                                 ('--variant', 'missing', 'unknown_variant'),
                                 ('--variant', 'loop', 'cycle'), ('--variant', 'web', 'cycle')]:
            with self.subTest(name=name, flag=flag):
                err = self.resolve('--catalog', custom, flag, name, status=1)['error']
                self.assertEqual(err['code'], code)
                self.assertIn(name if name != 'web' else 'browsing', err['message'])

    def test_missing_layer_names_each_recipe_that_requested_it(self):
        catalog = json.loads(LOCALES.read_text())
        for name in ('uk-web', 'us-web'):
            catalog['variants'][name]['add'] = ['missing']
        custom = self.home / 'broken.json'
        custom.write_text(json.dumps(catalog))
        error = self.resolve('--catalog', custom, '--variant', 'uk-web', '--variant', 'us-web',
                             status=1)['error']
        self.assertEqual(error['sources'], ['variant:uk-web', 'variant:us-web'])

    def test_installed_command_resolves_without_checkout_or_gateway_access(self):
        subprocess.run(['bash', str(ROOT / 'install.sh'), '--codex', '--config-only'],
                       cwd=self.home, env=self.env, capture_output=True, check=True)
        installed = self.home / '.local/bin/agentenv'
        args = ['--variant', 'development', '--layer', 'scraping']
        self.assertEqual(self.resolve(*args, cli=installed), self.resolve(*args))
