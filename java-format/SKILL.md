---
name: java-format
description: Lint changed Java and MyBatis XML as you edit, before commit, or in a PR. Use for Java style reviews, IDEA inspection reports, format requests, and confirmed IDEA Reformat Code passes.
---

# Review Java and MyBatis changes

Use Python 3.10+ and JDK 17+. Run `python3` with the absolute path to [scripts/check_java_format.py](scripts/check_java_format.py) from the Java Git repository or pass `--repo DIR`.

## Review the current changes

- After editing a file, run `--file PATH` with a repository-relative or absolute path. Repeat the flag for related files to filter the diff.
- After a batch, run without scope flags to review tracked changes and untracked files together.
- Before a commit, run `--staged` to check the Git index, including partially staged files. Leave the user's staging choices intact.
- For a PR, use `--base REF` and optionally `--head REF`. The checker starts at the merge base and defaults to `HEAD`.
- Pass `--single-table` to reject joins and nested queries in MyBatis mappers outside Pay.

Report failures separately from advisory warnings. Exit code 1 means a check failed. Exit code 2 means the tool could not complete the review. The checker installs no Git hooks.

Treat a standalone `format` request as read-only. Show the files, selections, and proposed diff before IDEA **Reformat Code** or a separate formatting pass. Apply only the confirmed scope.

## Irreducible review checks

- Advisory warnings (`Warning: ...`) do not fail exit status. Check framework writes, dynamic JSON keys, and external contracts before editing.
- For a new standalone MyBatis `resultMap` with no prior mapping or sibling owning `*Mapper.xml`, verify the persisted columns against the table schema manually.

## Include IDEA findings

Include IDEA inspections in working-tree reviews on trusted projects. Pass `--idea-profile PROFILE.xml` to run [offline inspections](scripts/check_java_inspections.py) with `inspect.sh` (set `IDEA_INSPECT` to select the launcher), or pass `--idea-report PATH` to import a fresh offline XML file or directory. The checker reports findings on changed Java lines and fails on IDEA errors.

The formatter preview reads the project's IDEA Eclipse Formatter settings or `codeformat.xml`, then the parent workspace settings. Other checks still run when the preview is unavailable.

Run `python3 -m unittest discover -s java-format/tests` from the skills repository to test the checker.
