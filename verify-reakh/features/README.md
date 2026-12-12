# ReAkh Web feature index

The baseline uses the domestic build in desktop Chrome with a Chinese interface, one fixture user, and two separate chat histories. Each command starts with the same seed data and writes its own evidence under `logs/verify-reakh/`. Start with [Launch](../SKILL.md#launch).

| Feature | User action and expected result |
| --- | --- |
| [Send and reload](send.md) | Send a message in an existing chat. Confirm the saved answer in the history response and on the reloaded page. |
| [Resume a streaming answer](resume.md) | Reload while the answer is streaming. Check the ID of the resumed run and confirm that history contains one record for the turn. |
| [Switch sessions and restore drafts](sessions.md) | Open a session link, switch sessions in the sidebar, and read back each session's draft. |
| [Create a draft from an idea](ideas.md) | Open the catalog from the home page, reload it, preview an idea, and use it to fill the chat editor. |

Record which flow you ran, where you entered it, and the evidence directory. Keep the failure evidence if seed data is missing or the user action fails to reach the expected state. For an end-to-end product check, also collect the relevant backend, model, or device evidence.
