---
name: codex-setup
description: Install personal Codex subagent roles and their model settings on a new machine, or inspect and update the role mapping for any repository.
---

# Codex setup

Personal pstack agents live in [codex-agents/](codex-agents/). Cursor's `/setup-pstack` configures Cursor separately.

## Initialize this machine

Use Python 3.11 or later and follow the [Codex installation commands](../README.md#install-for-codex). The agent installer accepts `CODEX_HOME` or `--codex-home` for a custom agent installation. You can rerun it. It checks existing files and links for conflicts before writing. If you previously disabled subagents, check `agents.enabled` in `config.toml`.

## Codex agents

| pstack role | Codex agent |
| --- | --- |
| `feature, refactoring`, `bug-fix`, `perf-issue`, `hillclimb` | `pstack_builder` |
| `judgment and prose` | `pstack_judgment` |
| `swarm workers` | `pstack_worker` |
| `arena runners` | `pstack_builder`, `pstack_worker`, `pstack_judgment` |
| `arena cross-judge pool` | When no second-vendor model exists, the main agent gathers candidate evidence and states review scope. |
| `interrogate reviewers` | `pstack_code_review`, `pstack_worker`, `pstack_regression_review` |

Delegate by agent name when supported; otherwise read `model` and `model_reasoning_effort` from the matching TOML (or inherit main session when full history is needed). For pstack workflows, start every subagent kickoff with `Read <absolute-pstack-path>/skills/poteto-mode/worker.md before anything else.` using this checkout's real [worker.md](../pstack/skills/poteto-mode/worker.md) path.

## Change a model

Confirm model/effort availability first, update the template in `codex-agents/` and its installed copy together (preserving other roles), then rerun `install.py` to confirm they match. See [Codex subagents](https://developers.openai.com/codex/subagents/).
