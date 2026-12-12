# Connectors

The connector catalog lists supported datasources and filters them after the reader submits a search.

## Sub-features

- `connectors-open` shows the catalog heading.
- `connectors-filter` keeps a Redis card after the search is submitted.

## How to get to it (user POV)

- Hover `产品` and choose `已支持的数据源`.
- Open `/connector`.
- Type in the search box and press Enter.

## Driving it with site.mjs

Preconditions:

- `doctor` is healthy.
- The catalog includes a card named `Redis`.

- **From home.** Run `node <skill dir>/scripts/site.mjs hover --selector '[data-nav-key="product"] [data-menu-item]'` then `node <skill dir>/scripts/site.mjs click --text "已支持的数据源"`. Check the URL ends in `/connector` and capture the catalog before using the direct URL.
- **Open the catalog.** Run `node <skill dir>/scripts/site.mjs open /connector` and `node <skill dir>/scripts/site.mjs wait --text "支持 60+ 数据源"`. The `h1` is `支持 60+ 数据源`.
- **Submit a filter.** Run `node <skill dir>/scripts/site.mjs fill --selector '.search-container input' --value "Redis"` and `node <skill dir>/scripts/site.mjs press Enter`. Wait for `搜索： Redis`, then run `node <skill dir>/scripts/site.mjs wait --selector 'a[href$="/connector/redis/"] h2' --text Redis`. In the snapshot, check that a link starts with the card title `Redis` and none starts with the card title `MySQL`. The filter label alone also contains the query.
- **Proof.** Run `node <skill dir>/scripts/site.mjs snapshot --path artifacts/verify-official-site/connectors/page.json` and `node <skill dir>/scripts/site.mjs screenshot --path artifacts/verify-official-site/connectors/page.png`.

## Gotchas

- Typing alone does not filter. The catalog applies the query on Enter.
- The search field has no accessible name. Use `.search-container input`.
- `press Enter` goes to the focused input. Fill the field immediately before pressing Enter.
- Card names are the English datasource names, including `Redis`.
