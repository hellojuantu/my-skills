# ReAkh Console feature index

| User flow | Command argument | What it covers |
| --- | --- | --- |
| [Upgrade users and record registration sources](registration-migration.md) | `registration` | Flyway migrations, registration source parsing, and the admin user list and detail views |
| [Read plan entitlements concurrently for the first time](payment-concurrency.md) | `payment` | Console entitlement queries, Pay subject binding, the default Free subscription, and existing Pro entitlements |

From the `reakh-console/` repository root, run `docs/test/verify_reakh_console/verify.py` with the argument for the flow you changed. Use `all` to run both.
