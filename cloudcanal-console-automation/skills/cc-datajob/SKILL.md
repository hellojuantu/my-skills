---
name: cc-datajob
description: Create CloudCanal data jobs and change subscriptions through the Console API.
---

# Data job automation

Use `$CLOUDCANAL_SKILL/scripts/create_datajob.py` (`create-job`, `edit-job`, `update-transfer-object`, `precheck`, `job-extra-configs`, `generate-migration-tip`). Run `<subcommand> --help` for modes, flags, and JSON override options.

## Create gotchas

- **RDB columns required**: `create-job` and `edit-job` populate source table `columns` from the console; never submit empty `columns` for full/full-sync RDB jobs (full sync silently writes target defaults while incremental looks healthy).
- **Async creation**: A returned `dataJobId` does not finish creation. Wait for the `DATA_JOB_CREATE` console job before starting or adding check children; on failure, query `query-console-job --summary` and record `consoleJobId`, failed step, handler, and message.
- **Copied datasource config**: Query and merge runtime config (`query-ds-config`) rather than hardcoding—especially TiDB `pdHost`, StarRocks/Doris/SelectDB HTTP/FE/BE hosts, and proxy fields (only when proxy mode is enabled). Saved secrets may be masked; supply credentials via env/external file.
- **Unfamiliar pairs**: Run `job-extra-configs --defaults` and pass decisions via `--extra-json`. For exact frontend replay, store captured payloads outside the skill directory, run `precheck --stage final` and `call-service --service ccDataJobCreate --dry-run`, then delete any secret-bearing capture after verification.

## Verify advanced request contracts

Do not rely on the simplified builder alone for these cases—derive payloads from frontend source/types/WebOp and pass via `--*-json @file` (browser capture only if the user asks for page operation):

- `processorConfigList` (virtual/implicit columns, transforms, wide tables, LLM embedding/chat)
- `dataFilter`, `dstUpdateCondition`, target partition/sink options (DRDS, TDSQL, StarRocks/Doris/SelectDB, Iceberg/Paimon/DeltaLake, Greptime, Hive)
- `schemaWhiteListLevel === DB`, table patterns, black action lists, custom PKs
- MQ/Pulsar/RabbitMQ/Tunnel schema-less formats, tenants/namespaces/vhosts/exchanges, DDL/data topics, partition counts
- DynamoDB multi-target/flattened schema, or tasks using `advancedSetting`, `syncPartitionInfo`, `migrationPropertiesConfig`, `patternMeta`, or cycle fields

## Modify subscription

`edit-job` mirrors `Process.vue` (`--add-table`, `--remove-table`, `--full` for full tasks). Pass `--processor-without-add-json '[]'` to explicitly clear saved processors; use `--reduce-config-json` / `--*-without-add-json` or `update-transfer-object --payload-json @file` for complex remaps.

For unwrapped endpoints, record the row from `audit_frontend_parity.py` before adding a wrapper; use `call-service` (or `call-api` for raw paths) until then.
