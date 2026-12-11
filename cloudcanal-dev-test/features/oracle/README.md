# Verify Oracle LogMiner capture

Use the matrix for a named V1 or V2 mining case. Use a Console job and native target reads for a source-to-target sync check.

## Sub-features

- **LogMiner V1** covers ordinary DML and rollback, subscribed DDL, savepoints, mining modes, redo switches, and checkpoint restart. The matrix exercises non-LOB cases.
- **LogMiner V2** adds typed fields, LOB reconstruction, PDB isolation, and transaction recovery across archive files and restarts. Its matrix includes source-instance tests, JDBC recovery tests, and LogMiner query tests.
- Both seeded CRUD cases compare Oracle source and test target rows. The V2 large-LOB case also exercises production target writers. These are component checks. For a Console job, capture its task state and read the target directly.

## How to get to it (user POV)

In Console, select the Oracle datasource and intended Worker cluster for Test Connection. For a sync job, select the actual source and target, confirm the table mapping, and check the full-load rows and a fresh incremental marker. Follow the [data-path checks](../../SKILL.md#check-a-data-path) and [target readback](../../references/browser-job.md#compare-full-and-incremental-rows).

## Driving it with the Oracle matrix

From `CC_WORKSPACE`, use the scripts and `README.md` under `cloudcanal/ds-plugins/ds-oracle/src/test/resources/scripts`. Set `CC_ORACLE_MINI_REPO` to the isolated checkout on Mini and `CC_ORACLE_TEST_PROFILES` to the private JSON path on Mini. Use the example profile in that scripts directory as the template.

```sh
oracle_scripts=ds-plugins/ds-oracle/src/test/resources/scripts
python3 "$CC_WORKSPACE/cloudcanal/$oracle_scripts/run-oracle-v1-matrix.py" --help
python3 "$CC_WORKSPACE/cloudcanal/$oracle_scripts/run-oracle-v2-matrix.py" --help
python3 "$CC_DEV_TEST/scripts/run_mini_test.py" --workdir "$CC_ORACLE_MINI_REPO" -- \
  python3 "$oracle_scripts/run-oracle-v1-matrix.py" --secrets "$CC_ORACLE_TEST_PROFILES" --profile oracle19c --case v1-checkpoint
python3 "$CC_DEV_TEST/scripts/run_mini_test.py" --workdir "$CC_ORACLE_MINI_REPO" -- \
  python3 "$oracle_scripts/run-oracle-v2-matrix.py" --secrets "$CC_ORACLE_TEST_PROFILES" --profile oracle19c --case v2-checkpoint --typed-mode both
```

## Gotchas

- Both runners accept repeated `--case`. V2 also accepts `--all --typed-mode both`. Keep `--lob-mode` to eligible cases listed in the V2 runner's `SHARED_CASES`. V2 LOB reconstruction requires typed fields. Use an 11g profile for `v1-continuous-11g`.
- Keep the JSON outside the repository with `0600` permissions. Each profile needs `CC_ORACLE_TEST_URL`, `CC_ORACLE_TEST_USER`, and `CC_ORACLE_TEST_PASSWORD`. V2 PDB isolation also needs `CC_ORACLE_TEST_PDB` and `CC_ORACLE_OTHER_PDB_URL` for the two pluggable databases. Set `CC_ORACLE_MINER_USER`, `CC_ORACLE_MINER_PASSWORD`, and `CC_ORACLE_MINER_SERVICE` for the root mining connection in the same profile. Select it with `--pdb-profile`. Those cases skip by default.
- Run on Mini against an isolated test database with archive and supplemental logging. Cases create and drop test tables, and some switch redo logs. Keep concurrent runs in separate checkouts and test databases.
- Both runners write under the Oracle module's `build/v1-evidence/` or `build/v2-evidence/`. Keep the timestamped run's `summary.json` and each case's `result.json`, `gradle.log`, and JUnit XML. V2 also records the plan, progress, observed modes, and mining windows when reported. Only count matched, passing cases. Report skips and incomplete runs separately.
