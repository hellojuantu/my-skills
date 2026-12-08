---
name: datasource-lab
description: Install and maintain CloudCanal test databases on Mini through MotherData first, record a temporary manual instance only when no template fits, check databases and disks, and connect verified datasources to CloudCanal slots.
---

# Datasource Lab

All CloudCanal test databases and one-off reproductions live on Mini under `~/datasource-lab` (`MINI_SSH_HOST` in `mini.env`; SSH verification uses [Mini SSH identity check](../cloudcanal-dev-test/skills/cc-setup/SKILL.md#mini-ssh-identity-check)). Keep `private/` ledgers, credentials, and snapshots on Mini (`0600`); reports and this repo stay redacted.

## Manual install on Mini

Reuse a verified MotherData instance first, install via MotherData template second (`http://<mini-host>:8765`), and install manually only when `python3 scripts/check-deployment-route.py http://<mini-host>:8765 <engine>` exits `0` (`1` = use MotherData template; `2` = fix args). Check Mini ports/disk first, record `labRecord` in `host-locations.json` and credentials in `private/connections.local.json` (`0600`), then verify connectivity and register on an authorized CloudCanal slot.

To upgrade MotherData, follow [Publish master to Mini](skills/lab-motherdata-deploy/SKILL.md) and check `scripts/check-service.py` before/after. Ask user confirmation on exact objects before uninstalling databases or removing volumes/images.

## CloudCanal slot connection check

After adding datasources, publishing, or full sync, run Console API **Test Connection** per slot and Worker cluster (browser page only when asked), then validate redacted exports (`--help` for flags; use `consolePort` from [Mini slot registration](../cloudcanal-dev-test/references/mini-release.md) and `labRecord` for manual instances):

```sh
python3 scripts/check-service.py http://<mini-host>:8765 > motherdata.json
python3 scripts/check-slot-connections.py motherdata.json expected.json evidence.json --slot 8111 --source-id 5
```

Keep failed/missing raw errors verbatim in the report.

## Weekly datasource check

Scheduled Monday 9:00 via [lab-weekly-check](skills/lab-weekly-check/SKILL.md), writing one [Mini CHECK report](references/check-report.md). Stay strictly read-only—skip Console **Test Connection** on registered relational DBs (it mutates version metadata).

- Archive full per-scope candidate snapshots (`host-locations.json`, `private/motherdata-connections.local.json`, `private/connections.local.json`, `private/datasources-247.local.json`, `private/datasource-locations.json`) under `private/health-checks/<RUN_UTC>/` with `summary.snapshotSha256ByScope`.
- Run smallest authenticated read-only probes (`SELECT 1` / `FROM DUAL` / `FROM DUMMY`, ping, cluster health, namespaces, broker metadata). If reusing `probe_connections.py`, import `probe` only (do not run its CLI entry; pass Oracle `host:port:service` as `privateHost`).
- Update `latest.json` atomically, diff via `scripts/list-delta.py`, cite existing Worker test timestamps (or `not tested this round`), and run [Disk, images, and cleanup](#disk-images-and-cleanup). Wait for item-by-item user confirmation before publishing, repairing, or cleaning up.

For slot fixture seeding, preview `~/datasource-lab/datasource-fixtures/seed-run.py --slot <NN>` before applying with `--cookie-file`.

## Disk, images, and cleanup

Run `ssh -o BatchMode=yes mini '/usr/bin/python3 ~/datasource-lab/disk-status.py --weekly'`. Report macOS/Colima space and deltas, slot/Prometheus/MotherData health, and unreferenced containers/volumes/images/release backups with exact IDs and reclaimable space; execute only user-confirmed items after re-checking live references.
