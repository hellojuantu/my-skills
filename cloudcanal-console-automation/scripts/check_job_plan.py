#!/usr/bin/env python3
"""Check dry-run pairs and detach readback order in saved job handoff JSON."""

import argparse
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import re
import shlex
import sys

from cc_console.cli import build_parser
from cc_console.datajob import parse_id_list

LIFECYCLE = (
    "stop-job", "start-job", "continue-job", "attach-incre-task", "detach-incre-task",
    "restart-job", "replay-job", "delete-job", "activate-fsm", "inactivate-fsm", "operate-jobs",
)
READBACK = ("query-job", "list-console-jobs", "query-console-job")


def supported_commands(parser):
    # Aliases from argparse resolve to the same parser and handler.
    choices = next(action.choices for action in parser._actions if isinstance(action, argparse._SubParsersAction))
    canonical = {choices[name]: name for name in LIFECYCLE + READBACK}
    return {alias: canonical[choice] for alias, choice in choices.items() if choice in canonical}


def parse_action(command, parser, supported):
    if "create_datajob.py" not in command:
        return None
    lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    tokens = list(lexer)
    if tokens and re.fullmatch(r"python(?:3(?:\.\d+)?)?", Path(tokens[0]).name):
        tokens = tokens[1:]
    if len(tokens) < 2 or Path(tokens[0]).name != "create_datajob.py":
        raise ValueError("put the create_datajob.py invocation directly in its own action")
    command_name = supported.get(tokens[1])
    if command_name is None:
        return None
    if any(t and all(c in "();<>|&" for c in t) for t in tokens):
        raise ValueError("use one lifecycle command per action")
    with redirect_stderr(StringIO()), redirect_stdout(StringIO()):
        try:
            args = parser.parse_args(tokens[1:])
        except SystemExit:
            raise ValueError(f"invalid {command_name} arguments; see create_datajob.py {command_name} --help") from None
    args = vars(args)
    preview = args.pop("dry_run", False)
    args.pop("func")
    args["command"] = command_name
    job_ids = args.get("job_id")
    if isinstance(job_ids, str):
        job_ids = [job_ids]
    ids = parse_id_list(job_ids, "jobId") if job_ids else []
    if not ids and command_name in LIFECYCLE:
        raise ValueError("use --job-id to bind each lifecycle action to its job")
    extra = args.get("payload_json")
    if extra:
        if extra.startswith("@"):
            raise ValueError("use an inline --payload-json object so its job target can be checked")
        payload = json.loads(extra)
        if not isinstance(payload, dict) or "jobId" in payload:
            raise ValueError("omit jobId from --payload-json and set the job with --job-id")
    return command_name, ids, preview, args


def check_plan(plan):
    if not isinstance(plan, dict) or not isinstance(plan.get("jobs"), list) or not plan["jobs"]:
        raise ValueError("expected a handoff object with a nonempty jobs array")
    parser = build_parser()
    supported = supported_commands(parser)
    problems = []
    seen_jobs = set()
    for job in plan["jobs"]:
        if not isinstance(job, dict) or type(job.get("id")) is not int or job["id"] <= 0:
            raise ValueError("each job needs a positive integer id")
        job_id = job["id"]
        if job_id in seen_jobs or not isinstance(job.get("actions"), list):
            raise ValueError(f"job {job_id}: expected one record with an actions array")
        seen_jobs.add(job_id)
        previews = Counter()
        detach_action = None
        queried_async = False
        for index, action in enumerate(job["actions"], 1):
            where = f"job {job_id}, action {index}"
            if not isinstance(action, dict) or not isinstance(action.get("command"), str) or not action["command"].strip():
                problems.append(f"{where}: expected a nonempty command string")
                continue
            try:
                parsed = parse_action(action["command"], parser, supported)
                if parsed is None:
                    continue
                operation, target_ids, preview, args = parsed
                if target_ids and set(target_ids) != {job_id}:
                    raise ValueError(f"{operation} must target --job-id {job_id}")
                if operation in READBACK:
                    if detach_action is not None:
                        if operation == "query-console-job" or (
                            operation == "list-console-jobs" and args["label"] == "INCRE_TASK_DETACH"
                        ):
                            queried_async = True
                        elif operation == "query-job" and queried_async:
                            detach_action = None
                    continue
                if operation == "detach-incre-task" and not preview:
                    if detach_action is not None:
                        problems.append(detach_readback_problem(job_id, detach_action))
                    detach_action = index
                    queried_async = False
                signature = json.dumps(args, sort_keys=True)
                if preview:
                    previews[signature] += 1
                elif previews[signature]:
                    previews[signature] -= 1
                else:
                    raise ValueError(f"add an earlier {operation} --dry-run action with the same arguments")
            except ValueError as error:
                problems.append(f"{where}: {error}")
        if detach_action is not None:
            problems.append(detach_readback_problem(job_id, detach_action))
    return problems


def detach_readback_problem(job_id, action):
    return (f"job {job_id}, action {action}: after detach, query the INCRE_TASK_DETACH console job "
            f"and then use query-job --job-id {job_id} to read the detached task")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("handoff", type=Path)
    args = parser.parse_args()
    try:
        plan = json.loads(args.handoff.read_text(encoding="utf-8-sig"))
        problems = check_plan(plan)
    except (OSError, ValueError) as error:
        print(f"{args.handoff}: {error}", file=sys.stderr)
        return 1
    for error in problems:
        print(f"{args.handoff}: {error}", file=sys.stderr)
    if problems:
        return 1
    print(f"Job lifecycle handoff checks OK: {args.handoff}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
