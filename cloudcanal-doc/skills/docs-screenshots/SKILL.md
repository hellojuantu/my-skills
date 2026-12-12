---
name: docs-screenshots
description: Take CloudCanal or BladePipe how-to screenshots, border the PNGs, and capture the rendered article as one long image. Use when a doc page needs console shots, image borders, or a full-article picture.
---

# Doc screenshots

Resolve this skill's directory before running a script. Use the official site checkout. Follow the [guide workflow](../../SKILL.md) for writing and release checks.

## Rendered article

One Docusaurus process per checkout. A second `docusaurus start` in the same repo makes every doc page crash with `Cannot read properties of undefined (reading 'id')`.

Launch with [verify-official-site](../verify-official-site/SKILL.md). From the official site repository:

```bash
node <verify-official-site>/scripts/site.mjs longshot /docs/bestPractice/redis_loop_data_sync --path /tmp/article.png
```

`longshot` opens that path on the server this skill started, waits until every image in `.theme-doc-markdown` has loaded, and writes that element past the viewport. CloudCanal Chinese is the default brand. BladePipe is `launch --brand bladepipe`. Stop the other brand before switching.

## Borders

After the PNG files are on disk, run [border-markdown-images](../border-markdown-images/SKILL.md) on those files once.

## Console pictures

Open the console through the local proxy, not through `http://mini:8111` in a fresh browser. The app bundles time out over Tailscale.

```bash
node <this skill>/scripts/console-proxy.mjs
```

The proxy reads `jwt_token` from `~/.config/cloudcanal/slot01.cookie`, caches `/` and the JS files that page references, and listens on `http://127.0.0.1:8122`. Do not print the token. Drive that origin in the T3 preview at 1680×1050.

These choices change the picture.

- Click an iView select on its arrow. Then set the open list's `scrollTop` to the option's `offsetTop` and click the option.
- A language change reloads the create wizard and clears the form. Save the shot, switch language, and fill the form again.
- Open a job with a new query, such as `?v=3#/data/job/568`. A hash-only change leaves the previous job mounted.
- Click the refresh control (`#icon-v2-Refresh`) before reading a chart. The chart stays on "No data points" until that click.
- Do not delete jobs. Do not click the final create button when the picture is only the form.

## Place and review the images

- Use the CloudCanal Chinese Console for `ccDocs` and the overseas BladePipe English Console for `docs` and the English blog. Check the logo and labels after switching. Hide version and activation banners. Keep the controls, job state and chart time range visible.
- Capture the full form including its bottom buttons and rightmost column. For nested scroll panels, expand the panel or take separate steps. Check the PNG itself before adding a border. A browser viewport size alone does not prove coverage.
- Store related shots together under `blog/assets/blog/data_insights/<article>/`. Use `1.png`, `2.png`, etc. Keep existing numbers stable when replacing a shot. Both languages can reuse language-neutral results. Use distinct files for localized UI. Keep named diagrams.
- Link each shot directly below its step with a relative path. Search all guides and blogs before removing an unused image. Do not delete a shared file just because one page stopped using it.
- Run [review-images.mjs](scripts/review-images.mjs) from the site root as shown in the [guide workflow](../../SKILL.md). It uses the site Markdown parser and the border skill’s canvas dependency. It checks inline local PNGs, flags missing borders on numbered shots and lists local-only files. `--staged` reads pages and images from the Git index. Inspect the sheet for cropping, stale labels and reversed source and target roles. Verify the rendered pages last.
