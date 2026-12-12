# Create a chat draft from an idea

A user previews an idea in the catalog and clicks `做同款` (create one like this). The app returns to the chat home page with the idea's prompt in the editor.

## Sub-features

- `browse-ideas` opens `/ideas` from the home page and reloads the catalog.
- `preview-idea` opens the selected idea and waits for its preview to load.
- `prefill-chat` copies the idea's prompt and reference URL into the editor as an unsent draft.

## How to get to it (user POV)

Click the button for browsing ideas below the home page editor, or open `/ideas` directly. Select the to-do list titled `待办清单 · 深度确认模式`. When its preview is ready, click `做同款`.

## Driving it with Playwright

Run `~/.codex/skills/verify-reakh/verify.mjs ideas`. The runner clicks `[data-ideas-feed-start] button`, reloads `/ideas`, and clicks `[data-idea-id="12"]`. Check the response for `/idea-assets/12/preview.html` and wait for `[data-idea-preview][data-status="ready"]`. After using the idea, check that the home editor contains the full prompt from the repository's manifest and the reference URL for the selected preview. The `chat/stream` count must be zero. The three screenshots show the catalog, the preview, and the filled editor.

## Gotchas

The catalog order changes on reload. Select the idea by ID. In development, Vite serves the bundled assets from `ideas/`. A missing manifest, failed preview, or incomplete prompt fails this check. Site publishing is a separate operation.
