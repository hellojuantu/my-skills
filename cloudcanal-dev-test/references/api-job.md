# Accept through the Console API by default

Use [Console automation](../../cloudcanal-console-automation/SKILL.md) for datasource/job creation, configuration, start, and queries. Use [page evidence](browser-job.md) only when the user asks to operate the page.

1. Confirm Console origin, matching slot cookie session, and Worker cluster. For an unfamiliar source-target pair, check frontend source/types/WebOp and `--dry-run` first; do not open the browser wizard first.
2. After create, read back saved config, subscription, and mapping. Wait for async creation before starting. First-time activation (`fsmActive=false`, `INIT`) uses `continue-job` (`start-job` enforces this and refuses unactivated jobs).
3. Save redacted `create.json` (`requestUrl`, `method`, `httpStatus`, `code`, `dataJobId`) and post-start `query.json` (`requestUrl`, `data.{dataJobId,fsmActive,dataTasks}` plus CHECK counts/time when needed) in this round's evidence directory, then run:

```sh
python3 scripts/check_console_jobs.py api-job "$directory" "$directory/query.json"
```

4. A started job does not prove data correctness. Verify full load against the prepared sample; for incremental, confirm reader readiness, write a uniquely marked change, and read it back from the target engine (for binary data, verify bytes, length, and hash separately for full and incremental).
5. Run shared checks as needed:
   - [Stop a new incremental acceptance job](browser-job.md#stop-a-new-incremental-acceptance-job) (`stopped-test-job`)
   - [Compare full and incremental rows](browser-job.md#compare-full-and-incremental-rows) (`phase-readback`)
   - [Worker snapshot before release](browser-job.md#worker-snapshot-before-release) (`idle`)
   - CHECK freshness: `scripts/check_console_jobs.py fresh-check`

Report real entry, job/task IDs, API state, native target read-back, post-stop state, and anything unfinished.
