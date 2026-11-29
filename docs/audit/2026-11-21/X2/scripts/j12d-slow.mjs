import { chromium, newContext, sleep } from "./lib.mjs";
import { newLearner } from "./flow.mjs";
const b = await chromium.launch();
const { ctx, page: setup } = await newLearner(b, "j12e");
const [label, lat, kbps] = process.argv.slice(2).map((x, i) => (i ? Number(x) : x));
const p = await ctx.newPage();
const cdp = await ctx.newCDPSession(p);
await cdp.send("Network.enable"); await cdp.send("Network.setCacheDisabled", { cacheDisabled: true });
let bytes = 0; cdp.on("Network.loadingFinished", (e) => { bytes += e.encodedDataLength; });
await cdp.send("Network.emulateNetworkConditions", { offline: false, latency: lat, downloadThroughput: (kbps * 1024) / 8, uploadThroughput: (kbps * 1024) / 8 });
const t0 = Date.now();
p.goto("/lessons/new", { waitUntil: "commit" }).catch(() => {});
await p.locator("#topic").waitFor({ timeout: 150000 }); const tInput = Math.round((Date.now() - t0) / 1000);
await p.locator("#topic").fill("Fractions");
let tEnabled = null;
for (let i = 0; i < 40; i++) { if (await p.locator("form button[type=submit]").isEnabled().catch(() => false)) { tEnabled = Math.round((Date.now() - t0) / 1000); break; } await sleep(3000); }
console.log(`${label}: topic box visible after ${tInput}s; submit enabled after ${tEnabled ?? ">120"}s; transferred ${(bytes / 1024).toFixed(0)} KB`);
await b.close();
