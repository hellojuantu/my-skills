# my-skills

Personal skills. Start from the entry points below.

## Install for Codex

The Codex agent installer requires Python 3.11 or later for the standard library module `tomllib`. Check `python3 --version`. If it is older, use a supported interpreter such as `python3.12` for the installer.

Run these commands from the repository root.

```sh
python3 codex-setup/scripts/install.py
sh cloudcanal-dev-test/skills/cc-setup/scripts/link-skills.sh
```

Start a new Codex session to load the skills.

## Start here

Read the entry skills in this order.

1. [codex-setup](codex-setup/SKILL.md). Install personal Codex subagents and their model settings for any repository.
2. [pstack](pstack/README.md). On Cursor, use `/setup-pstack`. Codex sub-agent models are in [Codex agents](codex-setup/SKILL.md#codex-agents). Do the work with `/poteto-mode`.
3. [cc-setup](cloudcanal-dev-test/skills/cc-setup/SKILL.md). Connect Mini, and link the CloudCanal skills onto this machine.
4. [cloudcanal-dev-test](cloudcanal-dev-test/SKILL.md). Develop on Air or Pro, and run tests and acceptance on Mini.
5. [cloudcanal-console-automation](cloudcanal-console-automation/SKILL.md). On a Console that is already signed in, manage datasources, operate jobs, and check results.
6. [datasource-lab](datasource-lab/SKILL.md). Use this for test databases, connections, and inspections on Mini.
7. [juantu-mode](juantu-mode/SKILL.md). Read this when the user asks you to work in Juantu's way. Codex and Cursor use the same file.
8. [java-format](java-format/SKILL.md). Review Java and MyBatis changes from any Git project. To install just this skill, link this directory into your user skills directory.

For CloudCanal acceptance, choose a datasource feature or a sync route in the [feature map](cloudcanal-dev-test/features/README.md).
