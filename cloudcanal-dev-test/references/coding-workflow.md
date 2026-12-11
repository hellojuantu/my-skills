# Connect pstack to Codex and Claude

Upstream `pstack/` lives untouched under its [MIT license](../../pstack/LICENSE); start from [poteto-mode](../../pstack/skills/poteto-mode/SKILL.md) or [README](../../pstack/README.md). Dispatch named agents per [Codex agents](../../codex-setup/SKILL.md#codex-agents).

## Workspace rules

Link the shared workspace rules into `cc-all-in-one` after [linking skills](../skills/cc-setup/SKILL.md#link-the-skills):

```sh
ln -s "$HOME/.codex/skills/cloudcanal-dev-test/references/AGENTS.md" AGENTS.md
```

- Reverse-merge `origin/dev` into every Git repo under `cc-all-in-one`, fast-forward local `dev`, then run `python3 ~/.codex/skills/cloudcanal-dev-test/scripts/check_dev_merges.py`.
- Run [java-format](../../java-format/SKILL.md) for Java checks. For parameters alone, run `java ~/.codex/skills/java-format/scripts/CheckJavaParameters.java`.
- Push, PR, merge, and external automations require explicit user authorization.

## Update the manual QA document

Start from [qa-template.md](../assets/qa-template.md) (or edit the user's draft), mark unconfirmed customer/release-time/prerequisite fields pending, and validate with:

```sh
python3 ~/.codex/skills/cloudcanal-dev-test/scripts/check_qa_report.py /path/to/report.md --version 6.7.0.1
```
