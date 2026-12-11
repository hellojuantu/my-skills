# Concurrent first reads of plan entitlements

## Sub-features

When a new user first opens several pages that need plan entitlements, every request should return Free entitlements. Together the requests should create one payer, one subject binding, and one active subscription. An existing Pro user should keep the same subscription across repeated reads.

## How to get to it (user POV)

A user registers before Pay is configured. Once Pay is available, several pages request that user's entitlements for the first time. A second account starts on Free, uses its balance to buy Pro, and then requests its entitlements again.

## Driving it with HTTP and MySQL

From the Console repository, run `docs/test/verify_reakh_console/verify.py payment`. The driver uses the Pay admin API to create the test application and its Free and Pro plans and to credit the second account. That account buys Pro through Console at `/finance/plans/subscribe`. For the new account, the driver makes four concurrent `POST /finance/capabilities` requests. Check `LLM_CHAT_USER_ACTIVE_MAX` in every response. The expected value is 1 for Free and 5 for Pro.

In the `payment` evidence, check that the new account had no binding before its first request, that all four Pay transactions overlapped before the first binding write, and that all four responses returned Free. Check the payer, binding, and active subscription in Pay. Read the entitlements again and compare the IDs. For the Pro account, check all four responses and compare the subscription number before and after the reads.

## Gotchas

Registration normally tries to grant Free after its transaction commits. The driver registers the new user before it configures the Pay application, producing a registered account with no payment subject binding. MySQL uses its default global isolation level, `REPEATABLE-READ`. In the dedicated database, a row lock and a temporary trigger hold the Pay transactions just before the binding write. The driver releases the lock only after `performance_schema.data_locks` shows all four transactions waiting. The regression fails if it cannot establish that overlap. Check out the Pay revision you intend to test. The report records the Git revision and working tree status for both repositories.
