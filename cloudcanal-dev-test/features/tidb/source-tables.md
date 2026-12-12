# Select a TiDB source subscription table

Verify that the job wizard lists an existing table from the selected source.

## Sub-features

- Find a database and its table through the Console and match both names to the native TiDB catalog.

## How to get to it (user POV)

Open **Create Job** at `/#/data/job/create/process`, select the TiDB source and Worker cluster, and open the source database and table list.

## Driving it with the Console API and native SQL

Open a [verification session](../../references/verification-session.md) and run its doctor. Set `CC_TIDB_SOURCE_ID` to the source chosen in the wizard from the [TiDB registrations](connection.md#driving-it-with-the-console-api). Use the wizard's `CC_CLUSTER_ID`. Export `CC_TIDB_DB` and `CC_TIDB_TABLE` with the exact names of an existing source database and table. Its table picker calls `/cloudcanal/console/api/v1/inner/datasource/table/listNew`. These reads do not submit a job.

```bash
: "${CC_TIDB_DB:?Export the TiDB source database}" "${CC_TIDB_TABLE:?Export its table name}"
# Use the network selected in the wizard (PRIVATE or PUBLIC).
host_type=${CC_TIDB_HOST_TYPE:-PRIVATE}
cc list-dbs --data-source-id "$CC_TIDB_SOURCE_ID" --cluster-id "$CC_CLUSTER_ID" --host-type "$host_type" |
    jq -e --arg db "$CC_TIDB_DB" '
        map(select(.dbName == $db)) | select(length == 1) | .[0] | {dbName}' \
    > "$CC_VERIFY_RUN/tidb-picker-db.json"
host=$(cc query-ds --data-source-id "$CC_TIDB_SOURCE_ID" |
    jq -er --arg type "$host_type" 'if $type == "PRIVATE" then .privateHost else .publicHost end | strings | select(length > 0)')
cc call-service --service ccDataSourceTableListNew \
    --set dataSourceId="$CC_TIDB_SOURCE_ID" --set clusterId="$CC_CLUSTER_ID" \
    --set type=TiDB --set hostType="$host_type" --set host="$host" --set dbName="$CC_TIDB_DB" \
    --set endPointType=SOURCE --set tableSelectMode=LIST_ALL_AND_SELECT --set 'whiteTabs=[]' |
    jq -e --arg db "$CC_TIDB_DB" --arg table "$CC_TIDB_TABLE" \
        --argjson ds "$CC_TIDB_SOURCE_ID" --argjson cluster "$CC_CLUSTER_ID" '
        select((.code | tostring) == "1") | .data
        | map(select(.dbName == $db and .tableName == $table)) | select(length == 1) | .[0]
        | {dataSourceId: $ds, clusterId: $cluster, dbName, tableName, tableType, hasPk, hasUk}' \
    > "$CC_VERIFY_RUN/tidb-picker-table.json"
```

Read the native catalog on Mini using the same source endpoint. For the MySQL CLI, set `CC_TIDB_MYSQL_CNF` to a private client options file **on Mini** with the source connection and its TLS settings. If the fixture supplies its own native SQL client, execute the same SELECT in the selected database and save the matching JSON row at the same path. Keep passwords and client configuration out of the receipts.

```bash
: "${CC_TIDB_MYSQL_CNF:?Select the private MySQL client options file on Mini}"
sql="SELECT JSON_OBJECT('dbName', TABLE_SCHEMA, 'tableName', TABLE_NAME, 'tableType', TABLE_TYPE)
     FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_SCHEMA = DATABASE()"
python3 "$CC_DEV_TEST/scripts/run_mini_test.py" --workdir . -- \
    mysql --defaults-file="$CC_TIDB_MYSQL_CNF" --database="$CC_TIDB_DB" \
        --batch --raw --skip-column-names --execute="$sql" |
    jq -se --arg db "$CC_TIDB_DB" --arg table "$CC_TIDB_TABLE" '
        map(select(.dbName == $db and .tableName == $table)) | select(length == 1) | .[0]' \
    > "$CC_VERIFY_RUN/tidb-native-table.json"
```

```bash
jq -en --slurpfile picker "$CC_VERIFY_RUN/tidb-picker-table.json" \
    --slurpfile native "$CC_VERIFY_RUN/tidb-native-table.json" '
    ($picker | length) == 1 and ($native | length) == 1 and
    ([$picker[0].dbName, $picker[0].tableName] == [$native[0].dbName, $native[0].tableName])'
```

## Gotchas

The comparison must return `true`. The source picker requests primary-key metadata with `endPointType=SOURCE`. Unique-key lookup also depends on the Console account setting. Keep the native `tableType` such as `BASE TABLE` alongside the picker result. The picker can return `null` for `tableType` and `schemaName`.
