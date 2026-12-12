#!/usr/bin/env bash
set -euo pipefail

: "${CC_BASE_URL:?Set CC_BASE_URL to the selected Console origin}"
: "${CC_COOKIE_FILE:?Select the login cookie for that origin}"
: "${CC_CLUSTER_ID:?Select the Worker cluster for this run}"
: "${CLOUDCANAL_WEB_DIR:?Set CLOUDCANAL_WEB_DIR to the clouddm-web checkout}"
if [[ ! $CC_CLUSTER_ID =~ ^[1-9][0-9]*$ ]]; then
    echo "CC_CLUSTER_ID must be a positive integer" >&2
    exit 2
fi

skill=$(cd -P -- "$(dirname -- "$0")/.." && pwd -P)
console=(python3 "$skill/../cloudcanal-console-automation/scripts/create_datajob.py")
session=(--base-url "$CC_BASE_URL" --cookie-file "$CC_COOKIE_FILE")

"${console[@]}" doctor "${session[@]}" --frontend-dir "$CLOUDCANAL_WEB_DIR" --check-api |
    jq -e 'if .console.apiCheck.ok == true then true
           else error(.console.apiCheck.reason // "Console API check failed") end' >/dev/null

"${console[@]}" call-service "${session[@]}" --frontend-dir "$CLOUDCANAL_WEB_DIR" \
    --service ccWorkerListWorker --set "clusterId=$CC_CLUSTER_ID" |
    jq -e --arg origin "${CC_BASE_URL%/}" --argjson cluster "$CC_CLUSTER_ID" \
        --arg expected "${CC_EXPECT_WORKER_VERSION:-}" '
        if (.code | tostring) != "1" then error(.msg // "Worker lookup failed") else .data end
        | map(select(.clusterId == $cluster and .workerState == "ONLINE") | {id, version})
        | if length == 0 then error("No ONLINE Worker in cluster \($cluster)")
          elif any(.[]; (.id | type) != "number" or (.version | type) != "string" or .version == "")
          then error("ONLINE Worker is missing its ID or version")
          elif $expected != "" and any(.[]; .version != $expected)
          then error("Expected Worker version \($expected), observed \(map(.version) | unique)")
          else {checkedAt: (now | todateiso8601), origin: $origin, clusterId: $cluster, onlineWorkers: .}
          end'
