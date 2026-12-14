#!/usr/bin/env python3
"""Check the formatting of changed Java //-wrapped calls."""

import argparse
from codecs import escape_decode
import os
from pathlib import Path
import re
import subprocess
import sys


JAVA_LEXEME = re.compile(
    r'//[^\n]*|/\*[\s\S]*?\*/|"""(?:\\[\s\S]|(?!""")[^\\])*"""|"(?:\\.|[^"\\\n])*"'
    r"|'(?:\\.|[^'\\\n])*'|(?P<opening>\( //)[ \t]*$|[\w$]+|\S", re.MULTILINE
)


def call_starts(source):
    line = 0
    previous = 0
    for token in JAVA_LEXEME.finditer(source):
        if token.lastgroup == "opening":
            line += source.count("\n", previous, token.start())
            previous = token.start()
            yield line


def code_tokens(source):
    return [
        "(" if token.lastgroup == "opening" else token[0]
        for token in JAVA_LEXEME.finditer(source)
        if not token[0].startswith(("//", "/*"))
    ]


def has_multiple_arguments(line):
    tokens = code_tokens(line)
    pairs = {")": "(", "]": "[", "}": "{", ">": "<"}
    nested = []
    for index, token in enumerate(tokens[:-1]):
        if token == "<" and ">" not in tokens[index + 1:]:
            continue
        if token in pairs.values():
            nested.append(token)
        elif nested and pairs.get(token) == nested[-1]:
            nested.pop()
        elif token == "," and not nested:
            return True
    return False


def git(repo, *args):
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "git failed")
    return result.stdout


def pr_java_diff(repo, base, head="HEAD"):
    base_commit = git(repo, "rev-parse", "--verify", "--end-of-options", f"{base}^{{commit}}").strip()
    head_commit = git(repo, "rev-parse", "--verify", "--end-of-options", f"{head}^{{commit}}").strip()
    merge_base = git(repo, "merge-base", base_commit, head_commit).strip()
    revision_range = f"{merge_base}..{head_commit}"
    patch = git(repo, "diff", "--no-color", "--no-ext-diff", "--no-textconv", "--find-renames",
                "--src-prefix=a/", "--dst-prefix=b/", "--unified=0", revision_range, "--", "*.java")
    return revision_range, head_commit, patch


def java_diff_lines(diff, suffix=".java"):
    """Return added line numbers and deletion-only gaps after lines in the new file."""
    current = None
    new_line = 0
    in_hunk = False
    added = {}
    deleted_gaps = {}
    for raw in diff.split("\n"):
        if raw.startswith("diff --git "):
            current = None
            in_hunk = False
            continue
        if not in_hunk and raw.startswith("+++ "):
            path = raw[4:].rstrip("\t")
            if path.startswith('"') and path.endswith('"'):
                path = os.fsdecode(escape_decode(path[1:-1].encode())[0])
            current = path[2:] if path.startswith("b/") and path.endswith(suffix) else None
            continue
        if raw.startswith("@@"):
            in_hunk = True
            start, _, count = raw.split(" ")[2][1:].partition(",")
            new_line = int(start)
            if current is not None and count == "0":
                deleted_gaps.setdefault(current, set()).add(new_line)
            continue
        if not in_hunk or current is None or raw.startswith("\\"):
            continue
        if raw.startswith("+"):
            added.setdefault(current, set()).add(new_line)
            new_line += 1
        elif raw.startswith("-"):
            continue
        else:
            new_line += 1
    return added, deleted_gaps


def added_lines(diff):
    return java_diff_lines(diff)[0]


def removed_call_wraps(diff):
    """Find formatting-only replacements that remove an explicit call opening."""
    path = None
    line = 0
    before = []
    after = []
    for raw in [*diff.splitlines(), ""]:
        if path and raw.startswith("-"):
            before.append(raw[1:])
            continue
        if path and raw.startswith("+"):
            after.append(raw[1:])
            continue
        if path and before and after:
            old = "\n".join(before)
            new = "\n".join(after)
            if len(list(call_starts(old))) > len(list(call_starts(new))) and code_tokens(old) == code_tokens(new):
                yield f"{path}:{line}: Keep the //-wrapped call with one argument per line."
        line += len(after)
        before.clear()
        after.clear()
        if raw.startswith("diff --git "):
            path = None
        elif raw.startswith("+++ b/") and raw[6:].rstrip("\t").endswith(".java"):
            path = raw[6:].rstrip("\t")
        elif raw.startswith("@@"):
            line = int(raw.split(" ")[2][1:].split(",")[0])
        elif raw.startswith(" "):
            line += 1


