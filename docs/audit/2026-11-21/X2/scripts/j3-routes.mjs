// Routes and ledger: (A) Basics route, (B) perfect -> Expert lesson, (C) perfect -> both sheets, (D) self-rating,
// (E) build failure injected -> refund + clear error + Retry, (F) Stop during build -> release.
import { chromium, shot, settle, writeResult, stopTrace, dump, summarize, fakeLlm } from "./lib.mjs";
import { newLearner, createLessonUI, ledger, compact, runDeck, nextBtn, api, poll, sleep } from "./flow.mjs";
const only = process.argv[2];
const want = (n) => !only || only.split(",").includes(n);
const browser = await chromium.launch();
const results = [];
function mk(mailRef) {
  return {
    check: (n, pass, extra = "") => { results.push({ n, pass, extra }); console.log(pass ? "PASS" : "FAIL", n, extra); },
    L: (label) => { const l = ledger(mailRef.mail); console.log("  LEDGER", label, compact(l)); return l; },
  };
}
async function reachCheck(page, id) {
  await poll(page, `/lessons/${id}`, (x) => x?.stage === "awaiting_diagnostic", 180_000);
  await page.reload(); await nextBtn(page).waitFor({ timeout: 60_000 });
}
if (want("A")) {
  console.log("== A: Basics route");
  await fakeLlm("reset");
  const { ctx, page, mail } = await newLearner(browser, "ja", { ctxOpts: { trace: true } });
  const { check, L } = mk({ mail });
  try {
    const id = await createLessonUI(page, "Fractions");
    await reachCheck(page, id);
    let g = L("qc served"); check("A: Quick check 3 (+1 daily) -> 28", g.buckets === 28, compact(g));
    await runDeck(page, "dk");
    let l = await poll(page, `/lessons/${id}`, (x) => ["awaiting_prerequisite", "generating_lesson", "ready", "failed"].includes(x?.stage), 120_000);
    check("A: 0 right -> awaiting_prerequisite", l.stage === "awaiting_prerequisite", l.stage + " " + JSON.stringify(l.results?.diagnostic));
    g = L("after qc"); check("A: 7 held", g.held.length === 1 && g.held[0][1] === 7 && g.buckets === 21, compact(g));
    await page.reload(); await nextBtn(page).waitFor({ timeout: 60_000 });
    await shot(page, "ja-basics-check");
    await runDeck(page, "right", 8);
    l = await poll(page, `/lessons/${id}`, (x) => ["ready", "failed"].includes(x?.stage), 600_000, 3000);
    check("A: lesson ready", l.stage === "ready", l.stage + " prereq=" + JSON.stringify(l.prerequisites_to_cover));
    g = L("ready"); check("A: 7 committed, 21 left", g.held.length === 0 && g.buckets === 21, compact(g));
    await page.goto(`/lessons/${id}`); await settle(page, 2500); await shot(page, "ja-lesson-ready");
  } catch (e) { check("A EXCEPTION", false, String(e).slice(0, 400)); await shot(page, "ja-exc"); }
  dump(ctx, "browser-events.jsonl"); await stopTrace(ctx, "j3-A"); await ctx.close();
}
for (const [key, label, buttonRe, expectedTotal] of [["B", "Expert lesson", /expert lesson/i, 10], ["C", "both sheets", /both|sheets/i, 5]]) {
  if (!want(key)) continue;
  console.log(`== ${key}: perfect -> ${label}`);
  const { ctx, page, mail } = await newLearner(browser, "j" + key.toLowerCase(), { ctxOpts: { trace: true } });
  const { check, L } = mk({ mail });
  try {
    const id = await createLessonUI(page, "Fractions");
    await reachCheck(page, id);
    await runDeck(page, "right");
    let l = await poll(page, `/lessons/${id}`, (x) => ["awaiting_choice", "awaiting_prerequisite", "generating_lesson", "ready", "failed"].includes(x?.stage), 120_000);
    check(`${key}: 10/10 -> awaiting_choice`, l.stage === "awaiting_choice", l.stage + " " + JSON.stringify(l.results?.diagnostic));
    let g = L("after perfect qc"); console.log("   balance after perfect check:", g.buckets, "held", JSON.stringify(g.held));
    await page.reload(); await settle(page, 2000); await shot(page, `j${key.toLowerCase()}-choice`);
    console.log("   buttons:", (await page.getByRole("button").allInnerTexts()).join(" | ").replace(/\s+/g, " ").slice(0, 300));
    if (key === "C") { await page.getByText("Cheat sheet + revision sheet only").click(); await page.waitForTimeout(500); await shot(page, "jc-choice-sheets-picked"); console.log("   buttons:", (await page.getByRole("button").allInnerTexts()).join(" | ").replace(/\s+/g, " ").slice(0, 300)); }
    const btn = page.locator("main button.w-fit, main button").filter({ hasText: key === "B" ? /start my expert/i : /start|make|get my|sheets/i }).first();
    await btn.click();
    await page.waitForTimeout(2000);
    g = L("after choice");
    l = await poll(page, `/lessons/${id}`, (x) => ["ready", "failed"].includes(x?.stage), 600_000, 3000);
    g = L("after choice done");
    check(`${key}: total spent ${expectedTotal === 10 ? "10 (3+7)" : "5 (3+2)"} => balance ${31 - expectedTotal}`, g.buckets === 31 - expectedTotal && g.held.length === 0, compact(g) + " stage=" + l.stage);
    await page.goto(`/lessons/${id}?tab=sheets`).catch(() => {}); await settle(page, 2500); await shot(page, `j${key.toLowerCase()}-done`);
  } catch (e) { check(`${key} EXCEPTION`, false, String(e).slice(0, 400)); await shot(page, `j${key.toLowerCase()}-exc`); }
  dump(ctx, "browser-events.jsonl"); await stopTrace(ctx, "j3-" + key); await ctx.close();
}
if (want("D")) {
  console.log("== D: self-rating");
  const { ctx, page, mail } = await newLearner(browser, "jd", { ctxOpts: { trace: true } });
  const { check, L } = mk({ mail });
  try {
    await page.goto("/lessons/new");
    await page.locator("#topic").fill("Binary search");
    await page.getByText(/rate yourself/i).first().click();
    await page.waitForTimeout(500);
    await page.getByRole("radio", { name: /3 stars|three/i }).first().click().catch(() => {});
    await shot(page, "jd-selfrating-form");
    await page.locator("form button[type=submit]").click();
    await page.waitForURL(/\/lessons\/[0-9a-f-]{36}/, { timeout: 30_000 });
    const id = /\/lessons\/([0-9a-f-]{36})/.exec(page.url())[1];
    await sleep(1500);
    let g = L("self-rating started"); check("D: 10 held at start (20 left)", g.held.length === 1 && g.held[0][1] === 10 && g.buckets === 20, compact(g));
    const l = await poll(page, `/lessons/${id}`, (x) => ["ready", "failed"].includes(x?.stage), 600_000, 3000);
    g = L("ready"); check("D: committed at ready, balance 20 (+1 daily?)", l.stage === "ready" && g.held.length === 0, `balance ${g.buckets} stage ${l.stage} ${compact(g)}`);
  } catch (e) { check("D EXCEPTION", false, String(e).slice(0, 400)); await shot(page, "jd-exc"); }
  dump(ctx, "browser-events.jsonl"); await stopTrace(ctx, "j3-D"); await ctx.close();
}
if (want("E")) {
  console.log("== E: failure injection during the build (self-rating, 10 held)");
  await fakeLlm("reset");
  const { ctx, page, mail } = await newLearner(browser, "je", { ctxOpts: { trace: true } });
  const { check, L } = mk({ mail });
  try {
    await fakeLlm("fail", { mode: "invalid_json", schema: "LessonPlan", times: 40 });
    await page.goto("/lessons/new");
    await page.locator("#topic").fill("Binary search");
    await page.getByText(/rate yourself/i).first().click();
    await page.getByRole("radio", { name: /3 stars|three/i }).first().click().catch(() => {});
    await page.locator("form button[type=submit]").click();
    await page.waitForURL(/\/lessons\/[0-9a-f-]{36}/, { timeout: 30_000 });
    const id = /\/lessons\/([0-9a-f-]{36})/.exec(page.url())[1];
    const l = await poll(page, `/lessons/${id}`, (x) => ["ready", "failed"].includes(x?.stage), 600_000, 3000);
    await fakeLlm("reset");
    check("E: build fails", l.stage === "failed", l.stage + " | " + (l.error ?? ""));
    const g = L("after failure"); check("E: credits back, nothing held (balance 30 or 31)", g.held.length === 0 && g.buckets >= 30, compact(g));
    await page.reload(); await settle(page, 2000); await shot(page, "je-failed");
    const body = (await page.locator("main").innerText()).replace(/\s+/g, " ");
    console.log("   failed page text:", body.slice(0, 500));
    const rq = await api(page, "GET", `/credits/retry-quote?lesson=${id}`); console.log("   retry-quote", rq.status, JSON.stringify(rq.body).slice(0, 300));
    await page.getByRole("button", { name: /try again|retry/i }).first().click();
    await sleep(2000);
    const g2 = L("retry clicked"); console.log("   retry held:", JSON.stringify(g2.held));
    const l2 = await poll(page, `/lessons/${id}`, (x) => ["ready", "failed"].includes(x?.stage), 600_000, 3000);
    const g3 = L("after retry"); check("E: Retry works with the fake LLM healthy: ready, 10 spent once", l2.stage === "ready" && g3.held.length === 0 && g3.buckets === g.buckets - 10, compact(g3) + " stage=" + l2.stage);
  } catch (e) { check("E EXCEPTION", false, String(e).slice(0, 400)); await shot(page, "je-exc"); }
  await fakeLlm("reset");
  dump(ctx, "browser-events.jsonl"); await stopTrace(ctx, "j3-E"); await ctx.close();
}
if (want("F")) {
  console.log("== F: Stop during the build");
  await fakeLlm("reset");
  const { ctx, page, mail } = await newLearner(browser, "jf", { ctxOpts: { trace: true } });
  const { check, L } = mk({ mail });
  try {
    await fakeLlm("fail", { mode: "timeout", schema: "LessonPlan", times: 1, delay_s: 40 });
    await page.goto("/lessons/new");
    await page.locator("#topic").fill("Binary search");
    await page.getByText(/rate yourself/i).first().click();
    await page.getByRole("radio", { name: /3 stars|three/i }).first().click().catch(() => {});
    await page.locator("form button[type=submit]").click();
    await page.waitForURL(/\/lessons\/[0-9a-f-]{36}/, { timeout: 30_000 });
    const id = /\/lessons\/([0-9a-f-]{36})/.exec(page.url())[1];
    await poll(page, `/lessons/${id}`, (x) => x?.stage === "generating_lesson", 60_000, 1000).catch(() => {});
    await sleep(3000);
    let g = L("building"); check("F: 10 held while building", g.held.length === 1 && g.held[0][1] === 10, compact(g));
    await shot(page, "jf-building");
    await page.getByRole("button", { name: /stop/i }).first().click();
    await page.waitForTimeout(3000);
    await shot(page, "jf-after-stop");
    const l = await poll(page, `/lessons/${id}`, (x) => !["generating_lesson"].includes(x?.stage), 60_000, 1000).catch(() => null);
    g = L("after stop"); check("F: Stop releases the 10, nothing held", g.held.length === 0 && g.buckets >= 30, compact(g) + " stage=" + l?.stage);
    console.log("   page text:", (await page.locator("main").innerText()).replace(/\s+/g, " ").slice(0, 300));
  } catch (e) { check("F EXCEPTION", false, String(e).slice(0, 400)); await shot(page, "jf-exc"); }
  await fakeLlm("reset");
  dump(ctx, "browser-events.jsonl"); await stopTrace(ctx, "j3-F"); await ctx.close();
}
writeResult("j3-routes", { results });
await browser.close();
