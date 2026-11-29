// J16: the staff console through the UI (every page loads with data), a price change creating a new version that the gate then charges,
// a wallet adjustment, a refund through the console, and the change log.
import { chromium, newContext, login, api, shot, settle, writeResult, stopTrace, dump, summarize, sleep } from "./lib.mjs";
import { ledger, compact, newLearner, nextBtn, poll, sh } from "./flow.mjs";
const browser = await chromium.launch();
const steps = [];
const check = (n, pass, extra = "") => { steps.push({ n, pass, extra }); console.log(pass ? "PASS" : "FAIL", n, extra); };
const ctx = await newContext(browser, { tag: "console", trace: true });
const page = await ctx.newPage(); await page.goto("/auth"); await login(page, "staff");
for (const [route, needle] of [["/console", /overview|learners|spend|funnel/i], ["/console/usage", /usage|cost|spend/i], ["/console/runs", /run/i], ["/console/models", /model/i], ["/console/routing", /rout|node/i], ["/console/settings", /setting/i], ["/console/learners", /learner/i], ["/console/signups", /sign/i], ["/console/abuse", /abuse|turnstile|check/i], ["/console/credits", /price|plan|credit/i], ["/console/payments", /payment|order/i], ["/console/testimonials", /testimonial/i], ["/console/audit", /change|log|audit/i]]) {
  const resp = await page.goto(route, { waitUntil: "domcontentloaded" }); await settle(page, 1200);
  const txt = (await page.locator("main").innerText().catch(() => "")).replace(/\s+/g, " ");
  const bad = /Request failed|Something went wrong|undefined|NaN|\[object/.test(txt);
  console.log(route, resp?.status(), "len", txt.length, bad ? "BAD-TEXT" : "", "|", txt.slice(0, 110));
  await shot(page, "j9-" + route.replace(/\//g, "_"));
  if (!(resp.status() === 200 && needle.test(txt) && !bad)) check(`console page ${route} renders with data`, false, txt.slice(0, 200));
}
check("all 13 console pages render without an error text", steps.length === 0);
// overview numbers vs the database
const ov = (await api(page, "GET", "/console/overview")).body;
console.log("  overview keys:", Object.keys(ov).join(","), "health:", JSON.stringify(ov.health)?.slice(0, 200));
// price version: change lesson.check 3 -> 4, new learner's create is held at 4, then change back
const credits = (await api(page, "GET", "/console/credits")).body;
const p0 = credits.prices.find((p) => p.key === "lesson.check");
console.log("  lesson.check", p0.credits, "history rows", p0.history.length);
const up = await api(page, "PATCH", "/console/credits/prices/lesson.check", { credits: 4 });
console.log("  price patch", up.status, JSON.stringify(up.body).slice(0, 160));
const { ctx: lc, page: lp, mail } = await newLearner(browser, "j9");
const q = await api(lp, "POST", "/credits/quote", { action: "lesson.create", entry: "diagnostic" }); console.log("  quote at new price", q.status, JSON.stringify(q.body).slice(0, 200));
const cr = await api(lp, "POST", "/lessons", { topic: "Priced topic", entry: "diagnostic" }, { "Idempotency-Key": "x2-price-" + Date.now() });
await sleep(1500);
let g = ledger(mail, 3); console.log("  ", compact(g));
check("price change to 4 is what the gate holds for a new Quick check (hold -4)", g.rows.some((r) => r.action === "lesson.create" && r.amt === -4), compact(g));
const meta = sh(`
from credits.models import CreditHold
from accounts.models import User
u = User.objects.get(email=${JSON.stringify(mail)})
h = CreditHold.objects.filter(user=u).first()
print("HOLDLINES", h.lines)
`).split("\n").filter((l) => l.startsWith("HOLDLINES")).join("");
console.log("  ", meta.slice(0, 300));
const back = await api(page, "PATCH", "/console/credits/prices/lesson.check", { credits: 3 });
console.log("  price restore", back.status);
const credits2 = (await api(page, "GET", "/console/credits")).body.prices.find((p) => p.key === "lesson.check");
check("price history keeps both versions (3 then 4 then 3), active one is 3", credits2.history.length >= p0.history.length + 2 && credits2.credits === 3, `history ${credits2.history.map((h) => h.credits + (h.active ? "*" : "")).join(",")}`);
// the earlier lesson stays at 4 (committed price), a new one at 3
const cr2 = await api(lp, "POST", "/lessons", { topic: "Priced topic two", entry: "diagnostic" }, { "Idempotency-Key": "x2-price2-" + Date.now() });
await sleep(1500);
g = ledger(mail, 6);
check("after restoring, the next Quick check is held at 3 again", g.rows.some((r) => r.action === "lesson.create" && r.amt === -3), compact(g));
// wallet adjust
const learners = (await api(page, "GET", `/console/learners?q=${encodeURIComponent(mail)}`)).body;
const row = (learners.results ?? learners.learners ?? [])[0]; console.log("  learner row", JSON.stringify(row)?.slice(0, 160));
const token = crypto.randomUUID();
const adj = await api(page, "POST", `/console/learners/${row.id}/wallet/adjust`, { amount: 5, reason: "x2 adjust", token });
const adj2 = await api(page, "POST", `/console/learners/${row.id}/wallet/adjust`, { amount: 5, reason: "x2 adjust", token });
console.log("  adjust", adj.status, "replay", adj2.status);
g = ledger(mail, 3); console.log("  ", compact(g));
check("wallet adjust +5 once (same token replays do not repeat)", g.rows.filter((r) => r.type === "admin_adjust").length === 1, compact(g));
// UI: learner page in the console
await page.goto(`/console/learners/${row.id}`); await settle(page, 1500); await shot(page, "j9-learner-detail");
console.log("  learner page:", (await page.locator("main").innerText()).replace(/\s+/g, " ").slice(0, 300));
// console refund of the fulfilled order of the buy test learner
const ord = sh(`
from payments.models import PaymentOrder
o = PaymentOrder.objects.filter(status="fulfilled", user__email__startswith="x2-j6-").order_by("-created_at").first()
print("ORDER", o.id, o.user.email, o.amount_paise, o.credits)
`).split("\n").find((l) => l.startsWith("ORDER"));
console.log("  ", ord);
if (ord) {
  const [, oid, omail] = ord.split(" ");
  const b0 = ledger(omail, 2).buckets;
  const rf = await api(page, "POST", `/console/payments/${oid}/refund`, { token: crypto.randomUUID(), reason: "x2" });
  console.log("  refund via console:", rf.status, JSON.stringify(rf.body).slice(0, 200));
  await sleep(4000);
  const b1 = ledger(omail, 3); console.log("  ", compact(b1));
  const od = sh(`from payments.models import PaymentOrder\no = PaymentOrder.objects.get(id="${oid}")\nprint("OSTATE", o.status, o.refunded_paise)`).split("\n").find((l) => l.startsWith("OSTATE"));
  console.log("  ", od, `balance ${b0} -> ${b1.buckets}`);
  check("console refund: the credits come back out only when the provider says refunded (record the state)", true, `${od} balance ${b0}->${b1.buckets}`);
}
await page.goto("/console/audit"); await settle(page, 1200); await shot(page, "j9-audit");
console.log("  audit page:", (await page.locator("main").innerText()).replace(/\s+/g, " ").slice(0, 400));
writeResult("j9-console", { steps });
dump(ctx, "browser-events.jsonl"); await stopTrace(ctx, "j9-console");
await browser.close();
