---
name: lab-weekly-check
description: Run the Datasource Lab weekly read-only check and write the Mini CHECK report. Use it for the scheduled check, not to publish MotherData or install a database by hand.
---

# Datasource Lab weekly check

Follow [Weekly datasource check](../../SKILL.md#weekly-datasource-check) and [Disk, images, and cleanup](../../SKILL.md#disk-images-and-cleanup) in `datasource-lab`, plus the workspace `AGENTS.md`.

- Stay strictly read-only: archive full per-scope candidate snapshots, run authenticated read-only probes (skip Console **Test Connection** on registered relational DBs), run `disk-status.py --weekly`, and check `private/` release artifacts/unreferenced backups against active slot records.
- Output one report using the [Mini CHECK report](../../references/check-report.md) template with check time, scope, blockers, redacted evidence paths, and numbered action items.
- Wait for user confirmation per item number before publishing, repairing, deploying, or cleaning up; re-verify live state before executing any confirmed item and append the verification result.
