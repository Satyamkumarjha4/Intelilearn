import { chromium, newContext, shot, settle, sleep, fakeLlm } from "./lib.mjs";
import { ledger, compact, api, PW } from "./flow.mjs";
const [mail, lid] = process.argv.slice(2);
const b = await chromium.launch(); const ctx = await newContext(b, { tag: "j16b", trace: true }); const page = await ctx.newPage();
await page.goto("/auth"); await api(page, "POST", "/auth/login", { email: mail, password: PW });
await fakeLlm("reset"); await fakeLlm("fail", { mode: "timeout", schema: "*", times: 3, delay_s: 55 });
page.on("response", async (r) => { if (/\/repair$/.test(r.url())) console.log("  repair response", r.status(), (await r.text().catch(() => "")).slice(0, 120)); });
await page.goto(`/lessons/${lid}?tab=lesson`); await settle(page, 3500);
const fr = page.frames().find((f) => f !== page.mainFrame());
await fr.evaluate(() => window.dispatchEvent(new ErrorEvent("error", { message: "Synthetic crash from X2", error: new Error("Synthetic crash from X2") })));
for (const s of [3, 15, 30, 50]) {
  await sleep((s - (s === 3 ? 0 : [3, 15, 30, 50][[3, 15, 30, 50].indexOf(s) - 1])) * 1000);
  const txt = (await page.locator("main").innerText()).replace(/\s+/g, " ");
  console.log(`  t=${s}s overlay:`, /fixing/i.test(txt) ? txt.match(/Fixing[^.]*\.?/i)?.[0] : "none");
  if (s === 3) await shot(page, "j16b-repair-overlay");
}
const btns = await page.getByRole("button").allInnerTexts();
console.log("  buttons:", btns.join(" | ").replace(/\s+/g, " ").slice(0, 200));
await page.keyboard.press("Escape");
const prevBtn = page.getByRole("button", { name: /Next page/ });
await prevBtn.focus().catch(() => {}); await page.keyboard.press("Enter"); await sleep(600);
console.log("  after Enter on 'Next page' under the overlay:", (await page.locator("main").innerText()).match(/Page \d of \d/)?.[0]);
const rid = (await api(page, "GET", `/lessons/${lid}`)).body;
console.log("  lesson:", rid.stage, "active run:", rid.active_run_id, compact(ledger(mail, 2)));
await fakeLlm("reset");
await ctx.tracing.stop({ path: "../traces/j16b-repair.zip" });
await b.close();
