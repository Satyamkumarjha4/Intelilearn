import { chromium, newContext, login, api, shot, settle, writeResult, sleep } from "./lib.mjs";
import { ledger, compact, sh } from "./flow.mjs";
const browser = await chromium.launch();
const ctx = await newContext(browser, { tag: "console2" });
const page = await ctx.newPage(); await page.goto("/auth"); await login(page, "staff");
const ord = sh(`
from payments.models import PaymentOrder
o = PaymentOrder.objects.filter(status="fulfilled", user__email__startswith="x2-j6-").order_by("-created_at").first()
print("ORDER", o.id, o.user.email, o.amount_paise)
`).split("\n").find((l) => l.startsWith("ORDER"));
console.log(ord);
const [, oid, omail] = ord.split(" ");
const b0 = ledger(omail, 2).buckets;
const rf = await api(page, "POST", `/console/payments/${oid}/refund`, { token: crypto.randomUUID(), reason: "x2" });
console.log("refund via console:", rf.status, JSON.stringify(rf.body).slice(0, 300));
for (const s of [3, 8, 20]) {
  await sleep(s * 1000);
  const od = sh(`from payments.models import PaymentOrder\no = PaymentOrder.objects.get(id="${oid}")\nprint("OSTATE", o.status, o.refunded_paise)`).split("\n").find((l) => l.startsWith("OSTATE"));
  console.log(`  +${s}s`, od, "balance", b0, "->", ledger(omail, 2).buckets);
}
console.log(compact(ledger(omail, 4)));
await page.goto("/console/payments"); await settle(page, 1500); await shot(page, "j9-payments-after-refund");
console.log((await page.locator("main").innerText()).replace(/\s+/g, " ").slice(0, 700));
await browser.close();
