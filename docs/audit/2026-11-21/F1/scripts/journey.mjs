// The learner's journey on fresh synthetic accounts (f1-*@example.test): onboarding, new lesson form, Quick check
// generating, the deck, Basics check, mastery choice, the lesson build, the ready lesson, the Test deck and its result,
// the retake, sheets, the 402 card, a failed build, the quiz wizard, warm-up, quiz deck and result.
// The fake LLM is told to stall (timeout) or fail on cue to hold a state long enough for a screenshot.
import { chromium, Shooter, WIDTHS, fakeLlm, BASE } from "./lib.mjs";
import { djangoShell } from "./learner-shell.mjs";

const browser = await chromium.launch();
const s = new Shooter(browser, { group: "journey" });
const only = process.argv[2];
const want = (name) => !only || only.split(",").includes(name);
const [W360, W768, W1440] = WIDTHS;
const PW = "F1-strong-pass-2026!";
const stamp = Date.now().toString(36);

async function outboxCode(page, email, kind = "signup_code") {
  for (let i = 0; i < 60; i++) {
    const r = await page.request.get(`/api/dev/outbox?email=${encodeURIComponent(email)}`);
    const m = ((await r.json().catch(() => ({}))).messages ?? []).filter((x) => x.kind === kind && x.text);
    if (m.length) return m[0].text.match(/\b(\d{6})\b/)[1];
    await page.waitForTimeout(500);
  }
  throw new Error("no code");
}

async function newLearner(tag, { onboard = true } = {}) {
  const ctx = await s.context();
  const page = await ctx.newPage();
  await page.goto("/auth");
  const email = `f1-${tag}-${stamp}@example.test`;
  const reg = await Shooter.api(page, "POST", "/auth/register", { name: "Asha Learner", email, password: PW, accept_terms: true });
  if (reg.status !== 202) throw new Error(`register ${reg.status}`);
  const code = await outboxCode(page, email);
  const v = await Shooter.api(page, "POST", "/auth/verify", { email, code, purpose: "signup" });
  if (v.status !== 200) throw new Error(`verify ${v.status}`);
  if (onboard) {
    await Shooter.api(page, "PUT", "/profile", { education_level: "school", grade_or_year: "7", field_of_study: "", learning_preference: "mixed", goal: "exam_prep", preferred_language: "en", notes: "" });
  }
  return { ctx, page, email };
}

async function poll(page, path, done, ms = 150_000) {
  const end = Date.now() + ms;
  let last;
  while (Date.now() < end) {
    last = (await Shooter.api(page, "GET", path)).body;
    if (done(last)) return last;
    await page.waitForTimeout(1000);
  }
  throw new Error(`timeout on ${path}: ${JSON.stringify(last)?.slice(0, 300)}`);
}

const nextBtn = (page) => page.locator("[data-deck-continue]");

async function pick(page, locator) {
  for (let i = 0; i < 20; i++) {
    if ((await locator.getAttribute("aria-checked").catch(() => null)) === "true") return;
    await locator.click({ timeout: 5000 }).catch(() => {});
    await page.waitForTimeout(250);
  }
}

// Answers one Quick check card: "right" picks the true statement, "dk" picks I don't know.
async function answerQuickCheckCard(page, how) {
  const group = page.getByRole("radiogroup", { name: "Answers" }).first();
  await group.waitFor({ timeout: 120_000 });
  const radios = group.getByRole("radio");
  const texts = await radios.allInnerTexts();
  let idx = texts.findIndex((t) => (how === "right" ? /true statement/.test(t) : /don.t know/i.test(t)));
  if (idx < 0) idx = 0;
  await pick(page, radios.nth(idx));
}

async function advance(page) {
  const b = nextBtn(page);
  const label = (await b.innerText().catch(() => "")) || "";
  await b.click({ timeout: 10_000 }).catch(() => {});
  await page.waitForTimeout(600);
  return label;
}

