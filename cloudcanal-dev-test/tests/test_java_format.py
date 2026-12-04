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


def commit_changes(repo, message):
    git(repo, "add", ".")
    git(repo, "-c", "core.hooksPath=/dev/null", "-c", "user.name=Style Test",
        "-c", "user.email=style@example.invalid", "commit", "-q", "--no-gpg-sign", "-m", message)


class JavaFormatTest(unittest.TestCase):
    def test_pr_if_braces_check_uses_committed_changes(self):
        original = """class Example {
    void run(boolean enabled) {
        if (!enabled) return;

        if (enabled)
        {
            System.out.println("existing");
        }

        if (enabled) {
            System.out.println("kept");
        } else if (enabled) {
            System.out.println("allowed");
        }
    }
}
"""
        missing_braces = original.replace(
            '        {\n            System.out.println("existing");\n        }',
            '            System.out.println("existing");',
        ).replace(
            '        if (enabled) {\n            System.out.println("kept");',
            '        if (enabled)\n            log.warn("new message");\n\n'
            '        if (enabled) {\n            System.out.println("kept");',
        )
        fixed = original.replace(
            '        if (enabled) {\n            System.out.println("kept");',
            '        if (enabled) {\n            log.warn("New message");\n        }\n\n'
            '        if (enabled) {\n            System.out.println("kept");',
        )
        with TemporaryDirectory() as directory:
            repo = Path(directory)
            source = repo / "Example.java"
            git(repo, "init", "-q")

            source.write_text(original, encoding="utf-8")
            commit_changes(repo, "Base with historical unbraced if")
            base = git(repo, "rev-parse", "HEAD").strip()
            source.write_text(missing_braces, encoding="utf-8")
            commit_changes(repo, "Remove braces from one if and add another unbraced if")
            failing_head = git(repo, "rev-parse", "HEAD").strip()
            command = [sys.executable, str(CHECKER), "--repo", str(repo), "--base", base]

            failed = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(failed.returncode, 1, failed.stdout + failed.stderr)
            self.assertEqual([line for line in failed.stdout.splitlines() if "Add braces" in line], [
                "Example.java:5: Add braces around this if body.",
                "Example.java:8: Add braces around this if body.",
            ])
            self.assertIn("Example.java:9: Start the log message with 'New' instead of 'new'.", failed.stdout)

            source.write_text(fixed, encoding="utf-8")
            uncommitted_fix = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(uncommitted_fix.stdout, failed.stdout)
            self.assertEqual(uncommitted_fix.returncode, 1)
            commit_changes(repo, "Fix the changed if statements")
            passed = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(passed.returncode, 0, passed.stdout + passed.stderr)
            historical = subprocess.run([*command, "--head", failing_head], capture_output=True, text=True)
            self.assertEqual(historical.stdout, failed.stdout)
            self.assertEqual(historical.returncode, 1)

    def test_pr_blocks_only_unused_parameters_in_private_methods(self):
        old = """class Example {
    private void legacy(int unused) {}
}
"""
        new = old[:-2].replace("class Example {", "class Renamed {") + """    private int count(int unused, int used) {
        return unused() + used;
    }

    public void route(int context) {}

    private int unused() { return 1; }

    Runnable task = new Runnable() {
        public void run() {}
        private void helper(int lost) {}
    };
}
"""
        with TemporaryDirectory() as directory:
            repo = Path(directory)
            source = repo / "Example.java"
            git(repo, "init", "-q")
            source.write_text(old, encoding="utf-8")
            commit_changes(repo, "Historical private method")
            base = git(repo, "rev-parse", "HEAD").strip()
            source.write_text(new, encoding="utf-8")
            commit_changes(repo, "Add private and public unused parameters")
            command = [sys.executable, str(CHECKER), "--repo", str(repo), "--base", base]

            failed = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(failed.returncode, 1, failed.stdout + failed.stderr)
            self.assertIn("Example.java:3: Renamed.count: remove unused parameter 'unused'", failed.stdout)
            self.assertIn("Warning: Example.java:7: Renamed.route: unused parameter 'context'. "
                          "Check the signature's contract before removing it.", failed.stdout)
            self.assertIn("helper: remove unused parameter 'lost'", failed.stdout)
            self.assertNotIn(".legacy:", failed.stdout)

            fixed = new.replace("count(int unused, int used)", "count(int used)").replace("helper(int lost)", "helper()")
            source.write_text(fixed, encoding="utf-8")
            commit_changes(repo, "Remove the unused private parameter")
            passed = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(passed.returncode, 0, passed.stdout + passed.stderr)
            self.assertIn("Warning: Example.java:7: Renamed.route:", passed.stdout)

    def test_pr_static_final_spacing_checks_changed_production_fields(self):
        original = """class Example {
    private static final int LEGACY_FIRST = 1
            + 2
            + 3;
    private static final int LEGACY_SECOND = 2;

    void separator() {}

    private static final String FIRST =
            "first";

    private static final String SECOND = "second";

    private static final String THIRD = "third";

    private static final String FOURTH = "fourth";
}
"""
        bad = original.replace("            + 2\n", "").replace('"first";\n\n', '"first";\n').replace(
            '"third";\n\n', '"third";\n\n\n'
        )
        with TemporaryDirectory() as directory:
            repo = Path(directory)
            file = repo / "src/main/java/Example.java"
            test_file = repo / "src/test/java/ExampleTest.java"
            git(repo, "init", "-q")
            file.parent.mkdir(parents=True)
            file.write_text(original, encoding="utf-8")
            commit_changes(repo, "Baseline with a legacy adjacency")
            base = git(repo, "rev-parse", "HEAD").strip()
            file.write_text(bad, encoding="utf-8")
            test_file.parent.mkdir(parents=True)
            test_file.write_text("class ExampleTest {\n    static final int A = 1;\n    static final int B = 2;\n}\n", encoding="utf-8")
            enum = file.with_name("Codes.java")
            enum.write_text("enum Codes {\n    FIRST,\n    SECOND;\n}\n", encoding="utf-8")
            commit_changes(repo, "Change two field gaps and add compact fixtures")
            command = [sys.executable, str(CHECKER), "--repo", str(repo), "--base", base]

            failed = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(failed.returncode, 1, failed.stdout + failed.stderr)
            self.assertEqual([line for line in failed.stdout.splitlines() if "exactly one blank line" in line], [
                "src/main/java/Example.java:4: Use exactly one blank line before this static final field.",
                "src/main/java/Example.java:10: Use exactly one blank line before this static final field.",
                "src/main/java/Example.java:15: Use exactly one blank line before this static final field.",
            ])

            file.write_text(original, encoding="utf-8")
            commit_changes(repo, "Restore the expected field spacing")
            passed = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(passed.returncode, 0, passed.stdout + passed.stderr)

    def test_java_spacing_at_changed_block_boundaries(self):
        before = """class RedisFullProducer {
    void start() {
        RedisDsUtil.initJedisList( //
            sourceConfig.getNodes(), //
            sourceConfig.getUser(), //
            sourceConfig.getPassword(), //
            sourceConfig.getConnAndSoTimeoutMs(), //
            jedisList, //
            sourceConfig.getUseTLS(), //
            sourceConfig.getSecurityFileUrl() //
        );

        for (Jedis jedis : jedisList) {
            String host = jedis.getClient().getHost() + ":" + jedis.getClient().getPort();
            jedisMap.put(host, jedis);
        }
    }

    void stop() {
        if (!enableFullRdbScan) {
            if (!CollectionUtils.isEmpty(jedisList)) {
                jedisList.forEach(Jedis::close);
                jedisList.clear();
            }

            if (!CollectionUtils.isEmpty(jedisMap)) {
                jedisMap.values().forEach(Jedis::close);
                jedisMap.clear();
            }
        }
    }

    void untouched() {
        if (first) {
            consume(first);
        }
        if (second) {
            consume(second);
        }
    }

    void convertAndDownStream(RedisEvent event) {
        if (event instanceof PostRdbSyncEvent) {
            unfinishedNodeCount.decrementAndGet();
            return;
        }

        RdbRecord rdbRecord = redisEventProcessor.processRedisEventToRecord(event, -1);
        if (rdbRecord != null) {
            recordQueue.put(rdbRecord);
        }
    }
}
"""
        after = before.replace(");\n\n        for", ");\n        for")
        after = after.replace("}\n\n            if", "}\n            if")
        after = after.replace("}\n\n        RdbRecord", "}\n        RdbRecord")
        with TemporaryDirectory() as directory:
            repo = Path(directory)
            source = repo / "RedisFullProducer.java"
            git(repo, "init", "-q")
            source.write_text(before, encoding="utf-8")
            commit_changes(repo, "Baseline with separators")
            base = git(repo, "rev-parse", "HEAD").strip()
            command = [sys.executable, str(CHECKER), "--repo", str(repo)]
            source.write_text(after, encoding="utf-8")
            worktree = subprocess.run(command, capture_output=True, text=True)
            commit_changes(repo, "Remove the block separators")
            unspaced_commit = git(repo, "rev-parse", "HEAD").strip()
            pr_command = [*command, "--base", base]
            pr = subprocess.run(pr_command, capture_output=True, text=True)

            for result in (worktree, pr):
                with self.subTest(command=result.args):
                    self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                    findings = [line for line in result.stdout.splitlines() if "Insert a blank line" in line]
                    self.assertEqual(findings, [
                        "RedisFullProducer.java:12: Insert a blank line before the loop after this multiline call.",
                        "RedisFullProducer.java:24: Insert a blank line between these if blocks.",
                        "RedisFullProducer.java:45: Insert a blank line before this statement "
                        "to separate it from the preceding early-return if block.",
                    ])

            source.write_text(before, encoding="utf-8")
            commit_changes(repo, "Restore the separators")
            fixed = subprocess.run([*command, "--base", unspaced_commit], capture_output=True, text=True)
            self.assertEqual(fixed.returncode, 0, fixed.stdout + fixed.stderr)
            self.assertIn("Block spacing passed", fixed.stdout)

    def test_pr_block_spacing_checks_colon_cases_and_deletion_only(self):
        before = """class Example {
    void run(int code) {
        switch (code) {
            case 1:
                if (code > 0) {
                    first();
                }
                between();
                if (code < 3) {
                    second();
                }
                break;
            default:
                break;
        }
    }
}
"""
        after = before.replace("                between();\n", "")
        with TemporaryDirectory() as directory:
            repo = Path(directory)
            source = repo / "Example.java"
            git(repo, "init", "-q")
            source.write_text(before, encoding="utf-8")
            commit_changes(repo, "Keep a statement between the branches")
            base = git(repo, "rev-parse", "HEAD").strip()
            source.write_text(after, encoding="utf-8")
            commit_changes(repo, "Delete the intervening statement")
            command = [sys.executable, str(CHECKER), "--repo", str(repo), "--base", base]

            failed = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(failed.returncode, 1, failed.stdout + failed.stderr)
            self.assertIn("Example.java:8: Insert a blank line between these if blocks.", failed.stdout)

            fixed = before.replace("                between();\n", "\n")
            source.write_text(fixed, encoding="utf-8")
            commit_changes(repo, "Separate if blocks in the case")
            passed = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(passed.returncode, 0, passed.stdout + passed.stderr)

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
