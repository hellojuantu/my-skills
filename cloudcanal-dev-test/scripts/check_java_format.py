#!/usr/bin/env python3
"""Report the Java formatting review for the current Git working tree."""

import argparse
from collections import Counter
from pathlib import Path
import subprocess
import sys

from check_java_call_wrap import git
from check_java_qualifier_wrap import code_lexemes, report_qualifier_wraps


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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    args = parser.parse_args()
    repo = Path(git(args.repo, "rev-parse", "--show-toplevel").strip())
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
    preview = report_qualifier_wraps(repo, files)
    return int(whitespace or constants or wrapping or messages or preview)


if __name__ == "__main__":
    raise SystemExit(main())