if (want("onboarding")) {
  const { ctx, page } = await newLearner("onb", { onboard: false });
  await page.goto("/onboarding");
  await s.shot(page, "/onboarding", "step1", "new-learner", { wait: 1500 });
  const tiles = (label) => page.getByRole("radiogroup", { name: label }).getByRole("radio");
  await tiles("Where are you in your studies?").first().click().catch(() => {});
  await page.waitForTimeout(400);
  await s.shot(page, "/onboarding", "step1-picked", "new-learner", { widths: [W360] });
  const grade = page.locator('[role=radiogroup][aria-labelledby="grade-question"] [role=radio]');
  if (await grade.count()) await grade.nth(1).click().catch(() => {});
  await page.getByRole("button", { name: "Continue" }).click().catch(() => {});
  await s.shot(page, "/onboarding", "step2", "new-learner");
  await tiles("How do you learn best?").first().click().catch(() => {});
  await page.getByRole("button", { name: "Continue" }).click().catch(() => {});
  await s.shot(page, "/onboarding", "step3", "new-learner");
  await tiles("What's your main goal?").first().click().catch(() => {});
  await page.getByRole("button", { name: "Continue" }).click().catch(() => {});
  await page.getByRole("radiogroup", { name: "Lesson language" }).waitFor().catch(() => {});
  await s.shot(page, "/onboarding", "step4-language", "new-learner");
  await page.getByRole("button", { name: "Continue" }).click().catch(() => {});
  // the suggestions loading, then the list
  await page.waitForTimeout(300);
  await page.screenshot({ path: Shooter.file("/onboarding", "step5-loading", "new-learner", 1440) });
  await page.getByRole("radiogroup", { name: "Topics picked for you" }).waitFor({ timeout: 30_000 }).catch(() => {});
  await s.shot(page, "/onboarding", "step5-topics", "new-learner");
  await ctx.close();
}

if (want("newlesson")) {
  const { ctx, page } = await newLearner("form");
  await page.goto("/lessons");
  await s.shot(page, "/lessons", "empty", "fresh-learner");
  await page.goto("/lessons/new");
  await s.shot(page, "/lessons/new", "blank", "fresh-learner");
  await page.locator("#topic").fill("Binary search");
  await page.getByText(/rate yourself/i).first().click().catch(() => {});
  await page.waitForTimeout(400);
  await page.getByRole("radio", { name: /3 stars|three/i }).first().click().catch(() => {});
  await s.shot(page, "/lessons/new", "self-rating", "fresh-learner");
  await page.getByText(/study sheets/i).first().click().catch(() => {});
  await page.waitForTimeout(400);
  await s.shot(page, "/lessons/new", "sheets-intent", "fresh-learner");
  await page.locator("#topic").fill("प्रकाश संश्लेषण और पौधों में भोजन बनाने की प्रक्रिया");
  await s.shot(page, "/lessons/new", "hindi-topic", "fresh-learner", { widths: [W360] });
  // 503 when no model is set: simulate the error reply for the create call
  await page.route("**/api/lessons", (r) => (r.request().method() === "POST" ? r.fulfill({ status: 503, contentType: "application/json", body: JSON.stringify({ error: { code: "llm_not_configured", message: "No model is configured for this step." } }) }) : r.continue()));
  await page.getByText(/a lesson/i).first().click().catch(() => {});
  await page.locator("#topic").fill("Binary search");
  await page.locator("form button[type=submit]").click().catch(() => {});
  await page.waitForTimeout(1500);
  await s.shot(page, "/lessons/new", "error-503", "fresh-learner", { widths: [W360, W1440] });
  await ctx.close();
}

