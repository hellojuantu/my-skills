import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { createRequire } from "node:module";
import { parseArgs } from "node:util";
import { hasBorder } from "../../border-markdown-images/scripts/border.mjs";

const { values, positionals } = parseArgs({
  allowPositionals: true,
  options: { staged: { type: "boolean" }, sheet: { type: "string" } },
});
if (!positionals.length) throw new Error("Pass the Markdown pages to inspect from the site root.");
const { createCanvas, loadImage } = createRequire(new URL("../../border-markdown-images/package.json", import.meta.url))("canvas");
const site = createRequire(path.resolve("package.json"));
const { fromMarkdown } = await import(site.resolve("mdast-util-from-markdown"));
const git = (...args) => execFileSync("git", args, { maxBuffer: 64 * 1024 * 1024 });
const tracked = new Set(git("ls-files", "-z").toString().split("\0"));
function read(file) {
  if (values.staged && !tracked.has(file)) throw new Error(`Missing from Git index: ${file}`);
  return values.staged ? git("show", ":" + file) : fs.readFileSync(file);
}

const images = new Map();
for (const page of positionals.map(p => path.relative(process.cwd(), p))) {
  let count = 0;
  function visit(node) {
    if (node.type === "image" && !/^(?:[a-z]+:|\/)/i.test(node.url)) {
      const url = decodeURIComponent(node.url.split(/[?#]/)[0]);
      if (/\.png$/i.test(url)) {
        const file = path.join(path.dirname(page), url);
        if (file.startsWith("../")) throw new Error(`Image outside checkout: ${file}`);
        if (!images.has(file)) images.set(file, []);
        images.get(file).push(`${page}:${node.position.start.line}`);
        count++;
      }
    }
    node.children?.forEach(visit);
  }
  visit(fromMarkdown(read(page).toString()));
  console.log(`${page}: ${count} local PNG references`);
  if (!count) throw new Error(`No inline local PNGs found in ${page}`);
}

const sheet = values.sheet && createCanvas(1200, Math.ceil(images.size / 2) * 344);
const ctx = sheet?.getContext("2d");
let index = 0;
for (const [file, refs] of images) {
  const img = await loadImage(read(file));
  const name = path.basename(file);
  const label = `${name}  ${img.width}×${img.height}`;
  if (!tracked.has(file)) console.warn("Local only:", file);
  if (/^\d+\.png$/i.test(name) && !hasBorder(img)) {
    console.error("Missing frame:", file);
    process.exitCode = 1;
  }
  console.log(label, refs.join(", "));
  if (ctx) {
    const x = index % 2 * 600, y = Math.floor(index / 2) * 344;
    const scale = Math.min(590 / img.width, 312 / img.height);
    ctx.fillStyle = "#eee";
    ctx.fillRect(x, y, 600, 344);
    ctx.fillStyle = "#222";
    ctx.font = "16px sans-serif";
    ctx.fillText(label, x + 6, y + 19);
    ctx.drawImage(img, x + 5, y + 26, img.width * scale, img.height * scale);
    index++;
  }
}
if (sheet) fs.writeFileSync(values.sheet, sheet.toBuffer("image/png"), { flag: "wx" });
console.log(`${images.size} unique PNGs`);
