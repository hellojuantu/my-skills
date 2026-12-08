---
name: cloudcanal-tidb-source-test
description: Run and verify CloudCanal TiDB source CDC regression tests, including raw/comparable span correctness, DML/DDL ordering, TiKV CDC stream errors, DEADLINE_EXCEEDED retry, not_leader, epoch_not_match, partition table changes, checkpoint recovery, and log/metric validation. Use when a user asks to test, validate, regression-test, or produce a CloudCanal TiDB source CDC test report and can provide CloudCanal task logs, source TiDB credentials, target database credentials, and any needed manual task parameter changes.
---

# CloudCanal TiDB Source Test

Confirm inputs before running: log host/SSH access and paths (`<TASK>_INCREMENT.log`, `apply_commit.log`, optional `diff.log`), source TiDB + target DB credentials (env vars only), PD endpoint, task start time (pre-task seed rows are not CDC loss), and permission for destructive DDL or `cdcStubTimeout`/`fastFailKeywords` DEADLINE edits.

- **18-case plan**: use the canonical [e2e-case-plan.md](../cdc-integration/references/e2e-case-plan.md).
- **DB & stress tool**: `scripts/tidb_cdc_db_tool.py --help` (`prepare-schema`, `counts`, `post-probe`, `combo-stress`).
- **Log scanner**: `scripts/scan_cloudcanal_logs.sh` (holds all recovery & fatal marker patterns; pass `CC_MAIN_LOG`, `CC_APPLY_LOG`, and `CC_START_LINE` for line offsets or `CC_START_OFFSET` for byte offsets).
- **Log interpretation**: temporary nonzero `errRegionSize`/`uninitializedRegionSize` is acceptable if final metrics return to `0` and post-recovery DML syncs; `SKIP_SPAN_...` is normal for unsubscribed tables unless the subscribed table's own markers are lost.

Report environment/paths, cases run, marker counts, log/metric evidence, manual parameter edits, and known non-issues.
