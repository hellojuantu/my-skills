---
name: t3-setup
description: Set up shared skills for T3 Code, check workspace discovery, and recommend available models for pstack tasks. Use for T3 setup or when delegating pstack work through T3 MCP.
---

# T3 setup

Use Git and Python 3.11 or later on the T3 host. From the checkout root, install the skills and check the project open in T3.

```sh
python3 t3-setup/scripts/skills.py install t3
python3 t3-setup/scripts/skills.py check t3 --workspace /path/to/your/project
```

Edits take effect through links to this checkout. Rerun the installer after adding, moving or renaming a skill. It discovers top-level skills and package skills under `skills/` or `automations/*/skills/`.

## Recommend models at setup

When running setup in a T3 conversation, call `orchestrator_capabilities` once in the thread. If `features.appOwnedSubagents` is enabled, consider providers with `canRunChildTask`. For a provider other than the parent's, also require `canRunCrossProviderChildTask`. If none qualify, report that this session has no delegation targets.

Finish setup with a short recommendation, including on a repeat install. Name the eligible providers. For each task, suggest a catalog model and use a supported effort level when offered. Label a model as tested only after a child completes successfully. Report any quota or sign-in failure observed in this session and omit the affected targets from the recommendations.

| Task | How to choose |
| --- | --- |
| Implement a feature or fix a difficult bug | Prefer the available pstack implementation model at the user's budget. If that family is unavailable, suggest the current model or another capable model and say why. |
| Run a bounded verification | Use the pstack worker choice with a lower effort for a mechanical check. Name the command or observation the worker should return. |
| Review independently | Choose a different model vendor from the implementation when available. Two providers serving the same vendor count as one vendor for this purpose. |

Use the current [pstack role and budget guidance](../pstack/skills/setup-pstack/SKILL.md#3-budget-map-and-confirm) for the recommendation. Report any role that the current catalog cannot fill. If T3 MCP is unavailable, report that model availability is unverified. Keep the choices in the setup reply so the user can change them per task.

## Delegate through T3

If T3 MCP is unavailable, report the blocked delegation and continue any local steps.

For a pstack step that calls for a child, use the T3 MCP tool `delegate_task`. Set `role` to match the work, such as `implementation`, `test` or `review`. By default omit `target` to inherit the parent. For a model the user picks with `@`, an accepted recommendation, or a step that requires different model vendors, pass the catalog's exact `target.providerInstanceId`, `target.model` and any selected `target.options`. If a requested model is unavailable, report it and let the user choose.

Use one task brief across providers. Start it with `Read <absolute-path>/worker.md before anything else.` Resolve the checkout's [worker.md](../pstack/skills/poteto-mode/worker.md) and include the workspace path, the task and the evidence the child should return. The child receives only the brief. [T3 subagents](https://t3.codes/docs/subagents)

## Troubleshoot discovery

Codex reads `~/.codex/skills` (or `CODEX_HOME/skills`), Grok Build reads `~/.cursor/skills`, and Muse reads `~/.config/muse/skills` (under `XDG_CONFIG_HOME` when set). Antigravity reads the source directories in `~/.gemini/config/skills.json`.

With a running local T3 server, its CLI and Node.js 22+, the check reads the workspace menu through a short-lived read-only T3 session and revokes access afterward. When T3 is offline, it reports saved catalogs and marks live menus unverified. If an existing Google workspace still shows a retired slash command after refreshing the provider’s models, start a fresh Antigravity agent session in that workspace. For Muse the check also runs `muse skills list --enabled-only`. Ask Muse to use a skill by name, for example “Use java-format to review my changes.” [T3 Muse documentation](https://t3.codes/docs/providers-muse)
