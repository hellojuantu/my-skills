---
name: java-format
description: Lint changed Java and MyBatis XML as you edit, before commit, or in a PR. Use for Java style reviews, IDEA inspection reports, format requests, and confirmed IDEA Reformat Code passes.
---

# Review Java and MyBatis changes

Run `python3` with the absolute path to [check_java_format.py](scripts/check_java_format.py) from the Java Git repository or pass `--repo DIR`. Use Python 3.10+ and JDK 17+.

## Format with IDEA

For a standalone Java `format` request, run `--format-preview --file PATH` for the working tree. Repeat `--file` for additional targets. Show the full diff from the Eclipse formatter and statement spacing checks, including changes outside the edited lines, and confirm the scope before applying formatting. If IDEA uses a different formatter or the preview is unavailable, obtain an IDEA preview before proceeding.

Review any proposed `//` markers with the argument layout. Keep explanatory comments intact. If a wrapped call needs a named boolean or a complex argument extracted, review that code change separately.

For each confirmed file, clear the selection and run IDEA **Reformat Code** on the **whole file**. Apply any confirmed blank-line edits that IDEA leaves out, then rerun the preview to verify the result. Limit formatting to a selection or changed lines only when explicitly requested.

## Review the current changes

- After edits, repeat `--file PATH` for related files. Omit scope flags to review the whole batch, including untracked files.
- Before committing, use `--staged` and preserve partial staging.
- For a PR, use `--base REF` and optionally `--head REF`.
- Add `--single-table` when the single-table policy also applies outside Pay.
- Add `--mysql` to include changed MySQL `.sql` scripts. Use it only for MySQL inputs.

## Review findings

Report failures separately from warnings. Distinguish failed checks (exit 1) from an incomplete review (exit 2).

- Before acting on warnings, check framework reads and writes, dynamic JSON keys, and external contracts.
- For a new standalone MyBatis `resultMap` with no prior mapping or sibling owning `*Mapper.xml`, verify the persisted columns against the table schema manually.

Default lint warns when all direct calls to a private method in a changed top-level class discard its result. It skips overloaded names, ambiguous receivers and method references. This source check runs without IDEA.

## Include IDEA findings

For working-tree reviews on trusted projects, use `--idea-profile PROFILE.xml` to run offline inspections or `--idea-report PATH` to import a fresh XML report or directory from the same working tree. Set `IDEA_INSPECT` to select the `inspect.sh` launcher.
