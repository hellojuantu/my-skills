# Redis matrix and checkpoint recovery

The Redis matrix checks component behavior with isolated fixtures. On the Mini Console, a Redis sync job can stop and resume its original incremental task, apply writes from the pause, and continue applying new writes.

## Sub-features

- `redis-matrix` runs selected Redis component cases by image, group, and case name.
- `redis-checkpoint` verifies component recovery, including DB selection after restart and the handling of failed writes and replication gaps.
- `redis-console-resume` verifies the original task and target values after a Console stop and restart.

## How to get to it (user POV)

- In the `cloudcanal` checkout, open `ds-plugins/ds-redis/src/test/scripts/README-redis-matrix.md`. Run `run_redis_matrix.py --list` to find case names, or run the bundled script on Mini.
- On the selected Mini Console, open a Redis sync job and use its Stop and Start actions. Use [Console automation](../../../cloudcanal-console-automation/SKILL.md#lifecycle) by default. Use the [Console page workflow](../../references/browser-job.md#when-the-user-asks-for-the-page) when requested.

## Driving it with the Redis matrix and Console

Set `CC_WORKSPACE` to the absolute `cc_new` path, `CC_DEV_TEST` to the skill directory, and `CC_VERIFY_RUN` to the local evidence directory for this run. Use Python 3 and Docker on Mini. For the Console check, use a test Redis source and target with native read access, a logged-in session on the chosen Mini Console, and a running incremental task. Record the Redis versions, topology, database mapping, and `skipIncreRdb` setting.

### Run one matrix case

1. **Prepare the bundle.** Build on Air or Pro with the following command, or use a complete `redis-matrix` bundle from the revision under test. Record the revision. Copy the entire directory to a fresh Mini working directory, preserving `main/`, `test/`, `lib/`, and `scripts/`. Use the SSH alias from [Mini setup](../../skills/cc-setup/SKILL.md).

   ```sh
   cd "$CC_WORKSPACE/cloudcanal"
   redis_scripts=ds-plugins/ds-redis/src/test/scripts
   ./gradlew -I "$redis_scripts/redis_matrix_bundle.gradle" :ds-redis:redisMatrixBundle
   ```

   From the same checkout, prepare a fresh Mini directory and copy the bundle.

   ```sh
   git rev-parse HEAD > "$CC_VERIFY_RUN/matrix-revision.txt"
   MINI_SSH_HOST=$(sed -n 's/^MINI_SSH_HOST=//p' "$CC_DEV_TEST/skills/cc-setup/mini.env")
   MINI_REDIS_DIR=$(python3 "$CC_DEV_TEST/scripts/run_mini_test.py" --workdir datasource-lab -- \
       sh -c 'mkdir -p private/verification && mktemp -d "$PWD/private/verification/redis-XXXXXXXX"')
   scp -qr ds-plugins/ds-redis/build/redis-matrix "$MINI_SSH_HOST:$MINI_REDIS_DIR/"
   ```

2. **Run one image and case.** The list command prints `checkpoint db-3-restart`. The run command creates `results` under `MINI_REDIS_DIR`. Use a fresh or empty output directory for each run.

   ```sh
   python3 "$CC_DEV_TEST/scripts/run_mini_test.py" --workdir "$MINI_REDIS_DIR" -- \
     python3 redis-matrix/scripts/run_redis_matrix.py --group checkpoint --case db-3-restart --list
   python3 "$CC_DEV_TEST/scripts/run_mini_test.py" --workdir "$MINI_REDIS_DIR" -- \
     python3 redis-matrix/scripts/run_redis_matrix.py --bundle redis-matrix --output results \
       --image redis:7.4.2 --group checkpoint --case db-3-restart --jobs 1
   ```

3. **Read the evidence.** Retain the Mini host and exit receipt. Check the selected case, both phases, and the saved position before removing the Mini scratch directory.

   ```sh
   scp -qr "$MINI_SSH_HOST:$MINI_REDIS_DIR/results" "$CC_VERIFY_RUN/redis-matrix"
   results="$CC_VERIFY_RUN/redis-matrix"
   jq -e '.results | length == 1 and (.[0] |
       .image == "redis:7.4.2" and .group == "checkpoint" and .case == "db-3-restart" and .status == "PASS")' \
       "$results/matrix.json"
   case_dir="$results/01-checkpoint-db-3-restart"
   grep -F 'REDIS_CHECKPOINT_PASS db-start' "$case_dir/runner.log"
   grep -F 'REDIS_CHECKPOINT_PASS db-resume' "$case_dir/runner.log"
   test -s "$case_dir/position.json"
   ```

   The probe checks partial resync, the target value in DB 3, and the unchanged value in DB 0. On failure, collect the same results directory and read the case's `reason`, `runner.log`, and `redis.log` if present.

### Resume the original Console task

1. **Establish a baseline.** Use the [incremental write recipe](sync.md) on a job created for this run. Keep its create receipt, job ID, numeric `INCREMENT` task ID, Worker, and native baseline read-back. Use its evidence directory for subsequent snapshots.
2. **Pause and write.** Run `stop-job` with the original job ID. Poll `query-job` until `fsmActive=false` and every `INCREMENT` task is `STOP`. Save the redacted response and the stopped checkpoint. Write a second unique key at the source while the task is stopped, and verify it is absent on the mapped target. Keep the task attached during the pause.
3. **Resume and read back.** Run `start-job` with the same job ID. Query until the same `INCREMENT` task is `RUNNING` on a Worker. Read the exact paused key and value from the target. After reader readiness, write a third unique key at the source and read it back from the target. Use separate keys so the new write cannot overwrite the paused-period evidence. Record each write time, target read time, source and target DB, and expected and actual values. For a DB mapping check, also verify the wrong DB lacks the test keys where that DB exists.
4. **Save Console evidence.** [Capture the job state](../../references/verification-session.md#evidence) before stop, while stopped, and after resume. At the same points, use this function to read the selected task's Redis checkpoint. Save its stopped and post-resume outputs alongside `create.json`; compare the saved DB index and offsets. Record the reader's `PSYNC` and `CONTINUE` or the source's `sync_partial_ok` and `sync_full` counters when asserting partial resync. If the saved position is missing, report the missing checkpoint evidence.

   ```bash
   redis_checkpoint() {
       cc query-job --job-id "$1" | jq -e --argjson task "$2" '
           def decoded: if type == "string" then fromjson else . end;
           .dataTasks[] | select(.dataTaskType == "INCREMENT" and .dataTaskId == $task)
           | (.taskPosition | decoded) as $pos
           | ($pos.commonIncrePosStr | decoded | map({dbIndex, offset, initialSync, master, masterReplId})) as $entries
           | select(any($entries[]; .master == true and .initialSync == false and .dbIndex == 3
               and (.offset | type) == "number" and .offset >= 0
               and (.masterReplId | type) == "string" and (.masterReplId | length) > 0))
           | {taskId: .dataTaskId, positionTimestamp: $pos.positionTimestamp, entries: $entries}'
   }
   ```

   For these dedicated standalone DB 3 fixtures, wait for the baseline DB 3 write to appear in the saved checkpoint before stopping. The initial position created with the job can already have a numeric offset. Set `TASK_ID` to the original incremental task ID. Save `redis_checkpoint "$job_id" "$TASK_ID"` during the pause and again after both keys arrive. Validate the original create receipt against the resumed state.

   ```sh
   python3 "$CC_DEV_TEST/scripts/check_console_jobs.py" api-job \
     --running-increment-id "$TASK_ID" "$CC_VERIFY_RUN/redis-job" \
     "$CC_VERIFY_RUN/redis-job/resumed-query.json"
   ```

5. **Close the acceptance job.** Follow the stop and evidence checks for a job created and started for this run, unless the user asks to keep it running. Detach eligible tasks when the parallel acceptance workflow calls for it. Retain the evidence. [Stop a new incremental acceptance job](../../references/browser-job.md#stop-a-new-incremental-acceptance-job)

## Gotchas

- The matrix exit code can be zero when every selected case is `EXCLUDED`. Check the requested case's row in `matrix.json`. Snapshot-skip cases require `HEXPIRE`. For supported cases, defaults, and coverage limits, use the checkout's `README-redis-matrix.md` and `--list`.
- Matrix artifacts prove the component path in the fixture. `db-3-restart` writes its marker after the probe resumes. The Console pause test supplies evidence for the real job, persisted position, and paused-period write. The failover group needs a host JDK 17 and free loopback ports, saves `junit.log` and `result.json`, and uses a test target writer.
- Record the stop response, paused write, target absence, resume, and target read-back in order from the same driver. The Console client and the native Redis probe can timestamp responses on different machines.
- Check that the replication backlog can cover the Console pause if the expected result is partial resync. With a saved position and `skipIncreRdb=true`, a `FULLRESYNC` response reports a command gap and retains the saved position. With `skipIncreRdb=false`, the reader can apply the RDB and continue. Report which path you observed.
- Runners remove their own fixture containers at exit. If a run is interrupted, check for leftover containers from that run and remove only those. Keep the matrix and Console evidence through cleanup.
