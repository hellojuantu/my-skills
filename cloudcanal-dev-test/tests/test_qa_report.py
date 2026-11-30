import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


CHECKER = Path(__file__).resolve().parents[1] / "scripts" / "check_qa_report.py"
REPORT = """\
# [6.7.0.1]fix/example[测试人]

## 背景

- 开发人：测试人
- 环境
  - cloudcanal-product 分支：dev
  - cloudcanal 分支：fix/example
  - clougence-schema 分支：dev
  - clougence-rdp 分支：dev
  - clouddm-web 分支：dev
  - clougence-drivers 分支：dev
  - clougence-parser 分支：dev
- 面向客户
  - 待确认
- 发布时间
  - 待定
- 前置分支
  - 待确认

## 需求

- 修复同步漏读
- 支持 0 秒间隔

## 测试

- 修复同步漏读【done】
  - 实库逐条对账通过。
- 支持 0 秒间隔
  - 待执行压力测试。
"""


class QaReportCheck(unittest.TestCase):
    def check(self, contents, *args):
        with tempfile.TemporaryDirectory() as directory:
            report = Path(directory) / "开发自测 卷土.md"
            report.write_text(contents, encoding="utf-8")
            return subprocess.run(
                [sys.executable, str(CHECKER), str(report), *args],
                capture_output=True,
                text=True,
            )

    def test_accepts_yuque_report(self):
        result = self.check(REPORT, "--version", "6.7.0.1")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_accepts_unversioned_report_when_version_was_not_supplied(self):
        result = self.check(REPORT.replace("[6.7.0.1]", "", 1))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_rejects_previous_english_layout(self):
        report = "# 6.7.0.1 fix/example 测试人\n\n## Background\n\n## Requirement\n\n## Fix\n\n## Developer self-test\n"
        result = self.check(report, "--version", "6.7.0.1")
        self.assertEqual(result.returncode, 1)
        self.assertIn("背景 → 需求 → 测试", result.stderr)

    def test_rejects_version_under_environment(self):
        report = REPORT.replace("[6.7.0.1]", "", 1).replace(
            "- 面向客户", "  - 发布版本：6.7.0.1\n- 面向客户", 1
        )
        result = self.check(report, "--version", "6.7.0.1")
        self.assertEqual(result.returncode, 1)
        self.assertIn("[6.7.0.1]分支名[开发人]", result.stderr)
        self.assertIn("move 发布版本 to the title", result.stderr)

    def test_rejects_done_in_requirements(self):
        report = REPORT.replace("- 修复同步漏读\n", "- 修复同步漏读【done】\n", 1)
        result = self.check(report, "--version", "6.7.0.1")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Remove done markers from 需求", result.stderr)

    def test_rejects_test_bullets_in_different_order(self):
        report = REPORT.replace("- 修复同步漏读\n- 支持 0 秒间隔", "- 支持 0 秒间隔\n- 修复同步漏读", 1)
        result = self.check(report)
        self.assertEqual(result.returncode, 1)
        self.assertIn("in the same order", result.stderr)

    def test_ignores_headings_inside_test_snippets(self):
        report = REPORT + "  - 示例\n\n    ```sh\n# This is a shell comment\n    ```\n"
        result = self.check(report)
        self.assertEqual(result.returncode, 0, result.stderr)
