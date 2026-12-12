---
name: cloudcanal-doc
description: Update or review CloudCanal and BladePipe product documentation, bilingual how-to guides, FAQs, blog tutorials and their screenshots in clougence-official-site-and-docs.
---

# CloudCanal and BladePipe documentation

Work in the official site checkout. Read its Git status and the relevant product change first. A local draft, the Git index and a published page can differ.

1. Find the affected pages. Chinese CloudCanal guides live under `ccDocs`, English BladePipe guides under `docs`. Search `blog` and `ccBlog` for reused steps and image links. Respect narrower requests such as “FAQ only”.
2. Check names against the matching Console and defaults against the product code. Trace the path from configuration to the result. If the example disables automatic startup, tell the reader when to start the job. Verify a sample value at the destination before claiming data consistency.
3. Explain each decision once. Put the setting and action in the step, the default in the parameter reference and the consequence in one short FAQ. Describe the current release. Replace stale screenshots instead of telling readers to ignore them.
4. Use [docs-screenshots](skills/docs-screenshots/SKILL.md) for capture, [border-markdown-images](skills/border-markdown-images/SKILL.md) for raw PNGs and [verify-official-site](skills/verify-official-site/SKILL.md) for the rendered page.
5. From the site root, pass all pages that share screenshots to [review-images.mjs](skills/docs-screenshots/scripts/review-images.mjs). Check the sheet, then inspect small labels and all four edges at full size. For a release, repeat with `--staged` after staging the intended files. Report local-only images separately.

```sh
node ~/my-skills/cloudcanal-doc/skills/docs-screenshots/scripts/review-images.mjs \
  --sheet /tmp/redis-images.png ccDocs/bestPractice/redis_loop_data_sync.md \
  docs/bestPractice/redis_loop_data_sync.md blog/data_insights/redis_bidirectional_sync_anti_loop.md
```

Verify each affected brand. Check the rendered order, the first and last controls in each screenshot, and the result after the final action. A successful build or an image that loads can still show a cropped form.