if (want("quickcheck")) {
  const { ctx, page, email } = await newLearner("qc");
  // Hold the Quick check writer for 25 s so the "preparing" screen can be seen.
  await fakeLlm("reset");
  await fakeLlm("fail", { mode: "timeout", schema: "DiagnosticBundle", times: 1, delay_s: 25 });
  await page.goto("/lessons/new");
  await page.locator("#topic").fill("Binary search");
  await page.locator("form button[type=submit]").click();
  await page.waitForURL(/\/lessons\/[0-9a-f-]{36}/, { timeout: 30_000 });
  const id = /\/lessons\/([0-9a-f-]{36})/.exec(page.url())[1];
  await s.shot(page, "/lessons/[id]", "preparing-diagnostic", "fresh-learner", { wait: 1500 });
  await poll(page, `/lessons/${id}`, (l) => l?.stage === "awaiting_diagnostic", 180_000);
  await fakeLlm("reset");
  await page.reload();
  await nextBtn(page).waitFor({ timeout: 60_000 });
  await s.shot(page, "/lessons/[id]", "quick-check-card1", "fresh-learner", { wait: 1200 });
  await answerQuickCheckCard(page, "dk");
  await s.shot(page, "/lessons/[id]", "quick-check-dontknow-picked", "fresh-learner", { widths: [W360] });
  // keyboard: is focus visible on the options?
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  await page.screenshot({ path: Shooter.file("/lessons/[id]", "quick-check-keyboard-focus", "fresh-learner", 1440) });
  for (let i = 0; i < 12; i++) {
    if (i > 0) await answerQuickCheckCard(page, "dk");
    const label = await advance(page);
    if (/finish/i.test(label)) break;
  }
  await page.waitForTimeout(2000);
  await s.shot(page, "/lessons/[id]", "after-quick-check", "fresh-learner", { wait: 2000 });
  const l = await poll(page, `/lessons/${id}`, (x) => ["awaiting_prerequisite", "generating_lesson", "ready", "failed"].includes(x?.stage), 180_000);
  console.log("after qc stage", l.stage);
  if (l.stage === "awaiting_prerequisite") {
    await page.reload();
    await nextBtn(page).waitFor({ timeout: 60_000 }).catch(() => {});
    await s.shot(page, "/lessons/[id]", "basics-check", "fresh-learner", { wait: 1200 });
    await fakeLlm("fail", { mode: "timeout", schema: "LessonPlan", times: 1, delay_s: 30 });
    for (let i = 0; i < 8; i++) {
      await answerQuickCheckCard(page, "right");
      const label = await advance(page);
      if (/finish|hand in|send/i.test(label)) break;
    }
    await poll(page, `/lessons/${id}`, (x) => x?.stage === "generating_lesson", 120_000).catch(() => {});
    await page.waitForTimeout(4000);
    await page.reload();
    await s.shot(page, "/lessons/[id]", "generating-lesson", "fresh-learner", { wait: 2500 });
  }
  await poll(page, `/lessons/${id}`, (x) => ["ready", "failed"].includes(x?.stage), 400_000);
  await fakeLlm("reset");
  await page.goto(`/lessons/${id}?tab=lesson`);
  await s.shot(page, "/lessons/[id]", "ready-fresh-basics-lesson", "fresh-learner", { wait: 4000 });
  // The Test: start it, shoot each kind of card, the hand-in dialog, the result and the follow-up.
  await page.goto(`/lessons/${id}?tab=test`);
  await s.shot(page, "/lessons/[id]", "test-to-do", "fresh-learner", { wait: 2000 });
  await page.getByRole("button", { name: /start the test/i }).click().catch(() => {});
  await nextBtn(page).waitFor({ timeout: 60_000 }).catch(() => {});
  const seen = new Set();
  for (let i = 0; i < 12; i++) {
    const radios = page.getByRole("radiogroup", { name: "Answers" }).getByRole("radio");
    const boxes = page.getByRole("group", { name: "Answers" }).getByRole("checkbox");
    let kind = "text";
    if (await radios.count()) kind = "mcq";
    else if (await boxes.count()) kind = "msq";
    if (!seen.has(kind)) {
      seen.add(kind);
      await s.shot(page, "/lessons/[id]", `test-card-${kind}`, "fresh-learner", { wait: 800 });
    }
    if (kind === "mcq") await pick(page, radios.filter({ hasText: /Wrong/ }).first());
    else if (kind === "msq") await pick(page, boxes.filter({ hasText: /Wrong/ }).first());
    else {
      const box = page.getByRole("textbox").first();
      await box.fill("12").catch(() => {});
      if (!seen.has("text-filled")) { seen.add("text-filled"); await s.shot(page, "/lessons/[id]", "test-card-number-filled", "fresh-learner", { widths: [W360] }); }
    }
    const label = await advance(page);
    if (/hand in/i.test(label)) break;
  }
  const dialog = page.getByRole("dialog");
  if (await dialog.waitFor({ timeout: 8000 }).then(() => true, () => false)) {
    await s.shot(page, "/lessons/[id]", "test-hand-in-dialog", "fresh-learner", { fullPage: false });
    await dialog.getByRole("button", { name: /hand it in/i }).click().catch(() => {});
  }
  await page.waitForTimeout(3000);
  if (await page.getByRole("dialog").count()) await s.shot(page, "/lessons/[id]", "test-followup-dialog", "fresh-learner", { fullPage: false });
  await page.getByRole("dialog").getByRole("button", { name: "Not now" }).click().catch(() => {});
  await page.waitForTimeout(800);
  await s.shot(page, "/lessons/[id]", "test-result-fail", "fresh-learner", { wait: 1500 });
  // A retake, held so "Getting your questions ready" shows
  await fakeLlm("fail", { mode: "timeout", schema: "QuestionBatch", times: 1, delay_s: 25 });
  await page.getByRole("button", { name: /try again/i }).first().click().catch(() => {});
  await page.waitForTimeout(2500);
  await s.shot(page, "/lessons/[id]", "test-retake-getting-ready", "fresh-learner", { wait: 500 });
  await fakeLlm("reset");
  // Sheets tab: add a cheat sheet and watch it build
  await page.goto(`/lessons/${id}?tab=sheets`);
  await s.shot(page, "/lessons/[id]", "sheets-none", "fresh-learner", { wait: 2000 });
  await ctx.close();
}

