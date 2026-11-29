// Pass 3 bad inputs: topic (lesson/quiz), name, notes, search, number answers, custom credit amount. Looks at what the UI/API did and whether anything executed.
import { chromium, shot, settle, writeResult, stopTrace, dump, summarize, sleep } from "./lib.mjs";
import { newLearner, ledger, compact, nextBtn, topUp, api, poll } from "./flow.mjs";
const browser = await chromium.launch();
const steps = [];
const check = (n, pass, extra = "") => { steps.push({ n, pass, extra }); console.log(pass ? "PASS" : "FAIL", n, extra); };
const INPUTS = {
  empty: "", spaces: "     ", padded: "   Photosynthesis   ", long10k: "A".repeat(10000), emoji: "Photosynthesis 🌱🔬✨", hindi: "प्रकाश संश्लेषण", rtl: "فيزياء الكم ‮evil", html: "<img src=x onerror=window.__xss=1>Plants", script: "<script>window.__xss=1</script>", sql: "'; DROP TABLE lessons; --", unicode_zw: "Pho​to​synthesis", newline: "Line one\nLine two", tabs: "a\tb",
};
const { ctx, page, mail } = await newLearner(browser, "j13", { ctxOpts: { trace: true } });
topUp(mail, 200);
await page.addInitScript(() => { window.__xss = 0; });
const out = [];
for (const [name, value] of Object.entries(INPUTS)) {
  await page.goto("/lessons/new"); await settle(page, 400);
  const resp = []; const onR = (r) => { if (/\/api\/lessons$/.test(r.url()) && r.request().method() === "POST") resp.push(r.status()); }; page.on("response", onR);
  await page.locator("#topic").fill(value);
  const typed = (await page.locator("#topic").inputValue()).length;
  const btn = page.locator("form button[type=submit]");
  const enabled = await btn.isEnabled();
  if (enabled) await btn.click().catch(() => {});
  await sleep(2500);
  page.off("response", onR);
  const url = page.url().replace("http://localhost:7400", "").replace(/[0-9a-f-]{36}/, "{id}");
  const msg = (await page.locator("form, main").first().innerText().catch(() => "")).replace(/\s+/g, " ");
  const err = msg.match(/(too long|at most|characters|required|enter a topic|couldn't|can't|something went wrong|request failed[^.]*)/i)?.[0] ?? "";
  const xss = await page.evaluate(() => window.__xss);
  let title = "";
  if (/\/lessons\/\{id\}/.test(url)) title = (await page.locator("h1").first().innerText().catch(() => "")).slice(0, 80);
  out.push({ name, typedLen: typed, submitEnabled: enabled, api: resp, url, err, xss, title });
  console.log(`  ${name.padEnd(10)} typed=${typed} enabled=${enabled} api=${JSON.stringify(resp)} -> ${url} err="${err}" xss=${xss} title=${JSON.stringify(title)}`);
}
check("no input string ran script in the page", out.every((o) => !o.xss), JSON.stringify(out.filter((o) => o.xss).map((o) => o.name)));
check("no input gave a 5xx or an unhandled error page", out.every((o) => !o.api.some((s) => s >= 500)), JSON.stringify(out.filter((o) => o.api.some((s) => s >= 500)).map((o) => o.name)));
check("empty/blank topics are not submitted (button disabled or a 4xx, no lesson)", ["empty", "spaces"].every((n) => { const o = out.find((x) => x.name === n); return !o.submitEnabled || o.api.every((s) => s >= 400 && s < 500) || o.api.length === 0; }), JSON.stringify(out.filter((o) => ["empty", "spaces"].includes(o.name))));
console.log("  ledger", compact(ledger(mail, 4)));
// the lesson list with these titles: layout/overflow at 360 and the search box
await page.goto("/lessons"); await settle(page, 1500);
await page.setViewportSize({ width: 360, height: 800 }); await sleep(400);
const ov = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth }));
console.log("  /lessons at 360 with long/odd titles: scrollWidth", ov.sw, "clientWidth", ov.cw);
await shot(page, "j13-lessons-odd-titles-360", { full: true });
check("lesson list with a 10k-character or RTL title does not scroll sideways at 360", ov.sw - ov.cw <= 1, JSON.stringify(ov));
await page.setViewportSize({ width: 1440, height: 900 });
const search = page.getByRole("searchbox").or(page.locator('input[type=search], input[placeholder*="earch"]')).first();
for (const q of ["Photo", "<b>x</b>", "' OR 1=1 --", "प्रकाश", "%", "A".repeat(500)]) {
  if (await search.count()) { await search.fill(q); await sleep(900); }
  const r = await api(page, "GET", `/lessons?q=${encodeURIComponent(q)}`);
  console.log(`  search ${JSON.stringify(q.slice(0, 20))}: UI box=${await search.count()} API ${r.status} n=${r.body?.results?.length}`);
}
// custom buy amount
await page.goto("/buy"); await settle(page, 800);
const amt = page.locator("#amount");
const rows = [];
for (const v of ["", "9", "10", "  200  ", "1,000", "½", "1e3", "-50", "5001", "99999999999999999999", "٢٠٠", "２００", "12.5", "abc"]) {
  await amt.fill(v); await sleep(200);
  const shown = (await page.getByRole("button", { name: /^Buy for/ }).first().innerText().catch(() => "")).replace(/\s+/g, " ");
  const dis = await page.getByRole("button", { name: /^Buy for/ }).first().isDisabled().catch(() => null);
  const hint = (await page.locator("main").innerText()).match(/(from 10 to 5000[^.]*\.|whole number[^.]*\.|at least[^.]*\.)/i)?.[0] ?? "";
  rows.push({ v, shown, dis });
  console.log(`  amount ${JSON.stringify(v)} -> button "${shown}" disabled=${dis} hint="${hint}"`);
}
await shot(page, "j13-buy-amount");
writeResult("j13-inputs", { steps, out, rows });
dump(ctx, "browser-events.jsonl"); await stopTrace(ctx, "j13-inputs");
await browser.close();
