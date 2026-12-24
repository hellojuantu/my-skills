#!/usr/bin/env python3
"""Lint Java and MyBatis XML. Default: whole changed files, including untracked files."""

import argparse
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
from tempfile import TemporaryDirectory

from check_handbook import mysql_findings, xml_findings
from check_java_call_wrap import JAVA_LEXEME, violations_in_sources
from check_java_inspections import inspect_project, inspection_findings, report_inspections
from check_java_qualifier_wrap import format_snapshots, print_format_diff, report_qualifier_wraps
from check_mybatis import mapper_comparison_lines, mapper_findings
from git_diff import git, java_diff_lines, pr_range


BLOCK_GAP_MESSAGES = {
    "if-gap": "Insert a blank line between these if blocks.",
    "return-gap": "Insert a blank line before this statement to separate it from the preceding early-return if block.",
    "guard-gap": "Insert a blank line before this statement to separate it from the preceding early-exit if block.",
    "try-gap": "Insert a blank line before this statement to separate it from the preceding try block.",
    "block-gap": "Insert a blank line after this control block.",
    "multiline-gap": "Insert a blank line after this multiline statement.",
    "loop-gap": "Insert a blank line before the loop after this multiline call.",
}

FIELD_RULES = {"static-field", "field"}
IDIOM_RULES = {"var-local", "empty-catch", "diamond", "debug-output"}
MAIN_RULES = {
    "finally-return", "floating-suffix", "array-declaration", "fixed-list-mutation",
    "java-sql", "nested-model", "json-body", "raw-request-body", "action-dispatch-endpoint",
    "static-object-mapper", "service-test-hook", "scattered-guards", "boolean-flag-overload", "long-method",
    "mapper-param", "validate-fo", "long-suffix", "resource-field", "method-access",
}
TEST_SUGGESTIONS = {"test-calls-test", "test-order"}
SUGGESTIONS = TEST_SUGGESTIONS | {
    "abstract-contract", "log-json", "overload-order", "bean-copy", "logging-facade",
    "tab-indent", "comment-space", "keyword-space", "comma-space",
    "missing-override", "thread-local-field", "jdbc-time-field", "timer-thread", "deprecated-call", "static-via-instance",
    "current-millis", "thread-local-cleanup", "lock-cleanup", "to-array-cast", "fixed-list-change", "immutable-mutation",
    "package-name", "identifier-name", "type-name", "member-name", "constant-name", "abstract-name",
    "exception-name", "test-location", "interface-modifier", "enum-constructor-private", "method-length", "model-boolean-name",
    "model-primitive", "model-default",
    "equals-hash-code", "split-index", "enum-field", "direct-thread", "log-concatenation",
    "switch-fallthrough", "condition-assignment", "boxed-equality", "floating-equality", "decimal-equality", "decimal-constructor",
    "week-year", "collection-size", "map-merge", "foreach-mutation", "executor-factory",
    "shared-date-format", "repeated-pattern",
    "logger-lombok", "field-final", "unused-private-field", "constructor-lombok", "json-key", "json-tree-api",
    "string-enum", "complex-condition",
    "nested-condition-call", "compound-comparison", "argument-conversion", "mixed-logic", "deep-nesting",
}
TEAM_RULES = {
    "interface-public", "constructor-access", "test-helper-access", "mapper-method-body",
    "sneaky-throws", "final-class", "public-class", "log-error-throwable", "negated-helper",
    "start-cleanup", "test-resource-path", "inverted-boolean", "resolve-name",
    "complex-argument", "mixed-arguments", "complex-ternary", "boolean-flags", "empty-interface-default",
}
IMPORT_RULES = {"unused-import", "import-order", "import-gap"}
MESSAGE_RULES = {"message-initial", "error-log-format"}


def is_main_java(path):
    return "/src/main/java/" in "/" + path


def is_sdk_java(path):
    return "/sdk/" in "/" + path


def is_test_java(path):
    return "/src/test/" in "/" + path


def changed_files(repo, suffix, paths):
    diff_args = ("--name-only", "--diff-filter=d", "-z", "--", *paths)
    staged = git(repo, "diff", "--cached", *diff_args).split("\0")
    unstaged = git(repo, "diff", *diff_args).split("\0")
    untracked = git(repo, "ls-files", "--others", "--exclude-standard", "-z", "--", *paths).split("\0")
    return sorted({path for path in staged + unstaged + untracked if path.endswith(suffix) and (repo / path).is_file()})


