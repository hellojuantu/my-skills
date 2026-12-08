---
name: cc-java-format
description: Review every Java file changed in the current CloudCanal worktree and report format and style lint findings in chat. Use for format requests, readable Java layout while editing, and confirmed IDEA Reformat Code passes with canal-format.
---

# Format CloudCanal Java while editing

Write new and changed code in the project style as you edit. Apply these rules before showing the diff. At commit time, inspect the staged diff and use read-only checks.

## Review the current changes

Treat a standalone `format` request as a read-only review. Run the format checker from each CloudCanal Git repository in the task. It checks every staged, unstaged, and untracked Java file against both AST lint rules and the `canal-format` preview. A quoted snippet identifies a finding in its file. Check the rest of that file in the same pass. When the user asks to format a whole file, apply the verified fixes throughout that file and run the preview again.

```sh
python3 ~/.codex/skills/cloudcanal-dev-test/scripts/check_java_format.py
```

Post the complete file list and every finding directly in the current chat. Include each log and exception finding with its file, line, and expected capitalization. Identify which findings are on existing lines. Include the actual line break and a small proposed diff for manual wrapping. The checker runs `canal-format` on temporary copies with the installed IntelliJ Eclipse Formatter. Set `CC_ECLIPSE_FORMATTER_JAR` if the checker cannot discover `eclipse.jar`. Report an unavailable preview.

## Confirm formatting scope

Before a separate formatting pass, show the user the files, selections, and proposed changes. Include a small before-and-after diff for manual layout changes. Ask for confirmation and wait, including before running IDEA **Reformat Code**. An explicit request to apply a format to a stated scope counts as confirmation for that work. Continue the requested code changes using the style below while unrelated formatting awaits confirmation.

Read the current diff first so you can recognize the user's existing edits. Keep their deliberate blank lines and wrapping. Review the resulting diff against the approved scope and remove any extra changes introduced by the pass while preserving the user's edits.

## Apply the IDEA profile

Always use the **current project repository's** Eclipse Code Formatter configuration rather than hardcoding another repository's file (different repositories can differ in settings such as `lineSplit` or line-comment whitespace preservation). The checker resolves the profile in this order:

1. `<repo>/.idea/eclipseCodeFormatter.xml` (`pathToConfigFileJava` and `selectedJavaProfile`);
2. `<repo>/codeformat.xml` (`canal-format`, or the single profile in that file);
3. parent workspace `<workspace>/.idea/eclipseCodeFormatter.xml` only when the current repository defines neither.

Run **Reformat Code** on the approved selection in the editor using that project's profile. Use the whole file only when approval covers it. If IDEA cannot limit the action to the approved selection, leave the source as written and report the limitation.

## Coding style rules (all linted)

### Structure and spacing

- **Control-statement braces**: Always use braces `{ }` on changed `if`, `else`, `for`, `while`, and `do` bodies, even for single-statement bodies. Keep the original branches and their order in a formatting pass.
- **Field spacing (`src/main/java`)**: Separate adjacent class field declarations with one blank line—both `static final` constants and instance/annotated (`@Resource`, `@Value`, `@Getter`) fields. Unchanged pre-existing tight field pairs in legacy classes are ignored; newly added adjacent fields or deleted separators are flagged. Enum constants and record header components are exempt.
- **Block spacing**: Insert one blank line between distinct control blocks:
  - two adjacent braced `if` blocks;
  - an early-exit `if` guard (`return`, `throw`, `continue`, `break`, or `yield`) followed by the next statement (excluding `break;` in a `switch` case);
  - a braced `if` / `if-else` followed by a loop (`for`, `while`, `do`);
  - a braced `if-else` or `try` block followed by a non-exit statement (`src/main/java`);
  - a loop (`for`, `while`, `do`) followed by a braced `if` or another loop;
  - a multiline standalone method call followed by a loop.

### Wrapping and expressions

