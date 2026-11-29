// F2a-004: the session ends (access and refresh gone) while the learner answers the Quick check; they press Finish.
import { chromium, shot, settle, writeResult, stopTrace, dump, sleep } from "./lib.mjs";
import { newLearner, createLessonUI, ledger, compact, nextBtn, answerCard, advance, api, poll, PW } from "./flow.mjs";
const browser = await chromium.launch();
const { ctx, page, mail } = await newLearner(browser, "j11d", { ctxOpts: { trace: true } });
const id = await createLessonUI(page, "Fractions");
await poll(page, `/lessons/${id}`, (x) => x?.stage === "awaiting_diagnostic", 180000);
await page.reload(); await nextBtn(page).waitFor({ timeout: 60000 });
for (let i = 0; i < 4; i++) { await answerCard(page, "right"); await advance(page); }
for (const n of ["lc_access", "lc_refresh", "lc_session"]) await ctx.clearCookies({ name: n });
const rs = []; page.on("response", (r) => { if (r.url().includes("/api/")) rs.push(r.status() + " " + r.request().method() + " " + r.url().replace("http://localhost:7400/api", "").slice(0, 60)); });
for (let i = 0; i < 6; i++) { await answerCard(page, "right"); await advance(page); await sleep(300); }
await sleep(3000);
const toasts = (await page.locator("[data-sonner-toast]").allInnerTexts().catch(() => [])).join(" | ").replace(/\s+/g, " ");
console.log("after Finish with no session: url", page.url().replace("http://localhost:7400", "").replace(/[0-9a-f-]{36}/, "{id}"), "| toasts:", toasts, "| responses:", rs.slice(-5));
console.log("page:", (await page.locator("main").innerText()).replace(/\s+/g, " ").slice(0, 300));
console.log("header text:", (await page.locator("header").innerText().catch(() => "")).replace(/\s+/g, " "));
await shot(page, "j11-expired-finish");
// refresh the page now: what does the app do
await page.reload(); await settle(page, 1500);
console.log("after reload: url", page.url().replace("http://localhost:7400", "").replace(/[0-9a-f-]{36}/, "{id}"));
await shot(page, "j11-expired-reload");
// sign in again through the UI and come back
await api(page, "POST", "/auth/login", { email: mail, password: PW });
await page.goto(`/lessons/${id}`); await settle(page, 2500);
console.log("after signing in again: page:", (await page.locator("main").innerText()).replace(/\s+/g, " ").slice(0, 300));
console.log("ledger", compact(ledger(mail, 3)));
dump(ctx, "browser-events.jsonl"); await stopTrace(ctx, "j11-expired-submit");
await browser.close();
