// J9 continued: a quick quiz with written answers (AI-graded), retake, recommendation "Create a lesson for this" (9), lessons-sourced quiz (+1).
import { chromium, shot, settle, writeResult, stopTrace, dump, summarize, sleep } from "./lib.mjs";
import { newLearner, ledger, compact, pick, nextBtn, advance, api, poll, topUp } from "./flow.mjs";
const browser = await chromium.launch();
const { ctx, page, mail } = await newLearner(browser, "j4b", { ctxOpts: { trace: true } });
topUp(mail, 70);
const steps = [];
const check = (n, pass, extra = "") => { steps.push({ n, pass, extra }); console.log(pass ? "PASS" : "FAIL", n, extra); };
const L = (label) => { const l = ledger(mail, 6); console.log("  LEDGER", label, compact(l)); return l; };
try {
  const b0 = L("start").buckets;
  const made = await api(page, "POST", "/quick-quizzes", { source: { type: "topic", topic: "Fractions" }, num_questions: 10, types: ["mcq", "short_answer", "long_answer"], level: { mode: "self_rating", rating: 3 } }, { "Idempotency-Key": "x2-j4b-" + Date.now() });
  const qid = made.body.quiz_id;
  let g = L("quiz asked"); check("quiz.create 10 questions, rated level: 2 credits", b0 - g.buckets === 2, compact(g));
  await poll(page, `/quick-quizzes/${qid}`, (q) => q?.stage === "ready" && q?.open_attempt, 240_000, 1500);
  await page.goto(`/quizzes/${qid}`); await nextBtn(page).waitFor({ timeout: 60_000 });
  const kinds = {};
  for (let i = 0; i < 14; i++) {
    const radios = page.getByRole("radiogroup", { name: "Answers" }).getByRole("radio");
    const boxes = page.getByRole("group", { name: "Answers" }).getByRole("checkbox");
    const area = page.locator("textarea");
    let kind = "number";
    if (await radios.count()) kind = "mcq"; else if (await boxes.count()) kind = "msq"; else if (await area.count()) kind = "written";
    kinds[kind] = (kinds[kind] ?? 0) + 1;
    if (kind === "mcq") await pick(page, radios.first()); else if (kind === "msq") await pick(page, boxes.first()); else if (kind === "written") await area.first().fill("A fraction is a part of a whole, written as numerator over denominator."); else await page.getByRole("textbox").first().fill("3").catch(() => {});
    await page.waitForTimeout(150);
    const label = await advance(page);
    if (/hand in/i.test(label)) break;
  }
  console.log("  cards:", JSON.stringify(kinds));
  await page.getByRole("dialog").getByRole("button", { name: /hand it in/i }).click();
  await page.waitForTimeout(1500); await shot(page, "j4b-grading");
  const ids = await poll(page, `/quick-quizzes/${qid}`, (q) => q?.latest_score !== null || q?.stage === "failed", 180_000, 2000).catch(() => null);
  await sleep(1500); await shot(page, "j4b-result", { full: true });
  const txt = (await page.locator("main").innerText()).replace(/\s+/g, " ");
  console.log("  result page:", txt.slice(0, 500));
  g = L("graded"); check("grading written answers costs nothing extra", b0 - g.buckets === 2 && g.held.length === 0, compact(g));
  check("the result says written answers are AI-graded", /AI-graded|marked by AI/i.test(txt), txt.match(/AI[- ]graded[^.]*\./i)?.[0] ?? "");
  // retake
  const b1 = g.buckets;
  await page.getByRole("button", { name: /try again with new questions|new questions/i }).first().click();
  await sleep(4000);
  g = L("retake asked"); check("retake (quiz.retake): tier cost 2 (10 questions)", b1 - g.buckets === 2, compact(g));
  await nextBtn(page).waitFor({ timeout: 120_000 }).catch(() => {});
  // create a lesson from the topic quiz result
  const b2 = g.buckets;
  await page.goto(`/quizzes/${qid}`); await settle(page, 2000);
  const cl = page.getByRole("button", { name: /create a lesson for this/i });
  console.log("  create-lesson buttons:", await cl.count());
  // the retake is open: finish it blank first so a result exists
  const atts = (await api(page, "GET", `/quick-quizzes/${qid}`)).body;
  console.log("  quiz attempts:", JSON.stringify(atts.attempts_count), "latest", atts.latest_score);
  writeResult("j4b", { steps, kinds });
} catch (e) {
  check("EXCEPTION", false, String(e).slice(0, 500)); await shot(page, "j4b-exception");
}
dump(ctx, "browser-events.jsonl"); await stopTrace(ctx, "j4b");
await browser.close();
