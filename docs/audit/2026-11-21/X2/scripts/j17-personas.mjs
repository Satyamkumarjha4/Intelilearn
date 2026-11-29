// Seeded personas: wallets (plan buckets), no-credits 402 in the UI, streak repair (double-click), Hindi learner, Google learner, wallet history.
import { chromium, newContext, login, api, shot, settle, writeResult, stopTrace, dump, sleep, email } from "./lib.mjs";
import { ledger, compact, nextBtn, poll } from "./flow.mjs";
const browser = await chromium.launch();
const steps = [];
const check = (n, pass, extra = "") => { steps.push({ n, pass, extra }); console.log(pass ? "PASS" : "FAIL", n, extra); };
async function as(slug, fn, opts = {}) {
  const ctx = await newContext(browser, { tag: "p-" + slug, trace: opts.trace }); const page = await ctx.newPage(); await page.goto("/auth"); await login(page, slug);
  try { await fn(page, ctx); } catch (e) { check(`${slug} EXCEPTION`, false, String(e).slice(0, 300)); await shot(page, `j17-${slug}-exc`); }
  await ctx.close();
}
for (const slug of ["weekly", "monthly", "pro-plus"]) await as(slug, async (page) => {
  const w = (await api(page, "GET", "/credits/wallet")).body; const l = ledger(email(slug), 3);
  console.log(`  ${slug}: wallet balance ${w.balance} reserved ${w.reserved} buckets ${JSON.stringify(w.buckets)} next_expiry ${w.next_expiry}`);
  await page.goto("/wallet"); await settle(page, 1200); await shot(page, `j17-wallet-${slug}`);
  const txt = (await page.locator("main").innerText()).replace(/\s+/g, " ");
  console.log("   wallet page:", txt.slice(0, 260));
  const plan = { weekly: 100, monthly: 500, "pro-plus": 750 }[slug];
  check(`${slug}: plan credits (${plan}) are in the wallet and the page shows the balance`, w.balance >= plan && txt.includes(String(w.balance)), `balance ${w.balance}`);
  check(`${slug}: ledger consistent`, l.consistent, compact(l));
});
await as("zero-credits", async (page) => {
  await page.goto("/lessons/new"); await settle(page, 800);
  await page.locator("#topic").fill("Photosynthesis");
  const btn = page.locator("form button[type=submit]");
  console.log("  zero-credits: submit enabled", await btn.isEnabled(), "| form text:", (await page.locator("form").innerText()).replace(/\s+/g, " ").slice(0, 260));
  await shot(page, "j17-zero-new");
  const reqs = []; page.on("response", (r) => { if (/\/api\/lessons$/.test(r.url()) && r.request().method() === "POST") reqs.push(r.status()); });
  if (await btn.isEnabled()) await btn.click();
  await sleep(2500);
  const toast = (await page.locator("[data-sonner-toast]").allInnerTexts().catch(() => [])).join(" | ").replace(/\s+/g, " ");
  console.log("  zero-credits POST:", JSON.stringify(reqs), "toast:", toast, "url", page.url().replace("http://localhost:7400", ""));
  await shot(page, "j17-zero-402");
  const g = ledger(email("zero-credits"), 3);
  check("zero credits: no lesson and no hold is made, the learner sees how to buy", g.counts.lessons === 0 && g.held.length === 0 && /buy|credits/i.test(toast + (await page.locator("body").innerText())), `${JSON.stringify(reqs)} ${compact(g)}`);
});
await as("streak", async (page) => {
  const s0 = (await api(page, "GET", "/credits/streak")).body; console.log("  streak:", JSON.stringify(s0).slice(0, 300));
  const b0 = ledger(email("streak"), 2);
  await page.goto("/streak"); await settle(page, 1200); await shot(page, "j17-streak");
  const rep = page.getByRole("button", { name: /repair/i }).first();
  console.log("  repair button:", await rep.count(), "text:", (await page.locator("main").innerText()).replace(/\s+/g, " ").slice(0, 300));
  if (await rep.count()) {
    const rs = []; page.on("response", (r) => { if (/streak\/repair/.test(r.url())) rs.push(r.status()); });
    await rep.dblclick().catch(() => {}); await sleep(2500);
    await page.getByRole("dialog").getByRole("button", { name: /repair|yes|confirm/i }).dblclick({ timeout: 2000 }).catch(() => {}); await sleep(2500);
    const b1 = ledger(email("streak"), 3);
    console.log("  repair responses", JSON.stringify(rs), compact(b1));
    check("streak repair costs exactly 1 credit even if double-clicked", b0.buckets - b1.buckets === 1, `${b0.buckets} -> ${b1.buckets} responses ${JSON.stringify(rs)}`);
    const s1 = (await api(page, "GET", "/credits/streak")).body; console.log("  after:", JSON.stringify(s1).slice(0, 300));
    await shot(page, "j17-streak-after");
  }
}, { trace: true });
await as("hindi", async (page) => {
  const prof = (await api(page, "GET", "/profile")).body; console.log("  hindi profile language:", prof.preferred_language);
  await page.goto("/lessons/new"); await settle(page, 800); await shot(page, "j17-hindi-new");
  console.log("  new-lesson page words:", (await page.locator("main").innerText()).replace(/\s+/g, " ").slice(0, 160));
  const r = await api(page, "POST", "/lessons", { topic: "प्रकाश संश्लेषण", entry: "diagnostic" }, { "Idempotency-Key": "x2-hi-" + Date.now() });
  const l = await poll(page, `/lessons/${r.body.lesson_id}`, (x) => x?.stage === "awaiting_diagnostic", 180000);
  const quiz = (await api(page, "GET", `/lessons/${r.body.lesson_id}/quizzes/diagnostic`)).body;
  console.log("  hindi Quick check first question:", JSON.stringify(quiz.questions?.[0]?.question), "(mock model answers in English whatever the language)");
  await page.goto(`/lessons/${r.body.lesson_id}`); await nextBtn(page).waitFor({ timeout: 60000 }); await shot(page, "j17-hindi-quickcheck");
  console.log("  UI around the card:", (await page.locator("main").innerText()).replace(/\s+/g, " ").slice(0, 200));
});
await as("google", async (page) => {
  const me = (await api(page, "GET", "/auth/me")).body; console.log("  google me:", JSON.stringify(me).slice(0, 200));
  const pw = await api(page, "POST", "/auth/login", { email: email("google"), password: "anything-at-all-123" });
  check("a Google-only account cannot sign in with a password", pw.status >= 400, String(pw.status));
});
writeResult("j17-personas", { steps });
await browser.close();
