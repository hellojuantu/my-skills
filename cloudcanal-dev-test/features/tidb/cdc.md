# Verify TiDB incremental sync

Follow a committed source change from a TiDB table through its CloudCanal subscription to the target.

## Sub-features

- Check insert, update, and delete on the same row.
- Check subscribed DDL ordering, partitions, or mixed-case table names with the corresponding [CDC case](references/e2e-case-plan.md#cases-7-12-dml-ddl-partition-and-case-sensitivity).

## How to get to it (user POV)

Select a TiDB source, a separate target, and the [subscription tables](source-tables.md) in **Create Job**. Open the job from the Console job list and locate its incremental task.

## Driving it with the Console and database clients

1. Open the [verification session](../../references/verification-session.md). For the supplied test tables, follow the [schema and task setup](references/e2e-case-plan.md#environment-and-task-setup). Record the job and task IDs, Worker, start time, subscribed table, database endpoints, and initial log offsets. Load database credentials privately on Mini.
2. After the puller initializes and its resolved timestamp advances, carry out [case 7](references/e2e-case-plan.md#case-7-ordinary-committed-insertupdatedelete). Save the source write and the target read after each commit. Compare the marked row's values after insert and update, then confirm its absence after delete.
3. For a fresh post-case probe, run the [database helper](scripts/tidb_cdc_db_tool.py) in a Mini Python environment with PyMySQL and the case plan's connection settings. Set `CC_TIDB_TABLE` to the subscribed table with the case 7 columns (`cc_cdc_dml_main` in the bundled schema). Run this command from the TiDB directory.

   ```bash
   python3 scripts/tidb_cdc_db_tool.py post-probe --table "${CC_TIDB_TABLE:?Select the subscribed DML fixture}" \
       --marker "${CC_RUN_ID:?Set a unique run ID}_post"
   ```

Keep the target reads with the job state and [clean up the test job](../../references/browser-job.md#stop-a-new-incremental-acceptance-job) when the selected cases finish.

## Gotchas

- The incremental reader needs a PD endpoint and access to the source TiKV nodes. A TiDB instance using `unistore` can pass SQL Test Connection and table selection. Use a TiKV-backed registration for the CDC and recovery drives.
- Record when the incremental task became ready. Rows written before an incremental-only task started are outside its capture window.
- The [integration suite](references/integration-suite.md) defines the separate offline baseline, real TiDB Row V1/V2 decoder tests, and 18-case source-to-target run. Its [case plan](references/e2e-case-plan.md#destructive-opt-in) specifies the required topology and destructive opt-in for relevant cases.
