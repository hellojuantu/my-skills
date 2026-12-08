---
name: cloudcanal-console-automation
description: Drive CloudCanal Console through its login session and frontend APIs. Use it to manage and test datasources, create data jobs, change subscriptions or job config, start, stop, or rerun jobs, and adjust schedules or positions.
---

# CloudCanal console automation

Use Console frontend APIs via `scripts/create_datajob.py --help` (`doctor [--check-api]` on setup); operate pages only when explicitly asked. Keep `cloudcanal-dev-test` adjacent for `mini_names.py`.

## Lifecycle

- Login encrypts with `sm-crypto` (`SM_CRYPTO_NODE_MODULE_DIR` or `CLOUDCANAL_WEB_DIR`); store `0600` cookie files outside the repo per Mini slot origin. Hand login/SSO/identity prompts to the user.
- Preview writes with `--dry-run`; wait for async `DATA_JOB_CREATE` before starting; use `continue-job` for first FSM activation (`start-job` enforces this and refuses unactivated jobs).
- For unwrapped endpoints, inspect `clouddm-web` with `list-services`, audit with `scripts/audit_frontend_parity.py` and `scripts/audit_frontend_datasource_types.py`, and call via `call-service --dry-run`.
- Job operations never check or release slot claims ([Mini release](../cloudcanal-dev-test/references/mini-release.md)).

## Repair copied datasource configs

Jobs snapshot datasource config (`host`, `pdHost`, HTTP/FE/BE hosts, credentials) at creation—editing a datasource does not update existing jobs. Repair via `list-job-configs` → `update-job-configs --config NAME:END_POINT_TYPE:CONFIG_TYPE:value --dry-run` → `operate-console-job --action retry`. Reinitialize test data on the new endpoint if needed.

## Cleanup only when requested by the user

Delete temporary datasources (`delete --yes`) or jobs (`delete-job --delete-children --stop-first --inactivate-fsm`) only after the user confirms exact IDs and ownership.
