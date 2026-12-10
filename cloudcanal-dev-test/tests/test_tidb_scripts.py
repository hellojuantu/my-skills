import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


DEV_TEST = Path(__file__).resolve().parents[1]
SCAN_SCRIPT = DEV_TEST / "skills" / "tidb" / "source-test" / "scripts" / "scan_cloudcanal_logs.sh"
JUNIT_SCRIPT = DEV_TEST / "skills" / "tidb" / "cdc-integration" / "scripts" / "verify_junit_results.py"


class TidbScriptsTest(unittest.TestCase):
    def test_junit_rejects_case_outcomes_hidden_by_zero_summary(self):
        required = (
            '<testcase classname="com.clougence.cloudcanal.tidb.TiDBDsFactoryTest" '
            'name="shouldCreateConfiguredTiDBDataSource"/>',
            '<testcase classname="com.clougence.cloudcanal.tidb.worker.reader.incre_new.TestTiInstance" '
            'name="shouldDecodeAllPhysicalTypesIdenticallyFromRealRowV1AndV2Cdc"/>',
        )
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "TEST-Results.xml"
            for outcome in ("failure", "error", "skipped"):
                with self.subTest(outcome=outcome):
                    report.write_text(
                        '<testsuite tests="3" failures="0" errors="0" skipped="0">'
                        + "".join(required)
                        + f'<testcase classname="Extra" name="broken"><{outcome}/></testcase>'
                        + '</testsuite>', encoding="utf-8",
                    )
                    result = subprocess.run(
                        [sys.executable, str(JUNIT_SCRIPT), tmp], capture_output=True, text=True,
                    )
                    self.assertEqual(1, result.returncode, result.stdout)
                    self.assertIn("summary", result.stderr)

    def test_scan_cloudcanal_logs_respects_line_offset(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "TASK_INCREMENT.log"
            log.write_text(
                "line1 Process event failed\n"
                "line2 old noise\n"
                "line3 Region grpc error: DEADLINE_EXCEEDED\n"
                "line4 Region is initialized\n"
                "line5 ErrPrewriteNotMatch\n"
                "line6 [METRICS] allRegionSize:4,uninitializedRegionSize:0,errRegionSize:0,liveRegionSize:4\n",
                encoding="utf-8",
            )
            env = os.environ.copy()
            env["CC_MAIN_LOG"] = str(log)
            env["CC_START_LINE"] = "3"
            res = subprocess.run(["bash", str(SCAN_SCRIPT)], env=env, capture_output=True, text=True, check=True)
            self.assertIn("start_line=3", res.stdout)
            self.assertRegex(res.stdout, r"Process event failed\s+0\b")
            self.assertRegex(res.stdout, r"ErrPrewriteNotMatch\s+1\b")
            self.assertRegex(res.stdout, r"DEADLINE_EXCEEDED\s+1\b")
            self.assertIn("uninitializedRegionSize:0,errRegionSize:0", res.stdout)

    def test_verify_junit_results_rejects_skipped_and_passes_complete_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            jdir = Path(tmp)
            (jdir / "TEST-Required.xml").write_text(
                '<testsuite name="req" tests="2" failures="0" errors="0" skipped="0">'
                '<testcase classname="com.clougence.cloudcanal.tidb.TiDBDsFactoryTest" name="shouldCreateConfiguredTiDBDataSource"/>'
                '<testcase classname="com.clougence.cloudcanal.tidb.worker.reader.incre_new.TestTiInstance" name="shouldDecodeAllPhysicalTypesIdenticallyFromRealRowV1AndV2Cdc"/>'
                "</testsuite>\n",
                encoding="utf-8",
            )
            ok = subprocess.run([sys.executable, str(JUNIT_SCRIPT), str(jdir)], capture_output=True, text=True)
            self.assertEqual(0, ok.returncode, ok.stderr)

            (jdir / "TEST-Extra.xml").write_text(
                '<testsuite name="extra" tests="1" failures="0" errors="0" skipped="1">'
                '<testcase classname="com.clougence.cloudcanal.tidb.ExtraTest" name="skipMe"><skipped/></testcase>'
                "</testsuite>\n",
                encoding="utf-8",
            )
            bad = subprocess.run([sys.executable, str(JUNIT_SCRIPT), str(jdir)], capture_output=True, text=True)
            self.assertEqual(1, bad.returncode)
            self.assertIn("skipped=1", bad.stdout)


if __name__ == "__main__":
    unittest.main()
