---
name: cc-java-format
description: Review every Java and MyBatis mapper XML file changed in the current CloudCanal worktree and report format, style, and team-rule lint findings in chat. Use for format requests, readable Java layout while editing, and confirmed IDEA Reformat Code passes with canal-format.
---

# Format CloudCanal Java while editing

Run the checker from each CloudCanal Git repo; its diagnostics are the rule list (`--base <ref>` for PR range, `CC_ECLIPSE_FORMATTER_JAR` if `eclipse.jar` is not auto-discovered):

```sh
python3 ~/.codex/skills/cloudcanal-dev-test/scripts/check_java_format.py
```

## Review the current changes

Treat a standalone `format` request as read-only and post the file list and findings in chat. Before running IDEA **Reformat Code** or a separate formatting pass, show files, selections, and proposed diff and wait for confirmation; keep only changes inside the approved scope.
