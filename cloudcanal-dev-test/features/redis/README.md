# Redis verification

Test Connection works with either Redis registration. The Console sync and resume checks use standalone Redis at both ends. The component matrix runs with its own fixtures.

| User action | Feature card | Passing evidence |
| --- | --- | --- |
| Test a registered datasource from a Worker cluster | [Test Connection](connection.md) | The live test succeeds for the selected registration and cluster. |
| Sync a new key to the mapped database | [Incremental sync](sync.md) | The native target returns the expected value in DB 3. The key is absent in DB 0. |
| Resume a stopped incremental task | [Checkpoint recovery](recovery.md#resume-the-original-console-task) | The original task resumes and delivers both a paused-period write and a post-resume write. |
| Check DB selection across a component restart | [Redis matrix](recovery.md#run-one-matrix-case) | The selected image and case report `PASS`, with the saved position and both phases in the runner log. |
