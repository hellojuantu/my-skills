#!/usr/bin/env python3
"""Check a finished CloudCanal QA report against the default Yuque layout."""

import argparse
import re
import sys
from pathlib import Path


TEMPLATE = Path(__file__).resolve().parents[1] / "assets" / "qa-template.md"
HEADING = re.compile(r"^(#{1,6})[ \t]+(.+)$", re.MULTILINE)
BULLET = re.compile(r"^[-*+][ \t]+(.+)$", re.MULTILINE)
NESTED_BULLET = re.compile(r"^[ \t]+[-*+][ \t]+(.+)$", re.MULTILINE)
TITLE = re.compile(r"(?:\[([^\[\]\s]+)\])?([^\[\]\s]+)\[([^\[\]]+)\]")
FENCE = re.compile(r"^[ \t]*(`{3,}|~{3,})(.*)$")
DONE = re.compile(r"【[^】]*\bdone\b[^】]*】|\[[^\]]*\bdone\b[^\]]*\]", re.IGNORECASE)
TEST_STATUS = re.compile(r"\s*【[^】]+】\s*$")


def visible_text(source):
    fence = ""
    lines = []
    for line in re.sub(r"<!--.*?-->", "", source, flags=re.DOTALL).splitlines():
        marker = FENCE.match(line)
        if fence:
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                fence = ""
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


def background_fields(text):
    items = blocks(text, BULLET)
    fields = [field(match[1]) for match, _ in items]
    environment = next((body for match, body in items if field(match[1])[0] == "环境"), "")
    branches = [field(line) for line in NESTED_BULLET.findall(environment)]
    return fields, branches


def problems(report, template, version):
    expected = blocks(visible_text(template), HEADING)[1:]
    sections = blocks(visible_text(report), HEADING)
    expected_headings = [match.groups() for match, _ in expected]
    if not sections or sections[0][0][1] != "#" or [m.groups() for m, _ in sections[1:]] != expected_headings:
        headings = " → ".join(match[2] for match, _ in expected)
        return [f"Use one title followed by {headings} in the order in {TEMPLATE.name}."]

    errors = []
    title = TITLE.fullmatch(sections[0][0][2].strip())
    if not title or (version and title[1] != version):
        example = f"[{version}]分支名[开发人]" if version else "[版本号]分支名[开发人] or 分支名[开发人]"
        errors.append(f"Use {example} as the title; put any release version there.")

    fields, branches = background_fields(sections[1][1])
    expected_fields, expected_branches = background_fields(expected[0][1])
    if [key for key, _ in fields] != [key for key, _ in expected_fields]:
        errors.append("Use the 背景 fields and their order in the template.")
    if [key for key, _ in branches] != [key for key, _ in expected_branches]:
        errors.append("List the repository branches under 环境 in template order; move 发布版本 to the title.")
    elif not all(value for _, value in branches):
        errors.append("Fill in the actual branch for each repository under 环境.")
    if title and (
        title[2] != dict(branches).get("cloudcanal 分支")
        or title[3] != dict(fields).get("开发人")
    ):
        errors.append("Match the title's branch and developer to cloudcanal 分支 and 开发人 in 背景.")

    requirements_section = sections[2][1]
    requirements = [item.strip() for item in BULLET.findall(requirements_section)]
    test_items = [item.strip() for item in BULLET.findall(sections[3][1])]
    tests = [item if item in requirements else TEST_STATUS.sub("", item) for item in test_items]
    if DONE.search(requirements_section):
        errors.append("Remove done markers from 需求; record test status under 测试.")
    if not requirements or requirements != tests:
        errors.append("Repeat the 需求 bullets in the same order as the top-level 测试 bullets.")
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
