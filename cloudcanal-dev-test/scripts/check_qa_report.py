#!/usr/bin/env python3
"""Check a finished CloudCanal QA report against the default Yuque layout."""

import argparse
import re
import sys
from pathlib import Path


TEMPLATE = Path(__file__).resolve().parents[1] / "assets" / "qa-template.md"
HEADING = re.compile(r"^(#{1,6})[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$", re.MULTILINE)
BULLET = re.compile(r"^ ?[-*+][ \t]+(\S.*)$", re.MULTILINE)
NESTED_BULLET = re.compile(r"^([ \t]+)[-*+][ \t]+(\S.*)$", re.MULTILINE)
TITLE = re.compile(r"(?:\[([^\[\]\s]+)\])?([^\[\]\s]+)\[([^\[\]]+)\]")
FENCE = re.compile(r"^[ \t]*(`{3,}|~{3,})(.*)$")
VERSION_FIELD = re.compile(r"^[ \t]*[-*+][ \t]+发布版本(?:[ \t]*[:：].*)?[ \t]*$", re.MULTILINE)
DONE_WORD = r"(?<![a-z0-9_])done(?![a-z0-9_])"
DONE = re.compile(
    rf"【[^】\n]*{DONE_WORD}[^】\n]*】|\[[^\]\n]*{DONE_WORD}[^\]\n]*\]|[ \t]done[ \t]*$",
    re.IGNORECASE | re.MULTILINE,
)
TEST_STATUS = re.compile(r"\s*【[^】]+】\s*$")
INLINE_CODE = re.compile(r"(?<![\\`])(`+)(?!`)([^\n]*?)(?<!`)\1(?!`)")
CONFIG_LABEL = re.compile(r"(?:任务|作业)(?:配置|参数)[ \t]*(?:为|[:：])?[ \t]*$")
CONFIG_ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]*[ \t]*=(?![=>]).*")
RELEASE_NOTE = ("修复", "优化", "支持", "开放")
QUERY = re.compile(r"(?<![A-Za-z])(?:SELECT|INSERT|UPDATE|CREATE|GET|MGET|HGETALL|LRANGE|PTTL|INFO)(?![A-Za-z])", re.IGNORECASE)
LINK_TARGET = re.compile(r"(?:\]\([ \t]*|^ {0,3}\[[^\]\n]+\]:[ \t]*)(?:<([^>\n]+)>|([^\s)]+))", re.MULTILINE)
LINK_SCHEME = re.compile(r"^([a-z][a-z0-9+.-]*):", re.IGNORECASE)


def visible_text(source, include_code=True):
    fence = ""
    lines = []
    for line in re.sub(r"<!--.*?-->", "", source, flags=re.DOTALL).splitlines():
        marker = FENCE.match(line)
        if fence:
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                fence = ""
            elif include_code:
                lines.append(line.replace("#", " ", 1) if line.lstrip().startswith("#") else line)
        elif marker:
            fence = marker[1]
        else:
            lines.append(line)
    return "\n".join(lines)


def blocks(text, pattern):
    matches = list(pattern.finditer(text))
    ends = [match.start() for match in matches[1:]] + [len(text)]
    return [(match, text[match.end():end]) for match, end in zip(matches, ends)]


def field(item):
    label, *value = re.split(r"[:：]", item, maxsplit=1)
    return label.strip(), value[0].strip() if value else ""


def child_bullets(parent, body):
    prefix = parent[0][:parent.start(1) - parent.start()]
    minimum_indent = len(prefix.expandtabs(4))
    items_by_indent = {}
    for indent, item in NESTED_BULLET.findall(body):
        depth = len(indent.expandtabs(4))
        if minimum_indent <= depth < minimum_indent + 4:
            items_by_indent.setdefault(depth, []).append(item)

    return items_by_indent[min(items_by_indent)] if items_by_indent else []


def background_fields(text):
    items = blocks(text, BULLET)
    fields = [field(match[1]) for match, _ in items]
    environment = next(((match, body) for match, body in items if field(match[1])[0] == "环境"), None)
    branches = [field(item) for item in child_bullets(*environment)] if environment else []
    return fields, branches


