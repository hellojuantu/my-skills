from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


CHECKER = Path(__file__).resolve().parents[1] / "scripts" / "check_java_log_initials.py"
REDIS_THROW = 'throw new RuntimeException("redis cluster enable check failed, please check your redis nodes.", err);'


class JavaLogInitialsTest(unittest.TestCase):
    def check(self, code):
        with TemporaryDirectory() as directory:
            repo = Path(directory)
            (repo / "Example.java").write_text(code, encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(CHECKER), "--repo", str(repo), "Example.java"],
                capture_output=True, text=True,
            )
            self.assertEqual(result.stderr, "", result.stderr)
            return result

    def test_reports_body_after_bracket_label_at_its_own_line(self):
        result = self.check('''class Example {
    static final String TAG = "[Reader] ";
    void run() {
        LOG.info(TAG +
                "lowercase log body");
        LOG.info(TAG + "Uppercase log body");
    }
}''')
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(len(result.stdout.splitlines()), 1)
        self.assertIn("Example.java:5:", result.stdout)
        self.assertIn("'Lowercase'", result.stdout)

    def test_skips_body_when_prefix_contains_text_or_is_dynamic(self):
        result = self.check('''class Example {
    static final String WORD = "Reader ";
    static final String DYNAMIC = "[Reader]" + activity();
    void run(String prefix) {
        LOG.info(WORD + "lowercase word");
        LOG.info(DYNAMIC + "lowercase word");
        LOG.info(prefix + "lowercase word");
    }
}''')
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_skips_reassigned_variable_and_shadowed_field(self):
        result = self.check('''class Example {
    static final String TAG = "[Reader] ";
    void run(String TAG) {
        String tag = "[Reader] ";
        { tag = "Reading "; }
        LOG.info(tag + "the value");
        LOG.info(TAG + "the value");
    }
}''')
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_checks_real_redis_exception_text_outside_git(self):
        code = "class Example {\n    void run(Exception err) {\n        " + REDIS_THROW + "\n    }\n}\n"
        result = self.check(code)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertEqual(result.stdout.splitlines(), [
            "Example.java:3: Start the exception message with 'Redis' instead of 'redis'.",
        ])
        self.assertEqual(self.check(code.replace('"redis cluster', '"Redis cluster')).returncode, 0)

    def test_skips_non_prose_and_dynamic_exception_messages(self):
        result = self.check('''class Example {
    void run(String message) {
        throw new RuntimeException("cluster_enabled");
        throw new RuntimeException("-err" + message);
        throw new RuntimeException(message);
        throw new IllegalArgumentException("cluster_enabled");
    }
}''')
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_checks_other_exception_types_and_local_msg(self):
        result = self.check('''class Example {
    void run(String type) {
        throw new IllegalArgumentException("unsupported date class type: " + type);
    }
}''')
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertEqual(result.stdout.splitlines(), [
            "Example.java:3: Start the exception message with 'Unsupported' instead of 'unsupported'.",
        ])

    def test_checks_added_exception_lines_and_preserves_old_ones_in_git_modes(self):
        with TemporaryDirectory() as directory:
            repo = Path(directory)
            source = repo / "Example.java"
            other = repo / "Untracked.java"
            old = "class Example {\n    void old(Exception err) {\n        " + REDIS_THROW + "\n    }\n}\n"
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
            self.assertEqual(check(source.name).returncode, 0)

            other.write_text(old, encoding="utf-8")
            result = check(other.name)
            self.assertEqual(result.returncode, 1)
            self.assertIn("Untracked.java:3:", result.stdout)

            source.write_text(new, encoding="utf-8")
            unstaged = check(source.name)
            git("add", source.name)
            staged = check()
            git("commit", "-q", "--no-gpg-sign", "-m", "Add lowercase exception")
            committed = check("--commit", "HEAD")
            for result in (unstaged, staged, committed):
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout.splitlines(), [
                    "Example.java:6: Start the exception message with 'Redis' instead of 'redis'.",
                ])

    def test_checks_all_pr_commits_and_ignores_existing_violations(self):
        with TemporaryDirectory() as directory:
            repo = Path(directory)
            source = repo / "数据源 Tests" / "Example.java"
            old = (
                'class Example {\n'
                '    void old(Exception err) {\n'
                '        log.warn("old log message");\n'
                f'        {REDIS_THROW}\n'
                '    }\n'
                '}\n'
            )
            added_method = (
                '    void added(Exception err) {\n'
                '        log.warn("new log message");\n'
                f'        {REDIS_THROW}\n'
                '    }\n'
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
            self.assertEqual(failed.stdout.splitlines(), [
                f"{path}:7: Start the log message with 'New' instead of 'new'.",
                f"{path}:8: Start the exception message with 'Redis' instead of 'redis'.",
            ])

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
