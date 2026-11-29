// Pass 3 mobile: the main journey at 360x800 with touch (taps): sign-in, new lesson, Quick check, lesson, Test, result, quiz list, wallet, buy.
import { chromium, newContext, api, outboxCode, shot, settle, writeResult, stopTrace, dump, summarize, sleep } from "./lib.mjs";
import { ledger, compact, nextBtn, poll, PW, stamp } from "./flow.mjs";
const browser = await chromium.launch();
const ctx = await newContext(browser, { tag: "mobile", mobile: true, trace: true });
const page = await ctx.newPage();
const steps = [];
const check = (n, pass, extra = "") => { steps.push({ n, pass, extra }); console.log(pass ? "PASS" : "FAIL", n, extra); };
const over = async (label) => {
  const o = await page.evaluate(() => {
    const vw = document.documentElement.clientWidth; const bad = [];
    for (const el of document.querySelectorAll("body *")) { const r = el.getBoundingClientRect(); if (r.right > vw + 1 && r.width > 0 && getComputedStyle(el).position !== "fixed") { let p = el.parentElement, clipped = false; while (p) { if (/(hidden|auto|scroll|clip)/.test(getComputedStyle(p).overflowX)) { clipped = true; break; } p = p.parentElement; } if (!clipped) bad.push(el.tagName.toLowerCase() + "." + String(el.className?.baseVal ?? el.className).slice(0, 40)); } if (bad.length > 3) break; }
    return { sw: document.documentElement.scrollWidth, cw: vw, bad };
  });
  const ok = o.sw - o.cw <= 1;
  console.log(`  [${label}] scrollWidth ${o.sw} / ${o.cw}${ok ? "" : " OVERFLOW " + o.bad.join(",")}`);
  if (!ok) steps.push({ n: "overflow at 360: " + label, pass: false, extra: o.bad.join(",") });
  return ok;
};
const mail = `x2-mob-${stamp()}@example.test`;
await page.goto("/auth"); await settle(page, 500); await over("auth");
await page.getByRole("tab", { name: /create/i }).tap();
await page.locator("#name").fill("Mobile Learner"); await page.locator("#email").fill(mail); await page.locator("#password").fill(PW);
await page.locator('input[name="accept_terms"]').check();
await over("auth register filled"); await shot(page, "j15-register");
await page.locator("form button[type=submit]").tap();
await page.waitForURL(/\/auth\/verify/);
const code = await outboxCode(page, mail, "signup_code");
await page.locator('input[autocomplete="one-time-code"]').fill(code);
await page.waitForURL(/\/onboarding/, { timeout: 20000 }); await settle(page, 800); await over("onboarding1"); await shot(page, "j15-onboarding");
await api(page, "PUT", "/profile", { education_level: "school", grade_or_year: "7", field_of_study: "", learning_preference: "mixed", goal: "exam_prep", preferred_language: "en", notes: "" });
await page.goto("/lessons/new"); await settle(page, 600); await over("lessons/new"); await shot(page, "j15-new-lesson");
await page.locator("#topic").fill("Photosynthesis");
await page.locator("form button[type=submit]:not([disabled])").waitFor();
await page.locator("form button[type=submit]").tap();
await page.waitForURL(/\/lessons\/[0-9a-f-]{36}/); const id = /\/lessons\/([0-9a-f-]{36})/.exec(page.url())[1];
await settle(page, 300); await over("preparing"); await shot(page, "j15-preparing");
await poll(page, `/lessons/${id}`, (x) => x?.stage === "awaiting_diagnostic", 180000);
await page.reload(); await nextBtn(page).waitFor({ timeout: 60000 }); await settle(page, 500); await over("quick check card"); await shot(page, "j15-quickcheck");
for (let i = 0; i < 10; i++) {
  await page.getByRole("radiogroup", { name: "Answers" }).getByRole("radio").first().tap();
  await page.waitForTimeout(200);
  const label = await nextBtn(page).innerText();
  if (i === 4) await over("quick check card 5");
  await nextBtn(page).tap(); await page.waitForTimeout(450);
  if (/finish/i.test(label)) break;
}
await poll(page, `/lessons/${id}`, (x) => ["ready", "failed", "awaiting_prerequisite", "awaiting_choice"].includes(x?.stage), 600000, 3000);
let l = (await api(page, "GET", `/lessons/${id}`)).body;
console.log("  stage after quick check:", l.stage);
if (l.stage === "generating_lesson") { await page.reload(); await settle(page, 800); await over("building"); await shot(page, "j15-building"); }
await poll(page, `/lessons/${id}`, (x) => ["ready", "failed"].includes(x?.stage), 600000, 3000);
await page.goto(`/lessons/${id}?tab=lesson`); await settle(page, 3500); await over("lesson ready"); await shot(page, "j15-lesson");
const fr = page.frameLocator("iframe").first();
console.log("  lesson iframe present:", await page.locator("iframe").count(), "iframe height:", await page.locator("iframe").first().evaluate((e) => e.getBoundingClientRect().height).catch(() => "?"));
await page.goto(`/lessons/${id}?tab=test`); await settle(page, 1200); await over("test tab"); await shot(page, "j15-test");
await page.getByRole("button", { name: /start the test/i }).tap(); await nextBtn(page).waitFor({ timeout: 60000 }); await over("test card"); await shot(page, "j15-test-card");
for (let i = 0; i < 14; i++) {
  const radios = page.getByRole("radiogroup", { name: "Answers" }).getByRole("radio"); const boxes = page.getByRole("group", { name: "Answers" }).getByRole("checkbox");
  if (await radios.count()) await radios.nth(1).tap().catch(() => {}); else if (await boxes.count()) await boxes.first().tap().catch(() => {}); else { const tb = page.getByRole("textbox").first(); await tb.fill("12").catch(() => {}); if (i < 3) await over("numeric card"); }
  await page.waitForTimeout(150); const label = await nextBtn(page).innerText(); await nextBtn(page).tap(); await page.waitForTimeout(450); if (/hand in/i.test(label)) break;
}
await over("hand-in dialog"); await shot(page, "j15-handin");
await page.getByRole("dialog").getByRole("button", { name: /hand it in/i }).tap(); await page.waitForTimeout(3500);
await over("result dialog"); await shot(page, "j15-result-dialog");
await page.getByRole("dialog").getByRole("button", { name: "Not now" }).tap().catch(() => {}); await page.waitForTimeout(800);
await over("result"); await shot(page, "j15-result", { full: true });
for (const route of ["/lessons", "/quizzes", "/quizzes/new", "/wallet", "/wallet/history", "/streak", "/buy", "/profile"]) { await page.goto(route); await settle(page, 700); await over(route); await shot(page, "j15" + route.replace(/\//g, "_")); }
const g = ledger(mail, 4); console.log(compact(g));
check("mobile journey completes by touch (ledger consistent)", g.consistent);
const hdr = await page.evaluate(() => { const h = document.querySelector("header"); return h ? { sw: h.scrollWidth, cw: h.clientWidth } : null; });
console.log("  header", JSON.stringify(hdr));
writeResult("j15-mobile", { steps });
dump(ctx, "browser-events.jsonl"); await stopTrace(ctx, "j15-mobile");
await browser.close();
