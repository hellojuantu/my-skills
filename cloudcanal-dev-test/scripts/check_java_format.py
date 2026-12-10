#!/usr/bin/env python3
"""Review Java formatting and coding style in the working tree or check changes committed for a PR."""

import argparse
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from check_java_call_wrap import git, java_diff_lines, pr_java_diff, pr_violations
from check_java_log_initials import error_log_style_violations, lowercase_initials, message_finding
from check_java_qualifier_wrap import report_qualifier_wraps


BLOCK_GAP_MESSAGES = {
    "if-gap": "Insert a blank line between these if blocks.",
    "return-gap": "Insert a blank line before this statement to separate it from the preceding early-return if block.",
    "guard-gap": "Insert a blank line before this statement to separate it from the preceding early-exit if block.",
    "if-loop-gap": "Insert a blank line before this loop after the preceding if block.",
    "if-else-gap": "Insert a blank line before this statement to separate it from the preceding if/else block.",
    "loop-block-gap": "Insert a blank line between these control blocks.",
    "try-gap": "Insert a blank line before this statement to separate it from the preceding try block.",
    "loop-gap": "Insert a blank line before the loop after this multiline call.",
}

MAIN_ONLY_BLOCK_GAPS = {"if-else-gap", "try-gap"}
FIELD_RULES = {"static-field", "field"}
IDIOM_RULES = {"var-local", "empty-catch", "diamond", "debug-output"}
TEAM_RULES = {"sneaky-throws", "final-class", "public-class", "log-error-throwable", "negated-helper", "start-cleanup", "test-resource-path", "inverted-boolean", "resolve-name"}
XML_MARKUP = re.compile(r"<!\[CDATA\[.*?\]\]>|<!--.*?-->|<(?:[^>\"']|\"[^\"]*\"|'[^']*')*>", re.S)
SQL_COMPARISON = re.compile(r"&lt;|&gt;|>")
IMPORT_RULES = {"unused-import", "import-order", "import-gap"}


def is_main_java(path):
    return "/src/main/java/" in "/" + path


def is_test_java(path):
    return "/src/test/" in "/" + path


def changed_java_files(repo):
    diff_args = ("--name-only", "--diff-filter=d", "-z", "--", "*.java")
    staged = git(repo, "diff", "--cached", *diff_args).split("\0")
    unstaged = git(repo, "diff", *diff_args).split("\0")
    untracked = git(repo, "ls-files", "--others", "--exclude-standard", "-z", "--", "*.java").split("\0")
    return sorted({path for path in staged + unstaged + untracked if path.endswith(".java") and (repo / path).is_file()})


