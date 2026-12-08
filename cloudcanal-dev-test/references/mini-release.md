# Release from Air or Pro to Mini

Claim a release slot only when loading new code, replacing JARs, or restarting services. Existing-version jobs use the Mini Console API directly.

Read `~/datasource-lab/MINI-TEST-V1.md` and `cloudcanal-service/slots.json` on Mini for `consolePort`, `network`, `project`, and whether metadata DB / Prometheus are shared or per-slot. One release per slot at a time; different slots run in parallel. When adding a new slot, verify free port/subnet/volume, take an exclusive claim, and register it in `slots.json`.

## Prepare the artifacts

Deploy a full artifact set on a slot's first install or unknown baseline (reusing persistent volumes, schemas, and datasources). Use an incremental release only when a compatible same-branch baseline is verified by running JAR hashes. Mini 03 Console builds with `-Poutput`.

1. Build from a separate checkout on Air/Pro with JDK 17. Publish matching dependencies to an isolated Maven Local if schema/shared deps changed; sync IDEA Maven Local via [IDEA local dependencies](idea-dependencies.md) if workspace dependency versions changed. Install scripts that touch runtime paths may run only against isolated directories.
2. Write a release manifest (repo full SHAs, patch summary, baseline release for incremental, and each JAR's component, relative path, old/new SHA-256) to `~/datasource-lab/private/releases/<release-id>/` on Mini and read it back.
3. For new slots or config regeneration, run `python3 cloudcanal-service/prepare-slot.py <slot>` on Mini (`--activate` only when starting).

## Check idle, replace, and restart

Record planned replacements and rollback scope in the [Mini CHECK report](../../datasource-lab/references/check-report.md). Back up only if asked ([Backups](backups.md)).

1. **Claim slot**: Run `python3 scripts/slot_claim.py status`. Keep an existing `write` claim on the same branch; otherwise acquire (`slot_claim.py acquire <slot> --access write --machine <Air|Pro> --agent <tool> --run-id "$RELEASE_ID" --branch "$BRANCH"`, plus `--session-title`/`--session-id`/`--session-url` or `--new-slot`). Save `claimId` and `claimedAt` on the release record.
2. **Verify Worker idle**: Record `IDLE_CHECK_UTC`, capture [Worker snapshot before release](browser-job.md#worker-snapshot-before-release), and run:
   `python3 scripts/check_console_jobs.py idle --origin "$CONSOLE_ORIGIN" --worker "$WORKER" --not-before "$IDLE_CHECK_UTC" page-1.json ... [--job previous-job.json]`
   Switch to an idle slot or finish evidence if busy or incomplete.
3. **Replace & restart**: Update claim phase first: `slot_claim.py update <slot> --claim-id "$CLAIM_ID" --phase deploying`. Use `apply-release-01.py` only for slot 01's empty first release; otherwise use `jar-volume.sh` (or the slot's verified release entry). Stop only the services mounting the replaced JARs (full release usually includes Console and Sidecar), preserve ARM64 images and persistent volumes, then restart.
4. **Verify**: Read back replaced JAR hashes, confirm Console API + Worker `ONLINE` + Prometheus scrape + plugin version from startup logs/process. Run [CloudCanal slot connection check](../../datasource-lab/SKILL.md#cloudcanal-slot-connection-check) for datasource/driver changes and Console API acceptance (`check_console_jobs.py api-job` + native target read-back, see [cloudcanal-dev-test](../SKILL.md)) for sync/write/CHECK changes. Roll back and re-verify on failure.

## Release and handoff

Keep the `write` claim after testing and mark it awaiting handoff:

```sh
python3 scripts/slot_claim.py update 03 --claim-id "$CLAIM_ID" --phase awaiting-handoff --job-id 123 --note 'items still to verify'
```

If `status` returns `allRegisteredClaimed: true`, list every slot from that snapshot (port, machine, runId, branch, session title/id/link, `claimId`, marking missing fields `not recorded`) and wait for the user to choose which claim to keep/release or whether to add a slot.

Release only when the user explicitly asks: `slot_claim.py release <slot> --claim-id "$CLAIM_ID" --user-confirmed`. Confirm original session end and no active deploy/rollback before taking over a leftover claim. Releasing keeps jobs, datasources, JARs, and data; re-acquiring requires a fresh idle snapshot before deploying.
