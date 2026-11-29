// Review helper: puts several screenshots side by side (each scaled to a fixed width, cropped to a max height) in one
// PNG, with the file name above each. node grid.mjs <out.png> <width> <maxHeight> <png>...
import { readFileSync } from "node:fs";
import path from "node:path";
import { chromium } from "./lib.mjs";

const [out, width, maxH, ...files] = process.argv.slice(2);
const w = Number(width), h = Number(maxH);
const cells = files.map((f) => `<figure style="margin:0;width:${w}px;flex:none"><figcaption style="font:10px monospace;height:24px;overflow:hidden;word-break:break-all">${path.basename(f)}</figcaption><div style="height:${h}px;overflow:hidden;outline:1px solid #f0f"><img style="width:${w}px" src="data:image/png;base64,${readFileSync(f).toString("base64")}"></div></figure>`);
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: Math.min(files.length, 6) * (w + 8), height: h + 30 } });
await page.setContent(`<body style="margin:0;display:flex;flex-wrap:wrap;gap:8px;background:#999">${cells.join("")}</body>`);
await page.waitForTimeout(200);
await page.screenshot({ path: out, fullPage: true });
await browser.close();
console.log(out);
