# CloudCanal 工作区

相对链接以 `my-skills/cloudcanal-dev-test/references/AGENTS.md` 实际路径为准。

- 在 T3 中运行 `poteto-mode` 或其他 pstack 流程时，通过 [T3 MCP](../../t3-setup/SKILL.md#delegate-through-t3) 委派子任务。
- `juantu-mode`：读 [juantu-mode](../../juantu-mode/SKILL.md)。平时用完整句子直接回答刚才的问题。
- 构建与测试：Air/Pro 仅开发和构建；单测、前端测试、JDBC 和服务跑在 Mini，入口 [run_mini_test.py](../scripts/run_mini_test.py)（核对主机与退出码）。
- Console 与槽位：现有版本直接调 Mini Console API（仅用户要求看页面时开浏览器），启动任务不查槽位预留。需部署新代码时按 [槽位发布](mini-release.md) 独占槽位；满槽则列占用等用户选；验收后标 `awaiting-handoff`，仅用户明示再释放。
- 增量收尾：本轮新建并启动的增量验收任务按 [停任务](browser-job.md#stop-a-new-incremental-acceptance-job) 确认 `STOP`。并行验收的单个任务完成全部验证后即摘除并校验 Worker 分配。中途暂停仍按停任务流程，用户要求保留就记录状态。
- 反向合并 `dev`：按 [工作区规则](coding-workflow.md#workspace-rules) 逐仓库合并后跑 `check_dev_merges.py`。
- 提测文档：在用户原稿上改，按 [提测文档](coding-workflow.md#update-the-manual-qa-document) 用 `check_qa_report.py` 校验。
- Java 规范见 [java-format](../../java-format/SKILL.md)。编写时整理格式，单独运行 IDEA 格式化前列出范围并确认，提交前只做只读检查。
- 一个同步任务一个进程：Sidecar 用 `startTask.sh` 启动 `TaskCoreApplication`；停任务时 `stopTask.sh` 对进程发 `kill`，各组件的 `stop()` 在 JVM 关闭钩子里执行。`start()` 失败时进程 `System.exit(-1)`，Sidecar 按 Console 的状态重新拉起。
- 停止路径上被打断只影响日志。不要为了少打日志加中断判断、`running` 判断或关闭标记。要防的是会让位点越过未写入数据的情况，例如写入车道里的中断不能交给跳错策略。停止时 `SystemExistUncaughtExceptionHandler` 被触发不会打断关闭钩子。
- 改 Console 或槽位脚本后，在 `my-skills` 运行 `python3 -m unittest discover -s cloudcanal-console-automation/tests -p test_agent_corrections.py`。
- 身份复核：Console 用已登录会话（Automation 用同槽 `login --save-cookie`），遇登录/SSO/身份复核停下交用户；Mini SSH 遇 Tailscale 复核用 Chrome 已有 Google 登录打开链接，需本人点击时把链接留给用户。
- 全量/增量逐笔核对见 [验收规则与检查](../SKILL.md#acceptance-rules-and-checks)。
