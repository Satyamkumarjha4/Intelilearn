// F2c-001 in a real browser: does Enter inside the code editor lock the answer and move to the next card?
// A fresh synthetic learner makes a written-answer quiz on a programming topic through the API, then types code.
import { chromium, Shooter } from "./lib.mjs";

const browser = await chromium.launch();
const s = new Shooter(browser, { group: "f2c001" });
const ctx = await s.context();
const page = await ctx.newPage();
await page.goto("/auth");
const email = `f1-code-${Date.now().toString(36)}@example.test`;
await Shooter.api(page, "POST", "/auth/register", { name: "Kiran Code", email, password: "F1-strong-pass-2026!", accept_terms: true });
let code;
for (let i = 0; i < 60 && !code; i++) {
  const r = await page.request.get(`/api/dev/outbox?email=${encodeURIComponent(email)}`);
  const m = ((await r.json().catch(() => ({}))).messages ?? []).filter((x) => x.kind === "signup_code" && x.text);
  if (m.length) code = m[0].text.match(/\b(\d{6})\b/)[1];
  else await page.waitForTimeout(500);
}
await Shooter.api(page, "POST", "/auth/verify", { email, code, purpose: "signup" });
await Shooter.api(page, "PUT", "/profile", { education_level: "school", grade_or_year: "11", field_of_study: "", learning_preference: "mixed", goal: "exam_prep", preferred_language: "en", notes: "" });
const made = await Shooter.api(page, "POST", "/quick-quizzes", { source: { type: "topic", topic: "Python for loops" }, num_questions: 10, types: ["short_answer", "long_answer"], level: { mode: "self_rating", rating: 3 } });
console.log("create", made.status, JSON.stringify(made.body).slice(0, 200));
const id = made.body?.quiz_id;
for (let i = 0; i < 120; i++) {
  const q = (await Shooter.api(page, "GET", `/quick-quizzes/${id}`)).body;
  if (i % 10 === 0) console.log("quiz", q?.stage, JSON.stringify(q?.open_attempt)?.slice(0, 120));
  if (q?.stage === "ready" && q?.open_attempt) break;
  await page.waitForTimeout(1000);
}
await page.setViewportSize({ width: 1440, height: 900 });
// The fake model never names a language, so no card would use the code editor. In this browser only, mark the written
// questions as Python: the real component and its real key handler then run (the server is not involved in F2c-001).
const tag = (x) => {
  if (Array.isArray(x)) return x.map(tag);
  if (x && typeof x === "object") {
    for (const k of Object.keys(x)) x[k] = tag(x[k]);
    if (x.type === "short_answer" || x.type === "long_answer") x.language = process.env.F1_LANG ?? "python";
  }
  return x;
};
await page.route(/\/api\/quick-quizzes\//, async (r) => {
  if (r.request().method() !== "GET") return r.continue();
  const res = await r.fetch();
  const body = await res.json().catch(() => null);
  return body ? r.fulfill({ response: res, json: tag(body) }) : r.fulfill({ response: res });
});
page.on("console", (m) => { if (m.type() === "error" || m.type() === "warning") console.log("console:", m.text().slice(0, 200)); });
page.on("pageerror", (e) => console.log("pageerror:", String(e).slice(0, 200)));
page.on("requestfailed", (r) => console.log("requestfailed:", r.url().slice(0, 120), r.failure()?.errorText));
await page.goto(`/quizzes/${id}`);
await s.settle(page, 2500);
await page.screenshot({ path: Shooter.file("/quizzes/[id]", "code-quiz-opened", "fresh-learner", 1440) });
console.log("page text:", (await page.locator("main").innerText().catch(() => "")).replace(/\s+/g, " ").slice(0, 400));
page.setDefaultTimeout(5000);
const progress = () => page.getByText(/^\d+ \/ \d+$/).first().innerText().catch(() => "?");
await page.locator(".cm-editor").first().waitFor({ timeout: 15000 }).catch(() => console.log("no .cm-editor after 15 s; html:", ""));
console.log("editors:", await page.locator(".cm-editor").count(), "contenteditable:", await page.locator("[contenteditable=true]").count());
let found = false;
for (let i = 0; i < 12 && !found; i++) {
  const editor = page.locator(".cm-editor");
  if (await editor.count()) {
    found = true;
    await s.shot(page, "/quizzes/[id]", "card-code", "fresh-learner", { wait: 800 });
    const before = await progress();
    await editor.first().click();
    await page.keyboard.type("for i in range(3):");
    await page.keyboard.press("Enter");
    await page.waitForTimeout(1500);
    const after = await progress();
    const text = await editor.first().innerText().catch(() => "(editor gone)");
    console.log(`F2c-001: progress before Enter=${before} after Enter=${after}; editor text now: ${JSON.stringify(text).slice(0, 80)}`);
    await page.screenshot({ path: Shooter.file("/quizzes/[id]", "code-after-enter", "fresh-learner", 1440) });
    break;
  }
  const area = page.locator("textarea").first();
  if (await area.count()) await area.fill("A loop runs its body once for each item.");
  else await page.getByRole("textbox").first().fill("range").catch(() => {});
  await page.locator("[data-deck-continue]").click().catch(() => {});
  await page.waitForTimeout(900);
}
if (!found) console.log("F2c-001: no code editor card appeared in this quiz");
await browser.close();
