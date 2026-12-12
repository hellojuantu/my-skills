# Resume a streaming answer after reload

A user reloads after reading part of an answer. The submitted question stays in the chat, and the browser receives the rest of the same answer.

## Sub-features

- `reload-running` closes the page connection during generation and reopens the same session.
- `resume-once` subscribes to the original run, receives the last chunk, and reads one completed record from history.

## How to get to it (user POV)

Open `/c/fixture-a`, type a question, and click Send. Reload as soon as the first chunk appears. When the answer finishes, reload once more.

## Driving it with Playwright

Run `~/.codex/skills/verify-reakh/verify.mjs resume`. The fixture pauses between the first and second chunks so the browser can reload during generation. It continues streaming when the browser sends the application's `chat/resume_stream` request. Inspect `02-streaming.png`, `03-reloaded.png`, and the trace. Check that `resumedRun` matches the run for the final `stored.historyId` and that `chat/stream` appears exactly once.

## Gotchas

Reload during generation to exercise stream recovery. A reload after completion reads the saved history. The Web repository tests the limit of 30 consecutive failed attempts and the counter reset when a resume connection opens in `tests/useStreamChat.test.mjs`.
