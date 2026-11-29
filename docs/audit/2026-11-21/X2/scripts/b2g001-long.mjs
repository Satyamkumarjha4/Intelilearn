// B2g-001 in a browser: answer the Quick check while the queue (Redis) is down, then bring it back and press Retry.
import { chromium, shot, settle, stopTrace, dump, summarize } from "./lib.mjs";
import { newLearner, createLessonUI, ledger, compact, nextBtn, answerCard, advance, api, poll, sleep } from "./flow.mjs";
import { execFileSync } from "node:child_process";
const dk = (...a) => execFileSync("docker", a, { encoding: "utf8" });
const browser = await chromium.launch();
const { ctx, page, mail } = await newLearner(browser, "b2g2", { ctxOpts: { trace: true } });
const id = await createLessonUI(page, "Fractions");
await poll(page, `/lessons/${id}`, (x) => x?.stage === "awaiting_diagnostic", 180_000);
await page.reload(); await nextBtn(page).waitFor({ timeout: 60_000 });
for (let i = 0; i < 9; i++) { await answerCard(page, "right"); await advance(page); }
await answerCard(page, "right");
console.log("ledger before", compact(ledger(mail, 4)));
dk("stop", "socra-x2-redis-1");
console.log("redis stopped");
const t0 = Date.now();
await advance(page); // the last card: Finish -> opens the hand-in dialog?
await page.waitForTimeout(1500);
const dlg = page.getByRole("dialog");
if (await dlg.count()) { await shot(page, "b2g2-handin"); await dlg.getByRole("button", { name: /hand it in|send|finish/i }).click().catch((e) => console.log("dlg click", String(e).slice(0, 80))); }
await page.waitForTimeout(50000);
console.log(`after submit with redis down (${Math.round((Date.now() - t0) / 1000)}s): url`, page.url().replace("http://localhost:7400", ""));
const toasts = (await page.locator("[data-sonner-toast]").allInnerTexts().catch(() => [])).join(" | ").replace(/\s+/g, " ");
console.log("toasts:", toasts);
console.log("page:", (await page.locator("main").innerText().catch(() => "?")).replace(/\s+/g, " ").slice(0, 300));
await shot(page, "b2g2-redis-down");
dk("start", "socra-x2-redis-1");
for (let i = 0; i < 30; i++) { try { dk("exec", "socra-x2-redis-1", "sh", "-c", "[ -z \"$REDIS_PASSWORD\" ] || export REDISCLI_AUTH=\"$REDIS_PASSWORD\"; redis-cli ping"); break; } catch { await sleep(1000); } }
await sleep(5000);
console.log("redis back");
let l = (await api(page, "GET", `/lessons/${id}`)).body;
console.log("lesson", l.stage, "error:", (l.error ?? "").slice(0, 160));
console.log("ledger", compact(ledger(mail, 5)));
await page.reload(); await settle(page, 2500);
await shot(page, "b2g2-after-redis-back");
console.log("page:", (await page.locator("main").innerText()).replace(/\s+/g, " ").slice(0, 400));
console.log("buttons:", (await page.getByRole("button").allInnerTexts()).join(" | ").replace(/\s+/g, " "));
const retry = page.getByRole("button", { name: /retry|try again/i }).first();
if (await retry.count()) {
  await retry.click(); await sleep(3000);
  console.log("after Retry click: toasts", (await page.locator("[data-sonner-toast]").allInnerTexts().catch(() => [])).join(" | ").replace(/\s+/g, " "));
  l = await poll(page, `/lessons/${id}`, (x) => !["generating_lesson", "grading_diagnostic", "assessing"].includes(x?.stage) || false, 90_000, 2000).catch((e) => ({ stage: "timeout" }));
  console.log("after retry: stage", l.stage, "error:", (l.error ?? "").slice(0, 300));
  console.log("ledger", compact(ledger(mail, 6)));
  await shot(page, "b2g2-after-retry");
  console.log("page:", (await page.locator("main").innerText()).replace(/\s+/g, " ").slice(0, 300));
}
console.log("MAIL", mail, "LESSON", id);
dump(ctx, "browser-events.jsonl");
await stopTrace(ctx, "b2g001-long");
await browser.close();
