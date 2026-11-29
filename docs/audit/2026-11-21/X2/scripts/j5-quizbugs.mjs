// F2c-002 (refetch loop with a slow worker), F2c-007 (hidden kind stays in the request), F2c-003 (leaving the Test tab while questions are written).
import { chromium, shot, settle, writeResult, stopTrace, dump, summarize, fakeLlm } from "./lib.mjs";
import { newLearner, ledger, compact, pick, nextBtn, advance, api, poll, sleep } from "./flow.mjs";
const which = process.argv[2] ?? "all";
const browser = await chromium.launch();
const steps = [];
const check = (n, pass, extra = "") => { steps.push({ n, pass, extra }); console.log(pass ? "PASS" : "FAIL", n, extra); };
await fakeLlm("reset");
if (which === "all" || which === "007") {
  console.log("== F2c-007");
  const { ctx, page, mail } = await newLearner(browser, "f007");
  let body = null;
  page.on("request", (r) => { if (r.method() === "POST" && /\/api\/quick-quizzes$/.test(r.url())) body = r.postData(); });
  await page.goto("/quizzes/new"); await settle(page);
  await page.getByText("A topic", { exact: true }).click();
  await page.locator("#quiz-topic").fill("Quadratic equations");
  await page.getByRole("button", { name: "Next", exact: true }).click();
  await page.getByRole("button", { name: "10", exact: true }).click();
  await page.getByRole("button", { name: "Next", exact: true }).click();
  await sleep(2500);
  const cards = () => page.locator("main label, main [role=checkbox], main [data-slot=checkbox]");
  const kinds1 = (await page.locator("main").innerText()).replace(/\s+/g, " ").slice(0, 400);
  console.log("  kinds for Quadratic equations:", JSON.stringify(kinds1));
  await shot(page, "f007-kinds-quadratic");
  const num = page.getByText(/^(Numbers?|Number answers|Numerical)/).first();
  await num.click().catch(() => console.log("no numbers kind"));
  await sleep(400);
  await shot(page, "f007-numbers-ticked");
  // go back to the topic step, change topic
  await page.getByRole("button", { name: /^back$/i }).click().catch(() => {});
  await page.getByRole("button", { name: /^back$/i }).click().catch(() => {});
  await sleep(500);
  console.log("  on step:", (await page.locator("main").innerText()).replace(/\s+/g, " ").slice(0, 120));
  await page.locator("#quiz-topic").fill("Poetry of the Romantics").catch((e) => console.log("no topic box", String(e).slice(0, 80)));
  await page.getByRole("button", { name: "Next", exact: true }).click().catch(() => {});
  await sleep(2500);
  console.log("  on step:", (await page.locator("main").innerText()).replace(/\s+/g, " ").slice(0, 200));
  await page.getByRole("button", { name: "Next", exact: true }).click().catch(() => {});
  await sleep(1500);
  const kinds2 = (await page.locator("main").innerText()).replace(/\s+/g, " ").slice(0, 400);
  console.log("  kinds for Poetry:", JSON.stringify(kinds2));
  await shot(page, "f007-kinds-after");
  // tick one visible kind if none is ticked, then go on
  await page.getByRole("button", { name: "Next", exact: true }).click().catch((e) => console.log("next failed"));
  await sleep(800);
  await page.getByRole("radio", { name: "A quick warm-up" }).check({ force: true }).catch(() => {});
  await sleep(500);
  await shot(page, "f007-level-step");
  await page.getByRole("button", { name: /make my quiz/i }).click().catch((e) => console.log("no make", String(e).slice(0, 100)));
  await sleep(3000);
  const toast = (await page.locator("[data-sonner-toast], [role=status], [role=alert]").allInnerTexts().catch(() => [])).join(" | ").replace(/\s+/g, " ");
  console.log("  POST body:", body, "| toast/alerts:", toast.slice(0, 300));
  await shot(page, "f007-after-make");
  const types = body ? JSON.parse(body).types : null;
  check("F2c-007: a kind hidden after the topic changed is not sent", types && !types.includes("numerical"), JSON.stringify(types));
  dump(ctx, "browser-events.jsonl"); await ctx.close();
}
if (which === "all" || which === "002") {
  console.log("== F2c-002");
  const { ctx, page, mail } = await newLearner(browser, "f002");
  const made = await api(page, "POST", "/quick-quizzes", { source: { type: "topic", topic: "Fractions" }, num_questions: 10, types: ["mcq"], level: { mode: "calibration" } }, { "Idempotency-Key": "x2-f002-" + Date.now() });
  console.log("  create", made.status, JSON.stringify(made.body).slice(0, 100));
  const qid = made.body.quiz_id;
  await page.goto(`/quizzes/${qid}`);
  await page.getByRole("heading", { name: /Question 1 of 5/ }).waitFor({ timeout: 120_000 });
  await fakeLlm("fail", { mode: "timeout", schema: "QuestionBatch", times: 6, delay_s: 14 });
  let gets = 0, gets2 = 0;
  page.on("request", (r) => { if (r.method() === "GET" && new RegExp(`/api/quick-quizzes/${qid}(\\?.*)?$`).test(r.url())) gets++; if (r.method() === "GET" && /quick-quizzes\/.*calibration/.test(r.url())) gets2++; });
  for (let step = 1; step <= 5; step++) {
    await pick(page, page.getByRole("radiogroup", { name: "Answers" }).getByRole("radio", { name: /true statement/ }).first());
    if (step === 5) { gets = 0; }
    await page.getByRole("button", { name: step === 5 ? "Finish" : "Continue" }).click({ timeout: 5000 });
    await page.waitForTimeout(700);
  }
  const t0 = Date.now();
  await sleep(10_000);
  const per10 = gets;
  console.log("  GET /quick-quizzes/{id} in 10 s after the last answer:", per10, "calibration GETs", gets2);
  await shot(page, "f002-after-last-answer");
  check("F2c-002: fewer than ~1 GET/s while the worker is busy (10 s window)", per10 <= 12, `${per10} GETs in 10 s`);
  await fakeLlm("reset");
  dump(ctx, "browser-events.jsonl"); await ctx.close();
}
if (which === "all" || which === "003") {
  console.log("== F2c-003");
  const mailArg = process.argv[3], idArg = process.argv[4];
  const { PW } = await import("./flow.mjs");
  const { newContext } = await import("./lib.mjs");
  const ctx = await newContext(browser, { tag: "f003" });
  const page = await ctx.newPage();
  await page.goto("/auth");
  await api(page, "POST", "/auth/login", { email: mailArg, password: PW });
  await fakeLlm("fail", { mode: "timeout", schema: "QuestionBatch", times: 1, delay_s: 20 });
  await page.goto(`/lessons/${idArg}?tab=test`); await settle(page, 1500);
  await page.getByRole("button", { name: /try again|take it again|retake|start the test/i }).first().click();
  await sleep(2500);
  console.log("  preparing text:", (await page.locator("main").innerText()).replace(/\s+/g, " ").slice(0, 200));
  await page.getByRole("tab", { name: /^Lesson/ }).click();
  await sleep(1500);
  const toasts = (await page.locator("[data-sonner-toast]").allInnerTexts().catch(() => [])).join(" | ").replace(/\s+/g, " ");
  console.log("  toast after leaving the tab:", toasts);
  await shot(page, "f003-after-leaving");
  check("F2c-003: leaving the Test tab while questions are written shows no false error", !/couldn.t get your questions/i.test(toasts), toasts);
  const l = ledger(mailArg); console.log("  ", compact(l));
  await sleep(25_000);
  const att = (await api(page, "GET", `/lessons/${idArg}/test/attempts`)).body;
  console.log("  attempts after 25 s:", att.attempts.map((a) => `${a.attempt_no}:${a.status}`).join(","));
  await fakeLlm("reset");
  dump(ctx, "browser-events.jsonl"); await ctx.close();
}
writeResult("j5-quizbugs-" + which, { steps });
await browser.close();
