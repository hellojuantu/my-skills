---
name: t3-setup
description: Install this checkout's shared skills for T3 Code, check the workspace menus for stale or missing skills, and inspect the personal Codex subagent role settings.
---

# T3 setup

On the T3 host, use Git and Python 3.11 or later. The installer reads the Codex role templates with the standard library module `tomllib`. From the root of this checkout, run the installer and check the workspace open in T3.

```sh
python3 skills.py install t3
python3 skills.py check t3 --workspace /path/to/your/project
```

Edits take effect through links to this checkout. Rerun the installer after adding, moving or renaming a skill. It discovers top-level skills and package skills under `skills/` or `automations/*/skills/`.

## Troubleshoot discovery

Codex reads `~/.codex/skills` (or `CODEX_HOME/skills`), Grok Build reads `~/.cursor/skills`, and Muse reads `~/.config/muse/skills` (under `XDG_CONFIG_HOME` when set). Antigravity reads the source directories in `~/.gemini/config/skills.json`.

With a running local T3 server, its CLI and Node.js 22+, the check reads the workspace menu through a short-lived read-only T3 session and revokes access afterward. When T3 is offline, it reports saved catalogs and marks live menus unverified. If an existing Google workspace still shows a retired slash command after refreshing the provider’s models, start a fresh Antigravity agent session in that workspace. For Muse the check also runs `muse skills list --enabled-only`. Ask Muse to use a skill by name, for example “Use java-format to review my changes.” [T3 Muse documentation](https://t3.codes/docs/providers-muse)

## Codex agents

The T3 installer also installs the five [Codex role templates](codex-agents/) into Codex's `agents/` directory. Use `CODEX_HOME` for a custom location. If you previously disabled subagents, check `agents.enabled` in `config.toml`.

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

Confirm model/effort availability first, update the template in `codex-agents/` and its installed copy together, then run the T3 check. See [Codex subagents](https://developers.openai.com/codex/subagents/).
