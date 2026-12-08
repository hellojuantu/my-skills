import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL = Path(__file__).resolve().parents[1]
INSTALL = SKILL / "scripts" / "install.py"


def install(home):
    return subprocess.run([sys.executable, str(INSTALL), "--codex-home", str(home)], capture_output=True, text=True)


class InstallTest(unittest.TestCase):
    def test_install_is_idempotent_and_links_this_checkout(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            first = install(home)
            self.assertEqual(0, first.returncode, first.stderr)
            second = install(home)
            self.assertEqual(0, second.returncode, second.stderr)
            self.assertNotIn("Installed", second.stdout)

            agents = sorted(path.name for path in (home / "agents").iterdir())
            self.assertEqual(sorted(path.name for path in (SKILL / "codex-agents").glob("*.toml")), agents)
            self.assertEqual(SKILL.resolve(), (home / "skills" / "codex-setup").resolve())

    def test_changed_agent_is_reported_before_any_write(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            target = home / "agents" / "pstack-worker.toml"
            target.parent.mkdir(parents=True)
            target.write_text("name = \"local\"\n", encoding="utf-8")
            result = install(home)
            self.assertEqual(1, result.returncode)
            self.assertIn("pstack-worker.toml", result.stderr)
            self.assertFalse((home / "skills").exists())
            self.assertEqual(["pstack-worker.toml"], [path.name for path in (home / "agents").iterdir()])


if __name__ == "__main__":
    unittest.main()
