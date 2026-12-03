"""Behavior tests for docker/cc-switch; no network, no real agents."""
import json
import os
import pty
import select
import time
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "docker" / "cc-switch"
KEY = "ANTHROPIC_DEFAULT_{}_MODEL"


class CcSwitchTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.config = Path(temp.name) / "claude"
        self.config.mkdir()
        self.settings = self.config / "settings.json"
        self.settings.write_text(json.dumps({
            "env": {"DISABLE_TELEMETRY": "1", KEY.format("OPUS"): "claude-opus-5-5",
                    KEY.format("HAIKU"): "claude-haiku-5-5"},
            "enabledPlugins": {"superpowers@superpowers-marketplace": True}}))
        self.settings.chmod(0o640)
        self.env = dict(os.environ, CLAUDE_CONFIG_DIR=str(self.config))
        self.env.pop("CC_SWITCH_MODELS", None)
        self.env.pop("CC_SWITCH_SOURCE", None)
        self.env.update(XDG_CONFIG_HOME=str(Path(temp.name) / "cfg"), XDG_STATE_HOME=str(Path(temp.name) / "state"))
        (Path(temp.name) / "cfg" / "agentlaunch").mkdir(parents=True)
        (Path(temp.name) / "cfg" / "agentlaunch" / "config.json").write_text(json.dumps({"providers": {
            "alpha": {"models": ["alpha-opus-1", "alpha-haiku-1", "x-openrouter"]},
            "rdsec-ccug": {"models": ["gpt-9", "claude-haiku-9", "x-openrouter", "rone-auto", "claude-opus-9"]},
            "empty": {"models": []}}}))

    def run_script(self, *args, stdin="", ok=True):
        result = subprocess.run(["bash", str(SCRIPT), *args], input=stdin, env=self.env,
                                text=True, capture_output=True)
        self.assertEqual(result.returncode == 0, ok, result.stdout + result.stderr)
        return result

    def env_block(self):
        return json.loads(self.settings.read_text())["env"]

    def test_show(self):
        out = self.run_script("--show").stdout
        self.assertIn("opus    claude-opus-5-5", out)
        self.assertIn("sonnet  (built-in default)", out)

    def test_arguments_set_and_unset_preserving_other_settings(self):
        self.run_script("opus=claude-opus-5", "haiku=default", "sonnet=claude-sonnet-5[1m]")
        env = self.env_block()
        self.assertEqual(env[KEY.format("OPUS")], "claude-opus-5")
        self.assertEqual(env[KEY.format("SONNET")], "claude-sonnet-5[1m]")
        self.assertNotIn(KEY.format("HAIKU"), env)
        self.assertEqual(env["DISABLE_TELEMETRY"], "1")
        self.assertIn("enabledPlugins", json.loads(self.settings.read_text()))
        self.assertEqual(self.settings.stat().st_mode & 0o777, 0o640)

    def test_invalid_arguments_leave_file_untouched(self):
        before = self.settings.read_bytes()
        for bad in ("gpt=claude-opus-5", "opus", "opus=bad model", "opus="):
            self.assertIn("cc-switch:", self.run_script(bad, ok=False).stderr)
        self.assertEqual(self.settings.read_bytes(), before)

    def test_interactive_pick_custom_default_then_save(self):
        self.env["CC_SWITCH_MODELS"] = "model-a model-b"
        # sonnet -> list #2, opus -> custom, haiku -> built-in default, save.
        self.run_script(stdin="2\n2\n3\nc\nmy-opus\n1\nd\ns\n")
        env = self.env_block()
        self.assertEqual(env[KEY.format("SONNET")], "model-b")
        self.assertEqual(env[KEY.format("OPUS")], "my-opus")
        self.assertNotIn(KEY.format("HAIKU"), env)

    def test_interactive_quit_and_eof_do_not_write(self):
        before = self.settings.read_bytes()
        self.run_script(stdin="2\n1\nq\n")
        self.run_script(stdin="3\n1\n", ok=False)  # EOF mid-menu
        self.assertEqual(self.settings.read_bytes(), before)

    def test_catalog_sources_filter_and_tier_order(self):
        self.assertEqual(self.run_script("--providers").stdout.split(), [
            "alpha", "3", "models", "rdsec-ccug", "3", "models"])
        self.assertEqual(self.run_script("--list", "rdsec-ccug").stdout.split(),
                         ["gpt-9", "claude-haiku-9", "claude-opus-9"])
        self.run_script("--list", "nope", ok=False)
        # first source is alpha; haiku models are listed first for the haiku tier.
        out = self.run_script(stdin="1\nb\nq\n").stdout
        self.assertLess(out.index("alpha-haiku-1"), out.index("alpha-opus-1"))

    def test_interactive_source_switch_is_remembered_and_filter_works(self):
        self.run_script(stdin="p\n2\n3\n/opus\n1\ns\n")
        self.assertEqual(self.env_block()[KEY.format("OPUS")], "claude-opus-9")
        self.assertIn("rdsec-ccug", self.run_script(stdin="q\n").stdout)

    def run_tty(self, keys):
        """Drive the arrow-key menu through a pseudo-terminal."""
        pid, fd = pty.fork()
        if pid == 0:
            os.execvpe("bash", ["bash", str(SCRIPT)], self.env)
        out = b""
        def drain(wait):
            nonlocal out
            end = time.time() + wait
            while time.time() < end:
                if select.select([fd], [], [], 0.05)[0]:
                    try:
                        chunk = os.read(fd, 65536)
                    except OSError:
                        return
                    if not chunk:
                        return
                    out += chunk
        drain(0.5)
        for key in keys:
            os.write(fd, key)
            drain(0.3)
        _, status = os.waitpid(pid, 0)
        os.close(fd)
        return status, out.decode(errors="replace")

    def test_tty_arrow_menu_filter_and_save(self):
        down, enter = b"\x1b[B", b"\r"
        # sonnet row (down) -> Enter; source alpha lists haiku/opus ids; filter "opus" -> Enter;
        # then down x3 to "Save and quit" (rows: haiku, sonnet, opus, source, save) -> Space.
        keys = [down, enter, b"o", b"p", b"u", b"s", enter, down, down, down, b" "]
        status, out = self.run_tty(keys)
        self.assertEqual(status, 0, out)
        self.assertEqual(self.env_block()[KEY.format("SONNET")], "alpha-opus-1")

    def test_tty_escape_quits_without_saving(self):
        before = self.settings.read_bytes()
        status, out = self.run_tty([b"\x1b[B", b"\r", b"\x1b", b"\x1b"])
        self.assertEqual(status, 0, out)
        self.assertEqual(self.settings.read_bytes(), before)

    def test_missing_settings_is_created(self):
        self.settings.unlink()
        self.run_script("opus=claude-opus-5")
        self.assertEqual(self.env_block(), {KEY.format("OPUS"): "claude-opus-5"})

    def test_refuses_symlink(self):
        real = self.config / "real.json"
        self.settings.rename(real)
        self.settings.symlink_to(real)
        self.run_script("opus=claude-opus-5", ok=False)
        self.assertNotIn("claude-opus-5\"", real.read_text())


if __name__ == "__main__":
    unittest.main()
