# Configure pstack models in T3

T3 shares this profile across projects for the current user on the host. The file is `~/.t3/pstack-models.json`, or `pstack-models.json` under `T3CODE_HOME` if set. A linked machine uses its own profile.

## Preview and confirm

Resolve the checkout from the installed skill and run these commands from the checkout root. Use the JSON result of `orchestrator_capabilities` as the catalog. Reuse that result for this thread. If you need to extract fields from a large result, keep `features.appOwnedSubagents`, `inheritedProviderInstanceId`, and the providers' instance IDs, child-task flags, `omittedModels`, models, and option values. Keep the catalog and draft in temporary files.

```sh
python3 t3-setup/scripts/pstack_models.py show
python3 t3-setup/scripts/pstack_models.py preview --catalog /tmp/t3-capabilities.json --profile /tmp/pstack-draft.json
```

The draft has `version: 1`, a `budget` of `large`, `medium`, or `small`, and a `roles` object. Set each ordinary role to a T3 `target` object or `"inherit-parent"`. The panel roles `arena runners`, `arena cross-judge pool`, and `interrogate reviewers` take ordered lists or `null` for automatic selection. Preview fills omitted roles from the saved profile, then uses inheritance or automatic panels for roles without a saved choice. Show the user the available providers, eligible models, budget, and the complete proposed role assignments.

A target has the catalog's exact `providerInstanceId` and `model`, with an optional `options` map. Preview fills a missing reasoning option using the budget. The `large` starting effort is `xhigh` for implementation, judgment, and Gemini 4 Neon panel seats, and `high` for workers and other panel seats. `medium` lowers it one step, and `small` two. Preview selects a supported effort at or below the starting level. An explicitly chosen effort up to `xhigh` stays as entered. To apply a new budget to a previously saved role, remove its reasoning option from the draft so preview can recalculate it.

After the user confirms the displayed preview, save its JSON output as the approved file and run the following command. Make another preview if the user changes a selection. On cancellation, keep the current profile.

```sh
python3 t3-setup/scripts/pstack_models.py save --catalog /tmp/t3-capabilities.json --profile /tmp/pstack-approved.json --confirmed
```

Use `show` to read back the saved assignments.

## Use the profile

Use the current thread's capability catalog when [delegating a pstack role](pstack.md#build-the-delegation).

```sh
python3 t3-setup/scripts/pstack_models.py resolve 'feature, refactoring' --catalog /tmp/t3-capabilities.json
```

For an explicit choice, pass `--override` with a JSON file containing the exact T3 target. This wins over the saved role. Pass each object in `targets` directly to `delegate_task` as `target`. A `null` entry means omit the tool's `target` to inherit the parent. An unset panel can choose seats from the live catalog. A saved empty panel records that the user left it empty.

If preview or resolution asks for a lookup, call `orchestrator_capabilities` with `search` set to that model ID. Merge an exact match for the same provider instance into the current catalog and retry. If search yields no exact match, report the model as unavailable.

Report the reasons in `unavailable` before delegating. Stale saved targets stay in the profile until the user confirms a change. When the role permits inheriting or using fewer panel seats, state the adjustment. For an unavailable model explicitly requested for this task, ask the user to choose another.
