#!/usr/bin/env python3
import argparse
from collections import Counter
import re
import subprocess
from pathlib import Path

from check_java_call_wrap import added_lines, pr_java_diff


JAVA_TOKEN = re.compile(
    r'//[^\r\n]*|/\*[\s\S]*?\*/|"""[\s\S]*?"""|"(?:\\.|[^"\\\r\n])*"'
    r"|'(?:\\.|[^'\\\r\n])*'|[A-Za-z_$][\w$]*|\S"
)
MESSAGE_PREFIX = re.compile(r"(?:\[[^\]\r\n]*\]|\\[nrtfs]|[^A-Za-z\\])*")
TAG_PREFIX = re.compile(r"(?:[ \t]*\[[^\]\r\n]*\][ \t]*)*")
BRACKET_LABEL = re.compile(r'"(?:[ \t]*\[[^\]\r\n]+\])+[ \t]*"')
ENGLISH_WORD = re.compile(r"[a-z][A-Za-z0-9_]*")
EXCEPTION_PROSE = re.compile(r"[a-z][A-Za-z0-9]*[ \t]+[A-Za-z]")
EXCEPTION_TYPE = re.compile(r"[A-Z][A-Za-z0-9_$]*(?:Exception|Error)\Z")
LOG_LEVELS = {"trace", "debug", "info", "warn", "error"}


def message_literal(tokens, start):
    if tokens[start:start + 4] == ["String", ".", "format", "("]:
        start += 4
    if start < len(tokens) and tokens[start].startswith('"'):
        return start
    return None


def log_message(tokens, start, scopes, label_literals):
    literal = message_literal(tokens, start)
    if literal is not None or start >= len(tokens):
        return literal

    name = tokens[start]
    following = tokens[start + 1:start + 2]
    for scope in reversed(scopes):
        if name in scope:
            value = scope[name]
            if following == ["+"] and value in label_literals:
                return message_literal(tokens, start + 2)
            return value if following in ([","], [")"]) else None

    if following == [","] and re.fullmatch(r"[A-Z][A-Z0-9_]*", name):
        return message_literal(tokens, start + 2)
    return None


def throw_argument_start(tokens, index):
    """Return the token index of the first constructor argument for `throw new *Exception(...)`."""
    if tokens[index:index + 2] != ["throw", "new"]:
        return None
    cursor = index + 2
    if cursor >= len(tokens):
        return None
    last_name = tokens[cursor]
    cursor += 1
    while cursor + 1 < len(tokens) and tokens[cursor] == ".":
        last_name = tokens[cursor + 1]
        cursor += 2
    if not EXCEPTION_TYPE.fullmatch(last_name):
        return None
    if cursor < len(tokens) and tokens[cursor] == "(":
        return cursor + 1
    return None


def exception_message(tokens, start, scopes, label_literals):
    literal = log_message(tokens, start, scopes, label_literals)
    if literal is not None:
        return literal
    # Support constructors like `new ErrorMessageException(ConsoleErrorCode.FOO, "lowercase message")`
    cursor = start
    while cursor < len(tokens) and tokens[cursor] not in {",", ")", ";"}:
        cursor += 1
    if cursor + 1 < len(tokens) and tokens[cursor] == ",":
        return log_message(tokens, cursor + 1, scopes, label_literals)
    return None


