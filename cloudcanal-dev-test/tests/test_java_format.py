import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
CHECKER = SCRIPTS / "check_java_format.py"
sys.path.insert(0, str(SCRIPTS))
from check_java_call_wrap import git
from check_java_qualifier_wrap import qualifier_breaks


class JavaFormatTest(unittest.TestCase):
    def test_reports_newly_adjacent_static_final_fields(self):
        bad = '''class RedisKeyCountFetcher {
    private static final int    SCAN_STEP        = 512;
    private static final String KEYSPACE_SECTION = "keyspace";
    private static final String DB_PREFIX        = "db";

    private static final int LEGACY_FIRST = 1;
    private static final int LEGACY_SECOND = 2;
}
'''
        good = bad.replace("= 512;\n", "= 512;\n\n").replace('= "keyspace";\n', '= "keyspace";\n\n')
        with TemporaryDirectory() as directory:
            repo = Path(directory)
            path = repo / "RedisKeyCountFetcher.java"
            path.write_text(good, encoding="utf-8")
            git(repo, "init", "-q")
            git(repo, "add", path.name)
            git(repo, "-c", "core.hooksPath=/dev/null", "-c", "user.name=Style Test", "-c", "user.email=style@example.invalid",
                "commit", "-q", "--no-gpg-sign", "-m", "Base")

            command = [sys.executable, str(CHECKER), "--repo", str(repo)]
            path.write_text(bad, encoding="utf-8")
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertEqual([line for line in result.stdout.splitlines() if "Insert a blank line" in line], [
                "RedisKeyCountFetcher.java:3: Insert a blank line before this static final field.",
                "RedisKeyCountFetcher.java:4: Insert a blank line before this static final field.",
            ])

            path.write_text(good.replace('"keyspace"', '"updated"'), encoding="utf-8")
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_formatter_preview_reports_old_breaks_across_the_file(self):
        source = '''class Example {
    void workerResources() {
        MonitorConfigEntry taskCpu = MonitorConfigUtils
            .genMultiQueryEntry(title, patterns, legends);
    }

    void redisIncrement() {
        MonitorConfigEntry netReceiveBps = MonitorConfigUtils.genSingleQueryEntry(I18nMsgKeys.MONITOR_INCRE_NET_RECEIVE_BPS_TITLE
            .name(), TASK_INCRE_NET_RECEIVE_BPS_METRIC_PATTERN, I18nMetricQueryLegend.getTaskIncreNetReceiveBpsQl());
        RedisIpPort master = RedisDsUtil.fetchMasterNodeFromSentinel(ip, port, credentials);
        consume(source.config,
            convertedValue);
        var keys = entries.entrySet()
            .stream()
            .findFirst();
    }
}
'''
        preview = source.replace("RedisDsUtil.fetchMasterNodeFromSentinel", "RedisDsUtil\n            .fetchMasterNodeFromSentinel")
        preview = preview.replace("source.config", "source\n            .config")
        self.assertEqual(list(qualifier_breaks(source, preview)), [
            (4, 4, "MonitorConfigUtils ↵ .genMultiQueryEntry"),
            (9, 9, "MONITOR_INCRE_NET_RECEIVE_BPS_TITLE ↵ .name"),
            (10, 11, "RedisDsUtil ↵ .fetchMasterNodeFromSentinel"),
            (11, 13, "source ↵ .config"),
        ])

    def test_reports_the_whole_working_tree_including_files_without_findings(self):
        with TemporaryDirectory() as directory:
            repo = Path(directory)
            env = {
                **os.environ,
                "GIT_AUTHOR_NAME": "Style Test",
                "GIT_AUTHOR_EMAIL": "style@example.invalid",
                "GIT_COMMITTER_NAME": "Style Test",
                "GIT_COMMITTER_EMAIL": "style@example.invalid",
            }

            def git(*args):
                subprocess.run(
                    ["git", "-c", "core.hooksPath=/dev/null", *args],
                    cwd=repo, env=env, check=True, capture_output=True,
                )

            git("init", "-q")
            staged = repo / "RedisMetaServiceImpl.java"
            unstaged = repo / "RedisCheckPosManager.java"
            restored_worktree = repo / "ParsedEntry.java"
            untracked = repo / "With Space.java"
            deleted = repo / "Deleted.java"
            clean = repo / "Clean.java"
            for path in (staged, unstaged, restored_worktree, deleted, clean):
                path.write_text("class Example {}\n", encoding="utf-8")
            old_log = (
                'class RedisMetaServiceImpl {\n'
                '    void fetch() {\n'
                '        log.error("fetch redis pos failed,host:" + host + ",msg:" + msg, e);\n'
                '    }\n'
            )
            staged.write_text(old_log + "}\n", encoding="utf-8")
            old_exception = (
                'class RedisCheckPosManager {\n'
                '    void fetch(Exception e) {\n'
                '        throw new RuntimeException("fetch key count error: {}", e);\n'
                '    }\n'
            )
            unstaged.write_text(old_exception + "}\n", encoding="utf-8")
            git("add", ".")
            git("commit", "-q", "--no-gpg-sign", "-m", "Base")

            staged.write_text(old_log + "    int updated;\n}\n", encoding="utf-8")
            restored_worktree.write_text("class Example { int staged; }\n", encoding="utf-8")
            git("add", staged.name, restored_worktree.name)
            restored_worktree.write_text("class Example {}\n", encoding="utf-8")
            unstaged.write_text(old_exception + "    int updated;\n}\n", encoding="utf-8")
            untracked.write_text("class Example {\n    void start() {\n        call( //\n            false);\n    }\n}\n", encoding="utf-8")
            deleted.unlink()

            command = [sys.executable, str(CHECKER), "--repo", str(repo)]
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertEqual(result.stdout.splitlines()[:5], [
                "Changed Java files (4)",
                "  ParsedEntry.java",
                "  RedisCheckPosManager.java",
                "  RedisMetaServiceImpl.java",
                "  With Space.java",
            ])
            self.assertIn("RedisMetaServiceImpl.java:3: Start the log message with 'Fetch' instead of 'fetch'.", result.stdout)
            self.assertIn("RedisCheckPosManager.java:3: Start the exception message with 'Fetch' instead of 'fetch'.", result.stdout)
            self.assertIn("With Space.java:4: End every argument", result.stdout)
            self.assertNotIn("Deleted.java", result.stdout)
            self.assertNotIn("Clean.java", result.stdout)

            partial = subprocess.run([*command, unstaged.name], capture_output=True, text=True)
            self.assertEqual(partial.returncode, 2)
            self.assertIn("unrecognized arguments", partial.stderr)


if __name__ == "__main__":
    unittest.main()
