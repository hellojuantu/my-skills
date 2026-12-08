---
name: cc-validation
description: Check CloudCanal automation results and clean up temporary objects only when the user asks. Use for acceptance and cleanup, not for creating jobs.
---

# Validation checklist

- **Before handoff**: Run `doctor`, `audit_frontend_parity.py`, and `audit_frontend_datasource_types.py` against `CLOUDCANAL_WEB_DIR`. Keep credentials, cookies, and generated captures outside the repo (`check_repo_invariants.py` enforces this).
- **Before live writes**: Confirm `CC_BASE_URL`, cookie, and `clusters`; query dynamic KV/extra/runtime configs for unfamiliar pairs; verify with `--dry-run`.
- **After datasource writes**: Run `test` with the final datasource ID and cluster ID.
- **After job writes**: Run `query-job`, `query-job-schema`, and `precheck` (unless skipped); wait for async console jobs before start; start only when planned. Follow [API acceptance](../../../cloudcanal-dev-test/references/api-job.md) for CloudCanal changes.

Report Console URL, cluster ID, created IDs, connection/precheck/job/CHECK results, any failed async console job step, cleanup performed, and branches only verified by `--dry-run`.

## Cleanup only when requested by the user

Do not delete temporary datasources or jobs unless the user authorizes cleanup. Confirm exact IDs and test-run ownership first:
- Datasources: `delete --yes`
- Jobs (with children/active FSMs): `delete-job --delete-children --stop-first --inactivate-fsm`
