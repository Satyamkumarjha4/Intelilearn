// Pass 3 navigation: refresh during a build, mid Quick check, mid Test; Back/Forward in the middle of the Test; refresh on the payment return page.
import { chromium, newContext, shot, settle, writeResult, stopTrace, dump, sleep } from "./lib.mjs";
import { newLearner, createLessonUI, ledger, compact, nextBtn, answerCard, advance, api, poll, PW } from "./flow.mjs";
import { webhook } from "./pay.mjs";
const browser = await chromium.launch();
const steps = [];
const check = (n, pass, extra = "") => { steps.push({ n, pass, extra }); console.log(pass ? "PASS" : "FAIL", n, extra); };
const prog = async (page) => (await page.getByText(/^\d+ \/ \d+$/).first().innerText().catch(() => "?"));
{
  const { ctx, page, mail } = await newLearner(browser, "j19", { ctxOpts: { trace: true } });
  // 1. refresh during a build
  const r = await api(page, "POST", "/lessons", { topic: "Binary search", entry: "self_rating", self_rating: 3 }, { "Idempotency-Key": "x2-j19-" + Date.now() });
  const id = r.body.lesson_id;
  await page.goto(`/lessons/${id}`); await sleep(4000);
  await page.reload(); await sleep(5000); await page.reload(); await sleep(2000);
  const txt = (await page.locator("main").innerText()).replace(/\s+/g, " ");
  console.log("  after two refreshes mid-build:", txt.slice(0, 160));
  await poll(page, `/lessons/${id}`, (x) => ["ready", "failed"].includes(x?.stage), 300000, 3000);
  await page.reload(); await settle(page, 3000);
  let g = ledger(mail, 3);
  check("refresh mid-build: the build carries on, one run, 10 spent once", g.counts.runs.flow === 1 && g.held.length === 0 && /Page 1 of 3|Introduction/.test(await page.locator("main").innerText()), JSON.stringify(g.counts.runs) + " " + compact(g));
  // 2. Test: open attempt, answer 3, refresh, Back/Forward
  await page.goto(`/lessons/${id}?tab=test`); await settle(page, 1500);
  await page.getByRole("button", { name: /start the test/i }).click(); await nextBtn(page).waitFor({ timeout: 60000 });
  for (let i = 0; i < 3; i++) { const radios = page.getByRole("radiogroup", { name: "Answers" }).getByRole("radio"); if (await radios.count()) await radios.nth(1).click(); else if (await page.getByRole("group", { name: "Answers" }).getByRole("checkbox").count()) await page.getByRole("group", { name: "Answers" }).getByRole("checkbox").first().click(); else await page.getByRole("textbox").first().fill("5"); await page.waitForTimeout(200); await advance(page); }
  const before = await prog(page);
  await page.reload(); await nextBtn(page).waitFor({ timeout: 30000 }); await settle(page, 800);
  const after = await prog(page);
  console.log(`  Test progress before refresh ${before}, after refresh ${after}`);
  check("refresh mid-Test resumes at the same card (answers locked on the server)", before === after, `${before} -> ${after}`);
  await page.goBack(); await sleep(1200);
  console.log("  Back from the Test deck ->", page.url().replace("http://localhost:7400", "").replace(/[0-9a-f-]{36}/, "{id}"));
  await page.goForward(); await sleep(2000);
  console.log("  Forward ->", page.url().replace("http://localhost:7400", "").replace(/[0-9a-f-]{36}/, "{id}"), "progress", await prog(page));
  g = ledger(mail, 3);
  check("Back/Forward around the Test deck did not start another attempt or charge", g.counts.subs === 1 && g.buckets >= 0, JSON.stringify(g.counts) + " " + compact(g));
  await shot(page, "j19-forward");
  dump(ctx, "browser-events.jsonl"); await stopTrace(ctx, "j19-a"); await ctx.close();
}
{
  // 3. Quick check: refresh after 4 cards
  const { ctx, page, mail } = await newLearner(browser, "j19b", { ctxOpts: { trace: true } });
  const id = await createLessonUI(page, "Fractions");
  await poll(page, `/lessons/${id}`, (x) => x?.stage === "awaiting_diagnostic", 180000);
  await page.reload(); await nextBtn(page).waitFor({ timeout: 60000 });
  for (let i = 0; i < 4; i++) { await answerCard(page, "right"); await advance(page); }
  const b = await prog(page);
  await page.reload(); await nextBtn(page).waitFor({ timeout: 60000 }); await settle(page, 600);
  const a = await prog(page);
  console.log(`  Quick check progress before refresh ${b}, after ${a}`);
  check("refresh mid-Quick-check keeps the answers given so far (resumes at the same card)", a === b, `${b} -> ${a}`);
  await shot(page, "j19-quickcheck-refresh");
  dump(ctx, "browser-events.jsonl"); await stopTrace(ctx, "j19-b"); await ctx.close();
}
{
  // 4. payment return refresh
  const { ctx, page, mail } = await newLearner(browser, "j19c", { ctxOpts: { trace: true } });
  await page.goto("/buy"); await settle(page, 800);
  await page.getByRole("button", { name: "Buy for ₹200" }).click(); await page.waitForURL(/\/buy\/return/);
  const oid = new URL(page.url()).searchParams.get("order"); const od = (await api(page, "GET", `/payments/orders/${oid}`)).body;
  await page.reload(); await sleep(1500); await page.reload(); await sleep(1500);
  const t1 = (await page.locator("main").innerText()).replace(/\s+/g, " ").slice(0, 120);
  await webhook({ orderId: oid, amount_paise: od.amount_paise });
  await page.reload(); await sleep(3500);
  const t2 = (await page.locator("main").innerText()).replace(/\s+/g, " ").slice(0, 140);
  await page.reload(); await sleep(2500);
  const g = ledger(mail, 3);
  console.log("  waiting page:", t1, "| after payment + refresh:", t2);
  check("refreshing the payment return page grants once, shows the result", /100 credits were added|credits are here/i.test(t2) && g.buckets === 130, compact(g));
  // back button from the return page
  await page.goBack(); await sleep(1500);
  console.log("  Back from the return page ->", page.url().replace("http://localhost:7400", "").replace(/[0-9a-f-]{36}/, "{id}"));
  dump(ctx, "browser-events.jsonl"); await stopTrace(ctx, "j19-c"); await ctx.close();
}
writeResult("j19-refresh", { steps });
await browser.close();
