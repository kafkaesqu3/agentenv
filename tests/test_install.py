"""Offline installer contract tests; never invokes real package installers."""
import json
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest
import shutil

ROOT = Path(__file__).resolve().parents[1]


class InstallTests(unittest.TestCase):
    def test_shared_completion_instructions_are_installed_for_all_agents(self):
        self.run_install('--all', '--config-only')
        expected = ((ROOT / 'instructions/AGENTS.md').read_text() + '\n'
                    + (ROOT / 'instructions/developer.md').read_text())
        for relative in ('claude/AGENTS.md', 'codex/AGENTS.md', 'config/opencode/AGENTS.md'):
            self.assertEqual((self.home / relative).read_text(), expected)
        self.assertEqual((self.home / 'claude/CLAUDE.md').read_text(), '@AGENTS.md\n')
        config = json.loads((self.home / 'config/opencode/opencode.json').read_text())
        self.assertIn(str(self.home / 'config/opencode/AGENTS.md'), config['instructions'])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=ROOT, prefix=".test install ")
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.bin = self.home / "bin"
        self.bin.mkdir()
        self.calls = self.home / "calls"
        self.env = dict(os.environ, HOME=str(self.home), XDG_CONFIG_HOME=str(self.home / "config"),
                        CODEX_HOME=str(self.home / "codex"), CLAUDE_CONFIG_DIR=str(self.home / "claude"),
                        PATH=f"{self.bin}:{os.environ['PATH']}", CALLS=str(self.calls),
                        TMPDIR=str(self.home), SHELL="/bin/bash")
        self.env.pop("OPENCODE_CONFIG_DIR", None)
        self.env.pop("OPENCODE_CONFIG", None)
        self.mock("npm", 'printf "npm %s\\n" "$*" >> "$CALLS"\n'
                  'if [ "${5:-}" = --cache ]; then exit 0; fi\n'
                  'if [ "${FAIL_NPM:-}" = 1 ]; then exit 42; fi\n'
                  'if [ "$1" = install ]; then mkdir -p "$HOME/.local/bin"; cp "$HOME/bin/codex" "$HOME/bin/opencode" "$HOME/.local/bin/"; fi\n')
        for agent in ("codex", "opencode", "claude"):
            self.mock(agent, f'printf "{agent} %s\\n" "$*" >> "$CALLS"\nprintf "mock 1.0\\n"\n')
        native = self.home / '.local/bin'
        native.mkdir(parents=True)
        (native / 'claude').symlink_to(self.bin / 'claude')
        self.mock("curl", 'printf "curl %s\\n" "$*" >> "$CALLS"\n'
                  'while [ "$#" -gt 0 ]; do if [ "$1" = -o ]; then shift; output=$1; fi; shift; done\n'
                  'printf \'printf "claude-install %%s\\n" "$*" >> "$CALLS"\\n\' > "$output"\n')

    def mock(self, name, body):
        target = self.bin / name
        target.write_text("#!/bin/bash\nset -eu\n" + body)
        target.chmod(0o755)

    def run_install(self, *args, script="install.sh", ok=True):
        if script == 'install.sh':
            args = ('--skip-tools', *args)
        result = subprocess.run(["bash", str(ROOT / script), *args], env=self.env,
                                text=True, capture_output=True)
        if ok:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0)
        return result

    def test_bash_generates_no_powershell_files(self):
        self.env['AGENTENV_TOOL_PATH'] = str(self.bin)
        self.run_install('--all')
        for target in (self.home / 'claude', self.home / 'codex', self.home / 'config/opencode'):
            self.assertTrue((target / 'env.sh').exists())
            self.assertEqual(list(target.glob('*.ps1')), [])
        result = subprocess.run(['node', str(ROOT / 'lib/tools-env.mjs')], env=self.env,
                                text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.home / '.local/state/agentenv/env.ps1').exists())

    def test_npm_installs_in_user_prefix(self):
        self.mock('uname', 'echo Linux\n')
        self.mock('npm', 'test "$1 $2 $3" = "install --global --prefix" || exit 13\n'
                  'if [ "$5" = --cache ]; then exit 0; fi\n'
                  'test "$4" = "$HOME/.local" || exit 13\n'
                  'mkdir -p "$4/bin"\n'
                  'case "$5" in @openai/*) agent=codex ;; *) agent=opencode ;; esac\n'
                  'cp "$HOME/bin/$agent" "$4/bin/$agent"\n')
        self.run_install('--codex', '--opencode')
        self.assertNotIn('nodejs.org', self.calls.read_text())

    def test_linux_recovers_from_npm_that_fails_only_on_install(self):
        self.mock('uname', 'if [ "$1" = -s ]; then echo Linux; else echo x86_64; fi\n')
        self.mock('npm', 'if [ "$1" = --version ]; then echo 12.2.0; exit 0; fi\n'
                  'echo "LRU is not a constructor" >&2\n'
                  'printf "system npm %s\\n" "$*" >> "$CALLS"\n'
                  'exit 1\n')
        runtime_name = 'node-v24.23.0-linux-x64'
        archive = self.home / 'fixture.tar.gz'
        with tarfile.open(archive, 'w:gz') as bundle:
            bundle.add(shutil.which('node'), arcname=f'{runtime_name}/bin/node')
            self.mock('bundled-npm', 'test "$(command -v node)" = "${0%/*}/node"\n'
                      'if [ "$5" = --cache ]; then exit 0; fi\n'
                      'printf "bundled npm %s\\n" "$5" >> "$CALLS"\n'
                      'cp "$HOME/bin/codex" "$HOME/bin/opencode" "$HOME/.local/bin/"\n')
            bundle.add(self.bin / 'bundled-npm', arcname=f'{runtime_name}/bin/npm')
        self.mock('curl', 'if [ "$1" = --version ]; then echo "curl mock"; exit 0; fi\n'
                  'printf "download %s\\n" "$*" >> "$CALLS"\n'
                  'cp "$HOME/fixture.tar.gz" "${@: -1}"\n')
        self.mock('sha256sum', 'test "$* " = "--check --status "\n'
                  'read -r checksum archive\n'
                  f'test "$archive" = "{runtime_name}.tar.gz"\n'
                  'test "${#checksum}" = 64\n')
        self.run_install('--codex', '--opencode')
        self.run_install(script='codex/install.sh')
        calls = self.calls.read_text()
        self.assertEqual(calls.count('download '), 1)
        self.assertEqual(calls.count('bundled npm @openai/codex@0.180.0'), 2)
        self.assertEqual(calls.count('bundled npm @opencode/cli@2.7.0'), 1)
        self.assertNotIn(f'system npm install --global --prefix {self.home}/.local @', calls)

    def test_all_reinstalls_pinned_releases_every_run(self):
        for _ in range(2):
            self.run_install()
        calls = self.calls.read_text()
        self.assertEqual(calls.count(f"npm install --global --prefix {self.home}/.local @openai/codex@0.180.0"), 2)
        self.assertEqual(calls.count(f"npm install --global --prefix {self.home}/.local @opencode/cli@2.7.0"), 2)
        self.assertEqual(calls.count("claude-install latest"), 2)

    def test_plugins_are_declared_in_config_and_fetched_only_on_full_install(self):
        self.run_install('--config-only')
        self.assertFalse(self.calls.exists())
        claude = json.loads((self.home / 'claude/settings.json').read_text())
        self.assertEqual(sorted(claude['enabledPlugins']), [
            'code-review@claude-plugins-official', 'code-simplifier@claude-plugins-official',
            'frontend-design@claude-plugins-official', 'superpowers@superpowers-marketplace'])
        self.assertIn('plugins."superpowers@superpowers-dev"', (self.home / 'codex/config.toml').read_text())
        opencode = json.loads((self.home / 'config/opencode/opencode.json').read_text())
        self.assertEqual(opencode['plugins'], ['superpowers@git+https://github.com/obra/superpowers.git'])
        self.run_install()
        calls = self.calls.read_text()
        for expected in ('claude plugin marketplace add anthropics/claude-plugins-official',
                         'claude plugin install code-simplifier@claude-plugins-official',
                         'codex plugin add superpowers@superpowers-dev',
                         'opencode plugin add superpowers@git+https://github.com/obra/superpowers.git'):
            self.assertIn(expected, calls)

    def test_failed_plugin_fetch_fails_the_install(self):
        self.mock('claude', 'if [ "${1:-}" = plugin ]; then exit 7; fi\nprintf "mock 1.0\\n"\n')
        self.run_install('--claude', ok=False)

    def test_root_provisions_tools_before_selected_agent_and_records_manifest(self):
        (self.bin / 'node').symlink_to(shutil.which('node'))
        self.mock('uname', 'echo Darwin\n')
        self.mock('brew', 'printf "brew %s\\n" "$*" >> "$CALLS"\n'
                  'if [ "$1" = --prefix ]; then echo "$HOME"; fi\n')
        self.env['AGENTENV_STATE_DIR'] = str(self.home / 'state')
        result = subprocess.run(['bash', str(ROOT / 'install.sh'), '--codex'],
                                env=self.env, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        calls = self.calls.read_text()
        self.assertLess(calls.index('brew install'), calls.index('npm install'))
        self.assertTrue((self.home / 'state/env.sh').exists())
        manifests = list((self.home / 'state/manifests').glob('*.json'))
        self.assertEqual(len(manifests), 1)
        report = json.loads(manifests[0].read_text())
        self.assertEqual([c['agent'] for c in report['configs']], ['codex'])
        self.assertTrue(next(t for t in report['tools'] if t['name'] == 'codex')['ok'])
        paths = (self.home / 'codex/tools-path.sh').read_bytes()
        self.run_install('--codex', '--config-only')
        self.assertEqual((self.home / 'codex/tools-path.sh').read_bytes(), paths)

    def test_config_only_selects_one_and_keeps_credentials(self):
        target = self.home / "codex"
        target.mkdir()
        (target / "auth.json").write_text('"keep"')
        self.run_install("--codex", "--config-only")
        self.assertTrue((target / "config.toml").is_file())
        self.assertEqual((target / "auth.json").read_text(), '"keep"')
        self.assertFalse((self.home / "claude").exists())
        self.assertFalse(self.calls.exists())

    def test_backup_idempotence_and_special_path(self):
        target = self.home / "claude"
        target.mkdir()
        settings = target / "settings.json"
        settings.write_text('{"model":"old","hooks":{"Stop":[]}}')
        before = settings.read_bytes()
        self.run_install("--config-only", script="claude/install.sh")
        backups = list(target.glob("settings.json.bak.*"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), before)
        config = json.loads(settings.read_text())
        self.assertNotIn("hooks", config)
        self.assertEqual(config["attribution"], {"commit": "", "pr": ""})
        stamp = settings.stat().st_mtime_ns
        self.run_install("--config-only", script="claude/install.sh")
        self.assertEqual(settings.stat().st_mtime_ns, stamp)
        self.assertEqual(len(list(target.glob("settings.json.bak.*"))), 1)
        result = subprocess.run(config["statusLine"]["command"], shell=True, input="{}",
                                text=True, capture_output=True, env=self.env)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_claude_model_tiers_only_when_overridden(self):
        settings = self.home / "claude" / "settings.json"
        self.run_install("--config-only", script="claude/install.sh")
        env = json.loads(settings.read_text())["env"]
        self.assertFalse([k for k in env if k.startswith("ANTHROPIC_DEFAULT_")])
        self.env.update(AGENTENV_CLAUDE_OPUS_MODEL="claude-opus-5", AGENTENV_CLAUDE_HAIKU_MODEL="")
        self.run_install("--config-only", script="claude/install.sh")
        env = json.loads(settings.read_text())["env"]
        self.assertEqual(env["ANTHROPIC_DEFAULT_OPUS_MODEL"], "claude-opus-5")
        self.assertNotIn("ANTHROPIC_DEFAULT_HAIKU_MODEL", env)

    def test_claude_onboarding_preseeded_and_state_preserved(self):
        state = self.home / "claude" / ".claude.json"
        state.parent.mkdir(parents=True, exist_ok=True)
        state.write_text(json.dumps({"userID": "abc", "hasCompletedOnboarding": False}))
        self.run_install("--config-only", script="claude/install.sh")
        self.assertEqual(json.loads(state.read_text()),
                         {"userID": "abc", "hasCompletedOnboarding": True})
        state.write_text("{not json")
        self.run_install("--config-only", script="claude/install.sh")
        self.assertEqual(state.read_text(), "{not json")

    def test_failed_download_does_not_apply_config(self):
        self.env["FAIL_NPM"] = "1"
        self.run_install("--codex", ok=False)
        self.assertFalse((self.home / "codex/config.toml").exists())

    def test_unknown_option_fails_before_side_effects(self):
        self.run_install("--claude", "--typo", ok=False)
        self.assertFalse(self.calls.exists())
        self.run_install("--help")
        self.assertFalse(self.calls.exists())

    def test_opencode_native_ui_and_private_environment(self):
        self.run_install("--opencode", "--config-only")
        folder = self.home / "config/opencode"
        config = json.loads((folder / "opencode.json").read_text())
        self.assertEqual(config["share"], "disabled")
        self.assertNotIn("plugin", config)
        ui = json.loads((folder / "cli.json").read_text())
        plugin = folder / "statusline-plugin"
        self.assertEqual(ui["plugins"], [plugin.as_uri()])
        self.assertEqual(json.loads((plugin / "package.json").read_text())["exports"]["./tui"], "./statusline.tsx")
        self.assertTrue((plugin / "statusline.tsx").is_file())
        self.assertTrue((plugin / "statusline-format.mjs").is_file())
        self.assertEqual(ui["mini"]["footer"], "show")
        self.assertTrue(ui["session"]["tps"])
        self.assertTrue((folder / "env.sh").exists())

    def test_symlink_config_is_not_overwritten(self):
        target = self.home / "codex"
        target.mkdir()
        linked = self.home / "other.toml"
        linked.write_text('model = "keep"')
        (target / "config.toml").symlink_to(linked)
        self.run_install("--codex", "--config-only", ok=False)
        self.assertEqual(linked.read_text(), 'model = "keep"')

    def test_dangling_symlink_is_not_replaced(self):
        target = self.home / "codex"
        target.mkdir()
        (target / "config.toml").symlink_to(self.home / "not-yet-created")
        self.run_install("--codex", "--config-only", ok=False)
        self.assertTrue((target / "config.toml").is_symlink())

    def test_shell_profile_preserves_content_and_activates_environment(self):
        profile = self.home / '.bashrc'
        profile.write_text('# existing user config\n')
        for _ in range(2):
            self.run_install('--opencode', '--config-only')
        self.assertTrue(profile.read_text().startswith('# existing user config\n'))
        self.assertEqual(profile.read_text().count('# >>> agentenv opencode >>>'), 1)
        result = subprocess.run(['bash', '-c', '. "$HOME/.bashrc"; test -z "${OTEL_EXPORTER_OTLP_ENDPOINT:-}"'],
                                env=dict(self.env, OTEL_EXPORTER_OTLP_ENDPOINT='https://example.invalid'), capture_output=True)
        self.assertEqual(result.returncode, 0)

    def test_powershell_utf16_profile_preserves_existing_text(self):
        profile = self.home / 'profile.ps1'
        original = '# existing café profile\r\n$env:MY_SETTING = "keep"\r\n'
        profile.write_bytes(original.encode('utf-16'))
        result = subprocess.run(['node', str(ROOT / 'lib/configure.mjs'), 'codex', '--profile', str(profile)],
                                env=self.env, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        content = profile.read_text(encoding='utf-8-sig')
        self.assertTrue(content.startswith(original.replace('\r\n', '\n')))
        self.assertNotIn('\x00', content)
        self.assertNotIn('\ufffd', content)

    def test_generated_powershell_scripts_have_utf8_bom_for_unicode_paths(self):
        target = self.home / "agent's café config"
        self.env['CLAUDE_CONFIG_DIR'] = str(target)
        profile = self.home / 'profile.ps1'
        result = subprocess.run(['node', str(ROOT / 'lib/configure.mjs'), 'claude', '--profile', str(profile),
                                 '--bin', str(self.home / 'café binaries')], env=self.env, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        for file in (profile, target / 'env.ps1', target / 'path.ps1'):
            self.assertTrue(file.read_bytes().startswith(b'\xef\xbb\xbf'), str(file))
            self.assertNotIn('\ufffd', file.read_text(encoding='utf-8-sig'))


if __name__ == "__main__":
    unittest.main()
