#!/usr/bin/env python3
"""Install this checkout's personal Codex agents and their entry skills."""

import argparse
import os
from pathlib import Path
import sys
import tomllib


def install(codex_home, agents_only=False, check=False):
    skill_dir = Path(__file__).resolve().parents[1]
    repo_dir = skill_dir.parent
    copies = []
    links = []
    for source in sorted((skill_dir / "codex-agents").glob("*.toml")):
        content = source.read_bytes()
        agent = tomllib.loads(content.decode("utf-8"))
        for key in ("name", "description", "model", "model_reasoning_effort", "developer_instructions"):
            if not isinstance(agent.get(key), str) or not agent[key].strip():
                raise ValueError(f"{source}: missing {key}")
        dest = codex_home / "agents" / source.name
        if dest.is_symlink() or dest.exists():
            if not dest.is_file() or dest.read_bytes() != content:
                raise ValueError(f"Existing agent differs: {dest}")
        else:
            copies.append((dest, content))

    for name in (() if agents_only else ("t3-setup", "pstack")):
        source = repo_dir / name
        dest = codex_home / "skills" / name
        if dest.is_symlink() or dest.exists():
            if not dest.is_symlink() or dest.resolve() != source:
                raise ValueError(f"Existing skill points elsewhere: {dest}")
        else:
            links.append((dest, source))

    if check and (copies or links):
        raise ValueError("Missing Codex installation: " + ", ".join(str(dest) for dest, _ in copies + links))
    for dest, content in copies:
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("xb") as output:
            output.write(content)
        print(f"Installed {dest}")
    for dest, source in links:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.symlink_to(source, target_is_directory=True)
        print(f"Linked {dest} -> {source}")
    print(f"Codex agents ready: {codex_home / 'agents'}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--codex-home", type=Path,
        default=Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")),
    )
    parser.add_argument("--agents-only", action="store_true", help="only handle the named Codex roles")
    parser.add_argument("--check", action="store_true", help="report missing or different files without writing")
    args = parser.parse_args()
    try:
        install(args.codex_home.expanduser().resolve(), agents_only=args.agents_only, check=args.check)
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
