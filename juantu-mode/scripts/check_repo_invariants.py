#!/usr/bin/env python3
"""Fail when tracked files leak local secrets or skill metadata drifts from the code it describes."""

import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path


SECRET_NAMES = re.compile(r"(^|/)(mini\.env|[^/]*\.(pem|key|jks|p12|keytab)|[^/]*cookie[^/]*\.(json|txt))$", re.I)
LOCAL_HOME = re.compile(r"/Users/[A-Za-z][\w.-]*/")
PSTACK_VERSION = re.compile(r"\bpstack\s+v?(\d+\.\d+\.\d+)", re.I)
FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n", re.S)
AGENT_KEYS = ("name", "description", "model", "model_reasoning_effort", "developer_instructions")


def tracked(repo):
    output = subprocess.run(
        ["git", "-C", str(repo), "ls-files", "-z"], capture_output=True, check=True
    ).stdout.decode("utf-8")
    return [repo / name for name in output.split("\0") if name]


def owned(repo, path):
    relative = path.relative_to(repo).as_posix()
    return not relative.startswith("pstack/")


def frontmatter(text):
    match = FRONTMATTER.match(text)
    if not match:
        return {}
    fields = {}
    for line in match.group(1).splitlines():
        key, sep, value = line.partition(":")
        if sep and not line[:1].isspace():
            fields[key.strip()] = value.strip().strip('"')
    return fields


def secret_problems(repo, files):
    problems = []
    for path in files:
        relative = path.relative_to(repo).as_posix()
        if SECRET_NAMES.search(relative):
            problems.append(f"{relative}: Tracked file looks like a local secret or session.")
            continue

        if not owned(repo, path) or not path.is_file():
            continue

        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue

        match = LOCAL_HOME.search(text)
        if match:
            problems.append(f"{relative}: Contains a machine-local home path {match.group(0)}.")
    return problems


def skill_problems(repo, files):
    problems = []
    names = {}
    for path in files:
        if path.name != "SKILL.md" or not owned(repo, path):
            continue

        relative = path.relative_to(repo).as_posix()
        fields = frontmatter(path.read_text(encoding="utf-8"))
        name = fields.get("name")
        if not name or not fields.get("description"):
            problems.append(f"{relative}: Frontmatter needs a name and a description.")
            continue

        if name in names:
            problems.append(f"{relative}: Skill name {name} is already used by {names[name]}.")
        names[name] = relative

    for path in files:
        if path.name != "openai.yaml" or path.parent.name != "agents" or not owned(repo, path):
            continue

        relative = path.relative_to(repo).as_posix()
        if not (path.parent.parent / "SKILL.md").is_file():
            problems.append(f"{relative}: No SKILL.md next to its agents/ directory.")

        for line in path.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.strip().partition(":")
            if sep and line[:1].isspace() and not value.strip():
                problems.append(f"{relative}: {key} is empty.")
    return problems


def agent_problems(repo, files):
    problems = []
    for path in files:
        relative = path.relative_to(repo).as_posix()
        if not relative.startswith("codex-setup/codex-agents/") or path.suffix != ".toml":
            continue

        try:
            agent = tomllib.loads(path.read_text(encoding="utf-8"))
        except tomllib.TOMLDecodeError as error:
            problems.append(f"{relative}: Invalid TOML ({error}).")
            continue

        missing = [key for key in AGENT_KEYS if not isinstance(agent.get(key), str) or not agent[key].strip()]
        if missing:
            problems.append(f"{relative}: Missing {', '.join(missing)}.")
    return problems


def version_problems(repo, files):
    manifest = repo / "pstack" / "plugin.json"
    if not manifest.is_file():
        return []

    current = json.loads(manifest.read_text(encoding="utf-8"))["version"]
    problems = []
    for path in files:
        if path.suffix != ".md" or not owned(repo, path):
            continue

        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for match in PSTACK_VERSION.finditer(line):
                if match.group(1) != current:
                    relative = path.relative_to(repo).as_posix()
                    problems.append(f"{relative}:{number}: Names pstack {match.group(1)}; pstack/plugin.json is {current}.")
    return problems


def check(repo):
    files = [path for path in tracked(repo) if path.exists()]
    return (
        secret_problems(repo, files)
        + skill_problems(repo, files)
        + agent_problems(repo, files)
        + version_problems(repo, files)
    )


def main(argv):
    repo = Path(argv[1]).resolve() if len(argv) > 1 else Path(__file__).resolve().parents[2]
    problems = check(repo)
    if problems:
        print("Repository invariants failed:", file=sys.stderr)
        for problem in problems:
            print(problem, file=sys.stderr)
        return 1

    print("Repository invariants hold.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
