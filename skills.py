#!/usr/bin/env python3
"""Install or check this checkout's skills for T3 Code."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


REPO = Path(__file__).resolve().parent
PROVIDERS = ("codex", "antigravity", "grok-build", "muse")
SKILL_NAME = re.compile(r"""name:\s*(['"]?)([a-z0-9][a-z0-9-]*)\1\s*""")


def catalog(repo):
    skills = {}
    for package in sorted(repo.iterdir()):
        if package.name.startswith(".") or not package.is_dir() or package.is_symlink():
            continue
        pages = [package / "SKILL.md", *package.glob("skills/**/SKILL.md"),
                 *package.glob("automations/*/skills/**/SKILL.md")]
        for page in sorted(p for p in pages if p.is_file()):
            header = page.read_text(encoding="utf-8").split("---\n", 2)
            lines = header[1].splitlines() if len(header) == 3 and header[0] == "" else []
            name = next((m[2] for line in lines if (m := SKILL_NAME.fullmatch(line))), None)
            if not name or name in skills:
                raise ValueError(f"Missing or duplicate skill name in {page}: {name}")
            skills[name] = page.parent
    if not skills:
        raise ValueError(f"No skills found in {repo}")
    return skills


def legacy_link(dest, repo):
    expected = repo / ".codex" / "skills" / dest.name
    if expected.resolve() != expected:
        return False
    return dest.resolve() == expected or (
        dest.readlink() == Path(repo.name) / ".codex" / "skills" / dest.name
        and not os.path.lexists(dest.parent / repo.name)
    )


def historical_skills(repo):
    if not (repo / ".git").exists():
        return {}
    result = subprocess.run(
        ["git", "-C", str(repo), "log", "--format=", "--no-renames", "-G^name:",
         "--unified=0", "-p", "--", ":(glob)[!.]*/**/SKILL.md"],
        capture_output=True, text=True, check=True,
    )
    names = {}
    before = after = None
    for line in result.stdout.splitlines():
        if line.startswith("--- "):
            before = (repo / line[6:]).parent if line.startswith("--- a/") else None
        elif line.startswith("+++ "):
            after = (repo / line[6:]).parent if line.startswith("+++ b/") else None
        elif line.startswith(("-name:", "+name:")) and (match := SKILL_NAME.fullmatch(line[1:])):
            directory = before if line.startswith("-") else after
            if directory:
                names.setdefault(match[2], set()).add(directory)
    return names


def link_changes(root, skills, repo, historical):
    changes = {}
    for name, source in skills.items():
        dest = root / name
        if dest.is_symlink():
            if dest.resolve() == source:
                continue
            if not legacy_link(dest, repo):
                target = dest.resolve()
                if target not in historical.get(name, ()) or not target.is_relative_to(repo):
                    raise ValueError(f"Skill link belongs to another location: {dest} -> {dest.readlink()}")
        elif dest.exists():
            raise ValueError(f"Existing skill is not a managed link: {dest}")
        changes[dest] = (dest.readlink() if dest.is_symlink() else None, source)
    if root.is_dir():
        for dest in root.iterdir():
            if dest.name in skills or not dest.is_symlink():
                continue
            target = dest.resolve()
            if target.is_relative_to(repo) and target in historical.get(dest.name, ()):
                changes[dest] = (dest.readlink(), None)
    return changes


def apply_links(changes):
    for dest, (previous, source) in changes.items():
        current = dest.readlink() if dest.is_symlink() else None
        if current != previous or (current is None and dest.exists()):
            if (source is not None and dest.is_symlink() and dest.resolve() == source) or (
                source is None and not os.path.lexists(dest)
            ):
                continue
            raise ValueError(f"Skill entry changed during installation: {dest}")
        if source is None:
            dest.unlink(missing_ok=True)
        else:
            dest.parent.mkdir(parents=True, exist_ok=True)
            if not dest.is_symlink():
                dest.symlink_to(source, target_is_directory=True)
            else:
                with tempfile.TemporaryDirectory(dir=dest.parent) as scratch:
                    link = Path(scratch) / "link"
                    link.symlink_to(source, target_is_directory=True)
                    link.replace(dest)


def google_config(path, skills, historical):
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if not isinstance(data, dict) or not isinstance(data.get("entries", []), list):
        raise ValueError(f"Invalid Antigravity skills configuration: {path}")
    roots = {source.parent for source in skills.values()}
    past_roots = {folder.parent for locations in historical.values() for folder in locations}
    entries = []
    covered = set()
    for entry in data.get("entries", []):
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
            raise ValueError(f"Invalid skill directory in {path}")
        target = (path.parent / entry["path"]).resolve()
        if target in roots:
            if entry in entries:
                continue
            covered.add(target)
        elif target in past_roots and not target.exists() and set(entry) == {"path"}:
            continue
        entries.append(entry)
    entries.extend({"path": str(root)} for root in sorted(roots - covered))
    updated = {**data, "entries": entries}
    return updated if data != updated else None


def write_config(path, data):
    path = path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as scratch:
        temporary = Path(scratch) / "skills.json"
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if path.exists():
            shutil.copymode(path, temporary)
        temporary.replace(path)


def saved_catalogs(t3_home, workspace):
    for path in sorted((t3_home / "caches").glob("*.json")):
        snapshot = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(snapshot, dict) or "driver" not in snapshot:
            continue
        scoped = next((item for item in snapshot.get("workspaceSnapshots", [])
                       if item.get("cwd") == str(workspace)), None)
        view = scoped or snapshot
        yield {**snapshot, **view, "workspace": bool(scoped), "pending": view.get("slashCommandsPending", False)}


def menu_issues(catalogs, skills, retired, live):
    issues = []
    observed = set()
    for view in catalogs:
        driver = view["driver"]
        provider = "grok-build" if driver == "cursor" else driver
        if provider not in PROVIDERS:
            continue
        observed.add(provider)
        instance = view.get("instanceId", driver)
        label = provider if instance == driver else f"{provider} ({instance})"
        if not view.get("enabled", True):
            print(f"{label} is disabled in T3")
            continue
        commands = {item["name"].removeprefix("/").removeprefix("skill:") for item in view.get("slashCommands", [])}
        visible = set(commands)
        hidden = set()
        origins = {}
        for item in view.get("skills", []):
            name = item["name"].removeprefix("pstack:")
            if item.get("enabled", True) and item.get("userInvocable", True):
                visible.add(name)
                path = item.get("path")
                if name in skills and path and Path(path).is_absolute():
                    origins.setdefault(name, set()).add(Path(path).resolve())
            else:
                hidden.add(name)
        for name, paths in origins.items():
            if skills[name] / "SKILL.md" not in paths:
                issues.append(f"{label} loads {name} from a different checkout: {', '.join(map(str, sorted(paths)))}")
        outdated = sorted(visible & retired)
        if outdated:
            issues.append(f"{label} still lists retired commands {', '.join(outdated)}. Refresh the provider or start its next agent session.")
        if driver == "muse" and not view.get("skills"):
            print(f"{label} loads skills natively. T3 lists {', '.join('/' + n for n in sorted(commands)) or 'no commands'}.")
            continue
        expected = skills.keys() - (hidden - visible)
        scope = "workspace" if view.get("workspace") else "provider"
        print(f"{label} {scope} menu lists {len(expected & visible)}/{len(expected)} repository names"
              f" ({len(skills) - len(expected)} hidden by the provider)")
        if view.get("pending"):
            print(f"{label} workspace menu is pending")
        elif view.get("workspace"):
            missing = sorted(expected - visible)
            if missing:
                issues.append(f"{label} workspace menu missing {', '.join(missing)}")
    for provider in sorted(set(PROVIDERS) - observed):
        print(f"{provider} has no {'live' if live else 'saved'} T3 catalog")
    return issues


def check_t3(t3_home, workspace, skills, retired, live_user):
    runtime = t3_home / "userdata/server-runtime.json"
    if live_user and runtime.is_file() and shutil.which("node") and shutil.which("t3"):
        result = subprocess.run(
            ["node", str(REPO / "scripts/t3-catalog.mjs"), str(t3_home), str(workspace)],
            capture_output=True, text=True, timeout=100,
        )
        if result.returncode == 0:
            print(f"Live T3 workspace {workspace}")
            return menu_issues(json.loads(result.stdout), skills, retired, True)
        print("Could not verify live T3 menus:", result.stderr.strip(), file=sys.stderr)
        failure = ["Live workspace verification unavailable"]
    else:
        failure = []
    print("Live menus unverified. Showing saved T3 catalogs.")
    return failure + menu_issues(saved_catalogs(t3_home, workspace), skills, retired, False)


def muse_check(workspace, skills, user_dir, config_dir):
    if not shutil.which("muse"):
        print("muse native list: CLI unavailable")
        return []
    result = subprocess.run(
        ["muse", "skills", "list", "--enabled-only", "--workspace", str(workspace), "--json"],
        capture_output=True, text=True, check=True, timeout=20,
    )
    found = set()
    for item in json.loads(result.stdout)["skills"]:
        name = item["name"]
        if name not in skills:
            continue
        path = item["path"].replace("$CONFIG_DIR/", str(config_dir) + "/").replace("$HOME/", str(user_dir) + "/")
        if Path(path).resolve() == (skills[name] / "SKILL.md").resolve():
            found.add(name)
    print(f"muse native list: {len(found)}/{len(skills)} from this checkout")
    missing = sorted(skills.keys() - found)
    return [f"Muse did not enable this checkout's skills: {', '.join(missing)}"] if missing else []


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("install", "check"))
    parser.add_argument("target", choices=("t3",))
    parser.add_argument("--user-home", type=Path, default=Path.home(), help="user directory for an isolated installation")
    parser.add_argument("--legacy-codex-links", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--codex-home", type=Path, help="Codex config directory (default: CODEX_HOME or ~/.codex)")
    parser.add_argument("--workspace", type=Path, default=Path.cwd(), help="workspace to look up in T3 and Muse")
    parser.add_argument("--t3-home", type=Path, help="T3 base directory (default: T3CODE_HOME or ~/.t3)")
    args = parser.parse_args(argv)
    if args.action == "check" and not args.workspace.is_dir():
        parser.error(f"Workspace directory does not exist: {args.workspace}")
    user_dir = args.user_home.expanduser().resolve()
    live_user = user_dir == Path.home().resolve()
    codex_dir = (args.codex_home or Path((os.environ.get("CODEX_HOME") if live_user else None) or user_dir / ".codex")).expanduser()
    config_root = Path(os.environ.get("XDG_CONFIG_HOME") or user_dir / ".config") if live_user else user_dir / ".config"
    muse_dir = config_root / "muse"
    roots = {"codex": codex_dir / "skills", "grok-build": user_dir / ".cursor/skills", "muse": muse_dir / "skills"}
    providers = ("codex",) if args.legacy_codex_links else PROVIDERS
    skills = catalog(REPO)
    historical = historical_skills(REPO)
    changes = {}
    for provider in providers:
        if provider in roots:
            entries = {**skills, "pstack": REPO / "pstack"} if provider == "codex" else skills
            changes.update(link_changes(roots[provider], entries, REPO, historical))
    config = user_dir / ".gemini/config/skills.json"
    updated = google_config(config, skills, historical) if "antigravity" in providers else None
    check = args.action == "check"
    issues = []
    if not args.legacy_codex_links:
        agent_command = [sys.executable, str(REPO / "t3-setup/scripts/install.py"), "--agents-only", "--codex-home", str(codex_dir)]
        result = subprocess.run(agent_command + (["--check"] if check else []), check=False)
        if result.returncode:
            if not check:
                return result.returncode
            issues.append("Codex agent installation needs attention")
    if check:
        issues.extend(f"{'Retire' if source is None else 'Link'} {dest}" for dest, (_, source) in changes.items())
        if updated is not None:
            issues.append(f"Update Antigravity skill roots in {config}")
    else:
        apply_links(changes)
        if updated is not None:
            write_config(config, updated)
    for provider in providers:
        print(f"{provider} source: {config if provider == 'antigravity' else roots[provider]}")
    print(f"Repository has {len(skills)} skills. Link changes: {len(changes)}.")
    if updated is not None:
        print(f"Antigravity skill roots {'need an update' if check else 'updated'} in {config}")
    if check and "muse" in providers and live_user:
        issues.extend(muse_check(args.workspace.resolve(), skills, user_dir, muse_dir))
    if check and args.target == "t3":
        base = args.t3_home or (os.environ.get("T3CODE_HOME") if live_user else None) or user_dir / ".t3"
        issues.extend(check_t3(Path(base).expanduser(), args.workspace.resolve(), skills, historical.keys() - skills.keys(), live_user))
    for issue in issues:
        print(issue, file=sys.stderr)
    return int(bool(issues))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
