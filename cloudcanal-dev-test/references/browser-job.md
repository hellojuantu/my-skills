# Collect Console page evidence

Default acceptance is Console API automation (`check_console_jobs.py api-job` + native target read-back, see [cloudcanal-dev-test](../SKILL.md)). Use the page steps below only when the user explicitly asks to use the page. The stop, readback, and Worker snapshot sections apply to both paths.

## When the user asks for the page

Open the requested Mini Console (or this round's claimed slot from [Mini release](mini-release.md)), verify the address bar origin, and reuse the logged-in session. Hand login, SSO, or identity checks to the user verbatim.

Mini primary account lives in `USER_EMAIL` inside `~/datasource-lab/cloudcanal-service/private/slot-<NN>/console.env` (never reuse an Air/default account). On `Account not exist`, compare against `USER_EMAIL` and do a read-only check of that slot's RDP schema; do not retry passwords.

Capture wizard screenshots and save redacted `create.json`, `detail.json`, `detail.png` (or `detail.jpg` for CUA), and post-start `query.json` in this round's evidence directory (Playwright/CDP can intercept `/cloudcanal/console/api/v1/inner/datajob/create` and `queryjob`), then validate:

```sh
python3 scripts/check_console_jobs.py browser-job "$directory" "$directory/query.json"
```

Review settings, full/incremental state, native target read-back, and CHECK counts. On failure, report the page reached, raw error, and missing evidence.

## Stop a new incremental acceptance job

After native read-back and the last incremental check (or after saving failure evidence), stop any incremental job created and started this round unless the user asks to keep it running. Use `stop-job` in [Console automation](../../cloudcanal-console-automation/SKILL.md#lifecycle) (or click Stop on the page when page mode was requested).

Query until `fsmActive=false` and every `INCREMENT` subtask is `STOP`, save `stopped-query.json` (`requestUrl`, `data.{dataJobId,fsmActive,dataTasks}`), and verify:

```sh
python3 scripts/check_console_jobs.py stopped-test-job --origin "$CONSOLE_ORIGIN" \
  --job-id "$JOB_ID" "$directory/stopped-query.json"
```

In parallel acceptance, detach each eligible incremental task you created as soon as all checks for that job are finished. Use the same procedure for an explicit detach request. Re-query before detaching and confirm `fsmActive=false` and the `INCREMENT` task is `STOP`. Console supports detach for sync or short-term sync migration jobs in `INCRE` or `CATCH_UP`. Use stop-only verification for jobs paused between checks and for ordinary stop requests on existing jobs. To detach, use the Console's **Detach Task** action (摘除任务) in page mode, or the Console automation CLI:

```sh
python3 ../cloudcanal-console-automation/scripts/create_datajob.py detach-incre-task \
  --base-url "$CONSOLE_ORIGIN" --cookie-file "$COOKIE_FILE" --job-id "$JOB_ID"
```

The CLI posts `{jobId}` to `/cloudcanal/console/api/v1/inner/datajob/detachincretask`. Query until the async `INCRE_TASK_DETACH` operation shows `SUCCESS` and the same incremental task reports `workerId: null`. If the task is already detached, use its current query response. Save that response with `workerId` retained:

```sh
python3 scripts/check_console_jobs.py stopped-test-job --require-detached \
  --origin "$CONSOLE_ORIGIN" --job-id "$JOB_ID" "$directory/detached-query.json"
```

Compare any persisted `taskPosition` before and after. To resume later, call `attach-incre-task` and query until the same `INCREMENT` task has a Worker. The attach operation can set `fsmActive=true` while the subtask stays `STOP`. If it stays `STOP`, call `start-job` using the same job ID.

Query until that task is `RUNNING`. If you have the original creation receipt, verify the new query using `check_console_jobs.py api-job --running-increment-id "$TASK_ID" "$directory" "$directory/resumed-query.json"`. Once the reader is ready, write a fresh marker at the source and read it back directly from the target.

Report job ID, incremental task IDs, final states, and the detach result when applicable. For deployed slots, continue at [Release and handoff](mini-release.md#release-and-handoff).

## Existing jobs and connection tests

After package replacement, resume an existing job and check state via `queryjob` (record persisted incremental position before stop and reader state after resume), native target read-back, and loaded JAR manifest. For connection/driver-only changes, record Console datasource ID, Worker cluster, options, and result (note when a test server is only protocol-compatible). If a page CHECK screenshot times out after `COMPLETE`, reopen by job ID read-only and match counts against `query-job`.

## Compare full and incremental rows

Declare the test matrix (source-target pairs, phases, modes, time zones, versions) up front and report the same dimensions, marking unrun pairs as not verified. Record phase, key/marker, expected source value, and actual target value per row (for LOB/binary: target type, NULL state, length, SHA-256, and native command exit receipt).

Sync and read back the full sample first; confirm incremental reader readiness (e.g., MySQL `Binlog Dump`) before writing the matching incremental sample. For timestamps, record UTC/epoch in a TSV with `full-<case>` / `cdc-<case>` (`phase`, `source_utc`, `target_utc`, `delta_seconds`, optional `datetime_equal`), then run:

```sh
python3 scripts/check_console_jobs.py phase-readback "$directory/compare.tsv" --expect correct
python3 scripts/check_console_jobs.py phase-readback "$directory/compare.tsv" --expect same-results
```

## Worker snapshot before release

After acquiring the slot claim, record `IDLE_CHECK_UTC`. Using an account that sees all jobs on the target Worker, clear extra filters and save every `listbypage` response as `{requestUrl, workerIp|workerId, capturedAt, data}` (`allJobCounts`, `jobVos`, subtasks/childJobs). Query any known unlisted job with `queryjob` in the same shape, then verify all files with `check_console_jobs.py idle` in [Mini release](mini-release.md).

## CHECK through the API

Use the API by default. In the CHECK wizard (when requested), wait for source database selection to settle before selecting the target database, then recheck selections and locate results by real database and table.
