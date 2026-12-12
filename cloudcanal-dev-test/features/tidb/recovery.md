# Verify TiDB checkpoint and TiKV fault recovery

A running sync job should catch up after a stop or a TiKV stream interruption and keep delivering new source changes.

## Sub-features

- Resume the original incremental task from its checkpoint.
- Recover from TiKV stream errors, split or leader changes, and verify post-recovery data, logs, and metrics.

## How to get to it (user POV)

Open the TiDB sync job from the Console job list. Use its Stop and Start actions for checkpoint recovery. For a TiKV fault, use the isolated test topology specified in the [case plan](references/e2e-case-plan.md#required-topology).

## Driving it with the Console, database clients, and task logs

1. Start with a working [TiDB sync job](cdc.md). Record its job and incremental task IDs, Worker, saved position, PD endpoint, and access to the incremental task log, `apply_commit.log`, and `diff.log` when available.
2. For [checkpoint restart](references/e2e-case-plan.md#case-15-checkpoint-restart), wait for the baseline marker on the target, stop the original task, and write a second unique marker at the source while it is stopped. Confirm that marker is absent at the target. Resume the same task, write a third marker, and read all three from the target. Compare the stopped `taskPosition.positionTimestamp` with the timestamp in parentheses in the resumed task's `Init position success` log line. Save that line and the subscribed table's `Puller is initialized` line from the new log window. The [Console procedure](../../references/browser-job.md#stop-a-new-incremental-acceptance-job) shows how to capture and check the state transitions.
3. For a fault case, capture the actual error and the [expected recovery sequence](references/e2e-case-plan.md) after the recorded offset. On the log host or on Mini with the log host configured, invoke the [log scanner](scripts/scan_cloudcanal_logs.sh) from this TiDB directory. Set `CC_MAIN_LOG`, optional `CC_APPLY_LOG`, and either `CC_START_LINE` or `CC_START_OFFSET`.

   ```bash
   bash scripts/scan_cloudcanal_logs.sh
   ```

4. Check final region metrics and use the [post-case probe](cdc.md#driving-it-with-the-console-and-database-clients). Save the marker values, log paths, scan offsets, and all task parameter changes. Restore the prior parameters.

## Gotchas

- Transient nonzero `errRegionSize` or `uninitializedRegionSize` can occur during recovery. Both should return to zero and the post-recovery DML should reach the target. For `SKIP_SPAN_...`, check whether the referenced table was subscribed and whether its expected markers arrived.
- The [case plan](references/e2e-case-plan.md#destructive-opt-in) covers permissions for destructive DDL, timeout injection, and topology changes. Confirm the permitted scope before changing `cdcStubTimeout` or `fastFailKeywords`. Mark an unobserved fault as `NOT TRIGGERED`.
