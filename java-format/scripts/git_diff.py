"""Git subprocess and unified-diff line range helpers for Java and XML checks."""

from codecs import escape_decode
import os
import subprocess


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


def pr_range(repo, base, head):
    base_commit = git(repo, "rev-parse", "--verify", "--end-of-options", f"{base}^{{commit}}").strip()
    head_commit = git(repo, "rev-parse", "--verify", "--end-of-options", f"{head}^{{commit}}").strip()
    merge_base = git(repo, "merge-base", base_commit, head_commit).strip()
    return merge_base, head_commit


def pr_java_diff(repo, base, head="HEAD"):
    merge_base, head_commit = pr_range(repo, base, head)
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
