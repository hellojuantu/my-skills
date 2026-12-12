#!/usr/bin/env python3
"""Preview, save, and resolve T3 model targets for pstack roles."""

import argparse
import json
import os
from pathlib import Path
import sys
import tempfile


SINGLE_ROLES = ("feature, refactoring", "bug-fix", "perf-issue", "hillclimb",
                "judgment and prose", "swarm workers")
PANELS = ("arena runners", "arena cross-judge pool", "interrogate reviewers")
ROLES = SINGLE_ROLES + PANELS
INHERITED = ("inherit-parent", "auto")
BUDGET_STEPS = {"large": 0, "medium": 1, "small": 2}
EFFORTS = ("minimal", "low", "medium", "high", "xhigh")
EFFORT_OPTIONS = ("reasoningEffort", "reasoning_effort", "effort", "thought_level")
PROFILE_NAME = "pstack-models.json"


class ModelLookupRequired(ValueError):
    def __init__(self, instance, model):
        self.target = {"providerInstanceId": instance, "model": model}
        super().__init__(f"{instance}/{model} is missing from the short T3 catalog. Search for {model} with orchestrator_capabilities.")


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"{path}: {error}") from error


def check_target(target, role):
    if target in INHERITED:
        return
    if (not isinstance(target, dict) or set(target) - {"providerInstanceId", "model", "options"}
            or not isinstance(target.get("providerInstanceId"), str) or not target["providerInstanceId"]
            or not isinstance(target.get("model"), str) or not target["model"]
            or not isinstance(target.get("options", {}), dict)
            or any(type(value) not in (str, bool) for value in target.get("options", {}).values())):
        raise ValueError(f"{role}: use inherit-parent or a T3 target with providerInstanceId, model, and optional options")


def role_targets(role, selection):
    if role not in PANELS:
        return [selection]
    if selection is None:
        return []
    if not isinstance(selection, list):
        raise ValueError(f"{role}: expected a list of targets or null for automatic selection")
    return selection


def check_profile(profile):
    if (not isinstance(profile, dict) or set(profile) != {"version", "budget", "roles"}
            or type(profile["version"]) is not int or profile["version"] != 1
            or profile["budget"] not in tuple(BUDGET_STEPS) or not isinstance(profile["roles"], dict)):
        raise ValueError("Expected a version 1 profile with budget (large, medium, or small) and roles")
    for role, selection in profile["roles"].items():
        if role not in ROLES:
            raise ValueError(f"Unknown pstack role: {role}")
        for target in role_targets(role, selection):
            check_target(target, role)
            if target in INHERITED:
                continue
            for name, value in target.get("options", {}).items():
                if name in EFFORT_OPTIONS and value not in EFFORTS:
                    raise ValueError(f"{role}: pstack profile effort is capped at xhigh. Unsupported effort: {value!r}")
    return profile


def load_profile(path):
    if not path.exists():
        return {"version": 1, "budget": "large", "roles": {}}
    return check_profile(read_json(path))


def available_providers(capabilities):
    if (not isinstance(capabilities, dict) or not isinstance(capabilities.get("features"), dict)
            or not isinstance(capabilities.get("providers"), list)
            or not isinstance(capabilities.get("inheritedProviderInstanceId"), str)):
        raise ValueError("Expected the current T3 orchestrator_capabilities result")
    parent = capabilities["inheritedProviderInstanceId"]
    available = {}
    if capabilities["features"].get("appOwnedSubagents"):
        for provider in capabilities["providers"]:
            instance = provider["providerInstanceId"]
            if not provider.get("canRunChildTask"):
                continue
            if instance != parent and not provider.get("canRunCrossProviderChildTask"):
                continue
            available[instance] = {
                "models": {model["id"]: {option["id"]: option["values"] for option in model.get("options") or []}
                           for model in provider.get("models", [])},
                "omitted": bool(provider.get("omittedModels")),
            }
    return parent, available


def supported_options(target, role, parent, providers):
    if target in INHERITED:
        if parent not in providers:
            raise ValueError(f"{role}: the current provider {parent} cannot be used for inheritance")
        return {}
    instance, model = target["providerInstanceId"], target["model"]
    provider = providers.get(instance)
    options = provider["models"].get(model) if provider else None
    if options is None:
        if provider and provider["omitted"]:
            raise ModelLookupRequired(instance, model)
        raise ValueError(f"{role}: {instance}/{model} cannot run a child in this session")
    for name, value in target.get("options", {}).items():
        choices = options.get(name, [])
        if not any(type(allowed) is type(value) and allowed == value for allowed in choices):
            raise ValueError(f"{role}: unsupported option {name}={value!r} for {instance}/{model}")
    return options


