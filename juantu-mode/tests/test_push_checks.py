import contextlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location('check_push', Path(__file__).resolve().parents[1] / 'scripts/check_push.py')
checks = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(checks)


def run(identifier=1, sha='abc', status='completed', conclusion='success'):
    return dict(databaseId=identifier, headSha=sha, status=status, conclusion=conclusion, url='https://github.invalid/run')


class PushChecks(unittest.TestCase):
    def wait(self, responses, ticks=(0,)):
        with patch.object(checks, 'command', side_effect=[json.dumps(r) for r in responses]) as command, \
                patch.object(checks.time, 'monotonic', side_effect=ticks), \
                patch.object(checks.time, 'sleep'), patch.object(checks.subprocess, 'run') as logs, \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            result = checks.wait_for_checks('owner/repo', 'topic', 'abc', 10, 1)
        return result, command, logs

    def test_waits_for_discovery_and_completion_of_exact_commit(self):
        result, command, logs = self.wait([
            [run(sha='old')], [run(status='in_progress', conclusion='')], [run()],
        ], (0, 0, 1))
        self.assertEqual(0, result)
        args = command.call_args.args
        self.assertEqual('abc', args[args.index('--commit') + 1])
        self.assertEqual('push', args[args.index('--event') + 1])
        logs.assert_not_called()

    def test_latest_run_overrides_an_old_success(self):
        result, _, logs = self.wait([[run(), run(2, conclusion='failure')]])
        self.assertEqual(1, result)
        self.assertIn('2', logs.call_args.args[0])
        self.assertIn('--log-failed', logs.call_args.args[0])

    def test_non_success_conclusions_fail(self):
        for conclusion in ('failure', 'cancelled', 'skipped', 'neutral', 'timed_out', 'action_required'):
            with self.subTest(conclusion=conclusion):
                self.assertEqual(1, self.wait([[run(conclusion=conclusion)]])[0])

    def test_no_run_or_pending_run_times_out(self):
        for rows in ([], [run(sha='old')], [run(status='queued', conclusion='')]):
            with self.subTest(rows=rows):
                self.assertEqual(1, self.wait([rows], (0, 11))[0])

    def test_push_error_never_checks_or_reports_success(self):
        with patch.object(checks, 'command', side_effect=['abc', 'topic', 'https://github.com/o/r.git', 'o/r', '']), \
                patch.object(checks.subprocess, 'run', side_effect=subprocess.CalledProcessError(1, 'git')), \
                patch.object(checks, 'wait_for_checks') as wait, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(1, checks.main(['--push']))
            wait.assert_not_called()

    def test_push_pins_sha_and_dirty_tree_is_rejected(self):
        for dirty in ('', ' M changed.py'):
            with self.subTest(dirty=dirty), \
                    patch.object(checks, 'command', side_effect=['abc', 'topic', 'https://github.com/o/r.git', 'o/r', dirty]), \
                    patch.object(checks.subprocess, 'run') as push, \
                    patch.object(checks, 'wait_for_checks', return_value=0) as wait, \
                    contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(1 if dirty else 0, checks.main(['--push']))
                if dirty:
                    push.assert_not_called()
                    wait.assert_not_called()
                else:
                    push.assert_called_once_with(['git', 'push', 'origin', 'abc:refs/heads/topic'], check=True)
                    self.assertEqual(('o/r', 'topic', 'abc'), wait.call_args.args[:3])

    def test_api_failure_cannot_report_success(self):
        with patch.object(checks, 'command', side_effect=subprocess.CalledProcessError(1, 'gh')), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(1, checks.main([]))


if __name__ == '__main__':
    unittest.main()
