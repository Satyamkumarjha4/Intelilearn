// Continue j2 learner: cheat sheet (2+1), revision sheet, Foundation follow-up (5); ledger after each.
import { chromium, newContext, shot, settle, writeResult, stopTrace, dump, summarize } from "./lib.mjs";
import { ledger, compact, nextBtn, api, poll, PW } from "./flow.mjs";
const [mail, id] = process.argv.slice(2);
const browser = await chromium.launch();
const ctx = await newContext(browser, { tag: "j2c", trace: true });
const page = await ctx.newPage();
await page.goto("/auth");
await api(page, "POST", "/auth/login", { email: mail, password: PW });
const steps = [];
const check = (n, pass, extra = "") => { steps.push({ n, pass, extra }); console.log(pass ? "PASS" : "FAIL", n, extra); };
const L = (label) => { const l = ledger(mail); console.log("  LEDGER", label, compact(l)); return l; };
try {
  let g = L("start"); const b0 = g.buckets;
  await page.goto(`/lessons/${id}?tab=sheets`); await settle(page, 1500);
  await page.getByRole("button", { name: /add cheat sheet/i }).click();
  await page.waitForTimeout(1500);
  g = L("cheat sheet asked");
  check("cheat sheet: 3 taken (2 + 1 grounded once)", g.buckets === b0 - 3, compact(g));
  await shot(page, "j2-sheet-building");
  await poll(page, `/lessons/${id}/materials`, (x) => JSON.stringify(x).includes("cheat_sheet") && !/generating|queued|running/.test(JSON.stringify(x)), 240_000, 2000);
  g = L("cheat sheet ready");
  check("cheat sheet ready: committed, nothing held", g.held.length === 0 && g.buckets === b0 - 3, compact(g));
  await page.reload(); await settle(page, 1500);
  await shot(page, "j2-sheet-ready");
  await page.getByRole("button", { name: /add revision sheet/i }).click().catch(() => {});
  await page.waitForTimeout(1500);
  g = L("revision sheet asked");
  check("revision sheet: 2 taken (grounding surcharge only once)", g.buckets === b0 - 5, compact(g));
  await poll(page, `/lessons/${id}/materials`, (x) => JSON.stringify(x).includes("revision_sheet") && !/generating|queued|running/.test(JSON.stringify(x)), 240_000, 2000);
  g = L("revision sheet ready");
  // follow-up: Foundation
  await page.goto(`/lessons/${id}?tab=test`); await settle(page, 2000);
  await shot(page, "j2-test-tab-after");
  const fb = page.getByRole("button", { name: /foundation lesson/i }).first();
  console.log("  foundation buttons:", await fb.count());
  const before = g.buckets;
  await fb.click().catch((e) => console.log("no foundation button", String(e).slice(0, 100)));
  await page.waitForTimeout(2500);
  await page.getByRole("dialog").getByRole("button", { name: /make a foundation lesson/i }).click({ timeout: 3000 }).catch(() => {});
  await page.waitForTimeout(3000);
  g = L("foundation asked");
  check("foundation follow-up: 5 held", before - g.buckets === 5, compact(g));
  console.log("  url", page.url());
  await shot(page, "j2-followup-created");
  writeResult("j2c", { id, mail, steps });
} catch (e) {
  check("EXCEPTION", false, String(e).slice(0, 500));
  await shot(page, "j2c-exception");
}
dump(ctx, "browser-events.jsonl");
console.log(JSON.stringify(summarize(ctx)));
await stopTrace(ctx, "j2c");
await browser.close();