def preview_target(target, role, budget, parent, providers):
    options = supported_options(target, role, parent, providers)
    effort_id = next((name for name in EFFORT_OPTIONS if name in options), None)
    if effort_id is None:
        return target
    if effort_id in target.get("options", {}):
        return target
    normal = "xhigh"
    if role == "swarm workers" or (role in PANELS and not target["model"].startswith("gemini-4-neon")):
        normal = "high"
    index = max(0, EFFORTS.index(normal) - BUDGET_STEPS[budget])
    value = next((effort for effort in reversed(EFFORTS[:index + 1]) if effort in options[effort_id]), None)
    if value is None:
        raise ValueError(f"{role}: {target['model']} has no supported effort at or below {EFFORTS[index]}")
    return {**target, "options": {**target.get("options", {}), effort_id: value}}


def prepare_profile(profile, parent, providers, *, preview):
    if not providers:
        raise ValueError("This T3 session has no eligible delegation targets")
    check_profile(profile)
    missing = set(ROLES) - profile["roles"].keys()
    if missing:
        raise ValueError("Confirm a complete preview. Missing roles: " + ", ".join(sorted(missing)))
    roles = {}
    for role, selection in profile["roles"].items():
        if selection is None:
            roles[role] = None
            continue
        targets = []
        for target in role_targets(role, selection):
            if preview:
                target = preview_target(target, role, profile["budget"], parent, providers)
            else:
                supported_options(target, role, parent, providers)
            targets.append(target)
        roles[role] = targets if role in PANELS else targets[0]
    return {**profile, "roles": roles}


def complete_draft(draft, path):
    check_profile(draft)
    if set(draft["roles"]) == set(ROLES):
        return draft
    defaults = {role: None if role in PANELS else "inherit-parent" for role in ROLES}
    return {**draft, "roles": {**defaults, **load_profile(path)["roles"], **draft["roles"]}}


def resolve_role(role, path, parent, providers, override):
    if override is not None:
        check_target(override, role)
        selection, source = [override], "explicit"
    else:
        roles = load_profile(path)["roles"]
        if role in roles:
            saved = roles[role]
            selection = role_targets(role, saved)
            source = "default" if saved is None else "profile"
        else:
            selection, source = ([] if role in PANELS else ["inherit-parent"]), "default"
    targets, unavailable, lookups = [], [], []
    for target in selection:
        try:
            supported_options(target, role, parent, providers)
        except ModelLookupRequired as error:
            if source == "explicit":
                raise
            lookups.append(error.target)
        except ValueError as error:
            unavailable.append(str(error))
        else:
            targets.append(None if target in INHERITED else target)
    if source == "explicit" and unavailable:
        raise ValueError(unavailable[0])
    return {"source": source, "targets": targets, "unavailable": unavailable, "lookup": lookups}


def save_profile(path, profile):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as scratch:
        draft = Path(scratch) / PROFILE_NAME
        draft.write_text(json.dumps(profile, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        draft.chmod(0o600)
        draft.replace(path)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--t3-home", type=Path,
                        default=Path(os.environ.get("T3CODE_HOME") or Path.home() / ".t3"))
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("show", help="read the saved profile")
    for action in ("preview", "save"):
        command = commands.add_parser(action)
        command.add_argument("--catalog", required=True, type=Path, help="current T3 capability JSON")
        command.add_argument("--profile", required=True, type=Path, help="draft or approved profile JSON")
        if action == "save":
            command.add_argument("--confirmed", action="store_true", help="save after the user accepts this profile")
    resolve = commands.add_parser("resolve", help="return the current targets for a pstack role")
    resolve.add_argument("role", choices=ROLES)
    resolve.add_argument("--catalog", required=True, type=Path, help="current T3 capability JSON")
    resolve.add_argument("--override", type=Path, help="explicit T3 target selected for this task, as JSON")
    args = parser.parse_args(argv)
    path = args.t3_home.expanduser() / PROFILE_NAME
    if args.action == "show":
        result = load_profile(path)
    else:
        parent, providers = available_providers(read_json(args.catalog))
        if args.action == "resolve":
            override = read_json(args.override) if args.override else None
            if args.override and override is None:
                raise ValueError("An explicit override must name a target or inherit-parent")
            result = resolve_role(args.role, path, parent, providers, override)
        else:
            draft = read_json(args.profile)
            preview = args.action == "preview"
            if preview:
                draft = complete_draft(draft, path)
            result = prepare_profile(draft, parent, providers, preview=preview)
            if args.action == "save":
                if not args.confirmed:
                    raise ValueError("Review the preview and confirm the profile before saving")
                save_profile(path, result)
                print(f"Saved {path}", file=sys.stderr)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as error:
        sys.exit(str(error))
