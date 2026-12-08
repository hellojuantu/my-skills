# Collaborate between Codex and Claude

Send Claude only the technical context needed for the review or fix; keep hosts, credentials, other sessions, and skill text local.

## From reproduction to delivery

1. **Reproduce**: Record version, real entry, expected vs actual result, minimal counterexample, and failure layer (storage/display/validation/config). Trace full, CDC, CHECK, and typed/untyped paths separately.
2. **Hand off in English**: Give symptom + reproducible evidence, code paths to inspect, acceptance criteria, behavior to preserve, and explicit out-of-scope items. Ask for analysis-only first when scope is not yet confirmed.
3. **Single writer per file**: State who edits this round. When Claude edits, Codex reviews independently and prepares tests/env; take over edits only when the user asks.
4. **Verify item by item**: Distinguish inference, source confirmation, patch, and passing test. Check call sites, shared readers/writers/serialization, failing-before-fix regression tests, and both positive/negative inputs. The user decides whether to forward review feedback.
5. **Close**: Once all fixes are ready, rerun regressions on the actual patch (native target read-back before CHECK), compare before vs after, and report patch/test status, IDs, remaining diffs, and blockers. Edit, commit, or push only with user authorization.

## Use the user's Claude session

When direct session access is authorized (e.g., tmux), confirm the named session is idle with an empty input before sending; if busy or a draft exists, leave it untouched and continue independent verification. Read back the latest message/status after sending to confirm receipt.

## English handoff template

> Please verify the causal path for each reproduced issue, then make the smallest fix within the agreed scope. For each issue, here is the entry point, the observed result, and the expected result.
>
> [Insert the failing case, a passing control, and the relevant code paths.]
>
> Trace the actual feature entry points and confirm the behavior of any shared paths affected by your change. Add a regression test for the failing case and include the test output. Call out any behavior changes, existing failures, or coverage that still needs integration testing. Keep [out-of-scope item] out of this patch. Let me know which fixes are ready for independent review and retesting.
