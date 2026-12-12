# Homepage

The CloudCanal homepage shows the product banner and opens the private-deployment install dialog from the primary button.

## Sub-features

- `home-banner` shows the CloudCanal banner title.
- `home-community` opens the private-deployment dialog from the banner button.

## How to get to it (user POV)

- Open `/`.
- Choose `下载私有部署版` in the banner.

## Driving it with site.mjs

Preconditions:

- `doctor` reports `brand: "clougence"` and `hasReadyText: true`. The expected title marker `CloudCanal-企业级数据同步` appears in the launch output.
- No other site from this skill is running.

- **Open home.** Run `node <skill dir>/scripts/site.mjs open /`. The page text contains `实时同步数据`.
- **Open the install dialog.** Choose `下载私有部署版`. Run `node <skill dir>/scripts/site.mjs click --text "下载私有部署版"`. The page text contains `CloudCanal 免费社区版`.
- **Proof.** Run `node <skill dir>/scripts/site.mjs snapshot --path artifacts/verify-official-site/home/page.json` and `node <skill dir>/scripts/site.mjs screenshot --path artifacts/verify-official-site/home/page.png`. The snapshot `h1` contains `实时同步数据` and the screenshot shows the dialog title.

## Gotchas

- The banner keyword beside the title rotates. Assert `实时同步数据`, not the rotating word.
- In development, the dialog requests the latest version from `http://localhost:8111`. The title still renders when that request fails. A visible title does not prove a package was downloaded.
- The desktop navbar is hidden below the `xl` breakpoint. The harness viewport is 1440×900.
