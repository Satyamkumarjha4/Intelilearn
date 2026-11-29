// Payment edge cases: underpaid, bad signature, refund event, double-click on Buy, abandoned checkouts (F2f-007 / B2b-002).
import { chromium, shot, settle, writeResult, stopTrace, dump, summarize } from "./lib.mjs";
import { newLearner, ledger, compact, api, sleep, sh } from "./flow.mjs";
import { webhook } from "./pay.mjs";
const browser = await chromium.launch();
const steps = [];
const check = (n, pass, extra = "") => { steps.push({ n, pass, extra }); console.log(pass ? "PASS" : "FAIL", n, extra); };
{
  const { ctx, page, mail } = await newLearner(browser, "j6b", { ctxOpts: { trace: true } });
  const L = (label) => { const l = ledger(mail); console.log("  LEDGER", label, compact(l)); return l; };
  const b0 = L("start").buckets;
  const o2 = await api(page, "POST", "/payments/orders", { plan: "one_time", credits: 50, gateway: "fake" }, { "Idempotency-Key": "x2-o2-" + Date.now() });
  check("order via API 201", o2.status === 201, JSON.stringify(o2.body).slice(0, 160));
  const w4 = await webhook({ orderId: o2.body.id, amount_paise: 100 });
  await sleep(1500);
  let g = L("underpaid webhook"); check("webhook with a smaller amount than the order does not grant", g.buckets === b0, w4.status + " " + w4.text + " " + compact(g));
  const od = (await api(page, "GET", `/payments/orders/${o2.body.id}`)).body; console.log("  order after underpaid:", od.status);
  const bad = await fetch(`http://localhost:7400/api/payments/webhooks/fake`, { method: "POST", body: "{}", headers: { "Content-Type": "application/json", "X-Fake-Signature": "00" } });
  check("bad signature rejected (4xx)", bad.status >= 400 && bad.status < 500, String(bad.status));
  // pay properly then refund event
  const w5 = await webhook({ orderId: o2.body.id, amount_paise: o2.body.amount_paise });
  await sleep(2000);
  g = L("paid 50"); check("50 credits granted", g.buckets === b0 + 50, compact(g));
  const w6 = await webhook({ orderId: o2.body.id, amount_paise: o2.body.amount_paise, kind: "refunded" });
  await sleep(3000);
  g = L("refund event"); console.log("  refund webhook", w6.status, w6.text);
  check("provider refund event takes the 50 back (balance = start)", g.buckets === b0, compact(g));
  const od2 = (await api(page, "GET", `/payments/orders/${o2.body.id}`)).body; console.log("  order after refund:", JSON.stringify(od2).slice(0, 300));
  // refund after spending: spend credits first, then refund a new order
  const o3 = await api(page, "POST", "/payments/orders", { plan: "one_time", credits: 10, gateway: "fake" }, { "Idempotency-Key": "x2-o3-" + Date.now() });
  await webhook({ orderId: o3.body.id, amount_paise: o3.body.amount_paise }); await sleep(1500);
  g = L("paid 10");
  await ctx.close();
}
{
  console.log("== double click on Buy, then abandoned checkouts");
  const { ctx, page, mail } = await newLearner(browser, "j6c", { ctxOpts: { trace: true } });
  const orders = [];
  page.on("response", async (r) => { if (/\/api\/payments\/orders$/.test(r.url()) && r.request().method() === "POST") orders.push({ s: r.status(), k: r.request().headers()["idempotency-key"] }); });
  await page.goto("/buy"); await settle(page, 1000);
  const btn = page.getByRole("button", { name: "Buy for ₹200" });
  await btn.dblclick();
  await page.waitForTimeout(3000);
  console.log("  after double-click: url", page.url().replace("http://localhost:7400", ""), "orders posted:", JSON.stringify(orders));
  check("double-click on Buy posts one order", orders.length === 1, JSON.stringify(orders));
  // go back and buy 3 more different abandoned
  const results = [];
  for (const [i, amt] of [50, 100, 500, 200].entries()) {
    await page.goto("/buy"); await settle(page, 800);
    const r0 = orders.length;
    await page.getByRole("button", { name: String(amt), exact: true }).click().catch(() => {});
    await page.getByRole("button", { name: /^Buy for ₹/ }).first().click();
    await page.waitForTimeout(2500);
    const txt = (await page.locator("main").innerText()).replace(/\s+/g, " ");
    results.push({ i, amt, posted: orders.slice(r0).map((o) => o.s), url: page.url().replace("http://localhost:7400", ""), err: /still being confirmed|too many|wait/i.test(txt) ? txt.match(/You have payments[^.]*\./)?.[0] ?? "message" : "" });
  }
  console.log("  abandon attempts:", JSON.stringify(results, null, 1));
  await shot(page, "j6c-too-many-pending");
  const dbq = sh(`
from payments.models import PaymentOrder
from accounts.models import User
u = User.objects.get(email=${JSON.stringify(mail)})
print("PENDING-ORDERS", PaymentOrder.objects.filter(user=u).values_list("status", flat=True).__len__(), list(PaymentOrder.objects.filter(user=u).values_list("status", "created_at", "amount_paise")))
`);
  console.log(dbq.split("\n").filter((l) => l.startsWith("PENDING")).join("\n"));
  check("F2f-007/B2b-002: an abandoned checkout cannot be cleared by the learner (4th order refused 409)", results.some((r) => r.posted.includes(409)), JSON.stringify(results.map((r) => r.posted)));
  const g = ledger(mail); console.log("  ", compact(g));
  await ctx.close();
}
writeResult("j6b", { steps });
await browser.close();
