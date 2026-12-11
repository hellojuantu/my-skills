# Test a TiDB datasource connection

A Worker tests the saved connection settings of a selected TiDB registration.

## Sub-features

- Verify the registered instance and test it on the Worker cluster used by the job.

## How to get to it (user POV)

Open the Console datasource list at `/#/ccdatasource`, select the registered TiDB instance, and choose **Test Connection** and the Worker cluster.

## Driving it with the Console API

Open a [verification session](../../references/verification-session.md) and run its doctor. List TiDB registrations and set `CC_TIDB_DS_ID` to the numeric ID of the instance to check.

```bash
cc list-ds --type TiDB | jq -c '.[] | {id, instanceId, instanceDesc}'
```

Define the [shared connection check](../../references/verification-session.md#test-a-registered-datasource) in the same Bash session. It submits the datasource page's Test Connection request.

```bash
test_ds_connection TiDB "${CC_TIDB_DS_ID:?Select a registered TiDB datasource ID}"
```

Keep the connection evidence with the doctor receipt.

## Gotchas

A successful connection receipt covers Worker connectivity. Use [incremental sync](cdc.md) to verify delivery of source changes to the target.
