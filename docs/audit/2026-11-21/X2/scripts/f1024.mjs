// F1-024 effect in a real browser: a written quiz on a programming topic. The fake model never names a language, so (as F1 did) the
// GET responses are rewritten in this browser to mark short/long answers as Python; the real component then runs.
import { chromium, shot, settle, writeResult } from "./lib.mjs";
import { newLearner, nextBtn, api, poll, sleep } from "./flow.mjs";
const browser = await chromium.launch();
const { ctx, page, mail } = await newLearner(browser, "f1024", { ctxOpts: { trace: true } });
const made = await api(page, "POST", "/quick-quizzes", { source: { type: "topic", topic: "Python for loops" }, num_questions: 10, types: ["short_answer", "long_answer"], level: { mode: "self_rating", rating: 3 } }, { "Idempotency-Key": "x2-f1024-" + Date.now() });
console.log("create", made.status);
const id = made.body.quiz_id;
await poll(page, `/quick-quizzes/${id}`, (q) => q?.stage === "ready" && q?.open_attempt, 240_000, 1500);
const tag = (x) => { if (Array.isArray(x)) return x.map(tag); if (x && typeof x === "object") { for (const k of Object.keys(x)) x[k] = tag(x[k]); if (x.type === "short_answer" || x.type === "long_answer") x.language = "python"; } return x; };
await page.route(/\/api\/quick-quizzes\//, async (r) => { if (r.request().method() !== "GET") return r.continue(); const res = await r.fetch(); const body = await res.json().catch(() => null); return body ? r.fulfill({ response: res, json: tag(body) }) : r.fulfill({ response: res }); });
await page.goto(`/quizzes/${id}`); await settle(page, 2500);
await shot(page, "f1024-code-card");
console.log("editors:", await page.locator(".cm-editor").count(), "textareas:", await page.locator("textarea").count(), "textboxes:", await page.getByRole("textbox").count());
console.log("continue enabled:", await nextBtn(page).isEnabled().catch(() => "n/a"));
console.log("buttons:", (await page.getByRole("button").allInnerTexts()).join(" | ").replace(/\s+/g, " ").slice(0, 300));
console.log("text:", (await page.locator("main").innerText()).replace(/\s+/g, " ").slice(0, 500));
// can the learner type anything? try clicking the answer area and typing
await page.locator("main [data-slot=card], main").first().click({ position: { x: 300, y: 350 } }).catch(() => {});
await page.keyboard.type("for i in range(3): print(i)");
console.log("continue enabled after typing:", await nextBtn(page).isEnabled().catch(() => "n/a"));
await shot(page, "f1024-after-typing");
// ways out: keyboard D (don't know)?
await page.keyboard.press("d");
console.log("continue enabled after D:", await nextBtn(page).isEnabled().catch(() => "n/a"));
await ctx.tracing.stop({ path: "../traces/f1024.zip" });
await browser.close();
