# Verify a feature on Mini

## Launch

Start Bash at the `cc_new` workspace. For verification on an existing version, open a new evidence directory and use the slot's existing Console session. Select the slot by its origin-bound cookie. The commands use the slot 01 cookie by default.

```bash
set -euo pipefail
umask 077
export CC_WORKSPACE="$PWD"
export CC_DEV_TEST="${CODEX_HOME:-$HOME/.codex}/skills/cloudcanal-dev-test"
export CLOUDCANAL_WEB_DIR="$CC_WORKSPACE/clouddm-web"
export CC_COOKIE_FILE="${CC_COOKIE_FILE:-$HOME/.config/cloudcanal/slot01.cookie}"
export CC_BASE_URL="${CC_BASE_URL:-$(sed -n 's/^# origin=//p' "$CC_COOKIE_FILE")}"
: "${CC_BASE_URL:?Select a slot session saved by Console login --save-cookie}"
mkdir -p "$CC_WORKSPACE/artifacts"
export CC_VERIFY_RUN
CC_VERIFY_RUN=$(mktemp -d "$CC_WORKSPACE/artifacts/cloudcanal-verify.XXXXXX")
cc() { python3 "$CC_DEV_TEST/../cloudcanal-console-automation/scripts/create_datajob.py" \
    "$@" --base-url "$CC_BASE_URL" --cookie-file "$CC_COOKIE_FILE"; }
cc clusters | jq -c '.[] | {id, clusterName, workerCount}'
```

Use the cluster selected for the test. When the slot has exactly one cluster with Workers and no cluster was specified, the following selects it. For multiple candidates, set `CC_CLUSTER_ID` to the intended ID from the list.

```bash
if [[ -z ${CC_CLUSTER_ID:-} ]]; then
    CC_CLUSTER_ID=$(cc clusters | jq -er '
        [.[] | select(.workerCount > 0) | .id]
        | if length == 1 then .[0] else error("Select CC_CLUSTER_ID from the cluster list") end')
fi
export CC_CLUSTER_ID
```

The shared lab supplies the Console metadata, login, Worker registration, and test datasources. For a first install or a new build, follow [Mini slot release](mini-release.md#prepare-the-artifacts) before this session. A fresh matrix fixture has its own launch and teardown in the [feature map](../features/README.md).

## Doctor

Run the read-only check before driving a feature. It verifies the session against the chosen origin and looks up ONLINE Workers in the selected cluster. A configured cluster can work without a default cluster. Set `CC_EXPECT_WORKER_VERSION` when the case requires a particular Worker version. For a deployed patch, also match the loaded JAR hashes against the release manifest.

```bash
"$CC_DEV_TEST/scripts/verify_console_ready.sh" > "$CC_VERIFY_RUN/doctor.json"
cat "$CC_VERIFY_RUN/doctor.json"
```

## Drive

Pick the user action in the [feature map](../features/README.md). The Console CLI calls the frontend APIs. For a requested page run, capture the actual [page action and result](browser-job.md#when-the-user-asks-for-the-page). Record the particular entry and sub-feature exercised.

### Test a registered datasource

Define this function in the session shell. Pass the Console datasource type and numeric registration ID. A job can use it for either end. Each call saves the selected registration, cluster, request, and result in its own evidence directory.

```bash
test_ds_connection() (
    set -euo pipefail
    local ds_type=$1 ds_id=$2 receipt
    [[ $ds_id =~ ^[1-9][0-9]*$ ]] || { echo "Select a numeric datasource ID" >&2; return 2; }
    receipt=$(mktemp -d "$CC_VERIFY_RUN/connection-$CC_CLUSTER_ID-$ds_id.XXXXXX") || return 1
    printf 'Connection evidence in %s\n' "$receipt"
    registration() {
        cc query-ds --data-source-id "$ds_id" |
            jq -e --arg id "$ds_id" --arg type "$ds_type" '
                select((.id | tostring) == $id and
                       (.dataSourceType | ascii_downcase) == ($type | ascii_downcase))
                | {id, instanceId, dataSourceType}'
    }
    registration > "$receipt/before.json" || return 1
    printf 'POST %s/cloudcanal/console/api/v1/inner/datasource/connection datasource=%s cluster=%s\n' \
        "$CC_BASE_URL" "$ds_id" "$CC_CLUSTER_ID" > "$receipt/action.txt" || return 1
    cc test --data-source-id "$ds_id" --cluster-id "$CC_CLUSTER_ID" --non-interactive |
        sed 's/, host=.*//' > "$receipt/result.txt" || return 1
    grep -Fx "Datasource connection ok, id=$ds_id, clusterId=$CC_CLUSTER_ID" "$receipt/result.txt" || return 1
    registration > "$receipt/after.json" || return 1
    cmp "$receipt/before.json" "$receipt/after.json"
)
```

## Evidence

Keep the action, its response, and an independent observation in `$CC_VERIFY_RUN`. A connection check records the chosen registration, cluster, and live test result. For a sync job record the source and target types, versions, IDs, phase, and a native target read of the unique source marker. For a matrix, record the checkout revision, image or profile, selected cases, and their individual results. Keep login cookies, database credentials, and unredacted configuration outside the evidence directory.

For a job, use this function to save the fields checked by `api-job` and `stopped-test-job`. Call it after the requested state is visible, for example `capture_job_state "$job_id" > "$CC_VERIFY_RUN/redis-job/query.json"`. The [Redis recovery card](../features/redis/recovery.md#resume-the-original-console-task) also captures the checkpoint.

```bash
capture_job_state() {
    local path=/cloudcanal/console/api/v1/inner/datajob/queryjob
    cc call-api --path "$path" --set "jobId=$1" |
        jq -e --arg url "${CC_BASE_URL%/}$path" --argjson id "$1" '
            select((.code | tostring) == "1" and .data.dataJobId == $id)
            | {requestUrl: $url, capturedAt: (now | todateiso8601),
               data: (.data | {dataJobId, fsmActive,
                   dataTasks: [.dataTasks[] | with_entries(select(.key |
                       IN("dataTaskId", "dataTaskType", "dataTaskStatus", "workerId")))]})}'
}
```

## Cleanup

Stop the incremental job created for this run after its final read-back. Follow the [stop and detach rules](browser-job.md#stop-a-new-incremental-acceptance-job). Clean up only this run's fixture containers and keys. A connection-only run creates no jobs, keys, or services. Keep the evidence directory and recheck its contents after cleanup.

```bash
test -s "$CC_VERIFY_RUN/doctor.json"
ls -1 "$CC_VERIFY_RUN"
```

## Helpers

`verify_console_ready.sh` prints a redacted JSON receipt and exits nonzero on a failed API, Worker, or requested version check. The [Redis sync recipe](../features/redis/sync.md) uses `record_job_create.py RECEIPT` with the usual `create-job` options. It runs the Console's precheck and records the observed HTTP status and job ID. Use [check_console_jobs.py](../scripts/check_console_jobs.py) to validate saved job receipts.
