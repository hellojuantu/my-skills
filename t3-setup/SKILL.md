---
name: t3-setup
description: Set up shared skills for T3 Code, check workspace discovery, and configure default pstack models from the current providers. Use for T3 setup or when delegating pstack work through T3 MCP.
---

# T3 setup

Use Git and Python 3.11 or later on the T3 host. From the checkout root, install the skills and check the project open in T3.

```sh
python3 t3-setup/scripts/skills.py install t3
python3 t3-setup/scripts/skills.py check t3 --workspace /path/to/your/project
```

Edits take effect through links to this checkout. Rerun the installer after adding, moving or renaming a skill. It discovers top-level skills and package skills under `skills/` or `automations/*/skills/`.

## Recommend models at setup

In a T3 conversation, read the saved model profile and use `orchestrator_capabilities` once for the thread. A child target needs `features.appOwnedSubagents` and `canRunChildTask`. A provider other than the parent's also needs `canRunCrossProviderChildTask`. Report any quota or sign-in failure observed in this session and omit the affected targets from the recommendations. If the live catalog is unavailable, leave the saved profile in place.

For `t3-setup` model configuration, follow the [pstack budget and role guidance](../pstack/skills/setup-pstack/SKILL.md#3-budget-map-and-confirm) and configure the [T3 model profile](references/pstack-models.md).

1. Offer `large`, `medium`, and `small`, with the saved budget as the starting point. Use pstack's `large` default on first setup.
2. Show a recommended provider, model, and supported effort for each role. Group roles with the same selection. Keep existing valid choices as defaults and flag any that need a new choice. Use available models that fit the work when an upstream default is missing. Choose distinct model vendors for independent review when possible.
3. Validate the complete preview and let the user accept it or change specific roles and panel seats. Save the exact profile only after the user confirms it. A request for recommendations alone ends with the preview.

## Delegate through T3

If a pstack entry was opened through an installed skill link, resolve its real path before following checkout-relative references. You can also open this skill by name and use the mapping here.

Use `delegate_task` with the [pstack workflow mappings](references/pstack.md). If T3 MCP is unavailable, report the blocked delegation and continue any local steps.

## Troubleshoot discovery

Codex reads `~/.codex/skills` (or `CODEX_HOME/skills`), Grok Build reads `~/.cursor/skills`, and Muse reads `~/.config/muse/skills` (under `XDG_CONFIG_HOME` when set). Antigravity reads the source directories in `~/.gemini/config/skills.json`.

With a running local T3 server, its CLI and Node.js 22+, the check refreshes the provider's model cache and workspace menu before checking skill names. It uses a short-lived read-only T3 session and revokes access afterward. When T3 is offline, it reports saved catalogs and marks live menus unverified.

In the Codex composer, type `$java` to find `java-format`. With **Show skills in slash menu** enabled, `/java` also finds it. If an existing Google workspace still shows a retired slash command after the refresh, start a fresh Antigravity agent session in that workspace. For Muse the check also runs `muse skills list --enabled-only`. Ask Muse to use a skill by name, for example “Use java-format to review my changes.” [T3 Muse documentation](https://t3.codes/docs/providers-muse)