def report_check(label, command, repo):
    result = subprocess.run(command, cwd=repo, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    print(f"{label} {'failed' if result.returncode else 'passed'}")
    if result.stdout:
        print(result.stdout.rstrip())
    return result.returncode != 0


def compiled_java_classpath(cache_prefix, sources, main_class):
    if not sources:
        raise RuntimeError(f"Missing Java checker sources for {main_class}.")
    digest = hashlib.sha256()
    for path in sources:
        digest.update(path.name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    cache_dir = Path(tempfile.gettempdir()) / f"{cache_prefix}-{digest.hexdigest()[:16]}"
    if (cache_dir / f"{main_class}.class").is_file():
        return cache_dir
    staging = Path(tempfile.mkdtemp(prefix=f"{cache_prefix}-build-", dir=cache_dir.parent))
    try:
        try:
            result = subprocess.run(["javac", "-d", str(staging), *map(str, sources)], capture_output=True, text=True)
        except FileNotFoundError as error:
            raise RuntimeError("The Java checker requires JDK 17 or newer on PATH.") from error
        if result.returncode:
            raise RuntimeError(result.stderr.strip() or f"Could not compile {main_class}.")
        try:
            os.replace(staging, cache_dir)
        except OSError:
            if not (cache_dir / f"{main_class}.class").is_file():
                raise
            shutil.rmtree(staging, ignore_errors=True)
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return cache_dir


def java_layout(sources, *, resolve_types=True):
    if not sources:
        return
    layout_sources = sorted(Path(__file__).with_name("java").glob("layout/*.java"))
    classpath = compiled_java_classpath("java-format-layout", layout_sources, "CheckJavaLayout")
    with TemporaryDirectory() as directory:
        snapshots = {}
        for index, (path, source) in enumerate(sources.items()):
            snapshot = Path(directory) / f"{index}.java"
            snapshot.write_text(source, encoding="utf-8")
            snapshots[snapshot] = path

        try:
            options = ["--types"] if resolve_types and any(is_main_java(p) or is_test_java(p) for p in sources) else []
            result = subprocess.run(["java", "-cp", str(classpath), "CheckJavaLayout", *options, *map(str, snapshots)], capture_output=True, text=True)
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
            elif rule in {"brace", "var-local", "unused-import", "import-order", "debug-output"} | TEAM_RULES | MAIN_RULES | SUGGESTIONS | MESSAGE_RULES:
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
        entries = list(java_layout(before_sources, resolve_types=False))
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


def gap_adjustment(lines, left_last, right_first):
    between = lines[left_last:right_first - 1]
    if all(line.strip() for line in between):
        return 1
    if len(between) > 1 and not any(line.strip() for line in between):
        return 1 - len(between)
    return 0


def insert_statement_gap(parts, left_last, right_first):
    end = parts[left_last - 1]
    newline = "\r\n" if end.endswith("\r\n") else "\n"
    if "/*" in end:
        region = "".join(parts[left_last - 1:right_first])
        for token in JAVA_LEXEME.finditer(region):
            if token.start() >= len(end):
                break
            if not token[0].startswith("/*") or token.end() <= len(end):
                continue
            if token.end() > len(region) - len(parts[right_first - 1]):
                # Both statements share the comment. Move it intact with the next statement.
                indent = end[:len(end) - len(end.lstrip())]
                parts[left_last - 1] = end[:token.start()].rstrip() + newline * 2 + indent + end[token.start():]
            else:
                parts[right_first - 1] = newline + parts[right_first - 1]
            return
    parts[left_last - 1] += newline


def space_statements(previews):
    lines = {path: text.splitlines(keepends=True) for path, text in previews.items()}
    for path, rule, bounds, _ in java_layout(previews, resolve_types=False):
        if rule not in BLOCK_GAP_MESSAGES:
            continue
        _, left_last, right_first, _ = bounds
        parts = lines[path]
        adjustment = gap_adjustment(parts, left_last, right_first)
        # Keep original line indices stable for nested blocks.
        if adjustment > 0 and left_last < right_first:
            insert_statement_gap(parts, left_last, right_first)
        elif adjustment < 0:
            for i in range(left_last + 1, right_first - 1):
                parts[i] = ""
    return {path: "".join(parts) for path, parts in lines.items()}


def report_format_preview(repo, files):
    sources = {path: (repo / path).read_bytes().decode("utf-8") for path in files}
    # A formatter can collapse existing calls or wrap new ones. Preserve both boundaries.
    _, label, previews = format_snapshots(repo, space_statements(sources), preserve_calls=True)
    spaced = space_statements(previews)
    print(f"Read-only Eclipse formatter preview ({label}) with statement spacing")
    print_format_diff(sources, spaced)


def token_spacing(source, changed):
    line = 1
    offset = 0
    previous = ""
    seen = set()
    for token in JAVA_LEXEME.finditer(source):
        gap = source[offset:token.start()]
        line += gap.count("\n")
        value = token[0]
        if line in changed:
            if "\t" in gap.rsplit("\n", 1)[-1] and (line, "tab") not in seen:
                seen.add((line, "tab"))
                yield line, "tab-indent", "Use spaces instead of tabs between Java tokens."
            if value.startswith("//") and value[2:].strip() and not value.startswith(("///", "//noinspection", "//region", "//endregion")):
                if not value.startswith("// ") or value[3].isspace():
                    yield line, "comment-space", "Use a single space after // before the comment text."
            if not gap and value == "(" and previous in {"if", "for", "switch", "while", "catch"}:
                yield line, "keyword-space", "Separate the control keyword and opening parenthesis."
            if not gap and previous == "," and value != "}" and (line, "comma") not in seen:
                seen.add((line, "comma"))
                yield line, "comma-space", "Separate comma-delimited items with a space or line break."
        line += value.count("\n")
        offset = token.end()
        previous = value


def layout_findings(sources, additions, deleted_gaps, before_sources=None, *, pr_mode=False, inspections=()):
    lines = {path: source.split("\n") for path, source in sources.items()}
    entries = list(java_layout(sources))
    for path, source in sources.items():
        if is_main_java(path):
            for line, rule, detail in token_spacing(source, additions.get(path, ())):
                yield rule, f"{path}:{line}: {detail}"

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

        if rule == "message-initial":
            first, last = bounds
            if first in changed:
                yield rule, f"{path}:{first}: {detail}"
            continue

        if rule == "error-log-format":
            first, last = bounds
            if is_main_java(path) and first in changed:
                yield rule, f"{path}:{first}: {detail}"
            continue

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

        if rule in MAIN_RULES or rule in SUGGESTIONS:
            first, last = bounds
            if rule == "static-object-mapper" and is_sdk_java(path):
                continue
            in_scope = is_test_java(path) if rule in TEST_SUGGESTIONS else is_main_java(path)
            if in_scope and changed_region(first, last, changed, deleted):
                if rule == "field-final":
                    if (f"{path}:{first}:", "FieldMayBeFinal", detail) in inspections:
                        continue
                    detail = f"Field '{detail}' may be final. Check framework writes before changing it."
                yield rule, f"{path}:{first}: {detail}"
            continue

        if rule in TEAM_RULES:
            first, last = bounds
            in_scope = rule not in {"test-resource-path", "test-helper-access"} or is_test_java(path)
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
            left_first, left_last, right_first, right_last = bounds
            adjustment = gap_adjustment(lines[path], left_last, right_first)
            if not adjustment:
                continue
            statements_changed = (changed_region(left_first, left_last, changed, deleted)
                                  or changed_region(right_first, right_last, changed, deleted))
            separator_changed = (any(left_last < line < right_first for line in changed)
                                 or any(left_last <= gap < right_first for gap in deleted))
            if statements_changed or separator_changed:
                message = BLOCK_GAP_MESSAGES[rule] if adjustment > 0 else "Keep exactly one blank line between statements."
                yield rule, f"{path}:{right_first}: {message}"


def report_findings(label, findings):
    print(f"{label} {'failed' if findings else 'passed'}")
    for finding in findings:
        print(finding)
    return bool(findings)


def report_layout_sections(layout):
    sections = (
        ({"message-initial"}, "Log and exception initials"),
        ({"error-log-format"}, "Error log format"),
        (TEAM_RULES | MAIN_RULES, "Team rules"),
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
    for rule, finding in layout:
        if rule in SUGGESTIONS:
            print(f"Warning: {finding} [{rule}]")
    return failed


def check_parameters(repo, runner_args, additions, deleted_gaps):
    runner = Path(__file__).with_name("java") / "parameters" / "CheckJavaParameters.java"
    classpath = compiled_java_classpath("java-format-params", [runner], "CheckJavaParameters")
    result = subprocess.run(["java", "-cp", str(classpath), "CheckJavaParameters", "--pr-candidates", *runner_args],
                            cwd=repo, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "Could not check Java method parameters.")

    fields = result.stdout.split("\0")
    errors = []
    warnings = []
    for index in range(0, len(fields) - 1, 7):
        path, first, last, line, method, parameter, private = fields[index:index + 7]
        if not parameter:
            warnings.append(f"Warning: {path}:{line}: {method}: return value is never used")
            continue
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


def mapper_problems(repo, base, tip, xml, single_table):
    previous = git_show_map(repo, base, sorted(xml.sources)) if base else {}
    for path, source in xml.sources.items():
        def read_owner(name):
            if not name.isidentifier():
                return ""
            peer = Path(path).with_name(name + ".xml")
            if str(peer) in xml.sources:
                return xml.sources[str(peer)]
            if tip is None:
                target = repo / peer
                return target.read_text(encoding="utf-8") if target.is_file() and not target.is_symlink() else ""
            if tip == "":
                return git(repo, "show", f":{peer}") if git(repo, "ls-files", "--", str(peer)) else ""
            return git_show_map(repo, tip, [str(peer)]).get(str(peer), "")

        for line, message in mapper_findings(source, xml.additions.get(path, ()), xml.deleted_gaps.get(path, ()),
                                             single_table, previous=previous.get(path, ""), read_owner=read_owner):
            yield f"{path}:{line}: {message}"


def report_mapper_comparisons(sources, additions):
    findings = []
    for path, source in sorted(sources.items()):
        for line in sorted(mapper_comparison_lines(source) & set(additions.get(path, ()))):
            findings.append(f"{path}:{line}: Write this SQL comparison inside <![CDATA[ ... ]]>.")
    return report_findings("MyBatis SQL comparisons", findings)


@dataclass
class Changes:
    sources: dict
    additions: dict
    deleted_gaps: dict
    patch: str


def read_worktree(repo, suffix, paths, *, changed_only=False):
    if changed_only:
        names = changed_files(repo, suffix, paths)
    else:
        names = git(repo, "ls-files", "--cached", "--others", "--exclude-standard", "-z", "--", *paths).split("\0")
    sources = {}
    for name in sorted(set(names)):
        path = repo / name
        if name.endswith(suffix) and path.is_file() and path.resolve() == path:
            sources[name] = path.read_text(encoding="utf-8", errors="replace")
    lines = {name: range(1, len(source.splitlines()) + 1) for name, source in sources.items()}
    return Changes(sources, lines, {}, "")


def worktree_whitespace(sources):
    for path, source in sources.items():
        lines = source.splitlines()
        for number, line in enumerate(lines, 1):
            if line.endswith((" ", "\t")):
                yield f"{path}:{number}: trailing whitespace."
            if " \t" in line[:len(line) - len(line.lstrip(" \t"))]:
                yield f"{path}:{number}: space before tab in indent."
        if lines and not lines[-1].strip():
            yield f"{path}:{len(lines)}: blank line at EOF."


def source_patch(repo, revision, paths):
    return git(repo, "diff", "--unified=0", "--no-color", "--no-ext-diff", "--no-textconv",
               "--find-renames", "--src-prefix=a/", "--dst-prefix=b/", *revision, "--", *paths)


def read_changes(repo, revision, tip, suffix, paths):
    patch = source_patch(repo, revision, paths)
    additions, gaps = java_diff_lines(patch, suffix)
    candidates = additions.keys() | gaps.keys()
    if tip is None:
        untracked = set(git(repo, "ls-files", "--others", "--exclude-standard", "-z", "--", *paths).split("\0"))
        sources = {path: (repo / path).read_text(encoding="utf-8", errors="replace")
                   for path in sorted(candidates | untracked)
                   if path.endswith(suffix) and (repo / path).is_file() and not (repo / path).is_symlink()}
        for path in untracked & sources.keys():
            additions[path] = range(1, sources[path].count("\n") + 2)
    else:
        # An empty tip reads :path from the index, even for a partially staged file.
        sources = {path: git(repo, "show", f"{tip}:{path}") for path in sorted(candidates)}
    return Changes(sources, additions, gaps, patch)


def report_handbook(changes, checker):
    for path, source in changes.sources.items():
        changed = changes.additions.get(path, ())
        for line, rule, message in dict.fromkeys(checker(path, source)):
            if line in changed:
                print(f"Warning: {path}:{line}: {message} [{rule}]")


def excluded_paths(repo, tip, extra):
    name = ".java-format-ignore"
    config = repo / name
    if tip is None:
        content = config.read_text(encoding="utf-8") if config.is_file() and not config.is_symlink() else ""
    elif tip:
        content = git_show_map(repo, tip, [name]).get(name, "")
    else:
        content = git(repo, "show", ":" + name) if git(repo, "ls-files", "--", name) else ""

    entries = [line.strip() for line in content.splitlines() if line.strip() and not line.lstrip().startswith("#")]
    exclusions = []
    for entry in [*entries, *extra]:
        path = Path(entry)
        if path.is_absolute() or not path.parts or ".." in path.parts:
            raise ValueError(f"Expected a repository-relative exclusion: {entry}")
        exclusions.append(":(top,exclude,literal)" + path.as_posix())
    return exclusions


def check_changes(repo, args):
    whole = not (args.diff or args.staged or args.base)
    if whole:
        # Keep history for removed markers and mapper columns, never to suppress whole-file findings.
        base = None if args.all else (git(repo, "rev-parse", "--revs-only", "HEAD").strip() or None)
        tip, revision, runner = None, None, ["--all"]
    elif args.base:
        base, tip = pr_range(repo, args.base, args.head or "HEAD")
        revision = [f"{base}..{tip}"]
        runner = ["--between", base, tip]
    elif args.staged:
        has_head = subprocess.run(["git", "rev-parse", "--verify", "--quiet", "HEAD"], cwd=repo,
                                  stdout=subprocess.DEVNULL).returncode == 0
        base, tip = ("HEAD" if has_head else None), ""
        revision, runner = ["--cached"], []
    else:
        base, tip = "HEAD", None
        revision, runner = ["HEAD"], ["--worktree"]

    allowed = (".java", ".xml", ".sql") if args.mysql else (".java", ".xml")
    explicit_idea = args.idea_report or args.idea_profile
    if explicit_idea:
        allowed += (".gradle", ".gradle.kts")
    selected = []
    for name in args.file:
        path = (repo / name).resolve()
        if args.format_preview and path.suffix != ".java":
            raise ValueError(f"--format-preview requires a Java source: {name}")
        if not path.is_relative_to(repo) or not path.name.endswith(allowed):
            raise ValueError(f"Expected {', '.join(allowed)} inside {repo}: {name}")
        relative = path.relative_to(repo).as_posix()
        spec = ":(literal)" + relative
        if tip is None and not path.is_file():
            raise ValueError(f"File not found: {name}")
        if tip == "" and not git(repo, "ls-files", "--", spec):
            raise ValueError(f"File not in index: {name}")
        if tip and not git(repo, "ls-tree", "-r", "--name-only", tip, "--", spec):
            raise ValueError(f"File not found at {tip}: {name}")
        if whole and (repo / name).is_symlink():
            continue
        selected.append(relative)

    if args.format_preview:
        report_format_preview(repo, selected)
        return 0

    exclusions = excluded_paths(repo, tip, args.exclude)

    def paths_for(suffix):
        paths = [":(literal)" + path for path in selected if path.endswith(suffix)] if args.file else ["*" + suffix]
        return paths + exclusions if paths else []

    def scoped_changes(suffix, paths):
        if not whole:
            return read_changes(repo, revision, tip, suffix, paths)
        result = read_worktree(repo, suffix, paths, changed_only=not (args.all or selected))
        # A full-file check must still catch removal of existing call-wrap markers.
        if suffix == ".java" and base and result.sources:
            result.patch = source_patch(repo, [base], paths)
        return result

    java_paths = paths_for(".java")
    xml_paths = paths_for(".xml")
    changes = scoped_changes(".java", java_paths) if java_paths else None
    files = sorted(changes.sources) if changes else []
    label = "All Java files" if args.all else "Changed Java files"
    print(f"{label} ({len(files)})")
    for path in files:
        print(f"  {path}")
    failed = False
    inspection_lines = dict(changes.additions) if changes else {}
    if explicit_idea:
        for suffix in (".gradle", ".gradle.kts"):
            paths = paths_for(suffix)
            if paths:
                inspection_lines.update(scoped_changes(suffix, paths).additions)
    if args.mysql:
        sql_paths = paths_for(".sql")
        if sql_paths:
            sql = scoped_changes(".sql", sql_paths)
            inspection_lines.update(sql.additions)
            # PaySourceConventionTest enforces gmt_create/gmt_modified for the Pay schema.
            report_handbook(sql, lambda path, source: mysql_findings(source, pay=path == "docs/db/clougence_pay_current_schema.sql"))
    if xml_paths:
        xml = scoped_changes(".xml", xml_paths)
        if explicit_idea:
            inspection_lines.update(xml.additions)
        report_handbook(xml, xml_findings)
        failed = report_mapper_comparisons(xml.sources, xml.additions)
        problems = list(mapper_problems(repo, base, tip, xml, args.single_table))
        failed |= report_findings("MyBatis mapper conventions", problems)
    if not files and not inspection_lines and not explicit_idea:
        return int(failed)

    inspections = {}
    if args.no_idea:
        print("IDEA inspections skipped: --no-idea.")
    elif tip is not None:
        print("IDEA inspections skipped: staged and commit snapshots use source checks only.")
    elif not (args.idea_report or args.idea_profile):
        if (repo / ".idea").is_dir():
            args.idea_profile = Path(__file__).with_name("idea-default.xml")
        else:
            print("IDEA inspections skipped: no .idea project.")
    if args.idea_report:
        inspections = inspection_findings(repo, args.idea_report, inspection_lines)
    elif args.idea_profile:
        print(f"Running IDEA inspections with {args.idea_profile}", flush=True)
        try:
            inspections = inspect_project(repo, args.idea_profile, inspection_lines, mysql=args.mysql)
        except (RuntimeError, ValueError, OSError) as error:
            print(f"IDEA review incomplete: {error}", file=sys.stderr)
            inspections = None
    if files:
        if whole and not args.all and not selected:
            java_paths = [":(literal)" + path for path in files]
        sources = changes.sources
        additions = changes.additions
        if whole:
            failed |= report_findings("Java whitespace", list(worktree_whitespace(sources)))
        else:
            failed |= report_check("Java diff whitespace", ["git", "diff", "--check", *revision, "--", *java_paths], repo)
        failed |= report_findings("Wrapped calls", violations_in_sources(sources, changes.patch, additions))
        before = git_show_map(repo, base, sorted(sources)) if base and not whole else {}
        layout = list(layout_findings(sources, additions, changes.deleted_gaps, before_sources=before,
                                      pr_mode=tip is not None, inspections=inspections or {}))
        failed |= report_layout_sections(layout)
        failed |= check_parameters(repo, [*runner, "--", *java_paths], additions, changes.deleted_gaps)
        failed |= report_qualifier_wraps(repo, sources, additions, whole=whole)
    if inspections is None:
        return 2
    if args.idea_report or args.idea_profile:
        failed |= report_inspections(inspections, whole=whole)
    return int(failed)


def main():
    parser = argparse.ArgumentParser(
        prog="python3 " + shlex.quote(str(Path(__file__).absolute())),
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Examples
  %(prog)s --all --file src/Main.java
  %(prog)s --format-preview --file src/Main.java
  %(prog)s --base origin/main --exclude vendor

Requires Git, Python 3.10+ and JDK 17+. Exit codes: 0 passed (warnings allowed)
or preview produced, 1 failed checks, 2 incomplete review or invalid arguments.""")
    parser.add_argument("--repo", type=Path, default=Path.cwd(), help="Git repository (default: current directory).")
    scope = parser.add_argument_group(
        "Scope (choose one)",
        "Lint reads files without changing the index. Preserve partial staging when applying fixes."
    ).add_mutually_exclusive_group()
    scope.add_argument("--all", action="store_true",
                       help="Check every line of tracked and non-ignored untracked working-tree files. Skip deletions and symlinks.")
    scope.add_argument("--diff", action="store_true", help="Check changed lines against HEAD, including untracked files.")
    scope.add_argument("--staged", action="store_true", help="Lint only changes staged in the Git index.")
    scope.add_argument("--base", metavar="REF", help="Lint commits from the merge base with REF to HEAD or --head.")
    scope.add_argument("--format-preview", action="store_true",
                       help="Require Java --file paths. Show a read-only full Eclipse diff with spacing fixes. No lint or exclusions.")
    parser.add_argument("--head", metavar="REF", help="Override HEAD for --base only.")
    parser.add_argument("--file", action="append", default=[], metavar="PATH",
                        help="Select a file inside the repo by repo-relative or absolute path. Repeatable. In default mode, check the entire named file even if unchanged.")
    lint = parser.add_argument_group(
        "Lint filters",
        "Read .java-format-ignore at the repo root in the selected snapshot.\n"
        "One literal repo-relative path per line. No globs. Blank lines and # comments\n"
        "are ignored. Exclusions also apply to explicit --file paths during lint.")
    lint.add_argument("--exclude", action="append", default=[], metavar="PATH",
                      help="Skip an additional repo-relative file or directory. Repeatable.")
    lint.add_argument("--mysql", action="store_true", help="Check .sql files and use MySQL for live IDEA inspections. Source checks warn only.")
    lint.add_argument("--single-table", action="store_true", help="Reject JOINs and subqueries in all mappers (default: Pay only).")
    idea = parser.add_argument_group(
        "IDEA inspections (working tree only)",
        "Projects with .idea run idea-default.xml automatically for Java and --mysql SQL files.\n"
        "Explicit --idea-profile or --idea-report also checks XML and Gradle.\n"
        "--mysql overrides an inherited dialect for this run only. A conflicting project\n"
        "dialect returns 2. Existing reports keep their original dialect.\n"
        "Launcher order: IDEA_INSPECT, inspect.sh on PATH, then IntelliJ IDEA.app on macOS.\n"
        "In-scope IDEA errors fail lint. A missing or failed launcher returns 2 after\n"
        "source checks. Preview never runs IDEA.").add_mutually_exclusive_group()
    idea.add_argument("--no-idea", action="store_true", help="Skip IDEA for untrusted projects or source-only lint.")
    idea.add_argument("--idea-profile", type=Path, metavar="XML", help="Run IDEA with a custom inspection profile.")
    idea.add_argument("--idea-report", type=Path, metavar="PATH",
                      help="Read an XML report or directory from this working tree instead of launching IDEA.")
    parser.add_argument_group(
        "Eclipse formatter",
        "Profile order: .idea/eclipseCodeFormatter.xml, codeformat.xml, then\n"
        "../.idea/eclipseCodeFormatter.xml.\n"
        "Set CC_ECLIPSE_FORMATTER_JAR to override the JAR.\n"
        "If unavailable, lint skips formatting and --format-preview exits 2.")
    args = parser.parse_args()
    if args.format_preview:
        if not args.file:
            parser.error("--format-preview requires one or more Java --file paths")
        if args.exclude:
            parser.error("--exclude applies to lint only")
        if args.idea_report or args.idea_profile or args.single_table or args.mysql:
            parser.error("--format-preview cannot run inspections or mapper checks")
    if args.head is not None and args.base is None:
        parser.error("--head requires --base")
    if (args.idea_report or args.idea_profile) and (args.staged or args.base):
        parser.error("--idea-profile and --idea-report require working-tree lint")
    try:
        repo = Path(git(args.repo, "rev-parse", "--show-toplevel").strip()).resolve()
        return check_changes(repo, args)
    except (RuntimeError, ValueError, OSError) as error:
        print(error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
