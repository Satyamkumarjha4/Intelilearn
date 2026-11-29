// Continue the j2 learner: Test attempt 1 (fail) -> follow-up offer -> retest (2) -> sheet -> follow-up; ledger each step.
import { chromium, newContext, login, shot, settle, writeResult, stopTrace, dump, summarize } from "./lib.mjs";
import { ledger, compact, nextBtn, api, poll, PW, advance } from "./flow.mjs";
const [mail, id] = process.argv.slice(2);
const browser = await chromium.launch();
const ctx = await newContext(browser, { tag: "j2b", trace: true });
const page = await ctx.newPage();
await page.goto("/auth");
await api(page, "POST", "/auth/login", { email: mail, password: PW });
const steps = [];
const check = (n, pass, extra = "") => { steps.push({ n, pass, extra }); console.log(pass ? "PASS" : "FAIL", n, extra); };
const L = (label) => { const l = ledger(mail); console.log("  LEDGER", label, compact(l)); return l; };
async function takeTest(how) {
  for (let i = 0; i < 14; i++) {
    const radios = page.getByRole("radiogroup", { name: "Answers" }).getByRole("radio");
    const boxes = page.getByRole("group", { name: "Answers" }).getByRole("checkbox");
    if (await radios.count()) { const t = await radios.allInnerTexts(); const k = t.findIndex((x) => (how === "right" ? /true statement/.test(x) : /Wrong|false/.test(x))); const loc = radios.nth(k >= 0 ? k : 1); for (let j = 0; j < 10; j++) { if ((await loc.getAttribute("aria-checked")) === "true") break; await loc.click().catch(() => {}); await page.waitForTimeout(200); } }
    else if (await boxes.count()) { const t = await boxes.allInnerTexts(); const k = t.findIndex((x) => (how === "right" ? /true/.test(x) : /Wrong|false/.test(x))); await boxes.nth(k >= 0 ? k : 0).click().catch(() => {}); }
    else { await page.getByRole("textbox").first().fill("12").catch(() => {}); }
    const label = await advance(page);
    if (/hand in/i.test(label)) break;
  }
}
try {
  let g = L("start of test part");
  const bal0 = g.buckets;
  await page.goto(`/lessons/${id}?tab=test`); await settle(page, 1500);
  await page.getByRole("button", { name: /start the test/i }).click();
  await nextBtn(page).waitFor({ timeout: 60_000 });
  g = L("attempt 1 open");
  check("first Test attempt is free", g.buckets === bal0, compact(g));
  await shot(page, "j2-test-card1");
  await takeTest("wrong");
  const dlg = page.getByRole("dialog");
  await dlg.waitFor({ timeout: 8000 }).catch(() => {});
  await shot(page, "j2-test-handin");
  await dlg.getByRole("button", { name: /hand it in/i }).click().catch(() => {});
  await page.waitForTimeout(3500);
  await shot(page, "j2-test-result");
  const att = (await api(page, "GET", `/lessons/${id}/test/attempts`)).body;
  const first = (att.results ?? att)[0] ?? att;
  console.log("  attempts", JSON.stringify(att).slice(0, 600));
  g = L("attempt 1 handed in");
  check("hand-in costs nothing", g.buckets === bal0, compact(g));
  const les = (await api(page, "GET", `/lessons/${id}`)).body;
  check("lesson shows a test score after fail", les.test_status !== "not_started", JSON.stringify({ s: les.test_status, sc: les.test_score, f: les.followups }));
  // dismiss any dialog, then retest through the UI
  await page.getByRole("dialog").getByRole("button", { name: "Not now" }).click().catch(() => {});
  await page.waitForTimeout(600);
  await page.getByRole("button", { name: /try again|take it again|retake/i }).first().click();
  await page.waitForTimeout(2500);
  g = L("retest requested");
  check("retest: 2 held (balance bal0-2, one hold of 2 or already committed)", g.buckets === bal0 - 2, compact(g));
  await shot(page, "j2-retest-getting-ready");
  await nextBtn(page).waitFor({ timeout: 120_000 });
  g = L("retest ready");
  check("retest ready: 2 committed, nothing held", g.buckets === bal0 - 2 && g.held.length === 0, compact(g));
  await takeTest("right");
  await page.getByRole("dialog").getByRole("button", { name: /hand it in/i }).click().catch(() => {});
  await page.waitForTimeout(3500);
  await shot(page, "j2-retest-result");
  const att2 = (await api(page, "GET", `/lessons/${id}/test/attempts`)).body;
  console.log("  attempts2", JSON.stringify(att2).slice(0, 800));
  g = L("retest handed in");
  // sheet
  await page.getByRole("dialog").getByRole("button", { name: "Not now" }).click().catch(() => {});
  await page.goto(`/lessons/${id}?tab=sheets`); await settle(page, 1500);
  await shot(page, "j2-sheets-tab");
  const q = await api(page, "POST", "/credits/quote", { action: "sheet.generate", lesson: id, kinds: ["cheat_sheet"] });
  console.log("  quote sheet", q.status, JSON.stringify(q.body).slice(0, 300));
  const btn = page.getByRole("button", { name: /cheat sheet/i }).first();
  console.log("  sheet buttons:", (await page.getByRole("button").allInnerTexts()).join(" | ").replace(/\s+/g, " ").slice(0, 400));
  writeResult("j2b-test", { id, mail, steps });
} catch (e) {
  check("EXCEPTION", false, String(e).slice(0, 500));
  await shot(page, "j2b-exception");
}
dump(ctx, "browser-events.jsonl");
console.log(JSON.stringify(summarize(ctx)));
await stopTrace(ctx, "j2b-test");
await browser.close();
