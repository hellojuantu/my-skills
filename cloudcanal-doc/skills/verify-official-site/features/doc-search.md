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

- Use the [built Chinese site](../SKILL.md#launch). Development shows a warning that search needs a build.
- `doctor` is healthy.

Run each command below as `node <skill dir>/scripts/site.mjs <command>`.

1. From home, run `hover --selector '[data-nav-key="resources"] [data-menu-item]'` and `click --text "文档"`. Confirm the URL ends in `/docs/intro/product_intro`. For direct entry, use `open /docs/intro/product_intro`.
2. Run `click --selector 'input[aria-label="Search"]'` then `wait --selector 'input[aria-label="Search"][role="combobox"]' --timeout-ms 30000`. This waits for autocomplete to attach.
3. Run `fill --selector 'input[aria-label="Search"]' --value "添加 Redis 数据源"` then `wait --selector '[role="option"]' --text "添加 Redis 数据源" --timeout-ms 30000`. Capture the suggestions and check the first title is `添加 Redis 数据源`.
4. Run `click --selector '[role="option"]'` then `wait --selector h1 --text "添加 Redis 数据源"`. The URL contains `redis_datasource_add` and the `h1` is `添加 Redis 数据源`. Save `text` output showing the guide’s `数据源管理` and `新增数据源` instructions.

- **Proof.** Run `node <skill dir>/scripts/site.mjs snapshot --path artifacts/verify-official-site/doc-search/page.json` and `node <skill dir>/scripts/site.mjs screenshot --path artifacts/verify-official-site/doc-search/page.png`.

## Gotchas

- The search field is not rendered on `/`. Opening search from the homepage fails.
- Hover or focus starts loading the index. Filling the field before autocomplete attaches can leave the suggestion list empty.
- The accessible name stays `Search` on the Chinese locale. The placeholder may be translated.
- The sidebar can repeat the title. Restrict the click to a search option and check the destination.
