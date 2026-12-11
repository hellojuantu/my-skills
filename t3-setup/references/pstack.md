# Run pstack workflows in T3 Code

## Build the delegation

1. Resolve the installed skill to its checkout before resolving relative paths. Use the provider and model options from [T3 setup](../SKILL.md#recommend-models-at-setup).
2. Start `task` with `Read <absolute-path>/worker.md before anything else.` Use this checkout's [worker.md](../../pstack/skills/poteto-mode/worker.md). Add the goal, workspace, exact scope, allowed writes, and required evidence. A T3 child starts with this brief.
3. Choose a T3 `role` and add any required worker instructions to the brief.

| Workflow step | T3 role | Include in the brief |
| --- | --- | --- |
| Implement a feature, fix, or refactor as `poteto-agent` | `implementation` | The absolute [poteto-mode skill](../../pstack/skills/poteto-mode/SKILL.md) path and an instruction to read it for the principles. The parent owns the playbook. |
| Run a verification | `test` | The commands or expected observations and the revision under test. |
| Research or explain code | `research` | The question, code scope, and paths or observations that support the answer. |
| Judge alternatives or review findings | `review` | The rubric or review scope and what counts as evidence. |
| Review as Comment Sicko | `review` | The absolute [Comment Sicko instructions](../../pstack/agents/comment-sicko.md) path, the diff scope, and any known protected API contracts. Request its report format and limit edits to eligible comments. |

4. For an ordinary worker, omit `target` to inherit the parent. For an explicit model choice or a panel, use the catalog's exact provider instance ID, model ID, and supported options. Report any requested target that is unavailable. Use each workflow's rules for proceeding with fewer results.
5. Use the shared workspace for read-only checks. For independent writes to the same repo, use `isolation: "worktree"`. In a multi-repo project, verify that each assigned repo is present at the required revision in the isolated checkout before writing. If the tool cannot provide the required checkout, report that slice as blocked. A T3 worktree excludes uncommitted changes. For a dirty input, give the child the scoped diff and required new files, and verify the input before accepting its result.
6. Use `mode: "wait"` for one child when its result gates the next step. For fan-out, start the children with `mode: "async"`, then follow the tools' returned continuation. Match results to their original scopes and revisions. A failed or cancelled task counts as a gap. Use a fresh child for a retry or a new review. [T3 subagents](https://t3.codes/docs/subagents)

## Swarm

Use the [Swarm done predicate and report format](../../pstack/skills/swarm/SKILL.md). Choose `test`, `research`, or `implementation` per slice. For a model race, send identical inputs and record the exact T3 model per arm. For a requested different base, confirm the T3 child can start at that revision before counting the result. For a different machine, use a linked environment selected by the user.

## Arena and Interrogate

For [Arena](../../pstack/skills/arena/SKILL.md), choose at least two available candidates, give them the same brief, and isolate their writes. Use `implementation` for code and `design` for design options. Choose a judge from a vendor different from the parent's. A model served through two providers belongs to one vendor. If no eligible judge is available, record that and score the candidates as the parent.

For [Interrogate](../../pstack/skills/interrogate/SKILL.md), use `review` for the panel. Scope each child to the same current diff, including any applicable uncommitted input. A read-only report can use the shared workspace. A child that needs to write a test or reproduction uses an isolated worktree with the scoped input applied. Collect evidence from the revision each child reviewed.
