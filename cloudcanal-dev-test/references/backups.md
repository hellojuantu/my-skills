# Back up only when the user asks

Create a backup only when the user explicitly asks; do not ask a second time. Move and verify an existing backup rather than copying, repacking, or deleting another session's backup.

When asked, store backups on the target machine under `/tmp/codex-backup/<task>/<host-or-slot>/` using [backup.py](../scripts/backup.py) (`archive`, `verify`, `directory`, `check-path` — run `--help` for flags). Leave release artifacts, test inputs, and evidence in their original directories.

- **Database exports**: Get the private directory via `backup.py directory`, export with mode `0600`, archive with `--restore-target`, verify the manifest, then delete this round's raw export.
- **Docker/VM staged archives**: Move the complete archive into `/tmp/codex-backup/<task>/<host-or-slot>/`, record the restore target, verify manifest/archive, then delete this round's extra internal copy.
- **Naming**: `.new` is swap staging; `rollback`, `.pre-*`, and `.bak` are backups and must never stay in `HOME`, project dirs, release record dirs, or containers.
- **External release scripts**: Check the target with `backup.py check-path` before passing it (disable automatic backups when the user did not ask for one).
