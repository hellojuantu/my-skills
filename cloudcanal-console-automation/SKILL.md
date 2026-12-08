---
name: cloudcanal-console-automation
description: Drive CloudCanal Console through its login session and frontend APIs. Use it to manage and test datasources, create data jobs, change subscriptions or job config, start, stop, or rerun jobs, and adjust schedules or positions.
---

# CloudCanal console automation

Default to Console frontend APIs for creation, configuration, execution, and acceptance ([API evidence](../cloudcanal-dev-test/references/api-job.md)). Operate Console pages only when the user explicitly asks.

Run `scripts/create_datajob.py --help` (and `<subcommand> --help`) from this skill directory for CLI flags; run `doctor [--check-api]` on first setup. Keep the adjacent `cloudcanal-dev-test` skill present so `scripts/mini_names.py` can validate the Console origin.

## Session and auth

- Login encrypts passwords with `sm-crypto` (set `SM_CRYPTO_NODE_MODULE_DIR`, `CLOUDCANAL_WEB_DIR`, or `CLOUDCANAL_REAKH_DIR` if not found upward).
- On Mini, take the host from `mini.env` and the port from [slot registration](../cloudcanal-dev-test/references/mini-release.md). Save one `0600` cookie session outside the repo per origin with `login --base-url "$CC_BASE_URL" --save-cookie "$CC_COOKIE_FILE"`, then pass `--cookie-file`.
- Hand login pages, SSO, or identity checks to the user.

## Procedure

1. Confirm `--base-url`, `--cookie-file`, and `--cluster-id`. Load dynamic definitions (`query-kv`, `job-extra-configs`, `position-ops`, mapping rules) before writes; inspect frontend source/types/WebOp before an unverified datasource pair.
2. Preview mutations with `--dry-run`. After create/edit, read back the saved object; run `test` explicitly to verify datasource connectivity.
3. Wait for async job creation before starting. First activation (`fsmActive=false`, `INIT`) uses `continue-job` (`start-job` refuses unactivated jobs); `start-job` resumes previously activated stopped jobs.
4. Creating a job snapshots datasource configs (`host`, `pdHost`, HTTP/FE/BE addresses, credentials). Repair existing jobs via `list-job-configs` → `update-job-configs` → `operate-console-job --action retry` ([Repair copied datasource configs](skills/cc-job-operations/SKILL.md#repair-copied-datasource-configs)).
5. For unwrapped frontend endpoints, inspect with `list-services` and call via `call-service --dry-run` (or `call-api --path` for raw paths). Add a dedicated subcommand only after repeated reuse.
6. Clean up temporary objects only when authorized ([cleanup](skills/cc-validation/SKILL.md#cleanup-only-when-requested-by-the-user)). Prefer [Datasource Lab](../datasource-lab/SKILL.md) instances for Mini link tests.

## References

- [Datasources](skills/cc-datasource/SKILL.md)
- [Data jobs & subscriptions](skills/cc-datajob/SKILL.md)
- [Job operations, config, schedule, position](skills/cc-job-operations/SKILL.md)
- [Frontend parity & engine contracts](skills/cc-frontend-parity/SKILL.md)
- [Validation & cleanup](skills/cc-validation/SKILL.md)

Report verified datasources, pairs, stages, and any branch only verified with `--dry-run`.
