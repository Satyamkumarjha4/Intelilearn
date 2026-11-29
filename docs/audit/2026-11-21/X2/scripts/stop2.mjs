// B3b incidental: Stop within a second of create -> lesson stuck in preparing_diagnostic, Retry 409 wrong_stage. Seen in the browser.
import { chromium, shot, fakeLlm, api, sleep } from "./lib.mjs";
import { newLearner, ledger, compact } from "./flow.mjs";
const browser = await chromium.launch();
await fakeLlm("reset");
const { ctx, page, mail } = await newLearner(browser, "stop2", { ctxOpts: { trace: true } });
for (const wait of [0, 300, 1500]) {
  const r = await api(page, "POST", "/lessons", { topic: `Stop test ${wait}`, entry: "diagnostic" }, { "Idempotency-Key": `x2-stop2-${wait}-${Date.now()}` });
  const { lesson_id: id, run_id } = r.body;
  await sleep(wait);
  const c = await api(page, "POST", `/runs/${run_id}/cancel`);
  await sleep(6000);
  const l = (await api(page, "GET", `/lessons/${id}`)).body;
  const rt = await api(page, "POST", `/lessons/${id}/retry`, {}, { "Idempotency-Key": `x2-retry-${id}` });
  console.log(`wait=${wait}ms cancel=${c.status} stage=${l.stage} active=${l.active_run_id} retry=${rt.status} ${JSON.stringify(rt.body).slice(0, 120)}`);
  if (wait === 0 || wait === 300) {
    await page.goto(`/lessons/${id}`); await sleep(3000);
    await shot(page, `stop2-wait${wait}`);
    console.log("   UI:", (await page.locator("main").innerText()).replace(/\s+/g, " ").slice(0, 300));
    console.log("   buttons:", (await page.getByRole("button").allInnerTexts()).join(" | ").replace(/\s+/g, " "));
  }
  console.log("   ", compact(ledger(mail)));
}
await ctx.tracing.stop({ path: "../traces/stop2.zip" });
await browser.close();
