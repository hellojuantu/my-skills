#!/usr/bin/env python3
"""Check the current commit's GitHub push workflow, optionally pushing it first."""

import argparse
import json
import math
import subprocess
import sys
import time


def command(*args):
    return subprocess.check_output(args, text=True, timeout=60).strip()


def wait_for_checks(repo, branch, sha, timeout, interval):
    deadline = time.monotonic() + timeout
    while True:
        runs = json.loads(command(
            'gh', 'run', 'list', '--repo', repo, '--branch', branch, '--commit', sha,
            '--event', 'push', '--workflow', 'Checks', '--limit', '100',
            '--json', 'databaseId,headSha,status,conclusion,url',
        ))
        runs = [run for run in runs if run['headSha'] == sha]
        if runs:
            # Repeated pushes of the same commit must use the newest run.
            run = max(runs, key=lambda row: row['databaseId'])
            print(f"Checks {run['status']}: {run['url']}", flush=True)
            if run['status'] == 'completed':
                if run['conclusion'] == 'success':
                    print(f"Push verified: {sha} — {run['url']}", flush=True)
                    return 0
                print(f"Checks failed: {run['conclusion']} — {run['url']}", file=sys.stderr)
                subprocess.run([
                    'gh', 'run', 'view', str(run['databaseId']), '--repo', repo, '--log-failed',
                ], check=False)
                return 1
        else:
            print(f"Waiting for push Checks on {sha}", flush=True)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            print('Checks did not succeed before the timeout; push is not verified.', file=sys.stderr)
            return 1
        time.sleep(min(interval, remaining))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--push', action='store_true', help='push the current branch to origin first')
    parser.add_argument('--timeout', type=float, default=900, help='maximum wait in seconds')
    parser.add_argument('--interval', type=float, default=10, help='poll interval in seconds')
    args = parser.parse_args(argv)
    if not all(math.isfinite(value) and value > 0 for value in (args.timeout, args.interval)):
        parser.error('timeout and interval must be positive')
    try:
        sha = command('git', 'rev-parse', 'HEAD')
        branch = command('git', 'symbolic-ref', '--quiet', '--short', 'HEAD')
        remote = command('git', 'remote', 'get-url', '--push', 'origin')
        repo = command('gh', 'repo', 'view', remote, '--json', 'nameWithOwner', '--jq', '.nameWithOwner')
        if args.push:
            if command('git', 'status', '--porcelain'):
                raise ValueError('Commit or remove working-tree changes before make push.')
            # Use gh's existing login without changing credential configuration.
            subprocess.run([
                'git', '-c', 'credential.helper=', '-c',
                'credential.helper=!gh auth git-credential', 'push', 'origin',
                f'{sha}:refs/heads/{branch}',
            ], check=True)
        return wait_for_checks(repo, branch, sha, args.timeout, args.interval)
    except (subprocess.SubprocessError, OSError, ValueError, KeyError) as error:
        print(f'Push verification failed: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
