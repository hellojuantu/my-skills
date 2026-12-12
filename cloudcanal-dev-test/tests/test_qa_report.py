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

- 修复同步漏读的问题
- 优化扫描速度
- 支持 0 秒间隔
- 开放新链路

## 测试

- 修复同步漏读的问题【done】
  - 准备源表并 INSERT 一行。建全量加增量任务。执行 SELECT id FROM t。期望目标行数与源端一致。
- 优化扫描速度
  - 准备源表并 INSERT 一行。建任务。执行 SELECT id FROM t。期望扫描不读全表。
- 支持 0 秒间隔
  - 待测。将间隔设为 0 秒后 INSERT 一行。执行 SELECT id FROM t。期望下一次同步后目标能读到该行。
- 开放新链路
  - 准备源表并 INSERT 一行。建该链路的任务。执行 SELECT id FROM t。期望目标出现该行。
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

    def test_rejects_an_unshareable_evidence_link(self):
        for link in (
            "[回执](evidence/job.json)",
            "[截图](</tmp/QA Files/test.png>)",
            r"[截图](C:\QA\readback.png)",
            "[原记录](t3-thread://v2/private)",
            "[回执]: ../结果.md",
        ):
            with self.subTest(link=link):
                result = self.check(REPORT + "\n" + link + "\n")
                self.assertEqual(result.returncode, 1)
                self.assertIn("local link", result.stderr)

    def test_accepts_native_redis_readback_and_self_contained_examples(self):
        steps = "在 Redis 目标执行 MGET qa:a qa:b。期望依次返回 A、B。"
        report = REPORT.replace("准备源表并 INSERT 一行。建全量加增量任务。执行 SELECT id FROM t。期望目标行数与源端一致。", steps)
        report += "\n[本文测试](#测试) · [官方产品文档](https://www.clougence.com/docs/)\n"
        report += "\n    ```redis\n    SET qa:text \"[sample](example.txt)\"\n    ```\n"
        result = self.check(report)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_accepts_unversioned_report_when_version_was_not_supplied(self):
        result = self.check(REPORT.replace("[6.7.0.1]", "", 1))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_accepts_task_branch_from_product_repository(self):
        report = REPORT.replace("cloudcanal-product 分支：dev", "cloudcanal-product 分支：fix/example")
        report = report.replace("cloudcanal 分支：fix/example", "cloudcanal 分支：dev")
        result = self.check(report)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_accepts_render_equivalent_headings(self):
        for heading in ("## 背景  ", "## 背景 ##"):
            with self.subTest(heading=heading):
                result = self.check(REPORT.replace("## 背景", heading, 1))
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

    def test_rejects_duplicate_version_under_release_time(self):
        report = REPORT.replace("- 发布时间\n", "- 发布时间\n  - 发布版本：6.7.0.1\n", 1)
        result = self.check(report, "--version", "6.7.0.1")
        self.assertEqual(result.returncode, 1)
        self.assertIn("move 发布版本 to the title", result.stderr)

    def test_rejects_done_in_requirements(self):
        for marker in ("【done】", " done", "【客户done】"):
            with self.subTest(marker=marker):
                report = REPORT.replace("- 修复同步漏读的问题\n", f"- 修复同步漏读的问题{marker}\n", 1)
                report = report.replace("- 修复同步漏读的问题【done】\n", f"- 修复同步漏读的问题{marker}\n", 1)
                result = self.check(report, "--version", "6.7.0.1")
                self.assertEqual(result.returncode, 1)
                self.assertIn("Remove done markers from 需求", result.stderr)

    def test_rejects_environment_branch_at_the_wrong_level(self):
        for expected, misaligned in (
            ("  - cloudcanal-product 分支", " - cloudcanal-product 分支"),
            ("  - clougence-schema 分支", "    - clougence-schema 分支"),
        ):
            with self.subTest(misaligned=misaligned):
                result = self.check(REPORT.replace(expected, misaligned, 1))
                self.assertEqual(result.returncode, 1)
                self.assertIn("repository branches under 环境", result.stderr)

    def test_rejects_test_item_with_no_result_or_pending_case(self):
        result = self.check(REPORT.replace("  - 准备源表并 INSERT 一行。建全量加增量任务。执行 SELECT id FROM t。期望目标行数与源端一致。\n", "", 1))
        self.assertEqual(result.returncode, 1)
        self.assertIn("修复同步漏读的问题", result.stderr)
        self.assertIn("result or pending", result.stderr)

    def test_rejects_test_bullets_in_different_order(self):
        report = REPORT.replace("- 修复同步漏读的问题\n- 优化扫描速度", "- 优化扫描速度\n- 修复同步漏读的问题", 1)
        result = self.check(report)
        self.assertEqual(result.returncode, 1)
        self.assertIn("in the same order", result.stderr)

    def test_ignores_headings_inside_test_snippets(self):
        report = REPORT + "  - 示例\n\n    ```sh\n# This is a shell comment\n    ```\n"
        result = self.check(report)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_rejects_job_parameters_in_inline_code(self):
        for label, inline, assignment in (
            ("任务配置为 ", "`useTypedField=true`", "useTypedField=true"),
            ("任务配置为 ", "`` useTypedField=true ``", "useTypedField=true"),
            ("任务参数：", '`tableFilter="order detail"`', 'tableFilter="order detail"'),
            ("任务配置：", "`tableFilter=`", "tableFilter="),
            ("作业参数 ", '`tableFilter = "order detail"`', 'tableFilter = "order detail"'),
        ):
            with self.subTest(inline=inline):
                report = REPORT.replace(
                    "期望目标行数与源端一致。",
                    f"期望目标行数与源端一致。{label}{inline}。",
                )
                result = self.check(report)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn(f"Write {assignment} as plain text in 测试", result.stderr)

    def test_accepts_query_verb_touching_han_or_inside_a_fence(self):
        glued = REPORT.replace(
            "  - 准备源表并 INSERT 一行。建全量加增量任务。执行 SELECT id FROM t。期望目标行数与源端一致。\n",
            "  - 期望SELECT\n",
            1,
        )
        result = self.check(glued)
        self.assertEqual(result.returncode, 0, result.stderr)
        fenced = REPORT.replace(
            "  - 准备源表并 INSERT 一行。建全量加增量任务。执行 SELECT id FROM t。期望目标行数与源端一致。\n",
            "  - 建任务后执行查询，期望目标行数与源端一致。\n\n    ```sql\n    SELECT id FROM t\n    ```\n",
            1,
        )
        result = self.check(fenced)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_rejects_wording_outside_the_release_note(self):
        report = REPORT.replace("- 修复同步漏读的问题\n", "- 修复同步漏读\n", 1)
        report = report.replace(
            "  - 准备源表并 INSERT 一行。建全量加增量任务。执行 SELECT id FROM t。期望目标行数与源端一致。\n",
            "  - 实库逐条对账通过。\n",
            1,
        )
        result = self.check(report, "--version", "6.7.0.1")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("修复…问题, 优化…, 支持…, or 开放…", result.stderr)
        self.assertIn("preparation, the task, a query, and 期望", result.stderr)

    def test_accepts_plain_job_parameters_and_code_examples(self):
        report = REPORT.replace(
            "期望目标行数与源端一致。",
            "期望目标行数与源端一致。任务配置为 useTypedField=true，核对 SQL 条件 `id=1`、`t.id = 1`，"
            "脱敏函数为 `x=>x+1`。",
        )
        report += "  - 环境示例\n\n    ```sh\n    useTypedField=true\n    ```\n"
        result = self.check(report)
        self.assertEqual(result.returncode, 0, result.stderr)
