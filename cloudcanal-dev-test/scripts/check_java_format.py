#!/usr/bin/env python3
"""Review Java formatting in the working tree or check changes committed for a PR."""

import argparse
from collections import Counter
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from check_java_call_wrap import git, java_diff_lines, pr_java_diff
from check_java_log_initials import lowercase_initials, message_finding
from check_java_qualifier_wrap import code_lexemes, report_qualifier_wraps


BLOCK_GAP_MESSAGES = {
    "if-gap": "Insert a blank line between these if blocks.",
    "loop-gap": "Insert a blank line before the loop after this multiline call.",
    "return-gap": "Insert a blank line before this statement to separate it from the preceding early-return if block.",
}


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


def adjacent_constants(source):
    tokens_by_line = {}
    line = 1
    previous = 0
    for token in code_lexemes(source):
        line += source.count("\n", previous, token.start())
        previous = token.start()
        tokens_by_line.setdefault(line, []).append(token[0])

    fields = {}
    for line, tokens in tokens_by_line.items():
        if tokens[0] in {"public", "protected", "private"}:
            tokens = tokens[1:]
        if tokens[:2] in (["static", "final"], ["final", "static"]) and tokens[-1] == ";" and "=" in tokens:
            fields[line] = tuple(tokens)

    for line, tokens in fields.items():
        if line - 1 in fields:
            yield line, (fields[line - 1], tokens)


def report_constant_spacing(repo, files):
    tracked = set(git(repo, "ls-tree", "-r", "--name-only", "-z", "HEAD", "--", *files).split("\0"))
    findings = []
    for path in files:
        before = git(repo, "show", f"HEAD:{path}") if path in tracked else ""
        existing = Counter(pair for _, pair in adjacent_constants(before))
        for line, pair in adjacent_constants((repo / path).read_text(encoding="utf-8")):
            if existing[pair]:
                existing[pair] -= 1
            else:
                findings.append(f"{path}:{line}: Insert a blank line before this static final field.")
    print(f"Static final field spacing {'failed' if findings else 'passed'}")
    for finding in findings:
        print(finding)
    return bool(findings)


def pr_message_findings(sources, additions):
    for path, source in sources.items():
        if path not in additions:
            continue
        for offset, (word, kind) in lowercase_initials(source):
            line = source.count("\n", 0, offset) + 1
            if line in additions[path]:
                yield message_finding(path, line, word, kind)


def java_layout(sources):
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
            name, rule, *bounds = row.split(":")
            yield by_name[name], rule, tuple(map(int, bounds))


def changed_region(first, last, additions, deleted_gaps):
    return any(first <= line <= last for line in additions) or any(first <= gap < last for gap in deleted_gaps)


def layout_findings(sources, additions, deleted_gaps, *, block_gaps_only=False):
    lines = {path: source.split("\n") for path, source in sources.items()}
    for path, rule, bounds in java_layout(sources):
        if block_gaps_only and rule not in BLOCK_GAP_MESSAGES:
            continue
        changed = additions.get(path, ())
        deleted = deleted_gaps.get(path, ())
        if rule == "if":
            first, last = bounds
            if changed_region(first, last, changed, deleted):
                yield rule, f"{path}:{first}: Add braces around this if body."
            continue
        if rule == "field" and "/src/main/java/" not in "/" + path:
            continue

        left_first, left_last, right_first, right_last = bounds
        blanks = {line for line in range(left_last + 1, right_first) if not lines[path][line - 1].strip()}
        if (rule == "field" and len(blanks) == 1) or (rule in BLOCK_GAP_MESSAGES and blanks):
            continue
        statements_changed = changed_region(left_first, left_last, changed, deleted) or changed_region(
            right_first, right_last, changed, deleted
        )
        separator_changed = any(left_last < line < right_first for line in changed) or any(
            left_last <= gap < right_first for gap in deleted
        )
        if statements_changed or separator_changed:
            message = ("Use exactly one blank line before this static final field." if rule == "field"
                       else BLOCK_GAP_MESSAGES[rule])
            yield rule, f"{path}:{right_first}: {message}"


def report_findings(label, findings):
    print(f"{label} {'failed' if findings else 'passed'}")
    for finding in findings:
        print(finding)
    return bool(findings)


def check_worktree_block_spacing(repo, files):
    diff = git(repo, "diff", "--unified=0", "--no-color", "--no-ext-diff", "--no-textconv",
               "--src-prefix=a/", "--dst-prefix=b/", "HEAD", "--", "*.java")
    additions, deleted_gaps = java_diff_lines(diff)
    untracked = set(git(repo, "ls-files", "--others", "--exclude-standard", "-z", "--", "*.java").split("\0"))
    candidates = additions.keys() | deleted_gaps.keys() | untracked
    sources = {path: (repo / path).read_text(encoding="utf-8") for path in files if path in candidates}
    for path in untracked & sources.keys():
        additions[path] = range(1, sources[path].count("\n") + 2)
    findings = [finding for _, finding in layout_findings(
        sources, additions, deleted_gaps, block_gaps_only=True
    )] if sources else []
    return report_findings("Block spacing", findings)


def check_pr_parameters(repo, base, head, additions, deleted_gaps):
    runner = Path(__file__).with_name("CheckJavaParameters.java")
    result = subprocess.run(["java", str(runner), "--pr-candidates", "--between", base, head],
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


def check_pr_format(repo, base, head):
    revision_range, head_commit, diff = pr_java_diff(repo, base, head)
    additions, deleted_gaps = java_diff_lines(diff)
    sources = {path: git(repo, "show", f"{head_commit}:{path}") for path in sorted(additions.keys() | deleted_gaps.keys())}

    print(f"Changed Java files ({len(sources)})")
    for path in sources:
        print(f"  {path}")
    whitespace = report_check("Java diff whitespace", ["git", "diff", "--check", revision_range, "--", "*.java"], repo)
    if not sources:
        return int(whitespace)

    messages = list(pr_message_findings(sources, additions))
    print(f"Log and exception initials {'failed' if messages else 'passed'}")
    for finding in messages:
        print(finding)

    layout = list(layout_findings(sources, additions, deleted_gaps))
    for rules, label in (({"if"}, "If braces"), ({"field"}, "Static final field spacing"),
                         (BLOCK_GAP_MESSAGES, "Block spacing")):
        report_findings(label, [finding for category, finding in layout if category in rules])

    base_commit = revision_range.split("..", 1)[0]
    parameters = check_pr_parameters(repo, base_commit, head_commit, additions, deleted_gaps)
    return int(whitespace or parameters or bool(messages or layout))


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
    if not files:
        return 0

    whitespace = report_check("Java diff whitespace", ["git", "diff", "--check", "HEAD", "--", "*.java"], repo)
    constants = report_constant_spacing(repo, files)
    wrapping = report_check("Wrapped calls", [sys.executable, str(scripts / "check_java_call_wrap.py")], repo)
    messages = report_check(
        "Log and exception initials", [sys.executable, str(scripts / "check_java_log_initials.py"), "--whole-files", *files], repo,
    )
    try:
        block_spacing = check_worktree_block_spacing(repo, files)
    except RuntimeError as error:
        print(error, file=sys.stderr)
        block_spacing = None
    preview = report_qualifier_wraps(repo, files)
    if block_spacing is None:
        return 2
    return int(whitespace or constants or wrapping or messages or block_spacing or preview)


if __name__ == "__main__":
    raise SystemExit(main())