def report_check(label, command, repo):
    result = subprocess.run(command, cwd=repo, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    print(f"{label} {'failed' if result.returncode else 'passed'}")
    if result.stdout:
        print(result.stdout.rstrip())
    return result.returncode != 0


def pr_message_findings(sources, additions):
    for path, source in sources.items():
        if path not in additions:
            continue
        for offset, (word, kind) in lowercase_initials(source):
            line = source.count("\n", 0, offset) + 1
            if line in additions[path]:
                yield message_finding(path, line, word, kind)


def error_log_findings(sources, additions):
    for path, source in sources.items():
        if not is_main_java(path) or path not in additions:
            continue
        changed = additions[path]
        for offset, detail in error_log_style_violations(source):
            line = source.count("\n", 0, offset) + 1
            if line in changed:
                yield f"{path}:{line}: {detail}"


def java_layout(sources):
    if not sources:
        return
    with TemporaryDirectory() as directory:
        snapshots = {}
        for index, (path, source) in enumerate(sources.items()):
            snapshot = Path(directory) / f"{index}.java"
            snapshot.write_text(source, encoding="utf-8")
            snapshots[snapshot] = path

        runner = Path(__file__).with_name("CheckJavaLayout.java")
        try:
            result = subprocess.run(["java", str(runner), *snapshots], capture_output=True, text=True)
        except FileNotFoundError as error:
            raise RuntimeError("The Java layout check requires JDK 17 or newer on PATH.") from error
        if result.returncode:
            message = result.stderr.strip() or "Could not parse Java source."
            for snapshot, path in snapshots.items():
                message = message.replace(str(snapshot), path)
            raise RuntimeError(message)

        by_name = {snapshot.name: path for snapshot, path in snapshots.items()}
        for row in result.stdout.splitlines():
            parts = row.split(":")
            name, rule = parts[0], parts[1]
            if rule in FIELD_RULES:
                bounds = tuple(map(int, parts[2:6]))
                detail = (parts[6], parts[7])
            elif rule in BLOCK_GAP_MESSAGES or rule == "import-gap":
                bounds = tuple(map(int, parts[2:6]))
                detail = None
            elif rule in {"brace", "var-local", "unused-import", "import-order", "debug-output"} | TEAM_RULES:
                bounds = tuple(map(int, parts[2:4]))
                detail = ":".join(parts[4:])
            else:
                bounds = tuple(map(int, parts[2:4]))
                detail = None
            yield by_name[name], rule, bounds, detail


def changed_region(first, last, additions, deleted_gaps):
    return any(first <= line <= last for line in additions) or any(first <= gap < last for gap in deleted_gaps)


def field_gap_ok(lines, left_last, right_first):
    between = lines[left_last:right_first - 1]
    blanks = [line for line in between if not line.strip()]
    has_comment = any(line.strip() for line in between)
    return bool(blanks) if has_comment else len(blanks) == 1


def normalized_span(lines, first, last):
    return "".join("".join(lines[first - 1:last]).split())


def baseline_layout_state(before_sources):
    """Collect pre-existing tight field pairs (with normalized text) and unused imports from baseline sources."""
    tight_fields = {}
    unused_imports = {}
    if not before_sources:
        return tight_fields, unused_imports
    before_lines = {path: source.split("\n") for path, source in before_sources.items()}
    try:
        entries = list(java_layout(before_sources))
    except RuntimeError:
        return tight_fields, unused_imports
    for path, rule, bounds, detail in entries:
        if rule in FIELD_RULES:
            left_first, left_last, right_first, right_last = bounds
            if not field_gap_ok(before_lines[path], left_last, right_first):
                signature = (
                    detail,
                    normalized_span(before_lines[path], left_first, left_last),
                    normalized_span(before_lines[path], right_first, right_last),
                )
                tight_fields.setdefault(path, set()).add(signature)
        elif rule == "unused-import":
            unused_imports.setdefault(path, set()).add(detail)
    return tight_fields, unused_imports


def layout_findings(sources, additions, deleted_gaps, before_sources=None, *, pr_mode=False):
    lines = {path: source.split("\n") for path, source in sources.items()}
    entries = list(java_layout(sources))

    # Only parse baseline files that actually have a candidate field-spacing or unused-import finding.
    need_baseline = set()
    if before_sources:
        for path, rule, bounds, _ in entries:
            if path not in before_sources:
                continue
            if rule in FIELD_RULES and not is_test_java(path):
                _, left_last, right_first, _ = bounds
                if not field_gap_ok(lines[path], left_last, right_first):
                    need_baseline.add(path)
            elif rule == "unused-import":
                need_baseline.add(path)
    tight_before, unused_before = baseline_layout_state(
        {path: before_sources[path] for path in need_baseline} if need_baseline else {}
    )

    for path, rule, bounds, detail in entries:
        changed = additions.get(path, ())
        deleted = deleted_gaps.get(path, ())

        if rule == "brace":
            first, last = bounds
            if changed_region(first, last, changed, deleted):
                yield rule, f"{path}:{first}: Add braces around this {detail} body."
            continue

        if rule == "var-local":
            first, last = bounds
            if is_main_java(path) and changed_region(first, last, changed, deleted):
                yield rule, f"{path}:{first}: Replace 'var' with the explicit type for local '{detail}'."
            continue

        if rule in TEAM_RULES:
            first, last = bounds
            in_scope = rule != "start-cleanup" or "/worker/" in "/" + path
            if rule == "test-resource-path":
                in_scope = is_test_java(path)
            if in_scope and changed_region(first, last, changed, deleted):
                yield rule, f"{path}:{first}: {detail}"
            continue

        if rule == "empty-catch":
            first, last = bounds
            if changed_region(first, last, changed, deleted):
                yield rule, f"{path}:{first}: Add an explanatory comment (e.g. // ignore) or handle the exception in this empty catch block."
            continue

        if rule == "diamond":
            first, last = bounds
            if changed_region(first, last, changed, deleted):
                yield rule, f"{path}:{first}: Use the diamond operator '<>' instead of repeating explicit type arguments."
            continue

        if rule == "debug-output":
            first, last = bounds
            if is_main_java(path) and changed_region(first, last, changed, deleted):
                yield rule, f"{path}:{first}: Replace '{detail}' with the logger in production code."
            continue

        if rule == "unused-import":
            first, last = bounds
            if detail not in unused_before.get(path, ()) or changed_region(first, last, changed, deleted):
                yield rule, f"{path}:{first}: Remove unused import '{detail}'."
            continue

        if rule == "import-order":
            first, last = bounds
            if changed_region(first, last, changed, deleted):
                yield rule, f"{path}:{first}: Place import '{detail}' in canonical group order (static, java, javax, org, com, other)."
            continue

        if rule == "import-gap":
            left_first, left_last, right_first, right_last = bounds
            blanks = {line for line in range(left_last + 1, right_first) if not lines[path][line - 1].strip()}
            if blanks:
                continue
            if (changed_region(left_first, left_last, changed, deleted)
                    or changed_region(right_first, right_last, changed, deleted)
                    or any(left_last < line < right_first for line in changed)
                    or any(left_last <= gap < right_first for gap in deleted)):
                yield rule, f"{path}:{right_first}: Insert a blank line between different import groups."
            continue

        if rule in FIELD_RULES:
            if pr_mode and not is_main_java(path):
                continue
            if not pr_mode and is_test_java(path):
                continue
            left_first, left_last, right_first, right_last = bounds
            if field_gap_ok(lines[path], left_last, right_first):
                continue
            current_sig = (
                detail,
                normalized_span(lines[path], left_first, left_last),
                normalized_span(lines[path], right_first, right_last),
            )
            if current_sig in tight_before.get(path, ()):
                continue
            statements_changed = (changed_region(left_first, left_last, changed, deleted)
                                  or changed_region(right_first, right_last, changed, deleted))
            separator_changed = (any(left_last < line < right_first for line in changed)
                                 or any(left_last <= gap < right_first for gap in deleted))
            if statements_changed or separator_changed:
                noun = "static final field" if rule == "static-field" else "field"
                blanks = [line for line in lines[path][left_last:right_first - 1] if not line.strip()]
                if not pr_mode and not blanks:
                    yield rule, f"{path}:{right_first}: Insert a blank line before this {noun}."
                else:
                    yield rule, f"{path}:{right_first}: Use exactly one blank line before this {noun}."
            continue

        if rule in BLOCK_GAP_MESSAGES:
            if rule in MAIN_ONLY_BLOCK_GAPS and not is_main_java(path):
                continue
            left_first, left_last, right_first, right_last = bounds
            blanks = {line for line in range(left_last + 1, right_first) if not lines[path][line - 1].strip()}
            if blanks:
                continue
            statements_changed = (changed_region(left_first, left_last, changed, deleted)
                                  or changed_region(right_first, right_last, changed, deleted))
            separator_changed = (any(left_last < line < right_first for line in changed)
                                 or any(left_last <= gap < right_first for gap in deleted))
            if statements_changed or separator_changed:
                yield rule, f"{path}:{right_first}: {BLOCK_GAP_MESSAGES[rule]}"


def report_findings(label, findings):
    print(f"{label} {'failed' if findings else 'passed'}")
    for finding in findings:
        print(finding)
    return bool(findings)


def report_layout_sections(layout):
    sections = (
        (TEAM_RULES, "Team rules"),
        ({"brace"}, "Control braces"),
        (FIELD_RULES, "Field spacing"),
        (BLOCK_GAP_MESSAGES, "Block spacing"),
        (IDIOM_RULES, "Java style idioms"),
        (IMPORT_RULES, "Java imports"),
    )
    failed = False
    for rules, label in sections:
        section_findings = [finding for category, finding in layout if category in rules]
        failed = report_findings(label, section_findings) or failed
    return failed


def check_parameters(repo, runner_args, additions, deleted_gaps):
    runner = Path(__file__).with_name("CheckJavaParameters.java")
    result = subprocess.run(["java", str(runner), "--pr-candidates", *runner_args],
                            cwd=repo, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "Could not check Java method parameters.")

    fields = result.stdout.split("\0")
    errors = []
    warnings = []
    for index in range(0, len(fields) - 1, 7):
        path, first, last, line, method, parameter, private = fields[index:index + 7]
        if not changed_region(int(first), int(last), additions.get(path, ()), deleted_gaps.get(path, ())):
            continue
        location = f"{path}:{line}: {method}:"
        if private == "true":
            errors.append(f"{location} remove unused parameter '{parameter}' from the signature and callers, "
                          "or use it in the operation that needs it.")
        else:
            warnings.append(f"Warning: {location} unused parameter '{parameter}'. "
                            "Check the signature's contract before removing it.")
    failed = report_findings("Private method parameters", errors)
    for warning in warnings:
        print(warning)
    return failed


def git_show_map(repo, ref, paths):
    tracked = set(git(repo, "ls-tree", "-r", "--name-only", "-z", ref, "--", *paths).split("\0")) if paths else set()
    return {path: git(repo, "show", f"{ref}:{path}") for path in paths if path in tracked}


def check_pr_format(repo, base, head):
    revision_range, head_commit, diff = pr_java_diff(repo, base, head)
    base_commit = revision_range.split("..", 1)[0]
    additions, deleted_gaps = java_diff_lines(diff)
    changed_paths = sorted(additions.keys() | deleted_gaps.keys())
    sources = {path: git(repo, "show", f"{head_commit}:{path}") for path in changed_paths}

    print(f"Changed Java files ({len(sources)})")
    for path in sources:
        print(f"  {path}")
    whitespace = report_check("Java diff whitespace", ["git", "diff", "--check", revision_range, "--", "*.java"], repo)
    mappers = report_mapper_comparisons(*pr_mapper_state(repo, revision_range, head_commit))
    if not sources:
        return int(whitespace or mappers)

    wrapping_findings = pr_violations(repo, base, head)
    wrapping = report_findings("Wrapped calls", wrapping_findings)

    messages = list(pr_message_findings(sources, additions))
    msg_failed = report_findings("Log and exception initials", messages)
    err_logs = report_findings("Error log format", list(error_log_findings(sources, additions)))

    before_sources = git_show_map(repo, base_commit, changed_paths)
    layout = list(layout_findings(sources, additions, deleted_gaps, before_sources=before_sources, pr_mode=True))
    layout_failed = report_layout_sections(layout)

    parameters = check_parameters(repo, ["--between", base_commit, head_commit], additions, deleted_gaps)
    preview = report_qualifier_wraps(repo, changed_paths, additions=additions, sources=sources, require_tool=False)
    return int(whitespace or mappers or wrapping or msg_failed or err_logs or layout_failed or parameters or preview)


def mapper_comparison_lines(source):
    """Return lines with SQL comparison operators written outside CDATA in a MyBatis mapper."""
    if "<mapper" not in source:
        return set()
    spans = []
    position = 0
    for markup in XML_MARKUP.finditer(source):
        spans.append((position, markup.start()))
        position = markup.end()
    spans.append((position, len(source)))
    return {source.count("\n", 0, match.start()) + 1 for start, end in spans for match in SQL_COMPARISON.finditer(source, start, end)}


def report_mapper_comparisons(sources, additions):
    findings = []
    for path, source in sorted(sources.items()):
        for line in sorted(mapper_comparison_lines(source) & set(additions.get(path, ()))):
            findings.append(f"{path}:{line}: Write this SQL comparison inside <![CDATA[ ... ]]>.")
    return report_findings("MyBatis SQL comparisons", findings)


def worktree_mapper_state(repo):
    diff = git(repo, "diff", "--unified=0", "--no-color", "--no-ext-diff", "--no-textconv",
               "--src-prefix=a/", "--dst-prefix=b/", "HEAD", "--", "*.xml")
    additions, _ = java_diff_lines(diff, ".xml")
    untracked = {path for path in git(repo, "ls-files", "--others", "--exclude-standard", "-z", "--", "*.xml").split("\0") if path}
    paths = {path for path in additions.keys() | untracked if (repo / path).is_file()}
    sources = {path: (repo / path).read_text(encoding="utf-8", errors="replace") for path in paths}
    for path in untracked & paths:
        additions[path] = range(1, sources[path].count("\n") + 2)
    return sources, additions


def pr_mapper_state(repo, revision_range, head_commit):
    diff = git(repo, "diff", "--unified=0", "--no-color", "--no-ext-diff", "--no-textconv",
               "--src-prefix=a/", "--dst-prefix=b/", revision_range, "--", "*.xml")
    additions, _ = java_diff_lines(diff, ".xml")
    return {path: git(repo, "show", f"{head_commit}:{path}") for path in additions}, additions


def worktree_diff_state(repo, files):
    diff = git(repo, "diff", "--unified=0", "--no-color", "--no-ext-diff", "--no-textconv",
               "--src-prefix=a/", "--dst-prefix=b/", "HEAD", "--", "*.java")
    additions, deleted_gaps = java_diff_lines(diff)
    untracked = set(git(repo, "ls-files", "--others", "--exclude-standard", "-z", "--", "*.java").split("\0"))
    candidates = additions.keys() | deleted_gaps.keys() | untracked
    sources = {path: (repo / path).read_text(encoding="utf-8") for path in files if path in candidates}
    for path in untracked & sources.keys():
        additions[path] = range(1, sources[path].count("\n") + 2)
    return sources, additions, deleted_gaps


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--base", help="Check committed Java changes from the merge base with this ref.")
    parser.add_argument("--head", help="With --base, check this commit instead of HEAD.")
    args = parser.parse_args()
    if args.head is not None and args.base is None:
        parser.error("--head requires --base")
    repo = Path(git(args.repo, "rev-parse", "--show-toplevel").strip())
    if args.base is not None:
        try:
            return check_pr_format(repo, args.base, args.head or "HEAD")
        except RuntimeError as error:
            print(error, file=sys.stderr)
            return 2

    scripts = Path(__file__).resolve().parent
    files = changed_java_files(repo)

    print(f"Changed Java files ({len(files)})")
    for path in files:
        print(f"  {path}")
    mappers = report_mapper_comparisons(*worktree_mapper_state(repo))
    if not files:
        return int(mappers)

    whitespace = report_check("Java diff whitespace", ["git", "diff", "--check", "HEAD", "--", "*.java"], repo)
    wrapping = report_check("Wrapped calls", [sys.executable, str(scripts / "check_java_call_wrap.py")], repo)
    messages = report_check(
        "Log and exception initials",
        [sys.executable, str(scripts / "check_java_log_initials.py"), "--whole-files", *files],
        repo,
    )

    try:
        sources, additions, deleted_gaps = worktree_diff_state(repo, files)
        err_logs = report_findings("Error log format", list(error_log_findings(sources, additions)))
        before_sources = git_show_map(repo, "HEAD", sorted(sources))
        layout = list(layout_findings(sources, additions, deleted_gaps, before_sources=before_sources))
        layout_failed = report_layout_sections(layout)
        parameters = check_parameters(repo, ["--worktree"], additions, deleted_gaps)
    except RuntimeError as error:
        print(error, file=sys.stderr)
        return 2

    preview = report_qualifier_wraps(repo, files, additions=additions, require_tool=False)
    return int(whitespace or mappers or wrapping or messages or err_logs or layout_failed or parameters or preview)


if __name__ == "__main__":
    raise SystemExit(main())
