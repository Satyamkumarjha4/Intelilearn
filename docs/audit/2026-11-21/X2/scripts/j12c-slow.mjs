import { chromium, newContext, sleep, shot } from "./lib.mjs";
import { newLearner } from "./flow.mjs";
const b = await chromium.launch();
const { ctx, page } = await newLearner(b, "j12d");
for (const [label, lat, kbps] of [["Fast 3G (1.6 Mbps, 150 ms)", 150, 1600], ["Slow 3G (400 kbps, 400 ms)", 400, 400]]) {
  const p = await ctx.newPage();
  const cdp = await ctx.newCDPSession(p);
  await cdp.send("Network.enable"); await cdp.send("Network.setCacheDisabled", { cacheDisabled: true });
  let bytes = 0; cdp.on("Network.loadingFinished", (e) => { bytes += e.encodedDataLength; });
  await cdp.send("Network.emulateNetworkConditions", { offline: false, latency: lat, downloadThroughput: (kbps * 1024) / 8, uploadThroughput: (kbps * 1024) / 8 });
  const t0 = Date.now();
  await p.goto("/lessons/new", { waitUntil: "commit" });
  await p.locator("#topic").waitFor({ timeout: 120000 }); const tInput = Math.round((Date.now() - t0) / 1000);
  await p.locator("#topic").fill("Fractions");
  let tEnabled = null;
  for (let i = 0; i < 60; i++) { if (await p.locator("form button[type=submit]").isEnabled()) { tEnabled = Math.round((Date.now() - t0) / 1000); break; } await sleep(2000); }
  console.log(`${label}: topic box visible after ${tInput}s; submit enabled after ${tEnabled ?? ">120"}s; transferred ${(bytes / 1024).toFixed(0)} KB`);
  await p.close();
}
await b.close();
