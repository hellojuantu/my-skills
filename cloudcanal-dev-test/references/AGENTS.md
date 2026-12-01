# CloudCanal 工作区

本文的相对链接以 `my-skills/cloudcanal-dev-test/references/AGENTS.md` 的实际位置为准。

要用 poteto-mode，或任何 `pstack` 流程时，先读 [Codex 代理](../../codex-setup/SKILL.md#codex-agents)。按那个表派子代理。

用户要 juantu-mode 时，读 [juantu-mode](../../juantu-mode/SKILL.md)。平时用完整的句子回答刚才的问题。

在 Air 或 Pro 上开发和构建。单测、前端测试、JDBC 和测试服务在 Mini 上跑。入口是 [run_mini_test.py](../scripts/run_mini_test.py)。核对回执里的主机和退出码。

现有版本上建任务或查看任务时，直接打开 Mini Console。记下入口和任务 ID。要部署改过的代码时，先独占一个槽位。做法在 [槽位发布](mini-release.md)。槽位都被占时，列出占用的主机和会话，等用户选。验收后把预留标成 `awaiting-handoff`。用户明确说释放，再释放。启动任务时不要查槽位预留。

本轮新建并启动的增量验收任务，目标读回之后停掉。用户要求继续跑时，记下任务状态。停完后查询同一任务，确认增量子任务是 `STOP`。做法在 [新建增量验收任务收尾](browser-job.md#stop-a-new-incremental-acceptance-job)。

反向合并 `dev` 时，按 [工作区规则](coding-workflow.md#workspace-rules) 逐个仓库做。然后跑全工作区的合并核对。

改人工提测文档时，在用户的原稿上改。按 [提测文档](coding-workflow.md#update-the-manual-qa-document) 核对。

提交 Java 前，检查这次涉及的整份文件。日志英文正文的首字母大写。用 `//` 拆开的调用，每个参数末尾都写 `//`，包括最后一个。`);` 单独占一行。命令在 [提交前格式化](coding-workflow.md#format-the-java-files-before-you-commit)。

改到相关代码时跑对应的检查。

- Console 返回值里，一个值只用接口里的那一个字段。在 my-skills 仓库运行 `python3 cloudcanal-console-automation/scripts/check_console_field_aliases.py`。
- 启动任务不查槽位预留。不要写产品里没有的门禁。在 my-skills 仓库运行 `python3 cloudcanal-console-automation/scripts/check_no_invented_gates.py`。
- Mini 控制台主机名从 `mini.env` 读。不要在脚本里写死 `http://mini:`。在 my-skills 仓库运行 `python3 cloudcanal-console-automation/scripts/check_mini_host.py`。
- 查询预留用共享锁。`change_claim` 必须拿独占锁。检查要看到这次调用，不能只看锁函数本身。在 my-skills 仓库运行 `python3 cloudcanal-dev-test/skills/verify-slot-claim/scripts/code_matches_model.py`。

Console 页面用已经登录的会话。Mini Automation 用自己的 `login --save-cookie`。会话和槽位对应。遇到登录页、单点登录或身份复核，停在这一步，交给用户。

Mini SSH 要求 Tailscale 复核时，用 Google Chrome 打开链接。优先用 Chrome 里已有的 Google 登录。需要用户本人点时，把当前链接留给他。

全量和增量按 [验收规则与检查](../SKILL.md#acceptance-rules-and-checks) 逐笔核对。
