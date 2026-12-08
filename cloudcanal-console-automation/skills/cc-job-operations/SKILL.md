---
name: cc-job-operations
description: Operate CloudCanal jobs, config, schedules, and positions through the Console API. Use for start, stop, retry, config repair, and position changes, not for creating datasources.
---

# Job operations

Use `$CLOUDCANAL_SKILL/scripts/create_datajob.py` and run `<subcommand> --help` for flags (`--base-url`, `--cookie-file`, `--dry-run`).

## Lifecycle

Commands: `start-job`, `continue-job`, `stop-job`, `restart-job`, `replay-job`, `operate-jobs`.

- First activation of an `autoStart=false` job (`fsmActive=false`, `INIT`) uses `continue-job` (`BUILD_STRUCT`, if present, must be `COMPLETE`). `start-job` refuses unactivated jobs and is for resuming stopped jobs. `WAIT_START` is a scheduler state—do not activate again.
- These commands operate the target Console directly and never check or release slot claims (see [Mini release](../../../cloudcanal-dev-test/references/mini-release.md) for deploys).

## FSM and delete cleanup

When deletion fails because an FSM is active, use wrapped FSM commands (`list-fsm`, `query-fsm`, `inactivate-fsm`) rather than guessing raw paths. When the user authorizes cleanup, prefer one command:

```bash
python3 "$CLOUDCANAL_SKILL/scripts/create_datajob.py" delete-job \
  --base-url "$CC_BASE_URL" --cookie-file "$CC_COOKIE_FILE" \
  --job-id 81 --delete-children --stop-first --inactivate-fsm
```

If deletion still fails, query `query-fsm` and `query-job` and report the backend error, FSM ID, and task status.

## Logs and async console jobs

Commands: `tail-task-log`, `tail-worker-log`, `grep-operation-log`, `query-console-job --summary`, `operate-console-job --action retry`. (`--contains` filters matching lines, not whole files.)

## Configs

Commands: `get-job-config`, `list-job-config-tags`, `list-job-configs`, `update-job-configs`, `export-job-config`, `job-config-template --preview`.

### Repair copied datasource configs

Because jobs snapshot datasource config at creation, updating a datasource does not fix existing jobs:

1. Inspect affected keys with `list-job-configs --job-id <id> --config-name <key>` to get each entry's `endPointType` and `configType` (e.g., `SOURCE:DATASOURCE`).
2. Update via `update-job-configs --job-id <id> --config NAME:END_POINT_TYPE:CONFIG_TYPE:value --dry-run`, then apply.
3. Retry the failed async task via `operate-console-job --action retry --console-job-id <cid> --console-task-id <tid>`.
4. If test data was initialized on the old endpoint, reinitialize it on the new endpoint or recreate the job—retrying only repairs config.

## Positions, scheduling, and follow-up jobs

- Positions: query dynamic form via `position-ops` first, then `fetch-current-pos`, `update-incre-pos`, `reset-position`, or `reset-pos-to-current`.
- Scheduling: `time-schedule`, `manual-schedule`.
- Follow-up: `can-add-revise-task`, `add-revise-task`, `add-check-child-job`, `attach-incre-task`, `detach-incre-task`.
- Unwrapped endpoints: `call-service --service <key> --dry-run` (or `call-api --path <path>`); `--set k=v` parses JSON scalars.
