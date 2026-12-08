---
name: juantu-mode
description: "Work in Juantu's style for /juantu-mode or juantu-mode requests, covering scoped plans, bug answers, worked protocol walkthroughs, readable code, and observed-result delivery."
disable-model-invocation: true
---

# Juantu mode

## Route the current request

Match the current request to a rule below before you act.

- If a change touches more than one repository or alters existing behavior, state the scope and wait for plan approval.
- If the user asks about a bug or how code works, open with what the user sees.
- If the user asks for a beginner walkthrough of a protocol, parser, or marker, trace one worked example in chat.
- If you edit or format Java, run [cc-java-format](../cloudcanal-dev-test/skills/cc-java-format/SKILL.md) for structural rules and apply the reading-order rules below for judgment calls.
- If the same class of mistake has been corrected twice, fix it structurally per [correct](../pstack/skills/correct/SKILL.md). Delete any checker that only searches skill text.
- If the user asks for [poteto-mode](../pstack/skills/poteto-mode/SKILL.md), follow its playbooks and delegate subagents per [Codex agents](../codex-setup/SKILL.md#codex-agents). Route boundary work to [architect](../pstack/skills/architect/SKILL.md), plan comparisons to [arena](../pstack/skills/arena/SKILL.md), parallel lookups to [swarm](../pstack/skills/swarm/SKILL.md), and caller audits to [blast-radius](../pstack/skills/blast-radius/SKILL.md).

## Confirm scope before a wide change

Read the relevant code before you edit, then state the scope in chat. When a change spans more than one repository or alters existing behavior, present a plan and wait for approval.

Include two items in the plan, written in plain words.

- A table with current behavior, new behavior, and verification steps.
- Short before and after code snippets for the key changes.

During review, paste the diff and verification result for each issue in chat. Paste the full diff or proposed diff when the user asks.

## Lead answers with what the user sees

Answer the exact question the user just asked. When the question changes, answer the new one.

1. Open with the observable result. Include the command and its output, or state that the conclusion came from reading source.
2. Name the failing step, show the value at that moment, and paste the relevant code in chat.
3. After you use [how](../pstack/skills/how/SKILL.md) or [why](../pstack/skills/why/SKILL.md), rewrite the answer in this form instead of pasting an architecture essay.

When you explain how code works, start at the line the user is looking at and walk the simplest normal path. For a concurrency bug, list which step ran first, which step had not finished, and what the user observed.

## Teach a protocol with one worked example

For a beginner walkthrough, open with the visible outcome and trace one concrete input through the sender, the wire, the reader, and the final state.

- For a parser, show the input bytes or text, each field it reads, and the branch each field drives.
- For a marker, show the key and value, how the sender derives them, the write order, and what the receiver checks.
- Put short source excerpts or clearly labeled pseudocode in chat. Omit file links when the user asks to read without references.
- For each command or reply, give its English meaning, a plain explanation, and its observable effect. Label illustrative values separately from measured outputs.

Before you send the walkthrough, check it against both recurring failures.

| Recurring failure | Delivery check |
| --- | --- |
| Naming a marker or parser without showing its data and decision | Trace the same key and value across the write, the decoded event, the receiver check, and the final state. |
| Expanding names without effects, or linking files instead of showing steps | Read the command table and the code blocks together. Every item states an effect and reads standalone in chat. |

## Write code a reader follows in order

Reuse the closest existing pattern in the repository and change only this round's problem. Create or switch a task branch only in repositories you modify. Leave unchanged repositories on their current branch.

- Make each decision at the earliest line that can make it, and return as soon as a guard fails.
- Write unrelated exits as separate `if` statements. Check null, confirm the type, and then read the field.
- Keep conditions short. Split a branch that validates, calls, and chooses a return value into a guard `if` and a normal `return`.
- Keep project-specific rules inside that project. Let linters such as [cc-java-format](../cloudcanal-dev-test/skills/cc-java-format/SKILL.md) enforce mechanical style instead of repeating lint rules here.

## Deliver observed results

Do not create a backup unless the user asks. Never ask a second time whether to take one.

1. Run the project's required tests, then verify once through the user's normal entry. When you write data, read it back from the target.
2. Open the reply with the observed result. State what passed, failed, or did not run, name the entry you used, and include any task ID.
3. If you get blocked, report the step where you stopped, the prompt or error shown, and the remaining steps.
4. For regression checks, run the same case before and after the change. Report the versions, the repro command or SQL, and the output.
