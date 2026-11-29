import { chromium, newContext, shot, settle, sleep } from "./lib.mjs";
const b = await chromium.launch(); const ctx = await newContext(b); const page = await ctx.newPage();
await page.goto("/"); await settle(page);
const sec = page.locator("section", { has: page.getByRole("button", { name: "Adjacent" }) }).first();
await sec.scrollIntoViewIfNeeded();
console.log((await sec.innerText()).replace(/\s+/g, " ").slice(0, 400));
await shot(page, "dbg2-landing-sample");
const btn = page.getByRole("button", { name: "Adjacent" });
console.log("count", await btn.count(), "enabled", await btn.isEnabled(), "box", JSON.stringify(await btn.boundingBox()));
try { await btn.click({ timeout: 4000 }); console.log("clicked ok"); } catch (e) { console.log(String(e).slice(0, 500)); }
await sleep(800);
console.log((await sec.innerText()).replace(/\s+/g, " ").slice(0, 500));
await shot(page, "dbg2-landing-sample-after");
await b.close();
