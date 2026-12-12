# Verify a Redis incremental write

A Redis sync job copies a new key to the intended target database. This case uses standalone Redis on each side and preserves the database index.

## Sub-features

- Create a filtered Redis sync job and read back its saved settings.
- Verify a new DB 3 key on the target and check that DB 0 stays empty for that key.
- Check that an existing matching key and a new single-key write outside the prefix stay absent on the target.

## How to get to it (user POV)

Open **Create Job** at `/#/data/job/create/process`, select the two Redis datasources, and choose incremental sync. The job appears in `/#/data/job/list`. Open its details to see the incremental subtask.

## Driving it with the Console API and redis-cli

Use the [Mini session](../../references/verification-session.md). Choose two distinct disposable Redis instances with native access. Set their numeric IDs as `CC_REDIS_SOURCE_ID` and `CC_REDIS_TARGET_ID` and use the [shared connection check](connection.md) on each. Check the Redis versions, topology, and instance identity with native `INFO server` and `INFO replication`. Use a test spec from `cc list-job-specs --mode increment` as `CC_REDIS_SPEC_ID`.

```bash
test_ds_connection REDIS "$CC_REDIS_SOURCE_ID"
test_ds_connection REDIS "$CC_REDIS_TARGET_ID"
run_id=$(python3 -c 'import uuid; print(uuid.uuid4().hex[:16])')
job_name="verify_redis_$run_id"
prefix="ccverify:$run_id:"
printf 'Mini run_id=%s\n' "$run_id"
extra=$(jq -cn --arg regex "^$prefix" \
    '{keyRegex:$regex, enableDbMapping:true, skipIncreRdb:true, deCycle:false}')
job_args=(--source-ds-id "$CC_REDIS_SOURCE_ID" --target-ds-id "$CC_REDIS_TARGET_ID"
    --cluster-id "$CC_CLUSTER_ID" --spec-id "$CC_REDIS_SPEC_ID" --non-interactive
    --mode increment --job-name "$job_name" --level P4 --no-struct-migration
    --source-schema-json '[]' --target-schema-json '[]' --mapping-json '[]' --extra-json "$extra")
mkdir "$CC_VERIFY_RUN/redis-job"
preview_job_count() {
    cc list-jobs --job-name "$job_name" | jq -e 'select(.allJobCounts == 0) | {allJobCounts}'
}
preview_job_count > "$CC_VERIFY_RUN/redis-job/preview-before.json"
cc create-job "${job_args[@]}" --dry-run
preview_job_count > "$CC_VERIFY_RUN/redis-job/preview-after.json"
```

In Bash on Mini, set `run_id` to the value printed above and set `CC_REDIS_SOURCE_CONTAINER` and `CC_REDIS_TARGET_CONTAINER` to the verified fixtures. The functions below read the fixture password from `/devqa/secret`. Use the corresponding native clients for other fixtures.

```bash
set -euo pipefail
redis_at() {
    local container=$1
    shift
    docker exec "$container" sh -ec '
        REDISCLI_AUTH=$(cat /devqa/secret)
        export REDISCLI_AUTH
        exec redis-cli -e --raw "$@"
    ' sh "$@"
}
src() { redis_at "$CC_REDIS_SOURCE_CONTAINER" "$@"; }
dst() { redis_at "$CC_REDIS_TARGET_CONTAINER" "$@"; }
prefix="ccverify:${run_id:?Use the run ID from the Console session}:"
key="${prefix}db3"
value="value-$run_id"
existing="${prefix}existing"
outside="ccverify-outside:$run_id"
for db in 3 0; do
    test "$(src -n "$db" EXISTS "$key" "$existing" "$outside")" = 0
    test "$(dst -n "$db" EXISTS "$key" "$existing" "$outside")" = 0
done
test "$(src -n 3 SET "$existing" "$value" NX EX 600)" = OK
```

Return to the Console session to create the job.

```bash
receipt="$CC_VERIFY_RUN/redis-job/create.json"
python3 "$CC_DEV_TEST/scripts/record_job_create.py" "$receipt" \
    --base-url "$CC_BASE_URL" --cookie-file "$CC_COOKIE_FILE" "${job_args[@]}"
job_id=$(jq -er '.dataJobId' "$receipt")
```

The preview queries Console metadata. The real create runs the precheck and returns the job ID. Wait for async creation to succeed. Read the four SOURCE settings using `cc list-job-configs --job-id "$job_id" --config-name keyRegex` and the same command for `enableDbMapping`, `skipIncreRdb`, and `deCycle`. Match the four values to the create request before `cc continue-job --job-id "$job_id"`. Once the incremental task is running, [capture its state](../../references/verification-session.md#evidence) in `$CC_VERIFY_RUN/redis-job/query.json`. Wait for the reader log to show a replication handshake before writing the marker.

Back in the Mini Bash session, write two separate commands to DB 3 after the reader handshake. Read the excluded keys after the included write reaches the target.

```bash
written_at=$(date -u +%Y-%m-%dT%H:%M:%SZ)
test "$(src -n 3 SET "$outside" "$value" NX EX 600)" = OK
test "$(src -n 3 SET "$key" "$value" NX EX 300)" = OK
for attempt in {1..60}; do
    [[ $(dst -n 3 GET "$key") == "$value" ]] && break
    sleep 1
done
observed=$(dst -n 3 GET "$key")
db0_exists=$(dst -n 0 EXISTS "$key")
jq -n --arg key "$key" --arg expected "$value" --arg actual "$observed" \
    --arg written "$written_at" --argjson db0 "$db0_exists" \
    '{key: $key, sourceDb: 3, targetDb: 3, expected: $expected, actual: $actual,
      writtenAt: $written, readAt: (now | todateiso8601), targetDb0Exists: $db0}'
test "$observed" = "$value"
test "$db0_exists" = 0
for control in "$existing" "$outside"; do
    test "$(src -n 3 GET "$control")" = "$value"
    for db in 3 0; do
        count=$(dst -n "$db" EXISTS "$control")
        jq -cn --arg key "$control" --argjson db "$db" --argjson count "$count" \
            '{key: $key, targetDb: $db, exists: $count}'
        test "$count" = 0
    done
done
```

Save the observations and Mini exit status in the evidence directory. Run `check_console_jobs.py api-job` on the create and post-start receipts. For a stop and restart journey, continue with [Redis checkpoint recovery](recovery.md). At the end, [stop the new job](../../references/browser-job.md#stop-a-new-incremental-acceptance-job). On each fixture, delete each run-owned key only if its value still matches and verify `EXISTS` returns zero.

## Gotchas

- Different Console IDs can name the same Redis server. Check native identity before writing.
- `skipIncreRdb=true` starts with new commands. Keys written before the reader is ready do not establish a failed transfer. With `skipIncreRdb=false`, the first PSYNC can also load an RDB.
- If creation loses its response, look up the unique job name before retrying. The recorder reserves the receipt path before sending the create request.