def release_note_line(item):
    text = item.strip().rstrip("。.")
    if text.startswith("修复"):
        return text.endswith("问题")
    return text.startswith(RELEASE_NOTE[1:])


def tester_procedure(body):
    return "期望" in body and QUERY.search(body)


def problems(report, template, version):
    expected = blocks(visible_text(template), HEADING)[1:]
    sections = blocks(visible_text(report), HEADING)
    expected_headings = [match.groups() for match, _ in expected]
    if not sections or sections[0][0][1] != "#" or [m.groups() for m, _ in sections[1:]] != expected_headings:
        headings = " → ".join(match[2] for match, _ in expected)
        return [f"Use one title followed by {headings} in the order in {TEMPLATE.name}."]

    errors = []
    prose = INLINE_CODE.sub("", visible_text(report, include_code=False))
    for match in LINK_TARGET.finditer(prose):
        target = match[1] or match[2]
        if target.startswith("#"):
            continue
        scheme = LINK_SCHEME.match(target)
        if not scheme or len(scheme[1]) == 1 or scheme[1].lower() in ("file", "t3-context", "t3-thread", "vscode"):
            errors.append(f"Put the instructions and expected results in the report and remove the local link: {target}")
            break
    title = TITLE.fullmatch(sections[0][0][2].strip())
    if not title or (version and title[1] != version):
        example = f"[{version}]分支名[开发人]" if version else "[版本号]分支名[开发人] or 分支名[开发人]"
        errors.append(f"Use {example} as the title; put any release version there.")

    background = sections[1][1]
    fields, branches = background_fields(background)
    expected_fields, expected_branches = background_fields(expected[0][1])
    if VERSION_FIELD.search(background):
        errors.append("Remove the background field and move 发布版本 to the title.")
    if [key for key, _ in fields] != [key for key, _ in expected_fields]:
        errors.append("Use the 背景 fields and their order in the template.")
    if [key for key, _ in branches] != [key for key, _ in expected_branches]:
        errors.append("List the repository branches under 环境 in template order.")
    elif not all(value for _, value in branches):
        errors.append("Fill in the actual branch for each repository under 环境.")
    if title:
        if title[2] not in dict(branches).values():
            errors.append("Use a task branch from the repository branches listed under 环境.")
        if title[3] != dict(fields).get("开发人"):
            errors.append("Match the title's developer to 开发人 in 背景.")

    requirements_section = sections[2][1]
    requirements = [item.strip() for item in BULLET.findall(requirements_section)]
    test_section = sections[3][1]
    test_blocks = blocks(test_section, BULLET)
    test_items = [match[1].strip() for match, _ in test_blocks]
    tests = [item if item in requirements else TEST_STATUS.sub("", item) for item in test_items]
    if DONE.search(requirements_section):
        errors.append("Remove done markers from 需求; record test status under 测试.")
    if not requirements or requirements != tests:
        errors.append("Repeat the 需求 bullets in the same order as the top-level 测试 bullets.")
    for item in requirements:
        if not release_note_line(item):
            errors.append(
                "Write "
                + item
                + " as a release-note line: 修复…问题, 优化…, 支持…, or 开放…."
            )
    for match, body in test_blocks:
        if not tester_procedure(body):
            errors.append(
                "Write preparation, the task, a query, and 期望 under " + match[1].strip() + "."
            )
        if not child_bullets(match, body):
            errors.append(f"Add a test result or pending case under {match[1].strip()}.")
    for line in test_section.splitlines():
        for code in INLINE_CODE.finditer(line):
            assignment = code[2].strip()
            if CONFIG_LABEL.search(line[:code.start()]) and CONFIG_ASSIGNMENT.fullmatch(assignment):
                errors.append(f"Write {assignment} as plain text in 测试.")

    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--version", help="Release version supplied by the user")
    args = parser.parse_args()
    issues = problems(args.report.read_text(encoding="utf-8-sig"), TEMPLATE.read_text(encoding="utf-8"), args.version)
    for issue in issues:
        print(f"{args.report}: {issue}", file=sys.stderr)
    if issues:
        return 1
    print(f"Yuque QA layout OK: {args.report}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
