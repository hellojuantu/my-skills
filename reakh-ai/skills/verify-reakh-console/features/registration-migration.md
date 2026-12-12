# Upgrade users and record registration sources

## Sub-features

An existing account keeps the keyword entered by an operator, the original source string, and its audit timestamps. When a new user registers through a link with source parameters, the account keeps the original string and the admin views show the parsed channel and keyword.

## How to get to it (user POV)

Follow a registration link with `utm_source` and `utm_term`, then register and sign in with a verification code. As an administrator, search for the user in the user list and open their details. Use the same views to look up an account created before the upgrade.

## Driving it with HTTP and Flyway

From the Console repository, run `docs/test/verify_reakh_console/verify.py registration`. The driver migrates an empty database to `202611082000`, checks that the `src_channel` column is absent, and inserts a user with a historical keyword and two fixed timestamps. It then applies the production Flyway migrations. The report must show successful migrations `202611181200` and `202611181210`. Check that the legacy row's new channel is `NULL` and that every previously captured field matches its pre-upgrade value.

The driver calls `/verify/send_code` and `/register_and_login`, then queries `/user/query_login_user` with the new session. A separately authenticated administrator calls `/user/admin/list` and `/user/admin/detail`. For the new account, both admin responses and the database must contain the original source string, channel `baidu`, and the exact decoded keyword `会议 notes`.

## Gotchas

Give the legacy row a `keyword` that differs from the term in its source string. Starting with the current schema or using the same value for both fields can hide an incorrect backfill. Compare raw MySQL `DATETIME` values on the same instance. Sign in with a separate admin account so a login cannot change the legacy user's timestamps.
