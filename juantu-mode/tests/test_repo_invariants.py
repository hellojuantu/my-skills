import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_repo_invariants.py"
REPO = Path(__file__).resolve().parents[2]
AGENT = 'name = "a"\ndescription = "d"\nmodel = "m"\nmodel_reasoning_effort = "low"\ndeveloper_instructions = "x"\n'


def run(repo):
    return subprocess.run([sys.executable, str(SCRIPT), str(repo)], capture_output=True, text=True)


class RepoInvariantsTest(unittest.TestCase):
    def fixture(self, files):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        base = {
            "pstack/plugin.json": json.dumps({"version": "1.2.3"}),
            "demo/SKILL.md": "---\nname: demo\ndescription: Demo skill.\n---\n\n# Demo\n",
            "demo/agents/openai.yaml": 'interface:\n  display_name: "Demo"\n',
            "codex-setup/codex-agents/a.toml": AGENT,
        }
        base.update(files)
        for name, content in base.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
        return root

    def test_current_repository_holds(self):
        result = run(REPO)
        self.assertEqual(0, result.returncode, result.stderr)

    def test_clean_fixture_holds(self):
        result = run(self.fixture({}))
        self.assertEqual(0, result.returncode, result.stderr)

    def test_tracked_secret_and_local_home_fail(self):
        result = run(self.fixture({"cc/mini.env": "MINI=1\n", "demo/run.py": "ROOT = '" + "/Users/" + "alice/work'\n"}))
        self.assertEqual(1, result.returncode)
        self.assertIn("cc/mini.env", result.stderr)
        self.assertIn("demo/run.py", result.stderr)

    def test_duplicate_or_missing_skill_metadata_fails(self):
        result = run(self.fixture({
            "other/SKILL.md": "---\nname: demo\ndescription: Copy.\n---\n",
            "bare/SKILL.md": "# No frontmatter\n",
            "lonely/agents/openai.yaml": 'interface:\n  display_name:\n',
        }))
        self.assertEqual(1, result.returncode)
        self.assertIn("other/SKILL.md", result.stderr)
        self.assertIn("bare/SKILL.md", result.stderr)
        self.assertIn("lonely/agents/openai.yaml", result.stderr)

    def test_incomplete_agent_toml_fails(self):
        result = run(self.fixture({"codex-setup/codex-agents/b.toml": 'name = "b"\nmodel = ""\n'}))
        self.assertEqual(1, result.returncode)
        self.assertIn("b.toml", result.stderr)
        self.assertIn("model", result.stderr)

    def test_stale_pstack_version_fails_and_upstream_is_ignored(self):
        result = run(self.fixture({
            "demo/notes.md": "Uses pstack v1.0.0.\n",
            "pstack/README.md": "pstack 0.0.1 changelog\n",
        }))
        self.assertEqual(1, result.returncode)
        self.assertIn("demo/notes.md:1", result.stderr)
        self.assertNotIn("pstack/README.md", result.stderr)


if __name__ == "__main__":
    unittest.main()
