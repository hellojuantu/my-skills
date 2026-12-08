---
name: datasource-lab
description: Install and maintain CloudCanal test databases on Mini through MotherData first, record a temporary manual instance only when no template fits, check databases and disks, and connect verified datasources to CloudCanal slots.
---

# Datasource Lab

Enter `~/datasource-lab` on Mini via `MINI_SSH_HOST` from `mini.env` (if SSH asks for verification, see [Mini SSH identity check](../cloudcanal-dev-test/skills/cc-setup/SKILL.md#mini-ssh-identity-check)). Install every CloudCanal test database and one-off reproduction on Mini—reuse verified MotherData instances first, install via MotherData template second, and install manually only when no template fits.

Keep credentials, `private/` snapshots, and sessions on Mini (`0600`); check reports and this repo contain redacted fields only.

## Manual install on Mini

Run `python3 scripts/check-deployment-route.py http://<mini-host>:8765 <engine>` (add `--exact-image image:tag` only when required). Exit `1` = use MotherData template; exit `0` = only allowed path into manual install; exit `2` = fix arguments/directory first.

1. Check existing instances, ports, and disk on Mini via `ssh mini`, then deploy.
2. Add a stable `labRecord` under `instances` in `host-locations.json` (engine, version, install host, endpoint, container/service, purpose, evidence, plus lifetime/cleanup state if temporary) and store credentials under the same `labRecord` in `private/connections.local.json` (`0600`).
3. Verify connectivity and case reads/writes, then register on an authorized CloudCanal slot and run a Worker connection test.

## Create and maintain MotherData databases

MotherData runs at `http://mini:8765/` (`~/datasource-lab/motherdata-service/`, metadata in shared MySQL `motherdata` DB). To upgrade, follow [Publish master to Mini](skills/lab-motherdata-deploy/SKILL.md). Verify before/after with `python3 scripts/check-service.py http://<mini-host>:8765`.

Check existing installs before adding one; keep existing data when taking over an instance; verify real connection and reads/writes before recording in Lab. Always ask user confirmation on exact objects before uninstalling databases or removing volumes/images.

## Record MotherData connections

After install/takeover/change, update `private/motherdata-connections.local.json` (`0600`, JSON array with `id`, `scope="motherdata"`, `motherDataInstallId`, `type`, `host`, `port`, `database`, `user`, `password`, TLS fields) and `host-locations.json`. Sync fixed accounts by matching MotherData datasource ID across Lab ledger and each slot registration, then run Worker connection tests. Special per-case accounts go under `testAccounts` on the same Lab instance with their own CloudCanal registration.

## CloudCanal slot connection check

After adding datasources, publishing, or running full sync, run Console API **Test Connection** per slot and Worker cluster (browser page only when user asks). Export `motherdata.json` via `check-service.py`, prepare `expected.json` (`notBefore`, `slots.<port>.{cluster,sources}`), and save redacted `evidence.json` (`requestUrl` = `/cloudcanal/console/api/v1/inner/datasource/connection`, `instanceId`, `cluster`, `status="Successful"`, timezone-aware `testedAt`; add `--evidence-kind browser` with `pageUrl` only if browser check was requested):

```sh
python3 scripts/check-service.py http://<mini-host>:8765 > motherdata.json
python3 scripts/check-slot-connections.py motherdata.json expected.json evidence.json --slot 8111 --source-id 5 --source-id 6
```

Defaults check all MotherData sources on 8111 and 8112 (pass `consolePort` from [Mini slot registration](../cloudcanal-dev-test/references/mini-release.md) for other slots; pass `labRecord` for manual instances). Keep failed/missing raw errors verbatim in the report.

## Weekly datasource check

Runs Monday 9:00 via [Datasource Lab weekly check](skills/lab-weekly-check/SKILL.md) and writes one [Mini CHECK report](references/check-report.md). Read-only probes only—skip Console **Test Connection** on registered relational databases during weekly CHECK because it can mutate version metadata. Wait for user confirmation by report item number before any publish, repair, or cleanup.

1. Read `README.md`, `host-locations.json`, `private/motherdata-connections.local.json`, `private/connections.local.json`, `private/datasources-247.local.json`, `private/datasource-locations.json` (Air scope), and `private/health-checks/latest.json`. Archive full per-scope candidate snapshots under `private/health-checks/<RUN_UTC>/` (including previously down sources) and record `summary.snapshotSha256ByScope`.
2. Record `installHost`, `accessEndpoint`, `probeHost`, and evidence time separately (trace Air-forwarded endpoints to upstream; test loopback on its own host; mark bare listening ports as unverified).
3. Run smallest authenticated read-only probe using `private/health-venv` or native client (`SELECT 1` for MySQL/PG/SQLServer on target DB, `SELECT 1 FROM DUAL` for Oracle, `SELECT 1 FROM DUMMY` for HANA, ping for Mongo/Redis, cluster health for ES, list namespaces for Catalog, broker metadata for Kafka). If reusing `probe_connections.py`, import `probe` only—do not run its CLI entry (it overwrites the published list). For Oracle, pass `host:port:service` as `privateHost`. Keep port-open, missing-driver, permission-error, not-tested, and plain-file states distinct; bound transient retries.
4. Atomically update `latest.json` with per-result timings, retries, and host-grouped pass/fail/recovered/not-tested summary. Compare against the published list:
   ```sh
   ssh -o BatchMode=yes mini 'cd ~/datasource-lab && /usr/bin/python3 - private/health-checks/RUN_UTC/datasources-247.json private/usable-datasources.local.json private/health-checks/RUN_UTC/report.json' < scripts/list-delta.py
   ```
   (Add `--historical` only for legacy reports without snapshot summary; publishing requires a fresh probe.)
5. Cite existing Worker test results with timestamps (or mark `not tested this round`), complete [Disk, images, and cleanup](#disk-images-and-cleanup), and wait for user item-by-item confirmation before publishing (re-probe any changed record first, then publish atomically).

## Import or fill datasources on a slot

Read `commonDefaults` from `datasource-fixtures/catalog.json` on Mini for batch imports (verified MotherData IDs only). For isolated `mysql-pair`, check `cloudcanal-service/private/slot-<NN>/source-plan.json` and preview first:

```sh
ssh -o BatchMode=yes mini 'cat ~/datasource-lab/datasource-fixtures/seed-run.py' | python3 - --slot 01
```

Pass `--cookie-file "$SESSION_FILE"` when authorized to apply; stop on uniqueness or default-DB mismatch, then run Worker connection tests and record the CloudCanal datasource ID.

## Disk, images, and cleanup

Run `ssh -o BatchMode=yes mini '/usr/bin/python3 ~/datasource-lab/disk-status.py --weekly'`. Record macOS/Colima disk usage vs previous archive, direct health of running slots/Prometheus/MotherData, and orphan containers/volumes/images/old release artifacts from finished `cc-run-*` runs (verify no active job, registration, mount, build, or rollback references them). List exact IDs and estimated freed space; execute only user-confirmed items after re-checking live state, then record actual changes.
