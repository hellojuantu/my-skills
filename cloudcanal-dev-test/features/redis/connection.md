# Test a registered Redis connection

Test Connection asks a selected Worker cluster to connect to a Redis datasource with its saved settings.

## Sub-features

- Test an existing Redis registration on the selected cluster and capture the result.

## How to get to it (user POV)

Open the Console datasource list at `/#/ccdatasource`. Open **Test Connection** for the registered Redis instance and select the Worker cluster. The Console CLI's `test` command calls the same connection endpoint.

## Driving it with the Console API

Start the [verification session](../../references/verification-session.md) and run its doctor. List the registered Redis instances and select the test registration by its Console numeric ID.

```bash
cc list-ds --type REDIS | jq -c '.[] | {id, instanceId, instanceDesc}'
```

Set `CC_REDIS_DS_ID` to the selected ID. Define the [shared connection check](../../references/verification-session.md#test-a-registered-datasource) in the same Bash session.

```bash
test_ds_connection REDIS "${CC_REDIS_DS_ID:?Select a registered Redis datasource ID}"
```

The CLI must exit successfully. Its `Datasource connection ok` line identifies the selected datasource and cluster. The before and after registrations identify the same Redis instance. Keep these files through session cleanup.

## Gotchas

- A saved registration or a Worker marked ONLINE does not exercise the connection. Run `cc test`.
- Report missing registrations or access errors with the selected slot and cluster. A connection test proves connectivity. Use the [sync feature](sync.md) to prove replication.