if (want("choice")) {
  const { ctx, page } = await newLearner("perfect");
  await page.goto("/lessons/new");
  await page.locator("#topic").fill("Fractions");
  await page.locator("form button[type=submit]").click();
  await page.waitForURL(/\/lessons\/[0-9a-f-]{36}/, { timeout: 30_000 });
  const id = /\/lessons\/([0-9a-f-]{36})/.exec(page.url())[1];
  await poll(page, `/lessons/${id}`, (l) => l?.stage === "awaiting_diagnostic", 180_000);
  await page.reload();
  await nextBtn(page).waitFor({ timeout: 60_000 });
  for (let i = 0; i < 12; i++) {
    await answerQuickCheckCard(page, "right");
    const label = await advance(page);
    if (/finish/i.test(label)) break;
  }
  await poll(page, `/lessons/${id}`, (l) => l?.stage === "awaiting_choice", 120_000).catch(() => {});
  await page.reload();
  await s.shot(page, "/lessons/[id]", "mastery-choice", "fresh-learner", { wait: 2500 });
  await page.goto(`/lessons/${id}?tab=answers`);
  await s.shot(page, "/lessons/[id]", "quick-check-answers-review", "fresh-learner", { wait: 2500 });
  await ctx.close();
}

if (want("credits402")) {
  // A learner who can pay for the Quick check (3) and not the rest (7): the 402 card with saved answers.
  const { ctx, page, email } = await newLearner("broke");
  djangoShell(`
import uuid
from accounts.models import User
from credits.ledger import Ledger
user = User.objects.get(email=${JSON.stringify(email)})
ledger = Ledger()
extra = ledger.balance(user) - 4
if extra > 0:
    ledger.adjust(user, -extra, "f1-" + uuid.uuid4().hex, reason="f1 seed", actor="f1")
`);
  await page.goto("/lessons/new");
  await page.locator("#topic").fill("Ohm's law");
  await s.shot(page, "/lessons/new", "low-credits-4", "fresh-learner", { widths: [W360, W1440] });
  await page.locator("form button[type=submit]").click();
  await page.waitForURL(/\/lessons\/[0-9a-f-]{36}/, { timeout: 30_000 });
  const id = /\/lessons\/([0-9a-f-]{36})/.exec(page.url())[1];
  await poll(page, `/lessons/${id}`, (l) => l?.stage === "awaiting_diagnostic", 180_000);
  await page.reload();
  await nextBtn(page).waitFor({ timeout: 60_000 });
  for (let i = 0; i < 12; i++) {
    await answerQuickCheckCard(page, i % 2 ? "right" : "dk");
    const label = await advance(page);
    if (/finish/i.test(label)) break;
  }
  await page.waitForTimeout(3000);
  await s.shot(page, "/lessons/[id]", "quick-check-402-card", "fresh-learner", { wait: 1500 });
  // the header chip at 1 credit and the buy page from here
  await page.goto("/buy");
  await s.shot(page, "/buy", "from-402", "fresh-learner", { widths: [W360] });
  await ctx.close();
}

