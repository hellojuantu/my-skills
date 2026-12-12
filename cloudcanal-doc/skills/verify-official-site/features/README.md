# Official site verification map

This directory is the maintained source for verifying the local Docusaurus site. Read the index before driving, then use the matching feature file.

## Baseline preconditions

- For all four features, run `npm run build:clougence -- --locale zh` and then `node <skill dir>/scripts/site.mjs launch --built`. The development server lacks the search index.
- The default brand is `clougence` on `127.0.0.1` at a free port starting at 4173.
- `node <skill dir>/scripts/site.mjs doctor` must report `httpStatus` 200, `hasReadyText` true, and `listenerIsOurs` true. `hasReadyText` checks the SSR title, not the client-rendered banner.
- Never drive a dev server that was not started by this verification run.
- BladePipe and CloudDM use `launch --brand bladepipe` and `launch --brand clouddm`. Their navbar copy and doc trees differ. The recipes below are for CloudCanal Chinese (`--locale zh`).

## Driving conventions

- Start every recipe from the homepage unless its preconditions say otherwise.
- Use `data-nav-key`, `aria-label`, and visible Chinese labels. Do not click by coordinates.
- Run every browser action through `scripts/site.mjs`.
- Keep quoted labels unchanged.
- Write proof under `artifacts/verify-official-site/<feature>/`. Do not delete those files during cleanup.

## Proof and skip reporting

- Capture the action and the resulting page, not only the final screenshot.
- UI proof is a snapshot JSON (`url`, `title`, `h1`) plus a PNG.
- A doc proof also includes page text that contains the sentence under test.
- Record the feature file and the entry point with the artifacts.
- Report an unreachable path with the command that failed and the unmet precondition.
- Do not mark a skipped entry point as verified through a different path.

## Feature entry contract

Each feature file starts with an H1 and one paragraph, then exactly four H2 sections: `Sub-features`, `How to get to it (user POV)`, `Driving it with site.mjs`, `Gotchas`.

## Features

- [Homepage](./home.md) covers the CloudCanal banner and the private-deployment dialog.
- [Doc search](./doc-search.md) covers the docs search field and a Redis datasource hit.
- [Connectors](./connectors.md) covers the connector catalog search.
- [Pricing](./pricing.md) covers the pricing page heading.
