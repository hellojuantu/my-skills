---
name: verify-reakh-console
description: Verify ReAkh Console over HTTP with Flyway and MySQL after changes to registration source migration, admin attribution, or concurrent first entitlement reads that create a Free subscription or preserve an existing Pro subscription in clougence-pay.
---

# Verify ReAkh Console

## Launch

Run from the root of the `reakh-console/` checkout. Check that this checkout contains `docs/test/verify_reakh_console/verify.py` before you start. Use Python 3.9 or later, JDK 17, a running Docker engine, and the Gradle dependencies for the current checkout. The payment check also needs the sibling `../clougence-pay/` checkout. The first run needs access to the `mysql:8.0` image and the project dependencies. Set `JAVA_HOME` to select a JDK. Set `VERIFY_GRADLE_OFFLINE=1` if the dependencies are already cached.

```sh
docs/test/verify_reakh_console/verify.py all
```

Each run creates an empty MySQL 8 container on an OS-assigned loopback port and builds the services from the working trees. Console starts the same way it does in the project's Spring HTTP integration tests and uses production migrations, configuration, and authentication. The standalone registration check points Pay at an unused loopback port. The payment check starts Pay through its production entry point. When the runner prints `Driving registration` or `Driving payment`, migration, setup, and login checks have completed.

## Doctor

```sh
docs/test/verify_reakh_console/verify.py doctor
```

The standalone command starts a fresh environment. Each regression runs the same read-only checks on its own instance. The checks cover the service processes, the UID of the signed-in Console user, the database name, and the migration version. Runs that start Pay also check its health endpoint. A successful report contains a `doctor` object, and the command exits with status 0.

## Drive

| Behavior changed in the PR | Command from the Console repository root |
| --- | --- |
| Upgrading existing users, registration attribution, or the admin user list and detail views | `docs/test/verify_reakh_console/verify.py registration` |
| First entitlement reads, payment subject binding, or Free and Pro subscriptions | `docs/test/verify_reakh_console/verify.py payment` |
| Both flows or integration across the two repositories | `docs/test/verify_reakh_console/verify.py all` |

When an entry point, response field, or plan rule changes, update the regression in the Console PR and the corresponding entry in the [feature index](features/README.md). After several PRs, use `/maintain-verification-skill` to run through the full index again.

## Evidence

The first `Evidence` line prints the absolute path to the run's JSON file under `build/reports/verify-reakh-console/`. The exit code and `status` give the overall result. The `passed` list names the completed checks. The registration report shows the same legacy row before and after migration, the new user, and the values read from the admin list, admin detail, and database. The payment report records how many transactions waited simultaneously to create a binding, the entitlement returned by each request, the net change in row counts, and the Free and Pro subscription numbers. For failures observed with the previous implementation, see `docs/testing/verify-reakh-console-20261210.md` in the Console repository.

Verification codes use the project's local delivery mode. The checks exercise application code for issuing and consuming a code once, establishing sessions, checking admin permissions, signing HTTP requests between Console and Pay, and processing payment transactions. The fixture funds the Pro account through the Pay admin API. This suite covers subscriptions and entitlement reads. Verify external SMS delivery and payment provider charges separately.

## Cleanup

On completion, assertion failure, Ctrl+C, or SIGTERM, the runner stops its Console and Pay processes and removes its database container and temporary directory. The JSON report stays in the build directory. Raw logs and temporary credentials are removed with the run directory. Parallel runs use separate ports, database containers, and report files.

## Helpers

The command-line entry point is `docs/test/verify_reakh_console/verify.py {doctor,registration,payment,all}`. It calls the migration launcher and the registration and payment drivers in the same directory. The signed payment client reuses the HTTP integration tools in the sibling Pay checkout. For the requests, seed data, and expected results for each regression, see the [feature index](features/README.md).
