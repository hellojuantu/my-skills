---
name: border-markdown-images
description: Add the 1px black stroke, white mat, and shadow to PNG screenshots. Use when doc images need that border, or when the user mentions markdown image borders.
---

# Border markdown images

The drawing code is [scripts/border.mjs](scripts/border.mjs). It is the `processImageWithBorder` canvas sequence. It does not clone or call the markdown-image-replacer app.

From this skill directory, install once when `node_modules/canvas` is missing.

```bash
npm install --omit=dev
node scripts/border.mjs path/to/shot.png path/to/other.png
```

The script rewrites each file. The new size is `(width + 24) * 2` by `(height + 24) * 2`. Run it on the raw PNG. The script skips PNGs that already have this frame. Use the original PNG when replacing a cropped image.

Leave `borderLength` at 1 and `borderColor` at `#000000`. Do not send the image to TinyPNG.
