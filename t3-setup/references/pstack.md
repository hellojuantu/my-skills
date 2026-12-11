# Run pstack workflows in T3 Code

## Build the delegation

1. Resolve the installed skill to its checkout before resolving relative paths. Use the live provider and model options from [T3 setup](../SKILL.md#recommend-models-at-setup).
2. Start `task` with `Read <absolute-path>/worker.md before anything else.` Use this checkout's [worker.md](../../pstack/skills/poteto-mode/worker.md). Add the goal, workspace, exact scope, allowed writes, and required evidence. A T3 child starts with this brief.
3. Choose a T3 `role` and add any required worker instructions to the brief.

| Workflow step | T3 role | Saved pstack role | Include in the brief |
| --- | --- | --- | --- |
| Implement as `poteto-agent` | `implementation` | `feature, refactoring`, `bug-fix`, `perf-issue`, or `hillclimb` | The absolute [poteto-mode skill](../../pstack/skills/poteto-mode/SKILL.md) path and an instruction to read it for the principles. The parent owns the playbook. |
| Run a verification | `test` | `swarm workers` | The commands or expected observations and the revision under test. |
| Research or explain code | `research` | `judgment and prose` | The question, code scope, and paths or observations that support the answer. |
| Judge alternatives or review findings | `review` | `judgment and prose` or the panel role below | The rubric or review scope and what counts as evidence. |
| Review as Comment Sicko | `review` | `judgment and prose` | The absolute [Comment Sicko instructions](../../pstack/agents/comment-sicko.md) path, the diff scope, and any known protected API contracts. Request its report format and limit edits to eligible comments. |

4. Resolve the role from the [T3 model profile](pstack-models.md#use-the-profile). A model selected for the current task takes priority over the saved role. If neither supplies a model, inherit the parent for an ordinary worker or choose panel seats from the live catalog. Report unavailable choices and apply the workflow's rules for proceeding with fewer seats.
5. Use the shared workspace for read-only checks. For independent writes to the same repo, use `isolation: "worktree"`. In a multi-repo project, verify that each assigned repo is present at the required revision in the isolated checkout before writing. If the tool cannot provide the required checkout, report that slice as blocked. A T3 worktree excludes uncommitted changes. For a dirty input, give the child the scoped diff and required new files, and verify the input before accepting its result.
6. Use `mode: "wait"` for one child when its result gates the next step. For fan-out, start the children with `mode: "async"`, then follow the tools' returned continuation. Match results to their original scopes and revisions. A failed or cancelled task counts as a gap. Use a fresh child for a retry or a new review. [T3 subagents](https://t3.codes/docs/subagents)

## Swarm

Use the [Swarm done predicate and report format](../../pstack/skills/swarm/SKILL.md). Choose `test`, `research`, or `implementation` per slice, with the `swarm workers` model by default. For a model race, send identical inputs and record the exact T3 model per arm. For a requested different base, confirm the T3 child can start at that revision before counting the result. For a different machine, use a linked environment selected by the user.

## Arena and Interrogate

For [Arena](../../pstack/skills/arena/SKILL.md), use `arena runners` for the candidates. Use at least two available candidates, give them the same brief, and isolate their writes. Use `implementation` for code and `design` for design options. Use the first eligible judge in `arena cross-judge pool` from a vendor different from the parent's. An inherited model cannot serve as that judge. A model served through two providers belongs to one vendor. If no eligible judge is available, record that and score the candidates as the parent.

For [Interrogate](../../pstack/skills/interrogate/SKILL.md), use `review` with the `interrogate reviewers` panel. Scope each child to the same current diff, including any applicable uncommitted input. A read-only report can use the shared workspace. A child that needs to write a test or reproduction uses an isolated worktree with the scoped input applied. Collect evidence from the revision each child reviewed.
