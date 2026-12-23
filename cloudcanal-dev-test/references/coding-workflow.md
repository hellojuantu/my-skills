# Use pstack in the CloudCanal workspace

Start with [poteto-mode](../../pstack/skills/poteto-mode/SKILL.md). Its T3 entry delegates through [T3 MCP](../../t3-setup/SKILL.md#delegate-through-t3).

## Workspace rules

After [installing the skills](../skills/cc-setup/SKILL.md#link-the-skills), link [AGENTS.md](AGENTS.md) into `cc-all-in-one`. Set `MY_SKILLS_DIR` to this checkout's absolute path.

```sh
ln -s "$MY_SKILLS_DIR/cloudcanal-dev-test/references/AGENTS.md" AGENTS.md
```

- Reverse-merge `origin/dev` into every Git repo under `cc-all-in-one`, fast-forward local `dev`, then run `python3 "$MY_SKILLS_DIR/cloudcanal-dev-test/scripts/check_dev_merges.py"`.
- Run [java-format](../../java-format/SKILL.md) for Java checks. For parameters alone, run `java "$MY_SKILLS_DIR/java-format/scripts/java/parameters/CheckJavaParameters.java"`.
- Push, PR, merge, and external automations require explicit user authorization.

## Update the manual QA document

Edit the user's draft or start from [qa-template.md](../assets/qa-template.md). Copy the background fields the user supplies. Mark unknown customers, release dates and prerequisite branches pending.

- For a branch handoff, read its diff against the requested base in each affected repository. Cross-check the changed behavior against configuration definitions and test cases. A fix on a different branch can be a known issue to retest. Only claim the fix on a branch that contains it.
- Write each requirement as a short customer-facing release note in the style of the [CloudCanal release notes](https://www.clougence.com/docs/releaseNote/rn-cloudcanal-6-7-0-0). Name the affected path, setting and observable change. Repeat that line under 测试. Put exact parameter names, endpoint, defaults, units and the values to enter next to the relevant case.
- Write for a tester opening the product for the first time. Give the Console actions, sample data, source and target commands in execution order, an observable readiness check, expected values and failure conditions. Use a task table for configuration combinations. For full plus incremental sync, check the initial rows or keys before making the incremental change, then repeat the target query. Use the database's native commands.
- The handoff must work as a single document. Put the material needed to run and judge each case in the case itself. Leave workstation paths, lab nicknames, historical job IDs, commit inventories and coverage summaries in the engineering record. Identify known failures and pending formal cases where the tester can act on them. Component results alone do not establish a pass for a Console job.

Validate the document. Supply `--version` when the user gives a release version.

```sh
python3 "$MY_SKILLS_DIR/cloudcanal-dev-test/scripts/check_qa_report.py" /path/to/report.md
```
