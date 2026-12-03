"""Exercise the installed launcher with a local MCPJungle catalog and capture clients."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import tempfile
from threading import Thread
import unittest

ROOT = Path(__file__).resolve().parents[1]


class McpTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        clients = self.home / 'clients'
        clients.mkdir()
        self.launcher = self.home / '.local/bin/agentenv'
        self.env = {**os.environ, 'HOME': str(self.home),
                    'PATH': f"{clients}:{os.environ['PATH']}",
                    'CLAUDE_CONFIG_DIR': str(self.home / 'claude'),
                    'CODEX_HOME': str(self.home / 'codex'),
                    'OPENCODE_CONFIG_DIR': str(self.home / 'opencode')}
        self.env.pop('OPENCODE_CONFIG', None)
        for name in ('claude', 'codex', 'opencode'):
            client = clients / name
            client.write_text('#!/usr/bin/env python3\nimport os, sys, json\n'
                              'print(json.dumps([sys.argv[1:], os.getenv("OPENCODE_CONFIG_CONTENT")]))\n'
                              'sys.exit(int(os.getenv("CLIENT_EXIT", "0")))\n')
            client.chmod(0o755)

        self.requests = []
        groups = [{'name': 'docs', 'description': 'Library documentation', 'tool_count': 1,
                   'streamable_http_endpoint': '/custom/docs/mcp',
                   'tools': [{'server': 'manuals', 'name': 'lookup', 'canonical_name': 'manuals__lookup',
                              'description': 'Find a library manual'}]},
                  {'name': 'db', 'streamable_http_endpoint': '/custom/db/mcp',
                   'tool_count': 0, 'tools': []}]
        requests = self.requests

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                requests.append(self.path)
                if self.path != '/api/dashboard/tool-groups':
                    self.send_error(404)
                    return
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps({'tool_groups': groups}).encode())

            def log_message(self, *_):
                pass

        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.base = f'http://127.0.0.1:{server.server_port}'
        self.env['AGENTENV_MCPJUNGLE_URL'] = self.base
        subprocess.run(['bash', str(ROOT / 'install.sh'), '--all', '--config-only'],
                       cwd=self.home, env=self.env, capture_output=True, check=True)
        self.assertEqual(self.requests, [])

    def cli(self, *args, ok=True):
        result = subprocess.run([self.launcher, 'mcp', *args], env=self.env,
                                cwd=self.home, text=True, capture_output=True)
        if ok:
            self.assertEqual(result.returncode, 0, result.stderr)
        return result

    def test_catalog_and_shared_skill(self):
        shared = self.home / '.agents/skills/mcpjungle/SKILL.md'
        self.assertEqual((self.home / 'claude/skills/mcpjungle/SKILL.md').read_text(), shared.read_text())
        overview = self.cli('list').stdout
        self.assertIn('Library documentation', overview)
        self.assertNotIn('manuals__lookup', overview)
        self.assertIn('manuals__lookup', self.cli('show', 'docs').stdout)
        self.assertEqual(self.requests, ['/api/dashboard/tool-groups'] * 2)

    def test_codex_groups_use_catalog_endpoints_and_forward_args(self):
        args, _ = json.loads(self.cli('run', '--group', 'db', '--group', 'docs', '--group', 'db',
                                      '--', 'codex', 'resume', 'two words').stdout)
        self.assertEqual(args.count('-c'), 2)
        self.assertIn(f'mcp_servers.jungle_docs.url="{self.base}/custom/docs/mcp"', args)
        self.assertEqual(args[-2:], ['resume', 'two words'])

    def test_claude_all_uses_root_without_catalog_and_returns_client_exit(self):
        self.env['CLIENT_EXIT'] = '17'
        result = self.cli('run', '--all', '--', 'claude', 'two words', ok=False)
        self.assertEqual(result.returncode, 17, result.stderr)
        args, _ = json.loads(result.stdout)
        config = json.loads(args[0].removeprefix('--mcp-config='))
        self.assertEqual(config['mcpServers'], {'jungle_all': {'type': 'http', 'url': self.base + '/mcp'}})
        self.assertIn('two words', args)
        self.assertEqual(self.requests, [])

    def test_opencode_preserves_existing_settings_in_private_server(self):
        existing = {'model': 'example/original', 'mcp': {'servers': {'existing': {'enabled': False}}}}
        self.env['OPENCODE_CONFIG_CONTENT'] = json.dumps(existing)
        args, content = json.loads(self.cli('run', '--group', 'docs', '--', 'opencode', '--continue').stdout)
        config = json.loads(content)
        self.assertIn('--standalone', args)
        self.assertIn('--continue', args)
        self.assertEqual(config['model'], existing['model'])
        self.assertEqual(config['mcp']['servers']['existing'], {'enabled': False})
        self.assertEqual(config['mcp']['servers']['jungle_docs']['url'], self.base + '/custom/docs/mcp')

    def test_opencode_timeout_only_config_adds_a_server_map(self):
        self.env['OPENCODE_CONFIG_CONTENT'] = '''{
            // OpenCode accepts JSONC in its inline config.
            "instructions": ["https://example.org/manual", "text,}"],
            "mcp": {"timeout": {"startup": 25000}, /* keep timeout */},
        }'''
        _, content = json.loads(self.cli('run', '--all', '--', 'opencode').stdout)
        config = json.loads(content)
        self.assertEqual(config['instructions'], ['https://example.org/manual', 'text,}'])
        mcp = config['mcp']
        self.assertEqual(mcp['timeout'], {'startup': 25000})
        self.assertEqual(mcp['servers']['jungle_all']['url'], self.base + '/mcp')

    def test_invalid_selection_never_starts_client(self):
        for args in [('--all', '--group', 'docs'), (), ('--group', 'typo')]:
            with self.subTest(args=args):
                result = self.cli('run', *args, '--', 'codex', ok=False)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, '')
                self.assertTrue(result.stderr)

    def test_explicit_opencode_server_accepts_overlay_without_tui_flags(self):
        args, content = json.loads(self.cli('run', '--all', '--', 'opencode', 'serve').stdout)
        self.assertEqual(args, ['serve'])
        self.assertIn('jungle_all', json.loads(content)['mcp']['servers'])
