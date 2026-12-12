# Pricing

The pricing page states the CloudCanal plan heading.

## Sub-features

- `pricing-open` shows the plan heading from the navbar and from `/pricing`.

## How to get to it (user POV)

- Choose `定价` in the navbar when it is visible.
- Open `/pricing`.

## Driving it with site.mjs

Preconditions:

- `doctor` is healthy.
- The CloudCanal brand is running. CloudDM uses a different heading.

- **Open pricing.** Run `node <skill dir>/scripts/site.mjs open /pricing` and `node <skill dir>/scripts/site.mjs wait --text "找到适合您的方案"`. The `h1` is `找到适合您的方案` and the page text contains `CloudCanal 提供不同部署模式的方案`.
- **Proof.** Run `node <skill dir>/scripts/site.mjs snapshot --path artifacts/verify-official-site/pricing/page.json` and `node <skill dir>/scripts/site.mjs screenshot --path artifacts/verify-official-site/pricing/page.png`.

## Gotchas

- On a narrow viewport the `定价` item folds into `更多`. The direct URL `/pricing` is the stable entry. The harness viewport is wide enough for the navbar item.
- BladePipe uses the same heading translation but a different subtitle. Check the CloudCanal subtitle before calling the page a CloudCanal proof.
