---
name: codex-setup
description: Install personal Codex subagent roles and their model settings on a new machine, or inspect and update the role mapping for any repository.
---

# Codex setup

These personal pstack agents work across repositories. Their model settings live in [codex-agents/](codex-agents/). Cursor's `/setup-pstack` configures Cursor separately.

## Initialize this machine

From the repository root, run:

```sh
python3 codex-setup/scripts/install.py
```

The installer copies the five agent TOMLs into `~/.codex/agents/` and links `codex-setup` and `pstack` into `~/.codex/skills/`. It uses `CODEX_HOME` when set. Pass `--codex-home <directory>` to choose another install. A repeated run keeps matching files and links. If an existing file differs or a link points at another checkout, it reports the path before making changes.

Current Codex enables subagents by default. Check `agents.enabled` in `config.toml` if this machine has explicitly disabled them. Start a new chat after installation to load the agents and skills.

## Codex agents

| pstack role | Codex agent | Model | Effort |
| --- | --- | --- | --- |
| `feature, refactoring`, `bug-fix`, `perf-issue`, `hillclimb` | `pstack_builder` | `gpt-6.2-astra` | `high` |
| `judgment and prose` | `pstack_judgment` | `gpt-6.2-sol` | `high` |
| `swarm workers` | `pstack_worker` | `gpt-6.2-sol` | `medium` |
| `arena runners` | `pstack_builder`, `pstack_worker`, `pstack_judgment` | see each agent | see each agent |
| `arena cross-judge pool` | When there is no model from a second vendor, the main agent gathers the candidate evidence and states the review scope. | | |
| `interrogate reviewers` | `pstack_code_review`, `pstack_worker`, `pstack_regression_review` | `gpt-6.2-astra`, `gpt-6.2-sol`, `gpt-6.1-terra` | all `medium` |

When Codex can delegate by name, use these agent names. When the tool accepts only a model and an effort, read `model` and `model_reasoning_effort` from the matching TOML. When the full session history is needed, inherit the main session's model and effort.

For pstack workflows, the first line of each subagent's kickoff is `Read <absolute-pstack-path>/skills/poteto-mode/worker.md before anything else.`, using this checkout's real [worker.md](../pstack/skills/poteto-mode/worker.md) path.

## Change a model

Inspect the installed TOML and its template first. Confirm that the requested model and effort are available in the current session. Update the selected template and its installed copy together, preserving the other roles and any local customization. Run the installer again to check that they match.

The [Codex subagent documentation](https://developers.openai.com/codex/subagents/) describes standalone agent files and configuration precedence.