def is_closing_paren_line(stripped):
    """Return True when a line starts with ')' closing the wrapped call."""
    return stripped.startswith(")")


def is_boolean_equals(tokens):
    start = 0
    while start < len(tokens) and tokens[start] == "(":
        start += 1
    if tokens[start:start + 6] not in (["Boolean", ".", "TRUE", ".", "equals", "("],
                                        ["Boolean", ".", "FALSE", ".", "equals", "("]):
        return False

    depth = 1
    for index in range(start + 6, len(tokens)):
        if tokens[index] == "(":
            depth += 1
        elif tokens[index] == ")":
            depth -= 1
            if depth == 0:
                suffix = tokens[index + 1:]
                return suffix == [")"] * start or suffix == [")"] * start + [","]
    return False


def call_violation(lines, start, changed=None):
    check_all = changed is None or start + 1 in changed
    depth = 1
    argument = []
    for index in range(start + 1, len(lines)):
        stripped = lines[index].strip()
        if depth == 1:
            if is_closing_paren_line(stripped):
                return None
            argument_start = index
            argument.clear()
            if check_all or index + 1 in changed:
                if not stripped.endswith(" //"):
                    return index, "End every argument with // and put ');' on its own line: " + stripped
                if has_multiple_arguments(stripped):
                    return index, "Put one argument per line: " + stripped
        tokens = code_tokens(stripped)
        argument.extend(tokens)
        depth += tokens.count("(") - tokens.count(")")
        if depth <= 0:
            return None
        if depth == 1 and is_boolean_equals(argument):
            if check_all or any(line in changed for line in range(argument_start + 1, index + 2)):
                return argument_start, "Name the boolean in a local variable before passing it to the wrapped call. " + lines[argument_start].strip()
    if check_all:
        return start, "Unclosed // call"


def violations_in_sources(sources, diff, touched):
    found = list(removed_call_wraps(diff))
    for path, numbers in sorted(touched.items()):
        source = sources.get(path)
        if source is None:
            continue
        lines = source.splitlines()
        for start in call_starts(source):
            violation = call_violation(lines, start, numbers)
            if violation is None:
                continue
            line_index, message = violation
            found.append(f"{path}:{line_index + 1}: {message}")
    return found


def violations(repo, diff, untracked):
    touched = added_lines(diff)
    sources = {}
    for path in untracked:
        if path.endswith(".java") and (repo / path).is_file():
            text = (repo / path).read_text(encoding="utf-8", errors="replace")
            sources[path] = text
            touched.setdefault(path, set()).update(range(1, text.count("\n") + 2))
    for path in touched:
        if path not in sources and (repo / path).is_file():
            sources[path] = (repo / path).read_text(encoding="utf-8", errors="replace")
    return violations_in_sources(sources, diff, touched)


def pr_violations(repo, base, head="HEAD"):
    revision_range, head_commit, _ = pr_java_diff(repo, base, head)
    diff = git(repo, "diff", "--no-color", "--no-ext-diff", "--no-textconv", "--find-renames",
               "--src-prefix=a/", "--dst-prefix=b/", "--unified=3", revision_range, "--", "*.java")
    touched = added_lines(diff)
    sources = {path: git(repo, "show", f"{head_commit}:{path}") for path in touched}
    return violations_in_sources(sources, diff, touched)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--base", help="Check committed Java changes from the merge base with this ref.")
    parser.add_argument("--head", default="HEAD", help="With --base, check this commit instead of HEAD.")
    args = parser.parse_args()
    repo = args.repo.resolve()
    if args.base is not None:
        found = pr_violations(repo, args.base, args.head)
    else:
        diff = git(repo, "diff", "HEAD", "--unified=3")
        untracked = git(repo, "ls-files", "--others", "--exclude-standard", "-z", "--", "*.java").split("\0")
        found = violations(repo, diff, untracked)
    if found:
        print("\n".join(found), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
