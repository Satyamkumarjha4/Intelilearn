// Review helper: cuts a tall full-page PNG into readable tiles (several columns side by side), written to OUT.
// node tile.mjs <out-dir> <png>...   Tiles are for reading only; the full-page PNGs in screens/ are the evidence.
import { readFileSync, mkdirSync } from "node:fs";
import path from "node:path";
import { chromium } from "./lib.mjs";

const [out, ...files] = process.argv.slice(2);
mkdirSync(out, { recursive: true });
const browser = await chromium.launch();
const page = await browser.newPage();
for (const file of files) {
  const buf = readFileSync(file);
  const w = buf.readUInt32BE(16), h = buf.readUInt32BE(20);
  const cols = w <= 400 ? 4 : w <= 800 ? 2 : 1;
  const segH = w <= 400 ? 1400 : w <= 800 ? 1300 : 1000;
  const segs = Math.ceil(h / segH);
  const data = `data:image/png;base64,${buf.toString("base64")}`;
  let t = 0;
  for (let start = 0; start < segs; start += cols) {
    const parts = [];
    for (let c = 0; c < cols && start + c < segs; c++) {
      const y = (start + c) * segH;
      parts.push(`<div style="width:${w}px;height:${Math.min(segH, h - y)}px;overflow:hidden;outline:2px solid #f0f;position:relative;flex:none"><img src="${data}" style="position:absolute;top:${-y}px;left:0"><span style="position:absolute;right:2px;top:2px;background:#f0f;color:#fff;font:10px monospace">${y}</span></div>`);
    }
    await page.setViewportSize({ width: cols * (w + 8), height: segH });
    await page.setContent(`<body style="margin:0;display:flex;gap:8px;background:#999">${parts.join("")}</body>`);
    await page.waitForTimeout(100);
    const name = path.basename(file, ".png") + `__t${t++}.png`;
    await page.screenshot({ path: path.join(out, name), fullPage: true });
    console.log(path.join(out, name));
  }
}
await browser.close();
