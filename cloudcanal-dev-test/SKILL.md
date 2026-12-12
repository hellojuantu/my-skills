---
name: cloudcanal-dev-test
description: Develop and build CloudCanal on Air or Pro, run tests on Mini, and accept them on the real Console. Create a job on the existing version directly, and use a separate slot when you need to deploy. Also use this for CloudCanal coding rules, reverse-merging dev, and the manual QA note.
---

# Develop CloudCanal and accept it on Mini

Write and build on Air or Pro; run tests, JDBC checks, and services on Mini via:

```sh
python3 scripts/run_mini_test.py --workdir '<Mini directory>' -- <command> <arguments>
```

Route specialized work:
- Standalone `format` request: [java-format](../java-format/SKILL.md#review-the-current-changes).
- Console create/config/run/accept: [Console automation](../cloudcanal-console-automation/SKILL.md) (API by default; browser only when the user asks for the page).
- Deploy new code, JARs, or restarts: [Slot release](references/mini-release.md). Existing-version jobs call the Mini Console API directly.
- Test databases: reuse a registered Mini instance, or install via [Datasource lab](../datasource-lab/SKILL.md#manual-install-on-mini).
- Backups (only when explicitly asked): [Backups](references/backups.md).
- Release QA note: [Yuque QA workflow](references/coding-workflow.md#update-the-manual-qa-document).
- Run Poteto flows with [pstack](../pstack/README.md) and [T3 delegation](../t3-setup/SKILL.md#delegate-through-t3). For a Claude handoff, follow the [handoff guide](references/claude-collaboration.md).

## Work through one change

1. **Scope**: Switch a task branch only in repos this change touches; pin dependencies via a separate checkout at the target SHA. Record normal entry, minimal reproduction, expected observable result, repo branches/HEADs, and changed files. Copy dirty-workspace patches with `git diff --binary HEAD` and `git ls-files --others --exclude-standard`.
2. **Edit**: Follow [coding workflow](references/coding-workflow.md) and [java-format](../java-format/SKILL.md). Inspect callers before editing shared logic.
3. **Build & test**: Build only on Air/Pro (e.g., Gradle `assemble`, Maven `-Dmaven.test.skip=true package`). After dependency version changes, follow [IDEA local dependencies](references/idea-dependencies.md). Run unit/component/JDBC tests on Mini. For deploys, claim one free slot via [Slot release](references/mini-release.md); if all slots are occupied, list holders and wait for user choice.
4. **Accept the change.** Choose the check in the [feature index](#check-a-data-path). For a new API job, save redacted `create.json` and post-start `query.json`, then run `python3 scripts/check_console_jobs.py api-job "$directory" "$directory/query.json"`. Use [browser-job](references/browser-job.md#when-the-user-asks-for-the-page) when asked to verify the page. Verify data jobs by reading directly from the target. On API failures, record the API, job ID, raw error, and unfinished step.
5. **Close**: [Stop newly created incremental acceptance jobs and detach eligible tasks as they finish in a parallel run](references/browser-job.md#stop-a-new-incremental-acceptance-job). Report Console entry, job ID, API state, target read-back, and (if deployed) repo SHAs, slot, and loaded JAR checksums.

## Acceptance rules and checks

- `scripts/slot_claim.py status` lists slots and holders. Keep `write` claims as `awaiting-handoff` after testing; release only when the user explicitly asks. Never check slot claims when starting a job. Rerun [verify-slot-claim](skills/verify-slot-claim/SKILL.md) after editing lock/release paths in `slot_claim.py`.
- Use each slot's own `login --save-cookie` session (or the already logged-in browser when page actions are requested). Hand login/SSO/identity prompts to the user verbatim. For Tailscale SSH prompts, follow the [Mini SSH identity check](skills/cc-setup/SKILL.md#mini-ssh-identity-check).
- Report this round's job ID for Console end-to-end tests. For component tests, name the read and write stages reached.

## Check a data path

For pstack's project verification step, start a [verification session](references/verification-session.md) on the selected Mini Console. Choose a [feature by datasource or sync route](features/README.md) or use the shared checks below. Select the real source, target, and Worker cluster through [Console automation](../cloudcanal-console-automation/SKILL.md). Use [check_console_jobs.py](scripts/check_console_jobs.py) for saved job evidence.

| Feature | Procedure or command | Passing evidence |
| --- | --- | --- |
| Datasource or driver connection | [Worker Test Connection](../datasource-lab/SKILL.md#cloudcanal-slot-connection-check) and `check-slot-connections.py` | The datasource returns `Successful` on the selected slot and Worker cluster. Record the result in the [Mini CHECK report](../datasource-lab/references/check-report.md). |
| Job creation and mapping | Console `get-job-config` and `query-job-schema`, plus `api-job` for new jobs | Saved settings and mappings match. The created job has a `RUNNING` or `COMPLETE` work task. For auto-create, confirm both the saved option and the target objects. |
| Full and incremental sync | [Compare full and incremental rows](references/browser-job.md#compare-full-and-incremental-rows), `phase-readback` for timestamps | The full sample matches row by row. Once engine status or logs show the reader is ready, a uniquely marked change with the same business values matches on the target. |
| Stop or detach an incremental task | [Stop and detach](references/browser-job.md#stop-a-new-incremental-acceptance-job), `stopped-test-job` | `fsmActive=false` and every incremental task is `STOP`. After detach, `--require-detached` verifies `workerId=null`. |
| Incremental resume and checkpoint recovery | [Resume the original task](references/browser-job.md#stop-a-new-incremental-acceptance-job). Use `api-job --running-increment-id` with its creation receipt. | The same task is `RUNNING` on a Worker and a fresh marker reaches the target. For checkpoint recovery, record the saved position and verify the target receives a change written while the task was stopped. See [TiDB recovery](features/tidb/recovery.md). |
| Data CHECK and repair | [Run or replay CHECK](references/browser-job.md#check-through-the-api), `fresh-check`. For repair, use Console `add-revise-task`. | This run reaches `COMPLETE`. Compare row, difference, and missing counts with native target reads. After repair, verify the affected rows and rerun CHECK. |
| TiDB CDC fault recovery | [TiDB recovery](features/tidb/recovery.md) and the [CDC case plan](features/tidb/references/e2e-case-plan.md) | Logs show the expected fault and recovery. The next marked change reaches the target. |
