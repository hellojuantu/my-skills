---
name: verify-slot-claim
description: "Check that a CloudCanal slot release with an older claimId cannot clear the claim that is there now. Use when editing slot_claim.py, change_claim, acquire_claim, slot_lock, or the slot claim model."
---

# Slot reservation claimId

Property: `OwnerIsLive` (`owner = live`) in `model/SlotClaim.tla` guarantees that releasing with a stale `claimId` cannot clear a newer reservation.

## When to rerun

Rerun after changing `change_claim`, `acquire_claim`, `slot_lock`, or how `status` acquires locks in [slot_claim.py](../../scripts/slot_claim.py). Skip for docs or non-lock status fields.

## How to run

1. Source-to-model check (also runs in CI):
   `python3 cloudcanal-dev-test/skills/verify-slot-claim/scripts/code_matches_model.py`
2. Model check via `/statechart` on `cloudcanal-dev-test/skills/verify-slot-claim/model/SlotClaim.tla` (chart wording in `view.mjs`):
   - `SlotClaim.cfg` (`CheckIds = TRUE`) must pass.
   - `Broken.cfg` (`CheckIds = FALSE`) must fail with a counterexample where a stale release clears a later owner.

## How to read a failure

- **`code_matches_model.py` fails**: Code and model disagree (lock mutual exclusion, overwrite on acquire, or wrong-id release). Confirm expected behavior before touching the property or model.
- **`SlotClaim.cfg` fails while source check passes**: Fix the missing/extra lock step in the model; never weaken `OwnerIsLive`.
- **Only `Broken.cfg` fails**: Expected — confirms the check still catches stale-id release bugs.

## Scope

Single-slot concurrent acquire/update/release (2 callers, ≤ 3 claim IDs); multi-slot `status` lock-order snapshotting is covered by `code_matches_model.py`. Crash after directory creation, legacy text claims, user release consent, archive name collisions, slot registration, and SSH forwarding are out of model scope. Use `/maintain-formal-verification-skill` if code and model drift.
