from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_java_format import layout_findings


CHECKER = Path(__file__).resolve().parents[1] / "scripts" / "check_java_format.py"
REDIS_THROW = 'throw new RuntimeException("redis cluster enable check failed, please check your redis nodes.", err);'


class JavaLogInitialsTest(unittest.TestCase):
    def check_messages(self, code):
        lines = range(1, code.count("\n") + 2)
        return [
            detail for rule, detail in layout_findings({"Example.java": code}, {"Example.java": lines}, {})
            if rule == "message-initial"
        ]

    def test_reports_body_after_bracket_label_at_its_own_line(self):
        findings = self.check_messages('''class Example {
    static final String TAG = "[Reader] ";
    void run() {
        LOG.info(TAG +
                "lowercase log body");
        LOG.info(TAG + "Uppercase log body");
    }
}''')
        self.assertEqual(len(findings), 1, findings)
        self.assertIn("Example.java:5:", findings[0])
        self.assertIn("'Lowercase'", findings[0])

    def test_skips_body_when_prefix_contains_text_or_is_dynamic(self):
        findings = self.check_messages('''class Example {
    static final String WORD = "Reader ";
    static final String DYNAMIC = "[Reader]" + activity();
    void run(String prefix) {
        LOG.info(WORD + "lowercase word");
        LOG.info(DYNAMIC + "lowercase word");
        LOG.info(prefix + "lowercase word");
    }
}''')
        self.assertEqual(findings, [])

    def test_skips_reassigned_variable_and_shadowed_field(self):
        findings = self.check_messages('''class Example {
    static final String TAG = "[Reader] ";
    void run(String TAG) {
        String tag = "[Reader] ";
        { tag = "Reading "; }
        LOG.info(tag + "the value");
        LOG.info(TAG + "the value");
    }
}''')
        self.assertEqual(findings, [])

    def test_checks_real_redis_exception_text_outside_git(self):
        code = "class Example {\n    void run(Exception err) {\n        " + REDIS_THROW + "\n    }\n}\n"
        self.assertEqual(self.check_messages(code), [
            "Example.java:3: Start the exception message with 'Redis' instead of 'redis'.",
        ])
        self.assertEqual(self.check_messages(code.replace('"redis cluster', '"Redis cluster')), [])

    def test_skips_non_prose_and_dynamic_exception_messages(self):
        findings = self.check_messages('''class Example {
    void run(String message) {
        throw new RuntimeException("cluster_enabled");
        throw new RuntimeException("-err" + message);
        throw new RuntimeException(message);
        throw new IllegalArgumentException("cluster_enabled");
    }
}''')
        self.assertEqual(findings, [])

    def test_checks_other_exception_types_and_local_msg(self):
        findings = self.check_messages('''class Example {
    void run(String type) {
        throw new IllegalArgumentException("unsupported date class type: " + type);
    }
}''')
        self.assertEqual(findings, [
            "Example.java:3: Start the exception message with 'Unsupported' instead of 'unsupported'.",
        ])

    def test_checks_added_exception_lines_and_preserves_old_ones_in_git_modes(self):
        with TemporaryDirectory() as directory:
            repo = Path(directory)
            source = repo / "Example.java"
            other = repo / "Untracked.java"
            old = "public class Example {\n    void old(Exception err) {\n        " + REDIS_THROW + "\n    }\n}\n"
            new = old[:-2] + "    void another(Exception err) {\n        " + REDIS_THROW + "\n    }\n}\n"

            def git(*args):
                subprocess.run(["git", "-c", "user.name=Style Test", "-c", "user.email=style@example.invalid",
                                "-c", "core.hooksPath=/dev/null", *args], cwd=repo, check=True, capture_output=True)

            def check(*args):
                result = subprocess.run([sys.executable, str(CHECKER), "--repo", str(repo), *args],
                                        capture_output=True, text=True)
                self.assertEqual(result.stderr, "", result.stderr)
                return result

            git("init", "-q")
            source.write_text(old, encoding="utf-8")
            git("add", source.name)
            git("commit", "-q", "--no-gpg-sign", "-m", "Historical lowercase exception")
            self.assertEqual(check("--file", source.name).returncode, 1)
            self.assertEqual(check("--diff", "--file", source.name).returncode, 0)

            other.write_text(old.replace("Example", "Untracked"), encoding="utf-8")
            result = check("--file", other.name)
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn("Untracked.java:3: Start the exception message with 'Redis' instead of 'redis'.", result.stdout)

            source.write_text(new, encoding="utf-8")
            unstaged = check("--diff", "--file", source.name)
            git("add", source.name)
            staged = check("--staged")
            git("commit", "-q", "--no-gpg-sign", "-m", "Add lowercase exception")
            committed = check("--base", "HEAD^", "--head", "HEAD")
            for result in (unstaged, staged, committed):
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn("Example.java:6: Start the exception message with 'Redis' instead of 'redis'.", result.stdout)
                self.assertNotIn("Example.java:3:", result.stdout)

    def test_checks_all_pr_commits_and_ignores_existing_violations(self):
        with TemporaryDirectory() as directory:
            repo = Path(directory)
            source = repo / "数据源 Tests" / "Example.java"
            old = (
                "public class Example {\n"
                "    void old(Exception err) {\n"
                '        log.warn("old log message");\n'
                f"        {REDIS_THROW}\n"
                "    }\n"
                "}\n"
            )
            added_method = (
                "    void added(Exception err) {\n"
                '        log.warn("new log message");\n'
                f"        {REDIS_THROW}\n"
                "    }\n"
            )
            new = old[:-2] + added_method + "}\n"

            def git(*args):
                return subprocess.check_output(
                    ["git", "-c", "user.name=Style Test", "-c", "user.email=style@example.invalid",
                     "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false", *args],
                    cwd=repo, text=True,
                )

            command = [sys.executable, str(CHECKER), "--repo", str(repo), "--base", "target"]
            git("init", "-q", "-b", "target")
            source.parent.mkdir()
            source.write_text(old, encoding="utf-8")
            git("add", ".")
            git("commit", "-qm", "Historical style violations")
            git("switch", "-qc", "change")
            source.write_text(new, encoding="utf-8")
            git("commit", "-qam", "Add lowercase messages")
            (repo / "note.txt").write_text("Follow-up\n", encoding="utf-8")
            git("add", "note.txt")
            git("commit", "-qm", "Second commit without Java changes")
            git("switch", "-q", "target")
            source.write_text(old.replace('"old log', '"Old log'), encoding="utf-8")
            git("commit", "-qam", "Advance the target branch")
            git("switch", "-q", "change")
            self.assertEqual(git("status", "--porcelain"), "")

            failed = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(failed.returncode, 1, failed.stdout + failed.stderr)
            path = source.relative_to(repo).as_posix()
            self.assertIn(f"{path}:7: Start the log message with 'New' instead of 'new'.", failed.stdout)
            self.assertIn(f"{path}:8: Start the exception message with 'Redis' instead of 'redis'.", failed.stdout)
            self.assertNotIn(f"{path}:3:", failed.stdout)
            self.assertNotIn(f"{path}:4:", failed.stdout)

            fixed_method = added_method.replace('"new log', '"New log').replace(
                '"redis cluster', '"Redis cluster',
            )
            source.write_text(old[:-2] + fixed_method + "}\n", encoding="utf-8")
            uncommitted = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(uncommitted.stdout, failed.stdout)
            self.assertEqual(uncommitted.returncode, 1)
            git("commit", "-qam", "Capitalize the new messages")
            passed = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(passed.returncode, 0, passed.stdout + passed.stderr)
