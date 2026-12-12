# Switch sessions and restore each draft

A user edits two chats. Each time they switch in the sidebar, the history and unsent draft should belong to the selected session.

## Sub-features

- `select-session` checks that the route, history rows, and selected sidebar item identify the same session.
- `restore-draft` reopens each session and checks its draft text.

## How to get to it (user POV)

Open the first chat at `/c/fixture-a`. Select `Fixture B` in the desktop sidebar, then select `Fixture A` to return. You can reopen either chat from the sidebar.

## Driving it with Playwright

Run `~/.codex/skills/verify-reakh/verify.mjs sessions`. The runner selects each sidebar item by the `button` role and its exact name, `Fixture A` or `Fixture B`. It enters `Draft A` and `Draft B` in the respective editors, then revisits each session. Check the selected button's `aria-current="page"`, the `/c/` route, the matching history row, and the exact editor text. Compare `typed-A.png` and `typed-B.png` with `restored-A.png` and `restored-B.png`. The `chat/list_history` requests must cover both sessions, and the `chat/stream` request count must be zero.

## Gotchas

Leave both drafts unsent. The fixture supplies the session titles through the application's session list request. If a button or history row is missing, use `doctor` to check the seed data.