if (want("failed")) {
  const { ctx, page } = await newLearner("fail");
  await fakeLlm("reset");
  await fakeLlm("fail", { mode: "invalid_json", schema: "DiagnosticBundle", times: 30 });
  await page.goto("/lessons/new");
  await page.locator("#topic").fill("Newton's laws of motion");
  await page.locator("form button[type=submit]").click();
  await page.waitForURL(/\/lessons\/[0-9a-f-]{36}/, { timeout: 30_000 });
  const id = /\/lessons\/([0-9a-f-]{36})/.exec(page.url())[1];
  const l = await poll(page, `/lessons/${id}`, (x) => ["failed", "awaiting_diagnostic"].includes(x?.stage), 300_000);
  console.log("fail stage", l.stage);
  await fakeLlm("reset");
  await page.reload();
  await s.shot(page, "/lessons/[id]", `failed-${l.stage}`, "fresh-learner", { wait: 2500 });
  await page.goto("/lessons");
  await s.shot(page, "/lessons", "with-failed", "fresh-learner", { widths: [W360, W1440] });
  await ctx.close();
}

if (want("quiz")) {
  const { ctx, page } = await newLearner("quiz");
  await page.goto("/quizzes");
  await s.shot(page, "/quizzes", "empty", "fresh-learner");
  await page.goto("/quizzes/new");
  await s.shot(page, "/quizzes/new", "step-source", "fresh-learner");
  await page.getByText("A topic", { exact: true }).click().catch(() => {});
  await page.locator("#quiz-topic").fill("Python for loops").catch(() => {});
  await s.shot(page, "/quizzes/new", "step-source-topic", "fresh-learner", { widths: [W360] });
  await page.getByRole("button", { name: "Next", exact: true }).click().catch(() => {});
  await s.shot(page, "/quizzes/new", "step-count", "fresh-learner");
  await page.getByRole("button", { name: "10", exact: true }).click().catch(() => {});
  await page.getByRole("button", { name: "Next", exact: true }).click().catch(() => {});
  await page.waitForTimeout(1500);
  await s.shot(page, "/quizzes/new", "step-kinds", "fresh-learner");
  // tick every kind on offer
  const checks = page.getByRole("checkbox");
  for (let i = 0; i < (await checks.count()); i++) { if ((await checks.nth(i).getAttribute("aria-checked")) !== "true" && !(await checks.nth(i).isChecked().catch(() => false))) await checks.nth(i).click().catch(() => {}); }
  await s.shot(page, "/quizzes/new", "step-kinds-all", "fresh-learner", { widths: [W360] });
  await page.getByRole("button", { name: "Next", exact: true }).click().catch(() => {});
  await s.shot(page, "/quizzes/new", "step-level", "fresh-learner");
  await page.getByRole("radio", { name: "A quick warm-up" }).check({ force: true }).catch(() => {});
  await s.shot(page, "/quizzes/new", "step-level-warmup", "fresh-learner", { widths: [W360, W1440] });
  await page.getByRole("button", { name: "Make my quiz" }).click().catch(() => {});
  await page.waitForURL(/\/quizzes\/[0-9a-f-]{36}$/, { timeout: 30_000 }).catch(() => {});
  await s.shot(page, "/quizzes/[id]", "preparing", "fresh-learner", { widths: [W360, W1440], wait: 300 });
  const qid = /\/quizzes\/([0-9a-f-]{36})/.exec(page.url())?.[1];
  if (qid) {
    await page.getByRole("heading", { name: /Question 1 of 5/ }).waitFor({ timeout: 120_000 }).catch(() => {});
    await s.shot(page, "/quizzes/[id]", "warm-up", "fresh-learner", { wait: 1000 });
    for (let step = 1; step <= 5; step++) {
      await pick(page, page.getByRole("radiogroup", { name: "Answers" }).getByRole("radio", { name: /true statement/ }).first());
      await page.getByRole("button", { name: step === 5 ? "Finish" : "Continue" }).click({ timeout: 5000 }).catch(() => {});
      await page.waitForTimeout(800);
    }
    await page.waitForTimeout(1500);
    await s.shot(page, "/quizzes/[id]", "building-after-warmup", "fresh-learner", { widths: [W360, W1440] });
    await poll(page, `/quick-quizzes/${qid}`, (q) => q?.stage === "ready" && q?.open_attempt, 240_000).catch((e) => console.log(String(e)));
    await page.reload();
    await nextBtn(page).waitFor({ timeout: 60_000 }).catch(() => {});
    const seen = new Set();
    for (let i = 0; i < 12; i++) {
      const radios = page.getByRole("radiogroup", { name: "Answers" }).getByRole("radio");
      const boxes = page.getByRole("group", { name: "Answers" }).getByRole("checkbox");
      const editor = page.locator(".cm-editor");
      const area = page.locator("textarea");
      let kind = "number";
      if (await radios.count()) kind = "mcq";
      else if (await boxes.count()) kind = "msq";
      else if (await editor.count()) kind = "code";
      else if (await area.count()) kind = "written";
      if (!seen.has(kind)) { seen.add(kind); await s.shot(page, "/quizzes/[id]", `card-${kind}`, "fresh-learner", { wait: 800 }); }
      if (kind === "mcq") await pick(page, radios.first());
      else if (kind === "msq") await pick(page, boxes.first());
      else if (kind === "code") {
        // F2c-001: does Enter in the code editor lock the answer and move on?
        const before = await page.getByText(/^\d+ \/ \d+$/).first().innerText().catch(() => "");
        await editor.click();
        await page.keyboard.type("for i in range(3):");
        await page.keyboard.press("Enter");
        await page.waitForTimeout(1200);
        const after = await page.getByText(/^\d+ \/ \d+$/).first().innerText().catch(() => "");
        console.log(`F2c-001 code editor Enter: progress before=${before} after=${after}`);
        await page.screenshot({ path: Shooter.file("/quizzes/[id]", "code-after-enter", "fresh-learner", 1440) });
        if (before !== after) continue;
        await page.keyboard.type("    print(i)");
      } else if (kind === "written") await area.first().fill("A loop repeats a block of code for each item in a sequence.");
      else await page.getByRole("textbox").first().fill("3").catch(() => {});
      const label = await advance(page);
      if (/hand in/i.test(label)) break;
    }
    const dialog = page.getByRole("dialog");
    if (await dialog.waitFor({ timeout: 8000 }).then(() => true, () => false)) {
      await s.shot(page, "/quizzes/[id]", "hand-in-dialog", "fresh-learner", { fullPage: false, widths: [W360] });
      await dialog.getByRole("button", { name: /hand it in/i }).click().catch(() => {});
    }
    await page.waitForTimeout(1500);
    await s.shot(page, "/quizzes/[id]", "grading", "fresh-learner", { widths: [W360, W1440], wait: 300 });
    await page.getByText(/try again with new questions/i).waitFor({ timeout: 120_000 }).catch(() => {});
    await s.shot(page, "/quizzes/[id]", "result-topic", "fresh-learner", { wait: 1500 });
    await page.goto("/quizzes");
    await s.shot(page, "/quizzes", "one-quiz", "fresh-learner", { widths: [W360, W1440] });
  }
  await ctx.close();
}

await browser.close();
