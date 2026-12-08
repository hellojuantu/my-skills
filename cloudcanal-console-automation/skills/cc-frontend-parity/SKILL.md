---
name: cc-frontend-parity
description: Build automation parameters from CloudCanal frontend requests and engine-specific cases. Use for an unverified datasource pair or request body.
---

# Frontend parity notes

Frontend source in `clouddm-web` (`CLOUDCANAL_WEB_DIR` or `--frontend-dir`) is the payload contract. Cover CloudCanal `/cloudcanal/...` paths and datasource `/rdp/...` paths from `datasource.js` / `constant.js`; ignore `/clouddm/...` and unrelated RDP system APIs.

Primary files in `clouddm-web`:
- `src/components/function/mixin/createJobMixin.js` (`sourceSchema`, `targetSchema`, `mappingDef`, processors)
- `src/views/data/Process.vue` (edit-subscription payload)
- `src/views/dataSource/AddDataSource.vue` & `DataSource.vue` (RDP multipart add & updates)
- `src/services/http/api/{dataJob,datasource,webOp,fsm}.js` (endpoints)
- `src/views/dataSourceGroup.json` (datasource group classification — update Python constants in `cc_console` when frontend groups change rather than hardcoding by product name)

## Audit scripts

Before claiming parity with a frontend checkout, run:

```bash
python3 "$CLOUDCANAL_SKILL/scripts/audit_frontend_parity.py" --frontend-dir "$CLOUDCANAL_WEB_DIR" --format markdown
python3 "$CLOUDCANAL_SKILL/scripts/audit_frontend_datasource_types.py" --frontend-dir "$CLOUDCANAL_WEB_DIR" --format markdown
```

Use `--core` for the narrower datasource/job surface. Labels: `wrapped` (named CLI command), `call-service` (callable via frontend service key), `intentional-not-wrapped` (manual FSM activation—do not expose as normal ops).

Use `list-services` + `call-service` (`--api-file` on duplicate keys, `--method GET`, `--response text|raw --output FILE`, `--header X-Product-Code=...`, `--multipart` with `--json-part`/`--part`/`--file-part`/`--payload-part-name`).

## Parity checks before live writes

- **Datasource vs job config lifetime**: Job creation snapshots datasource config (TiDB `pdHost`, StarRocks/Doris/SelectDB HTTP/FE/BE hosts, MQ WebOp fields). Editing a datasource does not update existing jobs; repair them via [Repair copied datasource configs](../cc-job-operations/SKILL.md#repair-copied-datasource-configs).
- **Dry-run shape**: Normal DB targets usually have `targetSchema: null`; MQ→DB uses `ANY_DB` (or `ANY_SCHEMA` for `hasSchema` targets); Redis targets use `{"prefix", "suffixFields"}`; ES targets use `{"indexName", "fields", "idFieldNames"}`; DB sources include `COLUMN_COLUMN` even without explicit column mappings.
- **Verify against frontend source/types/WebOp** for unverified source-target pairs, complex edit-subscription remaps, engine partition/sink options, or LLM/RagApi/custom processors. Pass verified payloads via `--*-json @file` or update `cc_console`.
