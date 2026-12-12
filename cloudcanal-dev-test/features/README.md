# CloudCanal verification by datasource and sync route

Open a [verification session](../references/verification-session.md) on the selected Mini Console. A datasource is a registered instance. The job assigns its source and target. Use the datasource pages for connection, source capture, or target writes. For a check that depends on both ends, look up the [sync route](#sync-routes).

| Datasource type | Scope of the current cards |
| --- | --- |
| [TiDB](tidb/README.md) | Worker connection, source table selection, source CDC and recovery with a SQL target |
| [Redis](redis/README.md) | Worker connection, component matrix, and Redis → Redis jobs |
| [Oracle](oracle/README.md) | Oracle as source, LogMiner V1 and V2 capture, and their component matrices |

Add a new datasource type when it has a feature to verify. Place its card under `features/<type>/` and identify which role it exercises.

## Sync routes

The Create Job wizard shows which modes the selected Console offers for a source and target. The table links the verification procedures for individual routes.

| Source | Target | What to verify |
| --- | --- | --- |
| Standalone Redis | Standalone Redis | [Incremental writes to the mapped DB](redis/sync.md) and [resuming the original Console task](redis/recovery.md#resume-the-original-console-task) |

For a new route, link the existing source and target procedures in one row. Add a card at `features/routes/<source>-to-<target>.md` when the combination needs its own setup, mapping, or expected result.

For a capture change, exercise the affected source event. For a writer or type-mapping change, exercise the affected source values and target format. Record the actual pair, versions, sync phase, and native target read-back. Query the mapped row on a SQL target or consume the marked event from the mapped Kafka topic using the job's message format. A passing result covers that direction and configuration.

Use the [shared data-path checks](../SKILL.md#check-a-data-path) for job creation, mapping, CHECK, and repair. Use [Datasource Lab](../../datasource-lab/SKILL.md#manual-install-on-mini) to provision test instances.
