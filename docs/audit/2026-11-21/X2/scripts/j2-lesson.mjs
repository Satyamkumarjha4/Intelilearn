// J5-J8, J10, J11, J12: Quick check -> basics -> lesson -> Test (fail) -> retest -> sheet -> follow-up, ledger after every step.
import { chromium, shot, settle, writeResult, stopTrace, dump, summarize, fakeLlm } from "./lib.mjs";
import { newLearner, createLessonUI, ledger, compact, runDeck, answerCard, advance, nextBtn, api, poll, stageOf, sleep } from "./flow.mjs";
const browser = await chromium.launch();
const { ctx, page, mail } = await newLearner(browser, "j2", { ctxOpts: { trace: true } });
const steps = [];
const check = (n, pass, extra = "") => { steps.push({ n, pass, extra }); console.log(pass ? "PASS" : "FAIL", n, extra); };
const L = (label) => { const l = ledger(mail); console.log("  LEDGER", label, compact(l)); return l; };
let id;
try {
  check("start balance 30", L("start").buckets === 30);
  id = await createLessonUI(page, "Photosynthesis");
  let l = await poll(page, `/lessons/${id}`, (x) => x?.stage === "awaiting_diagnostic", 180_000);
  let g = L("quick check served");
  check("Quick check served: 3 charged (balance 27, no hold left)", g.buckets === 27 && g.held.length === 0, compact(g));
  await shot(page, "j2-quickcheck-served");
  await page.reload(); await nextBtn(page).waitFor({ timeout: 60_000 });
  const t0 = Date.now();
  await runDeck(page, "dk");
  l = await poll(page, `/lessons/${id}`, (x) => ["awaiting_prerequisite", "generating_lesson", "ready", "failed"].includes(x?.stage), 180_000);
  check("0 right -> Basics check (prerequisite)", l.stage === "awaiting_prerequisite", l.stage);
  g = L("after quick check answered");
  check("7 credits held (balance 20, one held row of 7)", g.buckets === 20 && g.held.length === 1 && g.held[0][1] === 7, compact(g));
  await page.reload(); await nextBtn(page).waitFor({ timeout: 60_000 });
  await runDeck(page, "right", 8);
  l = await poll(page, `/lessons/${id}`, (x) => ["generating_lesson", "ready", "failed"].includes(x?.stage), 120_000);
  g = L("lesson generating");
  l = await poll(page, `/lessons/${id}`, (x) => ["ready", "failed"].includes(x?.stage), 600_000, 3000);
  check("lesson ready (mock)", l.stage === "ready", l.stage + " in " + Math.round((Date.now() - t0) / 1000) + "s");
  g = L("lesson ready");
  check("7 committed at ready: balance 20, nothing held", g.buckets === 20 && g.held.length === 0, compact(g));
  await page.goto(`/lessons/${id}?tab=lesson`); await settle(page, 2500);
  await shot(page, "j2-lesson-ready");
  // Test attempt 1 (free)
  await page.goto(`/lessons/${id}?tab=test`); await settle(page, 1500);
  await page.getByRole("button", { name: /start the test/i }).click();
  await nextBtn(page).waitFor({ timeout: 60_000 });
  g = L("test attempt 1 started");
  check("first Test attempt is free (balance 20)", g.buckets === 20, compact(g));
  await shot(page, "j2-test-card1");
  for (let i = 0; i < 14; i++) {
    const radios = page.getByRole("radiogroup", { name: "Answers" }).getByRole("radio");
    const boxes = page.getByRole("group", { name: "Answers" }).getByRole("checkbox");
    if (await radios.count()) await answerCardSafe(page, radios);
    else if (await boxes.count()) await pickBox(page, boxes);
    else { const tb = page.getByRole("textbox").first(); await tb.fill("12").catch(() => {}); }
    const label = await advance(page);
    if (/hand in/i.test(label)) break;
  }
  const dlg = page.getByRole("dialog");
  await dlg.waitFor({ timeout: 8000 }).catch(() => {});
  await shot(page, "j2-test-handin");
  await dlg.getByRole("button", { name: /hand it in/i }).click().catch(() => {});
  await page.waitForTimeout(3000);
  await shot(page, "j2-test-result-dialog");
  g = L("test handed in");
  check("hand-in costs nothing (balance 20)", g.buckets === 20, compact(g));
  const att = (await api(page, "GET", `/lessons/${id}/test/attempts`)).body;
  console.log("  attempts", JSON.stringify(att).slice(0, 500));
  writeResult("j2-part1", { id, mail, steps });
} catch (e) {
  check("EXCEPTION", false, String(e).slice(0, 500));
  await shot(page, "j2-exception");
}
async function answerCardSafe(page, radios) {
  const t = await radios.allInnerTexts();
  const i = t.findIndex((x) => /Wrong/.test(x));
  const loc = radios.nth(i >= 0 ? i : 0);
  for (let k = 0; k < 10; k++) { if ((await loc.getAttribute("aria-checked")) === "true") return; await loc.click().catch(() => {}); await page.waitForTimeout(200); }
}
async function pickBox(page, boxes) {
  const t = await boxes.allInnerTexts();
  const i = t.findIndex((x) => /Wrong/.test(x));
  await boxes.nth(i >= 0 ? i : 0).click().catch(() => {});
}
dump(ctx, "browser-events.jsonl");
console.log(JSON.stringify(summarize(ctx)));
await stopTrace(ctx, "j2-lesson");
console.log("LESSON", id, "MAIL", mail);
await browser.close();
