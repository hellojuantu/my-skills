# Doc search

On a docs page, the navbar search field finds the Redis datasource guide.

## Sub-features

- `search-open` shows the search field only after a docs page is open.
- `search-hit` lists `添加 Redis 数据源` for the query `添加 Redis 数据源`.

## How to get to it (user POV)

- Open any docs page, such as `资源` → `文档`.
- Type in the search field whose accessible name is `Search`.

## Driving it with site.mjs

Preconditions:

- A CloudCanal docs page is open, so `input[aria-label="Search"]` exists.
- `doctor` is healthy.

- **Confirm the field.** Run `node <skill dir>/scripts/site.mjs open /docs/intro/product_intro`. The page contains an `input` with `aria-label="Search"`.
- **Search.** Run `node <skill dir>/scripts/site.mjs fill --selector 'input[aria-label="Search"]' --value "添加 Redis 数据源"` and `node <skill dir>/scripts/site.mjs wait --text "添加 Redis 数据源" --timeout-ms 30000`. The suggestion list contains `添加 Redis 数据源`.
- **Open the hit.** Run `node <skill dir>/scripts/site.mjs click --text "添加 Redis 数据源"`. The URL contains `redis_datasource_add` and the `h1` is `添加 Redis 数据源`.
- **Proof.** Run `node <skill dir>/scripts/site.mjs snapshot --path artifacts/verify-official-site/doc-search/page.json` and `node <skill dir>/scripts/site.mjs screenshot --path artifacts/verify-official-site/doc-search/page.png`.

## Gotchas

- The search field is not rendered on `/`. Opening search from the homepage fails.
- The first keystroke loads the search index. Wait for the suggestion text. A fixed sleep is not the condition.
- The accessible name stays `Search` on the Chinese locale. The placeholder may be translated.
- Suggestion clicks can match the same words in the sidebar. Run this recipe before expanding the Redis sidebar category, or the click may hit the sidebar link instead of the suggestion.
