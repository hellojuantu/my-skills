import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'check_job_plan.py'
CLI = 'python3 cloudcanal-console-automation/scripts/create_datajob.py'
STOP = CLI + ' stop-job --base-url "$CONSOLE_ORIGIN" --cookie-file "$COOKIE_FILE" --job-id 41'
QUERY = CLI + ' query-job --job-id 41'


class JobPlanCheck(unittest.TestCase):
    def run_check(self, commands):
        plan = {'jobs': [{'id': 41, 'actions': [{'command': c} for c in commands]},
                         {'id': 74, 'actions': []}]}
        with tempfile.TemporaryDirectory() as directory:
            handoff = Path(directory) / 'handoff.json'
            handoff.write_text(json.dumps(plan), encoding='utf-8')
            return subprocess.run([sys.executable, str(SCRIPT), str(handoff)], capture_output=True, text=True)

    def test_preview_can_use_alias_and_different_argument_order(self):
        preview = CLI + ' job-stop --job-id=41 --cookie-file "$COOKIE_FILE" --dry-run --base-url "$CONSOLE_ORIGIN"'
        result = self.run_check([preview, QUERY, STOP])
        self.assertEqual(0, result.returncode, result.stderr)

    def test_missing_or_late_preview_fails(self):
        for commands in ([QUERY, STOP], [STOP, STOP + ' --dry-run']):
            with self.subTest(commands=commands):
                result = self.run_check(commands)
                self.assertEqual(1, result.returncode)
                self.assertIn('--dry-run', result.stderr)

    def test_another_console_or_job_cannot_supply_the_preview(self):
        for old, new in (('$CONSOLE_ORIGIN', '$OTHER_ORIGIN'), ('--job-id 41', '--job-id 74')):
            with self.subTest(new=new):
                result = self.run_check([STOP.replace(old, new) + ' --dry-run', STOP])
                self.assertEqual(1, result.returncode)

    def test_preview_is_consumed_by_the_write(self):
        self.assertEqual(1, self.run_check([STOP + ' --dry-run', STOP, STOP]).returncode)

    def test_preview_cannot_mask_a_payload_target_override(self):
        detach = CLI + " detach-incre-task --job-id 41 --payload-json '{\"jobId\":74}'"
        result = self.run_check([detach + ' --dry-run', detach])
        self.assertEqual(1, result.returncode)

    def test_read_only_plan_does_not_need_preview(self):
        result = self.run_check([QUERY])
        self.assertEqual(0, result.returncode, result.stderr)

    def test_detach_requires_async_lookup_then_job_readback(self):
        detach = CLI + ' detach-incre-task --job-id 41'
        commands = [detach + ' --dry-run', detach]
        async_lookup = CLI + ' list-console-jobs --label INCRE_TASK_DETACH'
        for tail in ([QUERY], [QUERY, async_lookup], [async_lookup]):
            with self.subTest(tail=tail):
                result = self.run_check(commands + tail)
                self.assertEqual(1, result.returncode)
                self.assertIn('INCRE_TASK_DETACH', result.stderr)
        result = self.run_check(commands + [async_lookup, QUERY])
        self.assertEqual(0, result.returncode, result.stderr)


if __name__ == '__main__':
    unittest.main()
