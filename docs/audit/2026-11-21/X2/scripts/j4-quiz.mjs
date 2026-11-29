// J9: quick quiz on a topic, with warm-up: ledger, F2c-002 (refetch loop), F2c-006 (list label), F2c-007, F1-024 (code card), grading, retake, lesson from quiz.
import { chromium, shot, settle, writeResult, stopTrace, dump, summarize, fakeLlm } from "./lib.mjs";
import { newLearner, ledger, compact, pick, nextBtn, advance, api, poll, sleep } from "./flow.mjs";
const browser = await chromium.launch();
const { ctx, page, mail } = await newLearner(browser, "j4", { ctxOpts: { trace: true } });
const steps = [];
const check = (n, pass, extra = "") => { steps.push({ n, pass, extra }); console.log(pass ? "PASS" : "FAIL", n, extra); };
const L = (label) => { const l = ledger(mail); console.log("  LEDGER", label, compact(l)); return l; };
const hits = {};
page.on("request", (r) => { const m = /\/api\/quick-quizzes\/([0-9a-f-]{36})(\/[a-z\/]*)?(\?.*)?$/.exec(r.url()); if (m && r.method() === "GET") { const k = "GET " + (m[2] ?? ""); hits[k] = (hits[k] ?? 0) + 1; } });
try {
  await page.goto("/quizzes/new"); await settle(page);
  await page.getByText("A topic", { exact: true }).click();
  await page.locator("#quiz-topic").fill("Python for loops");
  await page.getByRole("button", { name: "Next", exact: true }).click();
  await page.getByRole("button", { name: "10", exact: true }).click();
  await page.getByRole("button", { name: "Next", exact: true }).click();
  await sleep(2000);
  await shot(page, "j4-kinds");
  const kinds = await page.getByRole("checkbox").evaluateAll((els) => els.map((e) => (e.getAttribute("aria-label") || e.closest("label")?.innerText || e.parentElement?.innerText || "").trim().slice(0, 40)));
  console.log("  kinds offered:", JSON.stringify(kinds));
  const checks = page.getByRole("checkbox");
  for (let i = 0; i < (await checks.count()); i++) { if ((await checks.nth(i).getAttribute("aria-checked")) !== "true" && !(await checks.nth(i).isChecked().catch(() => false))) await checks.nth(i).click().catch(() => {}); }
  await page.getByRole("button", { name: "Next", exact: true }).click();
  await page.getByRole("radio", { name: "A quick warm-up" }).check({ force: true }).catch(() => {});
  const quoteTxt = (await page.locator("main").innerText()).replace(/\s+/g, " ");
  console.log("  level step text:", quoteTxt.slice(0, 400));
  const b0 = L("before quiz").buckets;
  await page.getByRole("button", { name: "Make my quiz" }).click();
  await page.waitForURL(/\/quizzes\/[0-9a-f-]{36}$/, { timeout: 30_000 });
  const qid = /\/quizzes\/([0-9a-f-]{36})/.exec(page.url())[1];
  await sleep(1500);
  let g = L("quiz asked"); check("quiz.create: 10 questions + warm-up = 2 + 1 = 3", b0 - g.buckets === 3, compact(g));
  await page.getByRole("heading", { name: /Question 1 of 5/ }).waitFor({ timeout: 120_000 });
  await shot(page, "j4-warmup");
  for (let step = 1; step <= 5; step++) {
    await pick(page, page.getByRole("radiogroup", { name: "Answers" }).getByRole("radio", { name: /true statement/ }).first());
    if (step === 5) { for (const k of Object.keys(hits)) hits[k] = 0; }
    await page.getByRole("button", { name: step === 5 ? "Finish" : "Continue" }).click({ timeout: 5000 });
    await page.waitForTimeout(800);
  }
  const t0 = Date.now();
  await poll(page, `/quick-quizzes/${qid}`, (q) => q?.stage === "ready" && q?.open_attempt, 240_000, 500);
  const secs = Math.round((Date.now() - t0) / 1000);
  console.log("  GET counts after last warm-up answer", JSON.stringify(hits), "ready after", secs, "s");
  check("F2c-002: refetch rate of GET /quick-quizzes/{id} after the last warm-up answer (<= 1/s expected)", (hits["GET "] ?? 0) <= secs + 3, JSON.stringify(hits) + ` over ${secs}s`);
  g = L("quiz ready"); check("quiz ready: nothing held, 3 spent in total", g.held.length === 0 && b0 - g.buckets === 3, compact(g));
  // list label (F2c-006)
  await page.goto("/quizzes"); await settle(page, 1500);
  await shot(page, "j4-list-before-taking");
  const listText = (await page.locator("main").innerText()).replace(/\s+/g, " ");
  console.log("  /quizzes:", listText.slice(0, 300));
  check("F2c-006: a ready, never-taken quiz reads 'Ready to take' (not 'Being marked')", /ready to take/i.test(listText) && !/being marked/i.test(listText), listText.slice(0, 200));
  // take it
  await page.goto(`/quizzes/${qid}`); await nextBtn(page).waitFor({ timeout: 60_000 });
  const seen = {};
  let stuck = null;
  for (let i = 0; i < 14; i++) {
    const radios = page.getByRole("radiogroup", { name: "Answers" }).getByRole("radio");
    const boxes = page.getByRole("group", { name: "Answers" }).getByRole("checkbox");
    const editor = page.locator(".cm-editor");
    const area = page.locator("textarea");
    let kind = "number";
    if (await radios.count()) kind = "mcq"; else if (await boxes.count()) kind = "msq"; else if (await editor.count()) kind = "code"; else if (await area.count()) kind = "written";
    const prompt = (await page.locator("main h2, main h3").first().innerText().catch(() => "")).slice(0, 80);
    seen[kind] = (seen[kind] ?? 0) + 1;
    if (seen[kind] === 1) await shot(page, `j4-card-${kind}`);
    const enabled = await nextBtn(page).isEnabled().catch(() => false);
    console.log(`   card ${i + 1}: ${kind} | continue enabled=${enabled} | ${prompt}`);
    if (kind === "mcq") await pick(page, radios.first());
    else if (kind === "msq") await pick(page, boxes.first());
    else if (kind === "written") await area.first().fill("A loop repeats a block for each item.");
    else if (kind === "number") await page.getByRole("textbox").first().fill("3").catch(() => {});
    else if (kind === "code") { await editor.click().catch(() => {}); await page.keyboard.type("for i in range(3): pass"); await page.waitForTimeout(300); }
    if (!(await nextBtn(page).isEnabled().catch(() => false))) { stuck = { i: i + 1, kind, text: (await page.locator("main").innerText()).replace(/\s+/g, " ").slice(0, 300) }; await shot(page, `j4-stuck-${kind}`); break; }
    const label = await advance(page);
    if (/hand in/i.test(label)) break;
  }
  console.log("  card kinds seen:", JSON.stringify(seen), "stuck:", JSON.stringify(stuck));
  check("F1-024 effect: every card can be answered and Continue enables", !stuck, JSON.stringify(stuck));
  writeResult("j4-quiz", { qid, mail, seen, stuck, steps });
  console.log("QID", qid, "MAIL", mail);
} catch (e) {
  check("EXCEPTION", false, String(e).slice(0, 500));
  await shot(page, "j4-exception");
}
dump(ctx, "browser-events.jsonl");
console.log(JSON.stringify(summarize(ctx)));
await stopTrace(ctx, "j4-quiz");
await browser.close();
