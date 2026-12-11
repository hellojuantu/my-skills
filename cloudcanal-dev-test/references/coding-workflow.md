# Use pstack in the CloudCanal workspace

Start with [poteto-mode](../../pstack/skills/poteto-mode/SKILL.md) or the [pstack README](../../pstack/README.md). Delegate through [T3 MCP](../../t3-setup/SKILL.md#delegate-through-t3). Keep local integration outside the [upstream pstack package](../../pstack/LICENSE).

## Workspace rules

After [installing the skills](../skills/cc-setup/SKILL.md#link-the-skills), link [AGENTS.md](AGENTS.md) into `cc-all-in-one`. Set `MY_SKILLS_DIR` to this checkout's absolute path.

```sh
ln -s "$MY_SKILLS_DIR/cloudcanal-dev-test/references/AGENTS.md" AGENTS.md
```

- Reverse-merge `origin/dev` into every Git repo under `cc-all-in-one`, fast-forward local `dev`, then run `python3 "$MY_SKILLS_DIR/cloudcanal-dev-test/scripts/check_dev_merges.py"`.
- Run [java-format](../../java-format/SKILL.md) for Java checks. For parameters alone, run `java "$MY_SKILLS_DIR/java-format/scripts/CheckJavaParameters.java"`.
- Push, PR, merge, and external automations require explicit user authorization.

## Update the manual QA document

Start from [qa-template.md](../assets/qa-template.md) (or edit the user's draft), mark unconfirmed customer/release-time/prerequisite fields pending, and validate with:

```sh
python3 "$MY_SKILLS_DIR/cloudcanal-dev-test/scripts/check_qa_report.py" /path/to/report.md --version 6.7.0.1
```
