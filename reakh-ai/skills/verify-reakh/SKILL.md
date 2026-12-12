---
name: verify-reakh
description: Verify ReAkh Web chat and ideas in local Chrome after changes to message sending, stream recovery on reload, per-session drafts, or creating a draft from an idea. Capture screenshots and a Playwright trace.
---

# Verify ReAkh Web

Run commands from the Web repository root or from a workspace containing `reakh/`. From another directory, set `REAKH_WEB_ROOT` to the Web checkout. The runner loads Vite, Playwright, and `tests/fixtures/chat-virtual-scroll/mock-api.mjs` from that checkout and drives the application's Vue routes. Choose a user flow from the [feature index](features/README.md).

## Launch

Install stable Google Chrome and use Node.js 20.19 or later in the 20.x series, or Node.js 22.12 or later. In a fresh checkout, run `npm ci` to install the locked dependencies. The verification command uses the same Vite configuration as `npm run dev`.

```sh
~/.codex/skills/verify-reakh/verify.mjs send
```

The command starts a fresh instance, checks it, drives the page, saves evidence, and exits. The `Evidence` line prints the directory for this run. The `Ready` line prints the URL after the runner has loaded the app, queried the fixture user, and read the first session's history.

To inspect the page yourself, run the following command and open the printed `/c/fixture-a` URL in a separate browser profile or a private window. Press Ctrl+C in the launching terminal when finished.

```sh
~/.codex/skills/verify-reakh/verify.mjs serve
```

The OS assigns separate loopback ports to the page and the HTTP/SSE fixture. The in-memory fixture provides `Fixture User` and two sessions, `Fixture A` and `Fixture B`, with 40 turns each. It runs without a database migration, account password, or model key. Each automated run has its own browser context, Vite cache, and evidence directory, so runs can execute in parallel.

## Doctor

After `serve` prints `Ready`, copy the complete `verify.mjs doctor` command from the next line into a second terminal. It includes this run's evidence directory. The check verifies the checkout path, Git HEAD, run ID in the HTTP response, and app entry point. It then queries the user, both sessions, and the first session's history. On success it prints JSON containing `fixture-user`, `fixture-a`, and `fixture-b`. If it exits with a nonzero status, inspect that run's `instance.json` and restart. All four automated commands run the same check first.

## Drive

Run the command for the behavior you changed. Each starts its own instance.

| Command | Browser action | What to check |
| --- | --- | --- |
| `~/.codex/skills/verify-reakh/verify.mjs send` | Send a message in an existing chat, wait for the answer, and reload. | One submission and one completed history record. The reloaded page shows the same answer. |
| `~/.codex/skills/verify-reakh/verify.mjs resume` | Reload after the first chunk of the answer and wait for the stream to finish. | The client resumes the original run. History contains one submission, and the full answer is visible after reload. |
| `~/.codex/skills/verify-reakh/verify.mjs sessions` | Switch between two sessions in the sidebar and leave a draft in each. | The history, selected sidebar item, and draft all match the current session. The submission count is zero. |
| `~/.codex/skills/verify-reakh/verify.mjs ideas` | Open the ideas catalog from the home page, reload it, preview the to-do list, and use it to start a draft. | The preview loads. The home editor contains the idea's prompt and reference URL. The submission count is zero. |

## Evidence

Each run has a directory under `logs/verify-reakh/`. Open `instance.json` for the checkout, commit, and ports. In `result.json`, check the assertions, request paths, session and run IDs, stream events, page errors, and external origins the browser blocked. PNGs show the page before and after the actions. A successful run also saves the page's accessibility tree in `result.aria.txt`. Run the printed `show-trace` command to inspect clicks, reloads, snapshots, and the network timeline in `trace.zip`. On failure, start with `error` in `result.json`. If the browser opened, also inspect `failure.png` and the trace.

To verify a write, check the user action, the network request, and a subsequent read of the saved result. For a draft, inspect the editor text and count the actual `chat/stream` requests. The browser only allows HTTP requests to this run's page origin. The server sends Console requests to the local fixture. When testing a real backend, model, payment service, or native WebView, collect the corresponding service response, storage record, or device evidence. The Web repository lists prerequisites for testing live sessions in `docs/chat-session-draft-stream-browser-test-plan.md`.

## Cleanup

On success or failure, automated commands close Chrome, Vite, and the HTTP/SSE fixture and remove that run's temporary Vite cache. To stop `serve`, press Ctrl+C in its terminal or send SIGTERM to the process. After cleanup, the same `doctor` command should fail to connect. Keep the `Evidence` directory to review `result.json`, screenshots, and traces.

## Helpers

The runner uses the session buttons, editor, send button, and idea cards on the production pages. All commands use [verify.mjs](verify.mjs). For more chat history scenarios, see `tests/fixtures/chat-virtual-scroll/README.md` in the Web repository.
