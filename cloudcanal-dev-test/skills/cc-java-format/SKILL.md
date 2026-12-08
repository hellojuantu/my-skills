---
name: cc-java-format
description: Review every Java file changed in the current CloudCanal worktree and report format and style lint findings in chat. Use for format requests, readable Java layout while editing, and confirmed IDEA Reformat Code passes with canal-format.
---

# Format CloudCanal Java while editing

The rules live in the checker. Run it, and read its findings instead of a rule list.

```sh
python3 ~/.codex/skills/cloudcanal-dev-test/scripts/check_java_format.py            # working tree
python3 ~/.codex/skills/cloudcanal-dev-test/scripts/check_java_format.py --base <ref> # PR range
```

Run it from each CloudCanal Git repository in the task. It covers staged, unstaged, and untracked Java files, and previews the repository's own `canal-format` profile. Set `CC_ECLIPSE_FORMATTER_JAR` when it cannot find `eclipse.jar`, and report an unavailable preview.

## Review the current changes

Treat a standalone `format` request as a read-only review. Post the complete file list and every finding in chat. Say which findings are on lines that already existed. For a manual `//` wrap, show the current line break and a small proposed diff.

## Confirm formatting scope

Write new and changed code in the project style as you edit. Before a separate formatting pass, including IDEA **Reformat Code**, show the files, the selections, and a small before-and-after diff, and wait for confirmation. An explicit request to format a stated scope is that confirmation.

Read the current diff first and keep the user's deliberate blank lines and wrapping. After the pass, remove any change outside the approved scope. If IDEA cannot limit Reformat Code to the approved selection, leave the source as written and report it.
