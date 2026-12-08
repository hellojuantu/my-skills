# Connect pstack to Codex and Claude

The sibling `pstack/` directory is Lauren Tan's pstack, kept unchanged under its [MIT license](../../pstack/LICENSE). Start from [poteto-mode](../../pstack/skills/poteto-mode/SKILL.md) or the [README](../../pstack/README.md). This page covers only how this install connects.

## Workspace rules

The [shared workspace instructions](AGENTS.md) live in `my-skills` so each workspace links the same file. After [linking the skills](../skills/cc-setup/SKILL.md#link-the-skills), run this in the root of `cc-all-in-one` on each machine. Move an existing `AGENTS.md` aside after comparing it.

```sh
ln -s "$HOME/.codex/skills/cloudcanal-dev-test/references/AGENTS.md" AGENTS.md
```

When a pstack flow asks for a root cause or an impact judgment, start from a reproduction, a normal control, and the closest existing implementation. Keep the existing entry when the call shape can stay, and put the behavior difference in the layer that owns that meaning. When you verify a protocol such as Binlog, compare `dev` and the current version on the same real sample and record the earliest failing step. A fixture conclusion covers only the steps the fixture reached.

Report a source check, a unit test, a build, and a real-database read-back as separate results.

## Task branch scope

Create or switch a task branch only in a repository that has changes. Syncing `dev`, building a dependency, and switching the task branch are separate actions. Pin another version for a dependency with a separate checkout or worktree.

## Reverse-merge dev

In every Git project under `cc-all-in-one`, fetch `origin/dev`, merge it into the feature branch, and fast-forward local `dev`. Then run:

```sh
python3 ~/.codex/skills/cloudcanal-dev-test/scripts/check_dev_merges.py
```

## Name a local before you pass it

When an argument needs parsing, conversion, or a combination, hold it in a local with a name that says what it means, then pass the local.

## Update the manual QA document

Copy the [Yuque QA template](../assets/qa-template.md), or edit the document the user provides and follow their corrections. Mark the customer, release time, and prerequisite branch as pending when you cannot confirm them. Keep reverted changes and build or rollback notes in the development record. The checker enforces the layout:

```sh
python3 ~/.codex/skills/cloudcanal-dev-test/scripts/check_qa_report.py /path/to/report.md --version 6.7.0.1
```

## Review Java changes

Before committing, review the staged diff and keep each task's changes in its own staged range. Use `pika-idea-control` to confirm IDEA changelists. On JDK 17+, run the parameter check; its header lists the options and the cases it skips. When a parameter has no consumer along the whole call chain, delete it from the declaration and the callers together.

```sh
java ~/.codex/skills/cloudcanal-dev-test/scripts/CheckJavaParameters.java
```

## Map original tools to Codex

Dispatch a Cursor `Task` or a named model as [Codex agents](../../codex-setup/SKILL.md#codex-agents) says. When no independent reviewer is available, record which checks actually ran. A push, a PR, a merge, a plugin install, or an automation follows the permission the user gave for this task.
