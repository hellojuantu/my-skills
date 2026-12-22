#!/usr/bin/env python3
"""Check the formatting of changed Java //-wrapped calls."""

import argparse
from pathlib import Path
import re
import sys

from git_diff import added_lines, git, java_diff_lines, pr_java_diff, pr_range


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
