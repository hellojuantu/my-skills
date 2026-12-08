---
name: cc-datasource
description: Create, update, delete, and test CloudCanal datasources through a Console session. Use for datasource registration and connection checks.
---

# Datasource automation

Use `$CLOUDCANAL_SKILL/scripts/create_datajob.py` (`login`, `clusters`, `query-kv`, `create`, `list-ds`, `query-ds`, `query-ds-config`, `query-llm-config`, `test`, `update-ds-desc`, `update-ds-host`, `update-ds-account`, `upsert-ds-config`, `delete`). Run `<subcommand> --help` for flags.

## Rules and gotchas

- **Dynamic KV first**: Run `query-kv --type <type> --deploy-type <deploy>` before `create`, preview with `--dry-run`, and pass `--set KEY=VALUE`.
- **Saved runtime config**: Use `query-ds-config` for saved runtime settings (TiDB `pdHost`, StarRocks HTTP/BE hosts, SSL, proxy); treat `query-ds-kv-config` as a compatibility path unless a frontend trace uses it.
- **Test explicitly**: Creating or updating does not prove connectivity. Always run `test` (or `--test-after-add`) with the target `--cluster-id`. Use `call-service --service ccDataSourceTestConnectionBeforeAdd` only when a pre-add check is specifically needed.
- **Empty passwords**: `""` is a valid credential—preserve it explicitly rather than treating it as missing or substituting a default.
- **Secrets**: Never store cookies, passwords, keys, or captured payloads inside the skill directory.
- **Multipart / Oracle**: TLS/CA uploads map to RDP multipart names `securityFile`, `clientSecurityFile`, and `secretFile` (`rdpDataSourceAdd` uses `--payload-part-name DataSourceAddData`). Oracle supports `--as-sysdba`.
- **Unwrapped APIs**: Use `call-service --dry-run` (or `call-api --path`); add a named subcommand only after repeated use.
