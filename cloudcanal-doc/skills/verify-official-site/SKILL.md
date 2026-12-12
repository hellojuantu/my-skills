---
name: verify-official-site
description: Launch and drive the ClouGence official Docusaurus site (CloudCanal Chinese docs by default, also BladePipe and CloudDM) in a browser. Use when proving homepage, docs, search, connector, or pricing behavior on a local server.
---

# Verify the official site

The user-facing app in this repo is a Docusaurus website. CloudCanal Chinese docs are the default verification brand. BladePipe (`npm start`) and CloudDM (`npm run start:dm`) are the other brands. Login, registration, and download-link APIs call `http://localhost:8111` in development and are outside this site.

There is no database and no seed step. Page content comes from `ccDocs`, `docs`, `dmDocs`, and `src/pages`. Use one dev server per checkout. Two processes on different ports can still overwrite the same generated routes. Never drive a server this skill did not start.

Resolve [scripts/site.mjs](scripts/site.mjs) beside this skill. If this page was opened through an installed skill link, resolve that link to the checkout before using the path. From the official site repository, run `node` with that absolute path. In the commands below, `<skill dir>` is that resolved directory. Chrome is `/Applications/Google Chrome.app/Contents/MacOS/Google Chrome`. Node 22 supplies `fetch` and `WebSocket`.

## Launch

For a full pass through the [feature map](features/README.md), build and serve CloudCanal Chinese from the current checkout. Run these commands before starting any dev server:

```bash
npm run build:clougence -- --locale zh
node <skill dir>/scripts/site.mjs launch --built
```

This serves the local `build/` directory with the CloudCanal config. Rebuild after source changes. The search plugin returns no hits in development, even when a previous build exists.

For development without indexed search, the default brand is CloudCanal:

```bash
node <skill dir>/scripts/site.mjs launch
```

That runs `npm run start:clougence -- --port <free port starting at 4173> --host 127.0.0.1 --no-open`. BladePipe is `launch --brand bladepipe`. CloudDM is `launch --brand clouddm`.

For a build, wait for the serving log and the same homepage check below. For development, the log must contain `Docusaurus website is running at` and `compiled successfully`, and `GET /` returns 200 whose SSR title contains the brand marker (`CloudCanal-企业级数据同步`, `BladePipe`, or `CloudDM企业级数据管理工具`). The banner sentence is client-rendered and is not in that first HTML response. Launch waits up to 180 seconds. It refuses to start when a previous instance from this skill is still alive.

Teardown is `node <skill dir>/scripts/site.mjs cleanup`. It signals the server and Chrome process groups recorded in `<skill dir>/.run/state.json`, then deletes that `.run` directory.

## Doctor

Run this before the first drive and after a failed drive:

```bash
node <skill dir>/scripts/site.mjs doctor
```

It exits 0 only when the recorded pid is alive, that pid or a child is listening on the recorded port, and the homepage returns 200 containing the brand SSR title. The JSON also reports `@docusaurus/core` from `package.json` (currently `3.8.1`) and `git rev-parse --short HEAD`.

## Drive

Viewport is 1440×900 so the desktop navbar (`data-nav-key`) is visible. Commands:

```bash
node <skill dir>/scripts/site.mjs open /docs/intro/product_intro
node <skill dir>/scripts/site.mjs hover --selector '[data-nav-key="resources"] [data-menu-item]'
node <skill dir>/scripts/site.mjs click --text "文档"
node <skill dir>/scripts/site.mjs click --selector 'a.menu__link'
node <skill dir>/scripts/site.mjs click --selector 'input[aria-label="Search"]'
node <skill dir>/scripts/site.mjs wait --selector 'input[aria-label="Search"][role="combobox"]'
node <skill dir>/scripts/site.mjs fill --selector 'input[aria-label="Search"]' --value "添加 Redis 数据源"
node <skill dir>/scripts/site.mjs wait --selector '[role="option"]' --text "添加 Redis 数据源"
node <skill dir>/scripts/site.mjs open /connector
node <skill dir>/scripts/site.mjs fill --selector '.search-container input' --value Redis
node <skill dir>/scripts/site.mjs press Enter
node <skill dir>/scripts/site.mjs wait --text "搜索： Redis"
node <skill dir>/scripts/site.mjs text
node <skill dir>/scripts/site.mjs url
```

`click --text` matches normalized visible text (falling back to `aria-label`) on links, buttons, summaries and menu items. Use `--selector` for inputs and search suggestions. `hover` moves the pointer to the selected element so the Ant Design navbar dropdown opens. `fill` targets the first visible match and sets its value through the native value setter and dispatches `input`, which is what the React search and connector fields listen to.

`wait --selector` waits for a visible match. Add `--text` to require the text inside that match. Use the [doc search recipe](features/doc-search.md) to check the suggestion and its destination.

Stable handles:

- Navbar keys: `[data-nav-key="product"]`, `[data-nav-key="solutions"]`, `[data-nav-key="customer-case"]`, `[data-nav-key="resources"]`.
- CloudCanal labels: `产品`, `解决方案`, `用户案例`, `资源`, `文档`, `博客`, `定价`, `已支持的数据源`.
- Docs sidebar categories: `数据链路`, `权限、配置与功能`, `Redis`. Doc link text `添加 Redis 数据源`.
- Docs search field: `input[aria-label="Search"]`. Use a `/docs/` page. The CloudCanal navbar hides search on the homepage and blog.
- Connector search field: `.search-container input`. Filter tag prefix is `搜索：`.
- Homepage primary button text: `下载私有部署版`.
- Community dialog title: `CloudCanal 免费社区版`.

## Evidence

Write proof under `artifacts/verify-official-site/<feature>/` from the repo root. Cleanup does not delete that directory.

```bash
node <skill dir>/scripts/site.mjs snapshot --path artifacts/verify-official-site/redis-datasource/page.json
node <skill dir>/scripts/site.mjs screenshot --path artifacts/verify-official-site/redis-datasource/page.png
node <skill dir>/scripts/site.mjs longshot /docs/bestPractice/redis_loop_data_sync --path /tmp/article.png
```

`screenshot` is the current viewport. `longshot` writes the `.theme-doc-markdown` element, including images below the fold. Check the source PNGs with [docs-screenshots](../docs-screenshots/SKILL.md) as well. This command only checks that each image loads.

A proof includes the action and the resulting state. Snapshot JSON records `url`, `title`, `h1`, and the first 80 nonempty link labels. The screenshot is the page after the action. For a content change, also record `text` output showing the sentence that must be on the page. Do not treat a dev-server log line alone as proof. In development, login and download flows call `http://localhost:8111`; a modal title can appear while that request fails. Do not claim a file was downloaded unless a new file exists on disk.

## Cleanup

```bash
node <skill dir>/scripts/site.mjs cleanup
```

This kills only the pid and Chrome pid stored for this run, then removes `<skill dir>/.run`. It does not delete `artifacts/verify-official-site`. After cleanup, `doctor` must fail because the state file is gone.

## Helpers

[scripts/site.mjs](scripts/site.mjs) is the only helper. From the official site repository, invoke `node` with its resolved absolute path, as shown above. `launch` prints JSON `{baseUrl,pid,brand,readyText}`. `doctor` prints the health JSON and exits non-zero when the instance is not worth driving.
