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

Report job ID, incremental task IDs, and final states (or blocker + last observed state). For deployed slots, continue at [Release and handoff](mini-release.md#release-and-handoff).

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
