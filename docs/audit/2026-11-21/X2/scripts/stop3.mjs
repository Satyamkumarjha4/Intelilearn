import { chromium, api, sleep, shot } from "./lib.mjs";
import { newLearner, ledger, compact } from "./flow.mjs";
const browser = await chromium.launch();
const { ctx, page, mail } = await newLearner(browser, "stop3");
const stuck = [];
for (const wait of [20, 50, 80, 110, 140, 170, 200, 230, 260, 20, 50, 80, 110, 140, 170, 200]) {
  const r = await api(page, "POST", "/lessons", { topic: `Stop3 ${wait}`, entry: "diagnostic" }, { "Idempotency-Key": `x2-s3-${wait}-${Date.now()}-${Math.random()}` });
  if (r.status !== 202) { console.log("create", r.status, JSON.stringify(r.body).slice(0, 100)); break; }
  const { lesson_id: id, run_id } = r.body;
  await sleep(wait);
  const c = await api(page, "POST", `/runs/${run_id}/cancel`);
  await sleep(4500);
  const l = (await api(page, "GET", `/lessons/${id}`)).body;
  const rt = l.stage === "failed" || l.stage === "preparing_diagnostic" ? await api(page, "POST", `/lessons/${id}/retry`, {}, { "Idempotency-Key": `x2-r-${id}` }) : { status: "-" };
  console.log(`wait=${wait} cancel=${c.status} stage=${l.stage} active=${!!l.active_run_id} retry=${rt.status}`);
  if (l.stage === "preparing_diagnostic" && !l.active_run_id) stuck.push(id);
}
console.log("stuck", stuck);
if (stuck.length) { await page.goto(`/lessons/${stuck[0]}`); await sleep(3000); await shot(page, "stop3-stuck"); console.log((await page.locator("main").innerText()).replace(/\s+/g, " ").slice(0, 400)); console.log((await page.getByRole("button").allInnerTexts()).join("|")); }
console.log(compact(ledger(mail, 3)));
await browser.close();
