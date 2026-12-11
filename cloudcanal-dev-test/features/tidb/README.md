# TiDB verification

Test Connection works with either TiDB registration. The other cards exercise TiDB as the source. The CDC and recovery procedures read a separate SQL target through the supplied PyMySQL probe.

| User action | Feature card |
| --- | --- |
| Test a registered datasource from the job’s Worker cluster | [Test Connection](connection.md) |
| Choose a database and table for a subscription | [Source table selection](source-tables.md) |
| Sync TiDB DML and DDL to the target | [Incremental sync](cdc.md) |
| Resume the same job or recover after a TiKV fault | [Checkpoint and fault recovery](recovery.md) |

For the complete decoder and CDC regression, follow the [integration suite](references/integration-suite.md).
