import contextlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SETUP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SETUP / "scripts"))

import skills


class SkillsTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.home = self.base / "user"
        self.repo = self.base / "my skills"
        self.cli = self.repo / "t3-setup/scripts/skills.py"
        self.cli.parent.mkdir(parents=True)
        shutil.copy(SETUP / "scripts/skills.py", self.cli)
        shutil.copy(SETUP / "SKILL.md", self.repo / "t3-setup")
        (self.repo / "pstack").mkdir()
        self.roots = [self.home / name for name in (".codex/skills", ".cursor/skills", ".config/muse/skills")]
        self.google = self.home / ".gemini/config/skills.json"

    def skill(self, relative, name):
        folder = self.repo / relative
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "SKILL.md").write_text(f"---\nname: {name}\ndescription: Test\n---\n")
        return folder

    def run_cli(self, action, cli=None):
        return subprocess.run([sys.executable, str(cli or self.cli), action, "t3",
                               "--user-home", str(self.home)], cwd=self.base, capture_output=True, text=True)

    def test_clean_install_rename_and_check(self):
        old = self.skill("feature/skills/old-folder", "old-name")
        self.google.parent.mkdir(parents=True)
        external = {"path": "../my-other-skills", "include": ["deploy"]}
        self.google.write_text(json.dumps({"entries": [external], "inherits": [{"path": "team.json"}]}))
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        subprocess.run(["git", "-C", str(self.repo), "add", "."], check=True)
        subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=fixture", "-c",
                        "user.email=fixture@localhost", "commit", "-qm", "original name"], check=True)

        new_machine = self.run_cli("check")
        self.assertNotEqual(0, new_machine.returncode)
        self.assertFalse(self.roots[0].exists())
        first = self.run_cli("install")
        self.assertEqual(0, first.returncode, first.stderr)
        self.assertFalse((self.home / ".codex/agents").exists())
        for root in self.roots:
            self.assertEqual(old, (root / "old-name").resolve(strict=True))

        installed_cli = self.roots[0] / "t3-setup/scripts/skills.py"
        installed_check = self.run_cli("check", installed_cli)
        self.assertEqual(0, installed_check.returncode, installed_check.stderr)

        shutil.rmtree(old)
        old.parent.rmdir()
        new = self.skill("java-format", "java-format")
        self.assertNotEqual(0, self.run_cli("check").returncode)
        for root in self.roots:
            self.assertTrue((root / "old-name").is_symlink())
        for action in ("install", "install", "check"):
            result = self.run_cli(action)
            self.assertEqual(0, result.returncode, result.stderr)
        for root in self.roots:
            self.assertFalse((root / "old-name").is_symlink())
            self.assertEqual(new, (root / "java-format").resolve(strict=True))
        config = json.loads(self.google.read_text())
        self.assertEqual([{"path": "team.json"}], config["inherits"])
        self.assertEqual([external, {"path": str(self.repo)}], config["entries"])

    def test_user_defined_codex_agent_survives_install_and_check(self):
        agent = self.home / ".codex/agents/pstack-worker.toml"
        agent.parent.mkdir(parents=True)
        contents = 'name = "local-worker"\n'
        agent.write_text(contents)
        for action in ("install", "check"):
            result = self.run_cli(action)
            self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(contents, agent.read_text())

    def test_foreign_skill_stops_install_before_other_providers_are_written(self):
        self.skill("java-format", "java-format")
        conflict = self.roots[-1] / "java-format"
        conflict.mkdir(parents=True)
        result = self.run_cli("install")
        self.assertNotEqual(0, result.returncode)
        self.assertTrue(conflict.is_dir())
        self.assertFalse(self.roots[0].exists())
        self.assertFalse(self.google.exists())

    def test_workspace_retired_command_fails_even_with_current_skill_present(self):
        catalog = {"driver": "antigravity", "workspace": True, "skills": [{"name": "java-format"}],
                   "slashCommands": [{"name": "cc-java-format"}]}
        with contextlib.redirect_stdout(io.StringIO()):
            issues = skills.menu_issues([catalog], {"java-format": None}, {"cc-java-format"}, True)
            self.assertEqual(1, len(issues))
            self.assertIn("cc-java-format", issues[0])
            catalog["slashCommands"] = [{"name": "java-format"}]
            self.assertEqual([], skills.menu_issues([catalog], {"java-format": None}, {"cc-java-format"}, True))

    @unittest.skipUnless(shutil.which("node"), "The live T3 catalog client requires Node.js")
    def test_live_catalog_reads_the_renamed_skill_from_each_enabled_provider(self):
        runtime = self.base / "userdata/server-runtime.json"
        runtime.parent.mkdir()
        runtime.write_text(json.dumps({"origin": "http://127.0.0.1:8080"}))
        result = subprocess.run(
            ["node", "--require", str(SETUP / "tests/fixtures/cached-catalog.cjs"),
             str(SETUP / "scripts/t3-catalog.mjs"), str(self.base), str(self.repo)],
            capture_output=True, text=True, check=True,
        )
        menus = {view["instanceId"]: [skill["name"] for skill in view["skills"]]
                 for view in json.loads(result.stdout) if view["workspace"]}
        self.assertEqual({"codex": ["java-format"], "cursor": ["java-format"]}, menus)

    def test_disabled_codex_skills_and_muse_native_catalog(self):
        catalogs = [
            {"driver": "codex", "workspace": True,
             "skills": [{"name": "pstack:architect"}, {"name": "pstack:sample", "enabled": False}]},
            {"driver": "muse", "workspace": True, "skills": [], "slashCommands": [{"name": "compact"}]},
        ]
        with contextlib.redirect_stdout(io.StringIO()):
            issues = skills.menu_issues(catalogs, {"architect": None, "sample": None}, set(), True)
        self.assertEqual([], issues)

    def test_workspace_skill_with_same_name_from_another_checkout(self):
        source = self.skill("java-format", "java-format")
        view = {"driver": "cursor", "workspace": True,
                "skills": [{"name": "java-format", "path": str(self.base / "other/SKILL.md")}]}
        with contextlib.redirect_stdout(io.StringIO()):
            issues = skills.menu_issues([view], {"java-format": source}, set(), True)
            self.assertEqual(1, len(issues))
            view["skills"][0]["path"] = str(source / "SKILL.md")
            self.assertEqual([], skills.menu_issues([view], {"java-format": source}, set(), True))


if __name__ == "__main__":
    unittest.main()
