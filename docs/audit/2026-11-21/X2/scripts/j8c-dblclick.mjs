// double-click: Foundation follow-up from the result dialog; Make my quiz.
import { chromium, shot, settle, writeResult, stopTrace, dump, summarize } from "./lib.mjs";
import { newLearner, ledger, compact, nextBtn, topUp, api, poll, sleep } from "./flow.mjs";
const browser = await chromium.launch();
const { ctx, page, mail } = await newLearner(browser, "j8c", { ctxOpts: { trace: true } });
const steps = [];
const check = (n, pass, extra = "") => { steps.push({ n, pass, extra }); console.log(pass ? "PASS" : "FAIL", n, extra); };
const hc = (g, k) => g.counts.holds[k] ?? 0;
const r = await api(page, "POST", "/lessons", { topic: "Photosynthesis", entry: "self_rating", self_rating: 3 }, { "Idempotency-Key": "x2-j8c-" + Date.now() });
const id = r.body.lesson_id;
await poll(page, `/lessons/${id}`, (x) => ["ready", "failed"].includes(x?.stage), 300_000, 3000);
await page.goto(`/lessons/${id}?tab=test`); await settle(page, 1500);
await page.getByRole("button", { name: /start the test/i }).click(); await nextBtn(page).waitFor({ timeout: 60000 });
for (let i = 0; i < 14; i++) {
  const radios = page.getByRole("radiogroup", { name: "Answers" }).getByRole("radio"); const boxes = page.getByRole("group", { name: "Answers" }).getByRole("checkbox");
  if (await radios.count()) await radios.nth(1).click().catch(() => {}); else if (await boxes.count()) await boxes.first().click().catch(() => {}); else await page.getByRole("textbox").first().fill("12").catch(() => {});
  await page.waitForTimeout(150); const label = await nextBtn(page).innerText(); await nextBtn(page).click(); await page.waitForTimeout(400); if (/hand in/i.test(label)) break;
}
await page.getByRole("dialog").getByRole("button", { name: /hand it in/i }).click();
await page.waitForTimeout(3500);
const fd = page.getByRole("dialog").getByRole("button", { name: /make a foundation lesson/i });
console.log("  followup dialog buttons:", await fd.count());
const before = ledger(mail, 2);
const reqs = []; page.on("response", (x) => { if (/followups$/.test(x.url())) reqs.push(x.status()); });
await fd.dblclick();
await sleep(4000);
let g = ledger(mail, 4);
check("dblclick on 'Make a Foundation lesson': 5 taken once, two lessons", before.buckets - g.buckets === 5 && g.counts.lessons === 2, JSON.stringify(reqs) + " " + JSON.stringify(g.counts.holds) + " " + compact(g));
console.log("  url", page.url().replace("http://localhost:7400", ""));
await page.goto("/quizzes/new"); await settle(page, 800);
await page.getByText("A topic", { exact: true }).click();
await page.locator("#quiz-topic").fill("Fractions");
await page.getByRole("button", { name: "Next", exact: true }).click();
await page.getByRole("button", { name: "5", exact: true }).click();
await page.getByRole("button", { name: "Next", exact: true }).click(); await sleep(1500);
await page.getByRole("button", { name: "Next", exact: true }).click(); await sleep(500);
await page.getByRole("radio", { name: "A quick warm-up" }).check({ force: true }).catch(() => {});
const q0 = ledger(mail, 2);
const qreq = []; page.on("response", (x) => { if (/quick-quizzes$/.test(x.url()) && x.request().method() === "POST") qreq.push(x.status()); });
await page.getByRole("button", { name: /make my quiz/i }).dblclick();
await sleep(4000);
g = ledger(mail, 4);
check("dblclick on 'Make my quiz': one quiz, one hold of 2 (5 questions 1 + warm-up 1)", g.counts.quizzes === 1 && q0.buckets - g.buckets === 2, JSON.stringify(qreq) + " " + JSON.stringify(g.counts) + " " + compact(g));
// rapid repeat: 5 clicks on the retake in the quiz result? (skipped)
writeResult("j8c", { steps });
await stopTrace(ctx, "j8c"); dump(ctx, "browser-events.jsonl");
await browser.close();
