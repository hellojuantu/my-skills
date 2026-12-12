---
name: reakh-ai
description: Choose and run ReAkh verification for Web chat, streaming recovery, drafts, ideas, Console registration migrations, and subscription concurrency.
---

# Verify ReAkh

Choose the check that covers the changed behavior.

- [Web](skills/verify-reakh/SKILL.md) runs chat and draft flows in Chrome against a local API fixture. Use the request log and trace to check what the browser sent and restored.
- [Console](skills/verify-reakh-console/SKILL.md) checks registration data after migration and subscription state after concurrent requests. Start with the prerequisites in the Console guide.

For a change that spans both projects, report the browser and service results separately. The Web fixture cannot establish what the backend persisted.