def lowercase_initials(source):
    matches = [match for match in JAVA_TOKEN.finditer(source) if not match[0].startswith(("//", "/*"))]
    tokens = [match[0] for match in matches]
    declarations = Counter(tokens[i + 1] for i, token in enumerate(tokens[:-1]) if token == "String")
    label_literals = set()
    scopes = [{}]
    violations = {}
    for index, token in enumerate(tokens):
        literal = None
        kind = "log"
        if token == "{":
            scopes.append({})
        elif token == "}" and len(scopes) > 1:
            scopes.pop()
        elif token == "String" and tokens[index + 2:index + 3] == ["="]:
            name = tokens[index + 1]
            scopes[-1][name] = message_literal(tokens, index + 3)
            modifier = index - 1
            while modifier >= 0 and tokens[modifier] in {"private", "public", "protected", "static", "transient"}:
                modifier -= 1
            if (modifier >= 0 and tokens[modifier] == "final" and declarations[name] == 1
                    and tokens[index + 4:index + 5] == [";"] and BRACKET_LABEL.fullmatch(tokens[index + 3])):
                label_literals.add(index + 3)
        elif tokens[index + 1:index + 2] == ["="] and any(token in scope for scope in scopes):
            scopes[-1][token] = message_literal(tokens, index + 2)
        elif (token.lower() in {"log", "logger"} and index + 3 < len(tokens)
              and tokens[index + 1] == "." and tokens[index + 2] in LOG_LEVELS and tokens[index + 3] == "("):
            literal = log_message(tokens, index + 4, scopes, label_literals)
        elif token == "throw":
            arg_start = throw_argument_start(tokens, index)
            if arg_start is not None:
                literal = exception_message(tokens, arg_start, scopes, label_literals)
                kind = "exception"

        if literal is None:
            continue
        message = tokens[literal]
        quote_width = 3 if message.startswith('"""') else 1
        body = message[quote_width:-quote_width]
        if kind == "exception":
            initial = TAG_PREFIX.match(body).end()
            while initial < len(body) and body[initial].isspace():
                initial += 1
            if not EXCEPTION_PROSE.match(body, initial):
                continue
        else:
            initial = MESSAGE_PREFIX.match(body).end()
        if word := ENGLISH_WORD.match(body, initial):
            offset = matches[literal].start() + quote_width + initial
            violations[offset] = word[0], kind
    return sorted(violations.items())


def message_finding(path, line, word, kind):
    return f"{path}:{line}: Start the {kind} message with '{word[0].upper() + word[1:]}' instead of '{word}'."


def split_call_arguments(tokens, open_paren):
    """Split top-level call arguments starting at '(' and return (args_list, close_paren) or (None, None)."""
    args = []
    current = []
    depth = 0
    for index in range(open_paren + 1, len(tokens)):
        token = tokens[index]
        if token in ("(", "[", "{"):
            depth += 1
            current.append(token)
        elif token in (")", "]", "}"):
            if depth == 0 and token == ")":
                if current:
                    args.append(current)
                return args, index
            depth -= 1
            current.append(token)
        elif token == "," and depth == 0:
            args.append(current)
            current = []
        else:
            current.append(token)
    return None, None


EXCEPTION_VAR = re.compile(r"^(?:e|ex|err|error|t|th|throwable|exception|[a-z][A-Za-z0-9]*(?:Exception|Error|Throwable))$")
ROOT_CAUSE_CALL = {"getRootCauseMessage", "getRootedCause"}


def error_log_style_violations(source):
    """Flag bare log.error("...", e) and reversed SLF4J log.error("...msg:{}", e, ExceptionUtils.getRootCauseMessage(e))."""
    matches = [match for match in JAVA_TOKEN.finditer(source) if not match[0].startswith(("//", "/*"))]
    tokens = [match[0] for match in matches]
    findings = []
    for index, token in enumerate(tokens):
        if not (
            token.lower() in {"log", "logger"}
            and index + 3 < len(tokens)
            and tokens[index + 1] == "."
            and tokens[index + 2] == "error"
            and tokens[index + 3] == "("
        ):
            continue
        args, _ = split_call_arguments(tokens, index + 3)
        if not args or len(args) < 2:
            continue
        first = args[0]
        if len(first) != 1 or not first[0].startswith('"'):
            continue
        fmt = first[0][1:-1]
        offset = matches[index].start()
        placeholders = fmt.count("{}")

        # Case 1: Reversed SLF4J order — Throwable before getRootCauseMessage(e), which drops the stack trace!
        if len(args) == 3 and placeholders == 1:
            second_is_exc = len(args[1]) == 1 and EXCEPTION_VAR.fullmatch(args[1][0]) is not None
            third_has_root_cause = any(tok in ROOT_CAUSE_CALL for tok in args[2])
            if second_is_exc and third_has_root_cause:
                exc_name = args[1][0]
                findings.append((
                    offset,
                    f"Put ExceptionUtils.getRootCauseMessage({exc_name}) before {exc_name} in log.error so '{{}}' formats the message and {exc_name} logs the stack trace.",
                ))
                continue

        # Case 2: Bare log.error("plain message", e) without {} placeholder -> unify to .msg:{} + getRootCauseMessage(e), e
        if len(args) == 2 and placeholders == 0:
            second_is_exc = len(args[1]) == 1 and EXCEPTION_VAR.fullmatch(args[1][0]) is not None
            if second_is_exc:
                exc_name = args[1][0]
                base = fmt.rstrip(".")
                findings.append((
                    offset,
                    f'Unify exception error log to log.error("{base}.msg:{{}}", ExceptionUtils.getRootCauseMessage({exc_name}), {exc_name}).',
                ))
    return findings


