import { createCanvas, loadImage } from "canvas";
import fs from "node:fs";
import { fileURLToPath } from "node:url";

const config = {
  imageOffset: 24,
  shadowOffset: 5,
  shadowBlur: 8,
  shadowColorAlpha: 3,
  shadowColor: "#000000",
  borderLength: 1,
  borderColor: "#000000",
};

export async function processImageWithBorder(inputBuffer, log = () => {}) {
  log("[border] start");
  const img = await loadImage(inputBuffer);
  log(`[border] ${img.width}x${img.height}`);
  const offset = config.imageOffset;
  const shadowOffset = config.shadowOffset;
  const canvasWidth = img.width + offset;
  const canvasHeight = img.height + offset;
  const pixelRatio = 2;
  const canvas = createCanvas(canvasWidth * pixelRatio, canvasHeight * pixelRatio);
  const ctx = canvas.getContext("2d");
  ctx.scale(pixelRatio, pixelRatio);
  const centerOffsetX = (canvasWidth - img.width - shadowOffset) / 2;
  const centerOffsetY = (canvasHeight - img.height - shadowOffset) / 2;
  ctx.fillStyle = "#ffffff";
  ctx.fillRect(centerOffsetX, centerOffsetY, img.width, img.height);
  ctx.save();
  ctx.globalAlpha = config.shadowColorAlpha / 10;
  ctx.shadowOffsetX = shadowOffset;
  ctx.shadowOffsetY = shadowOffset;
  ctx.shadowColor = config.shadowColor;
  ctx.shadowBlur = config.shadowBlur;
  ctx.fillStyle = "#ffffff";
  ctx.fillRect(centerOffsetX, centerOffsetY, img.width, img.height);
  ctx.restore();
  ctx.drawImage(img, centerOffsetX, centerOffsetY, img.width, img.height);
  ctx.lineWidth = config.borderLength;
  ctx.strokeStyle = config.borderColor;
  ctx.strokeRect(centerOffsetX, centerOffsetY, img.width, img.height);
  return canvas.toBuffer("image/png");
}

export function hasBorder(img) {
  const { width, height } = img;
  if (width <= 48 || height <= 48) return false;
  const ctx = createCanvas(1, 1).getContext("2d");
  function pixel(x, y) {
    ctx.clearRect(0, 0, 1, 1);
    ctx.drawImage(img, -x, -y);
    return ctx.getImageData(0, 0, 1, 1).data;
  }
  // The 2x stroke is centered on the inner edge of the asymmetric shadow mat.
  const inset = config.imageOffset - config.shadowOffset;
  const right = width - config.imageOffset - config.shadowOffset;
  const bottom = height - config.imageOffset - config.shadowOffset;
  return pixel(0, 0)[3] < 255 && [[inset, inset], [right, inset], [inset, bottom], [right, bottom]].every(([x, y]) => {
    const [r, g, b, alpha] = pixel(x, y);
    return alpha === 255 && r + g + b === 0;
  });
}

async function borderFile(file) {
  const input = fs.readFileSync(file);
  const before = await loadImage(input);
  if (hasBorder(before)) {
    console.log(`${file} already framed`);
    return;
  }
  const output = await processImageWithBorder(input);
  const after = await loadImage(output);
  const expectW = (before.width + config.imageOffset) * 2;
  const expectH = (before.height + config.imageOffset) * 2;
  if (after.width !== expectW || after.height !== expectH) {
    throw new Error(`${file} became ${after.width}x${after.height}, expected ${expectW}x${expectH}`);
  }
  const tmp = `${file}.bordering.png`;
  fs.writeFileSync(tmp, output);
  fs.renameSync(tmp, file);
  console.log(`${file} ${before.width}x${before.height} -> ${after.width}x${after.height}`);
}

if (process.argv[1] && fs.realpathSync(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const files = process.argv.slice(2);
  if (!files.length) {
    console.error("Usage: node border.mjs <image.png> [more.png]");
    process.exit(1);
  }
  for (const file of files) await borderFile(file);
}
