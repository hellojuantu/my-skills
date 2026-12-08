---
name: cloudcanal-tidb-source-test
description: Run and verify CloudCanal TiDB source CDC regression tests, including raw/comparable span correctness, DML/DDL ordering, TiKV CDC stream errors, DEADLINE_EXCEEDED retry, not_leader, epoch_not_match, partition table changes, checkpoint recovery, and log/metric validation. Use when a user asks to test, validate, regression-test, or produce a CloudCanal TiDB source CDC test report and can provide CloudCanal task logs, source TiDB credentials, target database credentials, and any needed manual task parameter changes.
---

# CloudCanal TiDB Source Test

Run a CloudCanal TiDB source CDC regression pass focused on data consistency, region subscription recovery, and DDL barriers.

## Required Inputs

Confirm before running: log host/SSH access and log paths (`<TASK>_INCREMENT.log`, `apply_commit.log`, optional `diff.log`); source TiDB and target DB connection info + test DB; PD HTTP endpoint (`http://<pd-host>:2379`); task start time (to distinguish pre-task seed rows); whether destructive DDL (`TRUNCATE`/`PARTITION`) and manual `cdcStubTimeout`/`fastFailKeywords` DEADLINE testing are allowed. Never put passwords in skill files—use env vars.

## Workflow

1. Select cases from [references/case-plan.md](references/case-plan.md) and log rules from [references/log-verification.md](references/log-verification.md).
2. Ensure CloudCanal subscribes the dedicated test DB, capture log line offsets (`CC_START_OFFSET`) before each disruptive case, and write uniquely prefixed markers.
3. Use `scripts/tidb_cdc_db_tool.py` (`prepare-schema`, `counts`, `post-probe`, `combo-stress` — run `--help` for flags and `CC_SRC_*`/`CC_DST_*`/`CC_TEST_DB` env vars) and `scripts/scan_cloudcanal_logs.sh` (`CC_MAIN_LOG`, `CC_APPLY_LOG`, optional `CC_LOG_HOST`/`CC_LOG_USER`/`CC_LOG_PASS`).
4. Verify both target data and logs. Temporary nonzero `errRegionSize`/`uninitializedRegionSize` during disruption is normal if final metrics return to `0` and post-recovery DML syncs. Rows created before incremental task start are not CDC loss.

Report environment/paths, cases run, marker prefixes and counts, log/metric recovery evidence, manual parameter changes, and known non-issues.
