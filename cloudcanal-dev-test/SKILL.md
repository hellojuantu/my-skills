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
- Standalone `format` request: [cc-java-format](skills/cc-java-format/SKILL.md#review-the-current-changes).
- Console create/config/run/accept: [Console automation](../cloudcanal-console-automation/SKILL.md) (API by default; browser only when the user asks for the page).
- Deploy new code, JARs, or restarts: [Slot release](references/mini-release.md). Existing-version jobs call the Mini Console API directly.
- Test databases: reuse a registered Mini instance, or install via [Datasource lab](../datasource-lab/SKILL.md#manual-install-on-mini).
- Backups (only when explicitly asked): [Backups](references/backups.md).
- Release QA note: [Yuque QA workflow](references/coding-workflow.md#update-the-manual-qa-document).
- Poteto flows & Claude handoff: [pstack README](../pstack/README.md), [Codex agents](../codex-setup/SKILL.md#codex-agents), [Claude handoff](references/claude-collaboration.md).

## Work through one change

1. **Scope**: Switch a task branch only in repos this change touches; pin dependencies via a separate checkout at the target SHA. Record normal entry, minimal reproduction, expected observable result, repo branches/HEADs, and changed files. Copy dirty-workspace patches with `git diff --binary HEAD` and `git ls-files --others --exclude-standard`.
2. **Edit**: Follow [coding workflow](references/coding-workflow.md) and [cc-java-format](skills/cc-java-format/SKILL.md). Inspect callers before editing shared logic.
3. **Build & test**: Build only on Air/Pro (e.g., Gradle `assemble`, Maven `-Dmaven.test.skip=true package`). After dependency version changes, follow [IDEA local dependencies](references/idea-dependencies.md). Run unit/component/JDBC tests on Mini. For deploys, claim one free slot via [Slot release](references/mini-release.md); if all slots are occupied, list holders and wait for user choice.
4. **Accept**: For datasource/driver changes, run [CloudCanal slot connection check](../datasource-lab/SKILL.md#cloudcanal-slot-connection-check) and record results in the [Mini CHECK report](../datasource-lab/references/check-report.md). For jobs, save redacted `create.json` + post-start `query.json`, verify with `python3 scripts/check_console_jobs.py api-job "$directory" "$directory/query.json"`, and perform native target read-back (use [Page evidence](references/browser-job.md) only when asked). On Tailscale SSH checks, follow [Mini SSH identity check](skills/cc-setup/SKILL.md#mini-ssh-identity-check). On API failures, record the API, job ID, raw error, and unfinished step.
5. **Close**: [Stop newly created incremental acceptance jobs and detach eligible tasks as they finish in a parallel run](references/browser-job.md#stop-a-new-incremental-acceptance-job). Report Console entry, job ID, API state, target read-back, and (if deployed) repo SHAs, slot, and loaded JAR checksums.

## Acceptance rules and checks

- `scripts/slot_claim.py status` lists slots and holders. Keep `write` claims as `awaiting-handoff` after testing; release only when the user explicitly asks. Never check slot claims when starting a job. Rerun [verify-slot-claim](skills/verify-slot-claim/SKILL.md) after editing lock/release paths in `slot_claim.py`.
- Use each slot's own `login --save-cookie` session (or the already logged-in browser when page actions are requested). Hand login/SSO/identity prompts to the user verbatim.
- Compare full and incremental results row-by-row on identical business values; verify timestamps with `scripts/check_console_jobs.py phase-readback` ([Compare full and incremental rows](references/browser-job.md#compare-full-and-incremental-rows)).
- Verify evidence with `scripts/check_console_jobs.py` (`api-job`, `browser-job`, `fresh-check`, `stopped-test-job`). A Console E2E report requires this round's job ID; a component test must state the actual read and write stages reached.

| Closeout rule | Enforced by |
| --- | --- |
| Parallel acceptance closes each eligible incremental job with its Worker assignment cleared. | `scripts/check_console_jobs.py stopped-test-job --require-detached` |
| A resumed task must be the original incremental task and be running on a Worker. | `scripts/check_console_jobs.py api-job --running-increment-id` |

## Check a data path

1. Query real source, target, and Worker cluster through the Console API; read saved config/mapping back after save, and query job/subtask state after start.
2. When auto-creating target objects, verify both saved API options and the objects on the target engine itself.
3. For incremental sync, confirm the reader is ready from engine status/logs, write a uniquely marked change, and read it back from the target engine.
4. When CHECK is required, run or rerun CHECK, verify with `scripts/check_console_jobs.py fresh-check`, and judge from target read-back plus CHECK row/diff/missing counts.
