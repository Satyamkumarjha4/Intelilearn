// J13: buy credits through the UI with the fake gateway: order -> return page -> signed webhook -> grant; replay; double-click; abandoned checkouts.
import { chromium, shot, settle, writeResult, stopTrace, dump, summarize } from "./lib.mjs";
import { newLearner, ledger, compact, api, sleep } from "./flow.mjs";
import { webhook } from "./pay.mjs";
const browser = await chromium.launch();
const { ctx, page, mail } = await newLearner(browser, "j6", { ctxOpts: { trace: true } });
const steps = [];
const check = (n, pass, extra = "") => { steps.push({ n, pass, extra }); console.log(pass ? "PASS" : "FAIL", n, extra); };
const L = (label) => { const l = ledger(mail); console.log("  LEDGER", label, compact(l)); return l; };
const orders = [];
page.on("response", async (r) => { if (/\/api\/payments\/orders$/.test(r.url()) && r.request().method() === "POST") orders.push({ status: r.status(), body: await r.json().catch(() => null), key: r.request().headers()["idempotency-key"] }); });
try {
  const b0 = L("start").buckets;
  await page.goto("/buy"); await settle(page, 1000);
  await page.getByRole("button", { name: "Buy for ₹200" }).click();
  await page.waitForURL(/\/buy\/return/, { timeout: 15000 });
  await settle(page, 1500);
  await shot(page, "j6-return-waiting");
  console.log("  return page:", (await page.locator("main").innerText()).replace(/\s+/g, " ").slice(0, 300));
  const oid = new URL(page.url()).searchParams.get("order");
  const od = (await api(page, "GET", `/payments/orders/${oid}`)).body;
  console.log("  order:", JSON.stringify(od).slice(0, 400));
  const o = { status: orders[0]?.status, key: orders[0]?.key, body: od };
  check("order created (201) with an idempotency key", o.status === 201 && !!o.key, JSON.stringify({ s: o.status, amt: od?.amount_paise, state: od?.state ?? od?.status }));
  let g = L("order created, unpaid"); check("no credits before the provider says paid", g.buckets === b0);
  const w = await webhook({ orderId: o.body.id, amount_paise: o.body.amount_paise });
  check("signed webhook accepted (200)", w.status === 200, w.status + " " + w.text);
  await sleep(6000);
  await shot(page, "j6-return-paid");
  console.log("  return page after pay:", (await page.locator("main").innerText()).replace(/\s+/g, " ").slice(0, 300));
  g = L("after webhook"); check("100 credits granted exactly once (+100)", g.buckets === b0 + 100, compact(g));
  // replay of the same event id
  const w2 = await webhook({ id: JSON.parse(w.body).id, orderId: o.body.id, amount_paise: o.body.amount_paise });
  await sleep(1000);
  g = L("after replay of the same event"); check("replayed webhook grants nothing more", g.buckets === b0 + 100, w2.status + " " + compact(g));
  // a second succeeded event with a new id for the same order
  const w3 = await webhook({ orderId: o.body.id, amount_paise: o.body.amount_paise });
  await sleep(1000);
  g = L("after a second 'succeeded' with a new event id"); check("a second succeeded event for a fulfilled order grants nothing", g.buckets === b0 + 100, w3.status + " " + compact(g));
  // wrong amount
  const o2 = await api(page, "POST", "/payments/orders", { credits: 50, gateway: "fake" }, { "Idempotency-Key": "x2-o2-" + Date.now() });
  console.log("  order2", o2.status, JSON.stringify(o2.body).slice(0, 200));
  const w4 = await webhook({ orderId: o2.body.id, amount_paise: 100 });
  await sleep(1500);
  g = L("underpaid webhook"); check("webhook with a smaller amount does not grant", g.buckets === b0 + 100, w4.status + " " + w4.text + " " + compact(g));
  // bad signature
  const bad = await fetch(`http://localhost:7400/api/payments/webhooks/fake`, { method: "POST", body: "{}", headers: { "Content-Type": "application/json", "X-Fake-Signature": "00" } });
  check("bad signature rejected (4xx)", bad.status >= 400 && bad.status < 500, String(bad.status));
  // refund by webhook
  writeResult("j6-buy", { mail, steps });
} catch (e) {
  check("EXCEPTION", false, String(e).slice(0, 500));
  await shot(page, "j6-exception");
}
dump(ctx, "browser-events.jsonl");
console.log(JSON.stringify(summarize(ctx)));
await stopTrace(ctx, "j6-buy");
console.log("MAIL", mail);
await browser.close();
