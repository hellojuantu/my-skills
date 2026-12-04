---
name: cc-java-format
description: Review every Java file changed in the current CloudCanal worktree and report format findings in chat. Use for format requests, readable Java layout while editing, and confirmed IDEA Reformat Code passes with canal-format.
---

# Format CloudCanal Java while editing

Write new and changed code in the project style as you edit. Apply these rules before showing the diff. At commit time, inspect the staged diff and use read-only checks.

## Review the current changes

Treat a standalone `format` request as a read-only review. Run the format checker from each CloudCanal Git repository in the task. It previews the full contents of every staged, unstaged, and untracked Java file. A quoted snippet identifies a finding in its file. Check the rest of that file in the same pass. When the user asks to format a whole file, apply the verified fixes throughout that file and run the preview again.

```sh
python3 ~/.codex/skills/cloudcanal-dev-test/scripts/check_java_format.py
```

Post the complete file list and every finding directly in the current chat. Include each log and exception finding with its file, line, and expected capitalization. Identify which findings are on existing lines. Include the actual line break and a small proposed diff for manual wrapping. The checker runs `canal-format` on temporary copies with the installed IntelliJ Eclipse Formatter. Set `CC_ECLIPSE_FORMATTER_JAR` if the checker cannot discover `eclipse.jar`. Report an unavailable preview.

## Confirm formatting scope

Before a separate formatting pass, show the user the files, selections, and proposed changes. Include a small before-and-after diff for manual layout changes. Ask for confirmation and wait, including before running IDEA **Reformat Code**. An explicit request to apply a format to a stated scope counts as confirmation for that work. Continue the requested code changes using the style below while unrelated formatting awaits confirmation.

Read the current diff first so you can recognize the user's existing edits. Keep their deliberate blank lines and wrapping. Review the resulting diff against the approved scope and remove any extra changes introduced by the pass while preserving the user's edits.

## Apply the IDEA profile

Use the project's existing Eclipse Code Formatter settings in IntelliJ IDEA. The CloudCanal workspace points to `cloudcanal/codeformat.xml` and selects the `canal-format` Java profile. Run **Reformat Code** on the approved selection in the editor. Use the whole file only when approval covers it. If IDEA cannot limit the action to the approved selection, leave the source as written and report the limitation.

## Check how the code reads

- Use one blank line between adjacent blocks with different jobs, such as a loop that collects results and the checks that follow. Keep statements that do one job together.
- Separate adjacent `static final` field declarations with one blank line, including fields of the same type. Apply this when adding or editing a declaration or when removing a separator.
- Use the `canal-format` preview to decide when to wrap arguments manually. Add `//` markers when the formatter puts `.method(...)` or `.field` on a different line from its qualifier. Check accesses inside arguments too. Keep ordinary argument wrapping and deliberate fluent layouts such as stream pipelines. To keep an access together, open the call with `( //`, put one argument on each line, end every argument line with `//`, and put `);` on its own line. Preview the result again to check that the qualifier stays with its method or field.
- Use braces on a changed `if` even when its body is one statement. Keep the original branches and their order in a formatting pass. Combining a guard with a lookup, replacing `if/else` with an early return, and extracting a method belong in the implementation diff when the task calls for them.
- Capitalize the first English word in log prose, after any tag, and in direct `throw new RuntimeException("…")` messages. For example, write `throw new RuntimeException("Fetch key count error", e)`.

```java
private static final int    SCAN_STEP        = 512;

private static final String KEYSPACE_SECTION = "keyspace";

private static final String DB_PREFIX        = "db";
```

```java
Client client = ClientFactory.connect( //
        endpoint, //
        config.getConnectionTimeout(), //
        config.getReadTimeout(), //
        config.isTlsEnabled() //
);

if (config.isHealthCheckEnabled()) {
    client.verifyConnection();
}
```

## Check behavior

Run with JDK 17 or newer. The working-tree check reports log and direct `RuntimeException` capitalization throughout each changed file. Use the formatter preview to find candidates for manual wrapping.

The checker reports changed block boundaries that lack an empty line. It covers two sibling braced `if` statements, a multiline standalone call followed by a sibling `for` loop, and a braced early-return guard followed by another statement. The worktree check also reports newly adjacent single-line `static final` declarations.

For an audit of an existing commit, run `check_java_log_initials.py --commit <commit>`. If a check flags an existing line outside an approved edit, show the line before asking to include it.

To check committed PR changes, run `check_java_format.py --base <target-ref>`. Pass `--head <commit>` to check a historical snapshot. This mode checks added message lines, changed `if` braces and block spacing, and changed production `static final` field spacing. It blocks unused parameters in new or changed private method signatures. Findings in eligible shared signatures are warnings.
