// Pass 3: two tabs of the same learner: (A) spending the last 3 credits twice, (B) the same Quick check answered from both,
// (C) the same Test attempt answered differently in both, (D) buying while a lesson builds.
import { chromium, shot, settle, writeResult, stopTrace, dump, summarize, fakeLlm } from "./lib.mjs";
import { newLearner, ledger, compact, nextBtn, topUp, sh, api, poll, sleep, createLessonUI } from "./flow.mjs";
import { webhook } from "./pay.mjs";
const which = process.argv[2] ?? "ABCD";
const browser = await chromium.launch();
const steps = [];
const check = (n, pass, extra = "") => { steps.push({ n, pass, extra }); console.log(pass ? "PASS" : "FAIL", n, extra); };
const setBalance = (mail, target) => sh(`
from accounts.models import User
from credits.ledger import Ledger
import uuid
u = User.objects.get(email=${JSON.stringify(mail)})
l = Ledger(); cur = l.balance(u)
if cur != ${target}: l.adjust(u, ${target} - cur, "x2-" + uuid.uuid4().hex, reason="x2 set balance", actor="x2")
print("SET")
`);
if (which.includes("A")) {
  console.log("== A: the last 3 credits, two tabs");
  const { ctx, page, mail } = await newLearner(browser, "j10a", { ctxOpts: { trace: true } });
  setBalance(mail, 3);
  const p2 = await ctx.newPage();
  for (const [p, t] of [[page, "Alpha topic"], [p2, "Beta topic"]]) { await p.goto("/lessons/new"); await p.locator("#topic").fill(t); }
  const res = [];
  for (const p of [page, p2]) p.on("response", (r) => { if (/\/api\/lessons$/.test(r.url()) && r.request().method() === "POST") res.push(r.status()); });
  await Promise.all([page.locator("form button[type=submit]").click(), p2.locator("form button[type=submit]").click()]);
  await sleep(4000);
  const g = ledger(mail, 6);
  check("two tabs, 3 credits: exactly one lesson is made, the other is refused with 402", g.counts.lessons === 1 && res.sort().join() === "202,402", JSON.stringify(res) + " " + JSON.stringify(g.counts) + " " + compact(g));
  await shot(p2, "j10a-tab2"); await shot(page, "j10a-tab1");
  console.log("  tab2 text:", (await p2.locator("body").innerText()).replace(/\s+/g, " ").slice(0, 250));
  dump(ctx, "browser-events.jsonl"); await stopTrace(ctx, "j10-A"); await ctx.close();
}
if (which.includes("B")) {
  console.log("== B: the same Quick check answered from two tabs");
  const { ctx, page, mail } = await newLearner(browser, "j10b", { ctxOpts: { trace: true } });
  const id = await createLessonUI(page, "Fractions");
  await poll(page, `/lessons/${id}`, (x) => x?.stage === "awaiting_diagnostic", 180_000);
  const p2 = await ctx.newPage();
  await page.goto(`/lessons/${id}`); await p2.goto(`/lessons/${id}`);
  const quiz = (await api(page, "GET", `/lessons/${id}/quizzes/diagnostic`)).body;
  const ids = quiz.questions.map((q) => q.id);
  const rightAnswers = Object.fromEntries(ids.map((q, i) => [q, i % 4]));
  const dk = Object.fromEntries(ids.map((q) => [q, 3]));
  const [r1, r2] = await Promise.all([
    api(page, "POST", `/lessons/${id}/quizzes/diagnostic/attempt`, { answers: rightAnswers }),
    api(p2, "POST", `/lessons/${id}/quizzes/diagnostic/attempt`, { answers: dk }),
  ]);
  console.log("  submits:", r1.status, JSON.stringify(r1.body).slice(0, 100), "|", r2.status, JSON.stringify(r2.body).slice(0, 100));
  await sleep(4000);
  const g = ledger(mail, 6);
  check("same Quick check from two tabs: one attempt wins, the other is refused (409), 7 held once", [r1.status, r2.status].filter((s) => s < 300).length === 1 && (g.held.length <= 1), `${r1.status}/${r2.status} ${compact(g)}`);
  const l = (await api(page, "GET", `/lessons/${id}`)).body;
  console.log("  lesson", l.stage, JSON.stringify(l.results?.diagnostic)?.slice(0, 100));
  dump(ctx, "browser-events.jsonl"); await stopTrace(ctx, "j10-B"); await ctx.close();
}
if (which.includes("C")) {
  console.log("== C: the same Test attempt in two tabs");
  const mail = process.argv[3], lid = process.argv[4];
  const { PW } = await import("./flow.mjs");
  const { newContext } = await import("./lib.mjs");
  const ctx = await newContext(browser, { tag: "j10c" });
  const page = await ctx.newPage(); await page.goto("/auth"); await api(page, "POST", "/auth/login", { email: mail, password: PW });
  const p2 = await ctx.newPage(); await p2.goto("/auth");
  let a = await api(page, "POST", `/lessons/${lid}/test/attempts`, {}, { "Idempotency-Key": "x2-c-" + Date.now() });
  console.log("  start attempt", a.status, JSON.stringify(a.body).slice(0, 150));
  const open = await poll(page, `/lessons/${lid}/test`, (x) => x?.questions?.length > 0, 90_000, 1500);
  const atts = (await api(page, "GET", `/lessons/${lid}/test/attempts`)).body.attempts;
  const aid = atts.find((x) => x.status === "in_progress").id;
  console.log("  open attempt", aid, "question keys", Object.keys(open.questions[0]).join(","));
  const q0 = open.questions[0].id;
  const [s1, s2] = await Promise.all([
    api(page, "PUT", `/lessons/${lid}/test/attempts/${aid}/answers/${q0}`, { answer: 0 }),
    api(p2, "PUT", `/lessons/${lid}/test/attempts/${aid}/answers/${q0}`, { answer: 1 }),
  ]);
  console.log("  parallel answers to Q1:", s1.status, JSON.stringify(s1.body).slice(0, 80), "|", s2.status, JSON.stringify(s2.body).slice(0, 80));
  const s3 = await api(p2, "PUT", `/lessons/${lid}/test/attempts/${aid}/answers/${q0}`, { answer: 2 });
  check("a locked answer cannot be changed from the other tab (409 locked)", s3.status === 409, String(s3.status) + " " + JSON.stringify(s3.body).slice(0, 80));
  const [h1, h2] = await Promise.all([
    api(page, "POST", `/lessons/${lid}/test/attempts/${aid}/submit`, {}),
    api(p2, "POST", `/lessons/${lid}/test/attempts/${aid}/submit`, {}),
  ]);
  console.log("  parallel submits:", h1.status, JSON.stringify(h1.body).slice(0, 120), "|", h2.status, JSON.stringify(h2.body).slice(0, 120));
  check("two parallel submits of one attempt: one grades, the other is refused or returns the same result", [h1.status, h2.status].filter((s) => s === 200).length >= 1 && [h1.status, h2.status].every((s) => s < 500), `${h1.status}/${h2.status}`);
  await ctx.close();
}
if (which.includes("D")) {
  console.log("== D: buying while a lesson builds");
  const { webhook: wh } = await import("./pay.mjs");
  const { ctx, page, mail } = await newLearner(browser, "j10d", { ctxOpts: { trace: true } });
  await fakeLlm("reset");
  await fakeLlm("fail", { mode: "timeout", schema: "LessonPlan", times: 1, delay_s: 25 });
  const r = await api(page, "POST", "/lessons", { topic: "Binary search", entry: "self_rating", self_rating: 3 }, { "Idempotency-Key": "x2-d-" + Date.now() });
  await sleep(4000);
  let g = ledger(mail, 3); console.log("  during build", compact(g));
  const p2 = await ctx.newPage(); await p2.goto("/buy"); await settle(p2, 800);
  await p2.getByRole("button", { name: "Buy for ₹200" }).click();
  await p2.waitForURL(/\/buy\/return/); const oid = new URL(p2.url()).searchParams.get("order");
  const od = (await api(p2, "GET", `/payments/orders/${oid}`)).body;
  await wh({ orderId: oid, amount_paise: od.amount_paise });
  await sleep(3000);
  g = ledger(mail, 4); console.log("  after the grant", compact(g));
  const l = await poll(page, `/lessons/${r.body.lesson_id}`, (x) => ["ready", "failed"].includes(x?.stage), 300_000, 3000);
  g = ledger(mail, 6);
  check("buying while a lesson builds: grant +100 lands, hold 10 committed once, balance 30-10+100 (+1 daily)", l.stage === "ready" && g.consistent && g.buckets >= 120 && g.held.length === 0, compact(g));
  await fakeLlm("reset");
  dump(ctx, "browser-events.jsonl"); await stopTrace(ctx, "j10-D"); await ctx.close();
}
writeResult("j10-twotabs-" + which, { steps });
await browser.close();
