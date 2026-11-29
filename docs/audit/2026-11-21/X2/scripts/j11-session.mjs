// Pass 3 session problems: (1) access cookie expires mid-quiz (silent refresh), (2) access and refresh both gone mid-flow (F2a-004),
// (3) logout in another tab, then act in the first tab / press Back.
import { chromium, shot, settle, writeResult, stopTrace, dump, summarize } from "./lib.mjs";
import { newLearner, createLessonUI, ledger, compact, nextBtn, answerCard, advance, api, poll, sleep } from "./flow.mjs";
const browser = await chromium.launch();
const steps = [];
const check = (n, pass, extra = "") => { steps.push({ n, pass, extra }); console.log(pass ? "PASS" : "FAIL", n, extra); };
async function readyCheck(tag) {
  const { ctx, page, mail } = await newLearner(browser, tag, { ctxOpts: { trace: true } });
  const id = await createLessonUI(page, "Fractions");
  await poll(page, `/lessons/${id}`, (x) => x?.stage === "awaiting_diagnostic", 180_000);
  await page.reload(); await nextBtn(page).waitFor({ timeout: 60_000 });
  return { ctx, page, mail, id };
}
const cookies = async (ctx) => (await ctx.cookies()).map((c) => c.name).filter((n) => /^lc_|csrf/.test(n)).join(",");
// (1) access cookie only
{
  const { ctx, page, mail, id } = await readyCheck("j11a");
  for (let i = 0; i < 3; i++) { await answerCard(page, "right"); await advance(page); }
  console.log("  cookies before:", await cookies(ctx));
  await ctx.clearCookies({ name: "lc_access" });
  const reqs = []; page.on("response", (r) => { if (r.url().includes("/api/")) reqs.push(r.status() + " " + r.request().method() + " " + r.url().replace("http://localhost:7400/api", "").slice(0, 50)); });
  await answerCard(page, "right"); await advance(page); await sleep(1500);
  console.log("  after access cookie removed, next card:", reqs.slice(-4), "cookies:", await cookies(ctx));
  const prog = await page.getByText(/^\d+ \/ \d+$/).first().innerText().catch(() => "?");
  check("(1) access cookie gone: the quiz carries on after a silent refresh", /5 \/ 10/.test(prog), "progress " + prog + " " + JSON.stringify(reqs.slice(-3)));
  // (2) both gone
  await ctx.clearCookies({ name: "lc_access" }); await ctx.clearCookies({ name: "lc_refresh" }); await ctx.clearCookies({ name: "lc_session" });
  reqs.length = 0;
  await answerCard(page, "right"); await advance(page); await sleep(2500);
  const toasts = (await page.locator("[data-sonner-toast]").allInnerTexts().catch(() => [])).join(" | ").replace(/\s+/g, " ");
  const prog2 = await page.getByText(/^\d+ \/ \d+$/).first().innerText().catch(() => "?");
  console.log("  (2) session ended mid-quiz: url", page.url().replace("http://localhost:7400", ""), "progress", prog2, "toasts:", toasts, "reqs", reqs.slice(-3));
  await shot(page, "j11-session-ended-midquiz");
  console.log("  page:", (await page.locator("body").innerText()).replace(/\s+/g, " ").slice(0, 300));
  check("(2) a session that ends mid-flow sends the learner to sign in (with a clear message) instead of failing silently", /\/auth/.test(page.url()) || /sign in|session|signed out/i.test(toasts), `url=${page.url()} toasts=${toasts}`);
  // continue clicking to see whether more requests fail silently
  for (let i = 0; i < 2; i++) { await answerCard(page, "right").catch(() => {}); await advance(page); await sleep(800); }
  console.log("  after two more clicks url:", page.url().replace("http://localhost:7400", ""), "header:", (await page.locator("header").innerText().catch(() => "")).replace(/\s+/g, " ").slice(0, 120));
  dump(ctx, "browser-events.jsonl"); await stopTrace(ctx, "j11-ab"); await ctx.close();
}
// (3) logout in another tab
{
  const { ctx, page, mail, id } = await readyCheck("j11c");
  const p2 = await ctx.newPage(); await p2.goto("/lessons"); await settle(p2, 800);
  // log out in tab 2 through the UI menu
  await p2.getByRole("button", { name: /asha learner|account|menu/i }).first().click().catch(() => {});
  await p2.getByRole("menuitem", { name: /sign out|log out/i }).click().catch(async () => { await p2.getByRole("button", { name: /sign out|log out/i }).click().catch(() => {}); });
  await sleep(2000);
  console.log("  tab2 after logout:", p2.url().replace("http://localhost:7400", ""), "cookies:", await cookies(ctx));
  const reqs = []; page.on("response", (r) => { if (r.url().includes("/api/")) reqs.push(r.status() + " " + r.request().method() + " " + r.url().replace("http://localhost:7400/api", "").slice(0, 50)); });
  for (let i = 0; i < 3; i++) { await answerCard(page, "right").catch(() => {}); await advance(page); await sleep(800); }
  await sleep(1500);
  const toasts = (await page.locator("[data-sonner-toast]").allInnerTexts().catch(() => [])).join(" | ").replace(/\s+/g, " ");
  console.log("  tab1 after logout elsewhere: url", page.url().replace("http://localhost:7400", ""), "toasts:", toasts, "reqs:", reqs.slice(-4));
  await shot(page, "j11-logout-other-tab");
  // Back button to the protected page after logout
  await p2.goto("/lessons/" + id).catch(() => {}); await settle(p2, 800);
  console.log("  tab2 opening the lesson URL after logout ->", p2.url().replace("http://localhost:7400", "").replace(/[0-9a-f-]{36}/, "{id}"));
  await p2.goBack().catch(() => {}); await sleep(800);
  console.log("  tab2 back ->", p2.url().replace("http://localhost:7400", "").replace(/[0-9a-f-]{36}/, "{id}"), "|", (await p2.locator("body").innerText()).replace(/\s+/g, " ").slice(0, 100));
  check("(3) logout in another tab: protected URLs redirect to sign-in", /\/auth/.test(p2.url()) || /sign in/i.test(await p2.locator("body").innerText()), p2.url());
  const stale = await api(page, "GET", "/credits/balance"); console.log("  tab1 API after logout:", stale.status);
  dump(ctx, "browser-events.jsonl"); await stopTrace(ctx, "j11-c"); await ctx.close();
}
writeResult("j11-session", { steps });
await browser.close();