- **Manual `//` call wrapping**: Use the `canal-format` preview to decide when to wrap arguments manually. Add `//` markers when the formatter puts `.method(...)` or `.field` on a different line from its qualifier. Keep ordinary argument wrapping and deliberate fluent layouts such as stream pipelines. To keep an access together, open the call with `( //`, put one argument on each line, end every argument line with `//`, and put `);` (or `)` / `), //` / `) //` for nested or chained calls) on its own line. Preview the result again to check that the qualifier stays with its method or field.
- **Named boolean arguments**: Name a nullable boolean flag in a local before passing it to a `//`-wrapped positional call (`Boolean.TRUE.equals(...)` and `Boolean.FALSE.equals(...)` are rejected as direct wrapped-call arguments).
- **Explicit local types (`src/main/java`)**: Do not use `var` for local variables in production code; declare the explicit type (tests may use `var`).
- **Diamond operator**: Use `<>` instead of repeating explicit type arguments when the declared LHS type already specifies them (e.g. `List<String> items = new ArrayList<>();`).

### Logging, exceptions, and safety

- **Log and exception message capitalization**: Capitalize the first English word in `log`/`logger` messages (after any `[Tag]` prefix) and in thrown exception prose (`throw new *Exception(...)` / `*Error(...)`, including `String.format(...)` and local `String msg = "..."`). For example, write `throw new IllegalArgumentException("Unsupported date class type: " + type)`.
- **No `@SneakyThrows`**: Declare checked exceptions or handle them explicitly across all repositories.
- **No bare empty `catch` blocks**: Either handle the exception or add an explanatory comment (such as `// ignore it`) inside the `catch` block.
- **No `System.out` / `System.err` / `printStackTrace()` (`src/main/java`)**: Use the SLF4J logger outside `public static void main`.

### Imports and method signatures

- **Unused imports**: Remove unused single-type and single-static imports (newly added or orphaned by deleting their last reference; Javadoc/comment references are respected).
- **Import group order**: Group imports in `static` → `java.` → `javax.` → `org.` → `com.` → other (`lombok.`, `io.`, `redis.`, etc.), separated by one blank line between groups (`jakarta.` is accepted in either the `javax.` or other group).
- **Unused parameters**: Remove unused parameters from new or changed private method signatures and their callers. Findings in eligible non-private signatures are reported as warnings.

```java
private static final int    SCAN_STEP        = 512;

private static final String KEYSPACE_SECTION = "keyspace";

private static final String DB_PREFIX        = "db";

@Resource
private DataJobService      dataJobService;

@Resource
private DataSourceService   dataSourceService;
```

```java
boolean tlsEnabled = Boolean.TRUE.equals(config.getTlsEnabled());
Client client = ClientFactory.connect( //
        endpoint, //
        config.getConnectionTimeout(), //
        config.getReadTimeout(), //
        tlsEnabled //
);

if (config.isHealthCheckEnabled()) {
    client.verifyConnection();
}
```

## Check behavior

Run with JDK 17 or newer. Both working-tree mode (`check_java_format.py`) and PR mode (`check_java_format.py --base <target-ref> [--head <commit>]`) enforce the same AST and Python lint rules:

| Check | Worktree mode | PR mode (`--base`) |
| --- | --- | --- |
| Diff whitespace (`git diff --check`) | Changed diff | PR diff |
| Control braces (`if`, `else`, `for`, `while`, `do`) | Changed lines | Changed lines |
| Field spacing (`static final` and instance fields in `src/main/java`) | Newly tight / changed | Newly tight / changed |
| Block spacing (`if-gap`, `guard-gap`, `if-loop-gap`, `if-else-gap`, `loop-block-gap`, `try-gap`, `loop-gap`) | Changed lines | Changed lines |
| Wrapped calls (`//` calls, single arg/line, no inline `Boolean.TRUE/FALSE.equals`) | Changed lines | Changed lines |
| Log and all-exception message capitalization | Whole changed files | Added lines |
| Java style idioms (`var` in `src/main/java`, `@SneakyThrows`, bare empty `catch`, redundant diamond `<>`, `System.out`/`printStackTrace` in `src/main/java`) | Changed lines | Changed lines |
| Java imports (newly unused imports, canonical import group order and blank lines) | Changed / newly unused | Changed / newly unused |
| Unused method parameters (errors on `private`, warnings on eligible shared signatures) | Changed vs `HEAD` | Changed vs `--base` |
| `canal-format` project profile preview (qualifier breaks + changed-line format diffs using the current repo's `codeformat.xml` / `.idea/eclipseCodeFormatter.xml`) | Whole changed files (breaks) + changed lines (format diffs) | Changed files (when Eclipse Formatter JAR is available) |

For an audit of an existing commit's log/exception messages alone, run `check_java_log_initials.py --commit <commit>`. If a check flags an existing line outside an approved edit, show the line before asking to include it.
