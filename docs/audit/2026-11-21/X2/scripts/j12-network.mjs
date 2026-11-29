// Pass 3 network: offline during the Quick check hand-in and during a build; slow 3G during generation and submit.
import { chromium, shot, settle, writeResult, stopTrace, dump, summarize, sleep } from "./lib.mjs";
import { newLearner, createLessonUI, ledger, compact, nextBtn, answerCard, advance, api, poll } from "./flow.mjs";
const browser = await chromium.launch();
const steps = [];
const check = (n, pass, extra = "") => { steps.push({ n, pass, extra }); console.log(pass ? "PASS" : "FAIL", n, extra); };
const toasts = async (page) => (await page.locator("[data-sonner-toast]").allInnerTexts().catch(() => [])).join(" | ").replace(/\s+/g, " ");
// (a) offline at the hand-in
{
  const { ctx, page, mail } = await newLearner(browser, "j12a", { ctxOpts: { trace: true } });
  const id = await createLessonUI(page, "Fractions");
  await poll(page, `/lessons/${id}`, (x) => x?.stage === "awaiting_diagnostic", 180_000);
  await page.reload(); await nextBtn(page).waitFor({ timeout: 60_000 });
  for (let i = 0; i < 9; i++) { await answerCard(page, "right"); await advance(page); }
  await answerCard(page, "right");
  await ctx.setOffline(true);
  await advance(page);   // Finish
  await page.getByRole("dialog").getByRole("button", { name: /hand it in|send|finish/i }).click({ timeout: 2000 }).catch(() => {});
  await sleep(5000);
  console.log("  offline hand-in: toasts:", await toasts(page), "| text:", (await page.locator("main").innerText()).replace(/\s+/g, " ").slice(0, 200));
  await shot(page, "j12-offline-handin");
  let l = (await api(page, "GET", `/lessons/${id}`).catch(() => ({ body: null }))).body;
  await ctx.setOffline(false);
  await sleep(1500);
  l = (await api(page, "GET", `/lessons/${id}`)).body;
  console.log("  back online: lesson stage", l.stage, "ledger", compact(ledger(mail, 3)));
  const retryBtn = page.getByRole("dialog").getByRole("button", { name: /hand it in|try again|send/i });
  console.log("  dialog still open:", await page.getByRole("dialog").count(), "buttons:", (await page.getByRole("button").allInnerTexts()).join("|").replace(/\s+/g, " ").slice(0, 200));
  if (await retryBtn.count()) { await retryBtn.first().click().catch(() => {}); await sleep(4000); }
  l = (await api(page, "GET", `/lessons/${id}`)).body;
  check("offline hand-in: after going online the learner can hand in again and the lesson moves on", l.stage !== "awaiting_diagnostic", "stage " + l.stage + " " + compact(ledger(mail, 3)));
  dump(ctx, "browser-events.jsonl"); await stopTrace(ctx, "j12-a"); await ctx.close();
}
// (b) offline for 25 s during a build, then online
if (!process.env.SKIP_B) {
  const { ctx, page, mail } = await newLearner(browser, "j12b", { ctxOpts: { trace: true } });
  const r = await api(page, "POST", "/lessons", { topic: "Binary search", entry: "self_rating", self_rating: 3 }, { "Idempotency-Key": "x2-j12b-" + Date.now() });
  await page.goto(`/lessons/${r.body.lesson_id}`); await sleep(4000);
  await ctx.setOffline(true); await sleep(25000);
  console.log("  offline 25 s during build: text:", (await page.locator("main").innerText()).replace(/\s+/g, " ").slice(0, 250), "| toasts:", await toasts(page));
  await shot(page, "j12-offline-build");
  await ctx.setOffline(false);
  const l = await poll(page, `/lessons/${r.body.lesson_id}`, (x) => ["ready", "failed"].includes(x?.stage), 300_000, 3000);
  await sleep(4000);
  const txt = (await page.locator("main").innerText()).replace(/\s+/g, " ");
  console.log("  after online: stage", l.stage, "| page:", txt.slice(0, 200));
  check("offline during a build: the page catches up by itself when the network returns (no reload needed)", /Lesson\b.*Test|Page 1 of 3|Introduction/i.test(txt) && !/BUILDING YOUR LESSON/i.test(txt), txt.slice(0, 160));
  dump(ctx, "browser-events.jsonl"); await stopTrace(ctx, "j12-b"); await ctx.close();
}
// (c) slow 3G: Quick check generation and hand-in
{
  const { ctx, page, mail } = await newLearner(browser, "j12c", { ctxOpts: { trace: true } });
  const cdp = await ctx.newCDPSession(page);
  await cdp.send("Network.enable");
  await cdp.send("Network.emulateNetworkConditions", { offline: false, latency: 400, downloadThroughput: (400 * 1024) / 8, uploadThroughput: (400 * 1024) / 8 });
  const t0 = Date.now();
  await page.goto("/lessons/new", { waitUntil: "domcontentloaded" }); await page.locator("#topic").waitFor({ timeout: 60000 });
  const tLoad = Math.round((Date.now() - t0) / 1000);
  await page.locator("#topic").fill("Fractions");
  const t1 = Date.now();
  await page.locator("form button[type=submit]:not([disabled])").waitFor({ timeout: 90_000 });
  console.log("  slow 3G: submit button became enabled after", Math.round((Date.now() - t1) / 1000), "s");
  await page.locator("form button[type=submit]").click();
  await page.waitForURL(/\/lessons\/[0-9a-f-]{36}/, { timeout: 60_000 });
  const id = /\/lessons\/([0-9a-f-]{36})/.exec(page.url())[1];
  await nextBtn(page).waitFor({ timeout: 180_000 });
  const tQuick = Math.round((Date.now() - t1) / 1000);
  console.log(`  slow 3G: /lessons/new loaded in ${tLoad}s; create -> first Quick check card in ${tQuick}s`);
  for (let i = 0; i < 9; i++) { await answerCard(page, "right"); await advance(page); }
  await answerCard(page, "right"); await advance(page);
  const t2 = Date.now();
  await page.getByRole("dialog").getByRole("button", { name: /hand it in|send|finish/i }).dblclick({ timeout: 3000 }).catch(() => {});
  await poll(page, `/lessons/${id}`, (x) => x?.stage !== "awaiting_diagnostic", 120_000, 1500);
  console.log(`  slow 3G hand-in (double-clicked) took ${Math.round((Date.now() - t2) / 1000)}s`);
  const g = ledger(mail, 4);
  check("slow 3G: create + hand-in with a double click charge once", (g.counts.holds["lesson.continue:held"] ?? 0) + (g.counts.holds["lesson.continue:committed"] ?? 0) === 1 && g.counts.lessons === 1, JSON.stringify(g.counts));
  await shot(page, "j12-slow3g");
  await cdp.send("Network.emulateNetworkConditions", { offline: false, latency: 0, downloadThroughput: -1, uploadThroughput: -1 });
  dump(ctx, "browser-events.jsonl"); await stopTrace(ctx, "j12-c"); await ctx.close();
}
writeResult("j12-network", { steps });
await browser.close();
