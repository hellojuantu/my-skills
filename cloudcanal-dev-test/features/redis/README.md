# Redis verification

Test Connection works with either Redis registration. The Console sync and resume checks use standalone Redis at both ends. The component matrix runs with its own fixtures.

| User action | Feature card | Passing evidence |
| --- | --- | --- |
| Test a registered datasource from a Worker cluster | [Test Connection](connection.md) | The live test succeeds for the selected registration and cluster. |
| Sync a new key to the mapped database | [Incremental sync](sync.md) | The native target returns the expected value in DB 3. The key is absent in DB 0. |
| Resume a stopped incremental task | [Checkpoint recovery](recovery.md#resume-the-original-console-task) | The original task resumes and delivers both a paused-period write and a post-resume write. |
| Check DB selection across a component restart | [Redis matrix](recovery.md#run-one-matrix-case) | The selected image and case report `PASS`, with the saved position and both phases in the runner log. |
| Inspect replication lag or bidirectional Cluster writes | [Heartbeat and Cluster matrix cases](#heartbeat-and-cluster-matrix-cases) | Each selected case reports `PASS` and its runner log records the observed behavior. |

## Heartbeat and Cluster matrix cases

Use the [matrix bundle on Mini](recovery.md#run-one-matrix-case). Select these cases when checking reader progress or transaction-based loop prevention.

| Group and case | What the component checks |
| --- | --- |
| `heartbeat / caught-up` | A caught-up reader can publish a heartbeat while the saved checkpoint still trails the source. The runner reports both offset gaps. |
| `heartbeat / behind` | A reader beyond its offset tolerance reports a gap and withholds the caught-up heartbeat. |
| `tx-sign / cluster-tx-unfiltered-bidi` | Writes travel in both directions between two Redis Clusters without a key filter. With `TX_SIGN`, one increment leaves the counter at one on each end. |

```sh
python3 "$CC_DEV_TEST/scripts/run_mini_test.py" --workdir "$MINI_REDIS_DIR" -- \
    python3 redis-matrix/scripts/run_redis_matrix.py --bundle redis-matrix --output progress-and-cluster \
      --image redis:7.4.2 --group heartbeat --case caught-up --case behind \
      --group tx-sign --case cluster-tx-unfiltered-bidi --jobs 1
```

Use a fresh output directory. Retain all three `PASS` rows from `matrix.json` and their `runner.log` files. The standalone Console route has a separate [job and native read-back](sync.md).
