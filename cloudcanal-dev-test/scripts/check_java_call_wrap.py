#!/usr/bin/env python3
"""Check the formatting of changed Java //-wrapped calls."""

import argparse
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
    for token in tokens[:-1]:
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


def added_lines(diff):
    """Map a repo-relative Java path to new-file line numbers introduced by the diff."""
    current = None
    new_line = 0
    added = {}
    for raw in diff.splitlines():
        if raw.startswith("+++ b/"):
            path = raw[6:].rstrip("\t")
            current = path if path.endswith(".java") else None
            continue
        if raw.startswith("@@"):
            # @@ -l,s +l,s @@
            plus = raw.split(" ")[2]
            new_line = int(plus[1:].split(",")[0])
            continue
        if current is None or raw.startswith("\\"):
            continue
        if raw.startswith("+"):
            added.setdefault(current, set()).add(new_line)
            new_line += 1
        elif raw.startswith("-"):
            continue
        else:
            new_line += 1
    return added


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


def call_violation(lines, start):
    index = start + 1
    while index < len(lines):
        stripped = lines[index].strip()
        if stripped == ");":
            return None
        if stripped.endswith(" //"):
            if has_multiple_arguments(stripped):
                return index, "Put one argument per line: " + stripped
            index += 1
            continue
        return index, (
            "End every argument with // and put ');' on its own line: "
            + stripped
        )
    return start, "Unclosed // call"


def violations(repo, diff, untracked):
    found = list(removed_call_wraps(diff))
    touched = added_lines(diff)
    for path in untracked:
        if path.endswith(".java"):
            text = (repo / path).read_text(encoding="utf-8", errors="replace")
            touched.setdefault(path, set()).update(range(1, text.count("\n") + 2))
    for path, numbers in sorted(touched.items()):
        file_path = repo / path
        if not file_path.is_file():
            continue
        source = file_path.read_text(encoding="utf-8", errors="replace")
        lines = source.splitlines()
        for start in call_starts(source):
            violation = call_violation(lines, start)
            if violation is None:
                continue
            line_index, message = violation
            if (line_index + 1) not in numbers and (start + 1) not in numbers:
                continue
            found.append(f"{path}:{line_index + 1}: {message}")
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    args = parser.parse_args()
    repo = args.repo.resolve()
    diff = git(repo, "diff", "HEAD", "--unified=3")
    untracked = git(repo, "ls-files", "--others", "--exclude-standard", "-z", "--", "*.java").split("\0")
    found = violations(repo, diff, untracked)
    if found:
        print("\n".join(found), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
