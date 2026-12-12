# Send a message and reload an existing chat

A user continues an existing chat, receives a streaming answer, and reloads the page. Both the question and the answer should still be visible.

## Sub-features

- `send-turn` submits one question through the editor and send button.
- `reload-turn` reads the same completed answer from the history endpoint.

## How to get to it (user POV)

Open `/c/fixture-a`, enter a message in the editor at the bottom, and click Send. When the answer finishes, reload the same page.

## Driving it with Playwright

Run `~/.codex/skills/verify-reakh/verify.mjs send`. The runner fills the visible `.chat-plain-text-editor[role="textbox"]` with a message unique to this run and clicks `.composer-submit-button`. Compare the draft in `01-draft.png` with the conversation in `03-reloaded.png`. In `result.json`, check for exactly one `chat/stream` request, a `stored.historyId`, and the status `COMPLETED`. In the trace, find the `chat/list_history` request triggered by the reload.

## Gotchas

Each fresh fixture starts with 40 previous turns per session. Wait for the session's history row and editor to appear. After the last chunk arrives, wait for the stop-generation button (`停止生成`) to disappear before checking the final state. To verify backend persistence, use a separate Console instance and inspect its database.
