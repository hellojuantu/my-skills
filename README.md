# Agent Skills in Practice

[![Checks](https://github.com/hellojuantu/my-skills/actions/workflows/checks.yml/badge.svg?branch=main)](https://github.com/hellojuantu/my-skills/actions/workflows/checks.yml)

I build skills that help coding agents review Java changes, test data replication, and verify what happens in the browser. Each skill explains what to check and what evidence to bring back.

## Can two replication paths agree and both be wrong?

Yes. In Los Angeles on November 1, 2026, **1:30 AM happens twice** as the clocks fall back. In this [regression test](cloudcanal-dev-test/tests/test_phase_readback.py), a full load and change data capture (CDC) both write the second occurrence instead of the first.

| Source (UTC) | Full load (UTC) | CDC (UTC) | Result |
| --- | --- | --- | --- |
| 08:30 | 09:30 | 09:30 | Both agree. Both are an hour late. |

Run the check from the repository root with Python 3.12. It uses local fixtures and needs no database.

```sh
python3.12 cloudcanal-dev-test/tests/test_phase_readback.py -v
```

Look for `test_same_result_and_correct_are_distinct`. It passes when the [checker](cloudcanal-dev-test/scripts/check_console_jobs.py) accepts the agreement between the two paths and rejects the result against the source.

## Explore the skills

| Task | Entry point |
| --- | --- |
| Review a Java or MyBatis diff before formatting it | [java-format](java-format/SKILL.md) |
| Test a migration and compare source and target rows | [cloudcanal-dev-test](cloudcanal-dev-test/SKILL.md) |
| Check a job preview before changing a live job | [cloudcanal-console-automation](cloudcanal-console-automation/SKILL.md) |
| Reload a streaming chat and check for duplicate submissions | [reakh-ai](reakh-ai/SKILL.md) |
| Check screenshots in CloudCanal and BladePipe guides | [cloudcanal-doc](cloudcanal-doc/SKILL.md) |
| Set up a CloudCanal workspace and its test databases | [cc-setup](cloudcanal-dev-test/skills/cc-setup/SKILL.md) · [datasource-lab](datasource-lab/SKILL.md) |

The CloudCanal and ReAkh integration checks require their respective project environments. [Juantu mode](juantu-mode/SKILL.md) contains my personal working conventions.

## Install for T3 Code

From this checkout, use Git and Python 3.11 or later. Replace the workspace path with the project where you want to use the skills.

```sh
python3 t3-setup/scripts/skills.py install t3
python3 t3-setup/scripts/skills.py check t3 --workspace /path/to/your/project
```

[The installer](t3-setup/SKILL.md) links skills to this checkout. Keep it in place and rerun the installer after moving or renaming a skill.

## Credits

I adapted [Lauren Tan’s pstack](pstack/README.md) for T3 Code. The bundled playbooks retain their [MIT license](pstack/LICENSE). Start with [poteto-mode](pstack/skills/poteto-mode/SKILL.md) to choose a playbook.
