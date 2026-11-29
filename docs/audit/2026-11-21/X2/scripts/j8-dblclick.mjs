// Pass 3: double and rapid clicks on every spend/submit action, counting what the server made (lessons, runs, holds, attempts).
import { chromium, shot, settle, writeResult, stopTrace, dump, summarize, fakeLlm } from "./lib.mjs";
import { newLearner, createLessonUI, ledger, compact, runDeck, nextBtn, topUp, api, poll, sleep } from "./flow.mjs";
const browser = await chromium.launch();
const { ctx, page, mail } = await newLearner(browser, "j8", { ctxOpts: { trace: true } });
topUp(mail, 100);
const steps = [];
const check = (n, pass, extra = "") => { steps.push({ n, pass, extra }); console.log(pass ? "PASS" : "FAIL", n, extra); };
const C = () => ledger(mail, 6);
const hc = (g, k) => g.counts.holds[k] ?? 0;
try {
  let g0 = C();
  // 1. create lesson: double-click the submit button
  await page.goto("/lessons/new"); await page.locator("#topic").fill("Photosynthesis");
  await page.locator("form button[type=submit]").dblclick();
  await page.waitForURL(/\/lessons\/[0-9a-f-]{36}/, { timeout: 30_000 });
  const id = /\/lessons\/([0-9a-f-]{36})/.exec(page.url())[1];
  await sleep(2000);
  let g = C();
  check("dblclick on 'create lesson': one lesson, one hold", g.counts.lessons === 1 && hc(g, "lesson.create:held") + hc(g, "lesson.create:committed") === 1, JSON.stringify(g.counts));
  await poll(page, `/lessons/${id}`, (x) => x?.stage === "awaiting_diagnostic", 180_000);
  await page.reload(); await nextBtn(page).waitFor({ timeout: 60_000 });
  // 2. Quick check hand-in: double-click on the hand-in button
  for (let i = 0; i < 10; i++) {
    const radios = page.getByRole("radiogroup", { name: "Answers" }).getByRole("radio");
    await radios.first().click(); await page.waitForTimeout(150);
    const label = await nextBtn(page).innerText();
    if (/finish|hand in/i.test(label)) { await nextBtn(page).click(); break; }
    await nextBtn(page).click(); await page.waitForTimeout(400);
  }
  const dlg = page.getByRole("dialog");
  if (await dlg.count()) await dlg.getByRole("button", { name: /hand it in|send|finish/i }).dblclick().catch(() => {});
  await sleep(4000);
  g = C();
  const l = await poll(page, `/lessons/${id}`, (x) => !["awaiting_diagnostic"].includes(x?.stage), 60_000);
  check("dblclick on the Quick check hand-in: 7 held once, one lesson.continue hold", hc(g, "lesson.continue:held") + hc(g, "lesson.continue:committed") === 1, JSON.stringify(g.counts.holds) + " stage=" + l.stage);
  // wait for the lesson
  await poll(page, `/lessons/${id}`, (x) => ["ready", "failed"].includes(x?.stage), 600_000, 3000);
  g = C();
  check("lesson built, ledger consistent", g.consistent && g.held.length === 0, compact(g));
  // 3. Test: start the test (dblclick), hand in (dblclick)
  await page.goto(`/lessons/${id}?tab=test`); await settle(page, 1500);
  await page.getByRole("button", { name: /start the test/i }).dblclick();
  await nextBtn(page).waitFor({ timeout: 60_000 });
  g = C(); check("dblclick on 'Start the test': exactly one attempt", g.counts.subs === 1, JSON.stringify(g.counts));
  for (let i = 0; i < 14; i++) {
    const radios = page.getByRole("radiogroup", { name: "Answers" }).getByRole("radio");
    const boxes = page.getByRole("group", { name: "Answers" }).getByRole("checkbox");
    if (await radios.count()) await radios.nth(1).click().catch(() => {});
    else if (await boxes.count()) await boxes.first().click().catch(() => {});
    else await page.getByRole("textbox").first().fill("12").catch(() => {});
    await page.waitForTimeout(150);
    const label = await nextBtn(page).innerText();
    await nextBtn(page).click(); await page.waitForTimeout(400);
    if (/hand in/i.test(label)) break;
  }
  const h2 = page.getByRole("dialog");
  await h2.waitFor({ timeout: 8000 }).catch(() => {});
  const reqs = []; page.on("response", (r) => { if (/\/submit$/.test(r.url())) reqs.push(r.status()); });
  await h2.getByRole("button", { name: /hand it in/i }).dblclick();
  await sleep(4000);
  console.log("  submit responses:", JSON.stringify(reqs));
  const att = (await api(page, "GET", `/lessons/${id}/test/attempts`)).body;
  check("dblclick on hand-in of the Test: one graded attempt, second submit refused or the same", att.attempts.length === 1 && att.attempts[0].status === "graded", JSON.stringify(att.attempts.map((a) => a.status)) + " submit=" + JSON.stringify(reqs));
  await page.getByRole("dialog").getByRole("button", { name: "Not now" }).click().catch(() => {});
  // 4. retake: dblclick
  const retake = page.getByRole("button", { name: /try again|take it again|retake/i }).first();
  await retake.dblclick();
  await sleep(4000);
  g = C(); check("dblclick on retake: one retake hold (2 credits), one new attempt", hc(g, "test.retake:held") + hc(g, "test.retake:committed") === 1 && g.counts.subs === 2, JSON.stringify(g.counts));
  await nextBtn(page).waitFor({ timeout: 120_000 });
  // 5. sheets
  await page.goto(`/lessons/${id}?tab=sheets`); await settle(page, 1500);
  await page.getByRole("button", { name: /add cheat sheet/i }).dblclick();
  await sleep(3000);
  g = C(); check("dblclick on 'Add cheat sheet': one sheet hold (3)", hc(g, "sheet.generate:held") + hc(g, "sheet.generate:committed") === 1, JSON.stringify(g.counts.holds) + " runs=" + JSON.stringify(g.counts.runs));
  await poll(page, `/lessons/${id}/materials`, (x) => JSON.stringify(x).includes("cheat_sheet") && !/generating|queued|running/.test(JSON.stringify(x)), 240_000, 2000);
  // 6. follow-up Foundation: double-click in the dialog
  await page.goto(`/lessons/${id}?tab=test`); await settle(page, 2000);
  await page.getByRole("button", { name: /foundation lesson/i }).first().click().catch(() => {});
  await page.waitForTimeout(1500);
  const fd = page.getByRole("dialog").getByRole("button", { name: /make a foundation lesson/i });
  if (await fd.count()) await fd.dblclick(); else console.log("  no foundation dialog");
  await sleep(4000);
  g = C(); check("dblclick on 'Make a Foundation lesson': one follow-up (5), 2 lessons", hc(g, "lesson.followup:held") + hc(g, "lesson.followup:committed") <= 1 && g.counts.lessons === 2, JSON.stringify(g.counts));
  // 7. quiz: Make my quiz dblclick
  await page.goto("/quizzes/new"); await settle(page, 800);
  await page.getByText("A topic", { exact: true }).click();
  await page.locator("#quiz-topic").fill("Fractions");
  await page.getByRole("button", { name: "Next", exact: true }).click();
  await page.getByRole("button", { name: "5", exact: true }).click();
  await page.getByRole("button", { name: "Next", exact: true }).click();
  await sleep(1500);
  await page.getByRole("button", { name: "Next", exact: true }).click();
  await sleep(600);
  await page.getByRole("button", { name: /make my quiz/i }).dblclick();
  await sleep(4000);
  g = C(); check("dblclick on 'Make my quiz': one quiz, one hold", g.counts.quizzes === 1 && hc(g, "quiz.create:held") + hc(g, "quiz.create:committed") === 1, JSON.stringify(g.counts));
  console.log("  final", compact(g));
  writeResult("j8-dblclick", { mail, steps });
} catch (e) {
  check("EXCEPTION", false, String(e).slice(0, 500));
  await shot(page, "j8-exception");
}
dump(ctx, "browser-events.jsonl");
console.log(JSON.stringify(summarize(ctx)));
await stopTrace(ctx, "j8-dblclick");
await browser.close();