def git(repo, *args):
    return subprocess.check_output(["git", *args], cwd=repo).decode("utf-8")


def worktree_path(repo, path):
    try:
        return (repo / path).resolve().relative_to(repo).as_posix()
    except ValueError:
        return None


def added_exception_lines(repo, paths, commit, working_tree):
    if commit:
        diff = git(repo, "diff-tree", "--root", "--no-commit-id", "--diff-merges=first-parent",
                   "-r", "--unified=0", commit, "--", "*.java")
        return added_lines(diff), set()
    if not working_tree:
        return added_lines(git(repo, "diff", "--cached", "--unified=0", "--", "*.java")), set()
    # Outside Git, and before the first commit, all explicit file lines are new.
    if subprocess.run(["git", "rev-parse", "--verify", "HEAD"], cwd=repo,
                      capture_output=True).returncode:
        return {}, set(paths)
    inside = [path for path in paths.values() if path is not None]
    outside = {file for file, path in paths.items() if path is None}
    if not inside:
        return {}, outside
    diff = git(repo, "diff", "--relative", "--unified=0", "HEAD", "--", *inside)
    untracked = set(git(repo, "ls-files", "--others", "-z", "--", *inside).split("\0"))
    return added_lines(diff), outside | {file for file, path in paths.items() if path in untracked}


def main():
    parser = argparse.ArgumentParser(description="Check Java log and exception message initials.")
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    revisions = parser.add_mutually_exclusive_group()
    revisions.add_argument("--commit", help="Check the Java files changed by this commit as stored in that commit.")
    revisions.add_argument("--base", help="Check log and exception lines changed between the merge base and HEAD.")
    parser.add_argument("--whole-files", action="store_true", help="Check exception messages on every line of each selected file.")
    parser.add_argument("files", nargs="*", help="Read these Java files from the working tree. Defaults to the staged Java files.")
    args = parser.parse_args()
    pr_mode = args.base is not None
    if (args.commit or pr_mode) and args.files:
        parser.error("choose either --commit, --base, or working-tree files")
    if pr_mode and args.whole_files:
        parser.error("--base checks changed lines and cannot be used with --whole-files")

    commit = args.commit
    if pr_mode:
        try:
            _, commit, diff = pr_java_diff(args.repo, args.base)
        except RuntimeError as error:
            parser.error(f"cannot compare {args.base!r} with HEAD: {error}")
        additions = added_lines(diff)
        files = additions
    elif args.files:
        files = args.files
    elif args.commit:
        files = git(args.repo, "diff-tree", "--root", "--no-commit-id", "--diff-merges=first-parent", "-r", "--name-only",
                    "--diff-filter=ACMR", "-z", args.commit, "--", "*.java").split("\0")
    else:
        files = git(args.repo, "diff", "--cached", "--name-only", "--diff-filter=ACMR",
                    "-z", "--", "*.java").split("\0")

    if pr_mode:
        paths = {path: path for path in files}
        whole_files = set()
    elif args.whole_files:
        paths = {}
        additions, whole_files = {}, set(files)
    else:
        repo = args.repo.resolve()
        paths = {path: worktree_path(repo, path) if args.files else path for path in files}
        additions, whole_files = added_exception_lines(repo, paths, args.commit, bool(args.files))
    failed = False
    for path in files:
        if not path.endswith(".java"):
            continue
        source = ((args.repo / path).read_text(encoding="utf-8") if args.files
                  else git(args.repo, "show", f"{commit or ''}:{path}"))
        for offset, (word, kind) in lowercase_initials(source):
            line = source.count("\n", 0, offset) + 1
            changed_lines_only = pr_mode or kind == "exception"
            if changed_lines_only and path not in whole_files and line not in additions.get(paths[path], ()):
                continue
            print(message_finding(path, line, word, kind))
            failed = True
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
