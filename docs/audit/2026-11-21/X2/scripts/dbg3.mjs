import { chromium, shot, settle, sleep, outboxCode } from "./lib.mjs";
import { newLearner, ledger, compact } from "./flow.mjs";
const b = await chromium.launch();
// onboarding: pick topic -> Start my quick check
{
  const { ctx, page, mail } = await newLearner(b, "dbg3", { onboard: false });
  await page.goto("/onboarding"); await settle(page, 1200);
  console.log("onboarding url", page.url(), (await page.locator("main").innerText()).replace(/\s+/g, " ").slice(0, 150));
  await page.evaluate(() => localStorage.setItem("x", "1"));
  // go through steps quickly
  const tiles = (label) => page.getByRole("radiogroup", { name: label }).getByRole("radio");
  for (let i = 0; i < 6 && !(await page.getByRole("radiogroup", { name: "Topics picked for you" }).count()); i++) {
    for (const lab of ["Where are you in your studies?", "How do you learn best?", "What's your main goal?"]) { if (await page.getByRole("radiogroup", { name: lab }).count()) await tiles(lab).first().click().catch(() => {}); }
    const grade = page.locator('[role=radiogroup][aria-labelledby="grade-question"] [role=radio]'); if (await grade.count()) await grade.nth(1).click().catch(() => {});
    await page.getByRole("button", { name: "Continue" }).click().catch(() => {});
    await sleep(500);
  }
  await page.getByRole("radiogroup", { name: "Topics picked for you" }).waitFor({ timeout: 30000 });
  console.log("balance before", compact(ledger(mail, 2)));
  await page.getByRole("radiogroup", { name: "Topics picked for you" }).getByRole("radio").first().click();
  await page.getByRole("button", { name: /start my quick check/i }).click();
  await sleep(3500);
  console.log("url after start:", page.url().replace("http://localhost:7400", ""));
  console.log("ledger after", compact(ledger(mail, 3)));
  await shot(page, "dbg3-after-onboarding-start");
  await ctx.close();
}
// reset error
{
  const { ctx, page, mail } = await newLearner(b, "dbg3r", {});
  await ctx.clearCookies();
  await sleep(62000);
  await page.goto("/auth/forgot"); await settle(page);
  await page.locator("#email").fill(mail); await page.locator("form button[type=submit]").click();
  await page.waitForURL(/\/auth\/reset/); 
  const code = await outboxCode(page, mail);
  console.log("codes found", code.length);
  await page.locator('input[autocomplete="one-time-code"]').fill(code);
  await page.locator("#new_password").fill("Brand-new-pass-2026!");
  const rs = []; page.on("response", async (r) => { if (r.url().includes("/api/")) rs.push(r.status() + " " + r.url().replace("http://localhost:7400", "") + " " + (await r.text().catch(() => "")).slice(0, 200)); });
  await page.locator("form button[type=submit]").click();
  await sleep(4000);
  console.log(page.url().replace("http://localhost:7400", ""), rs);
  console.log((await page.locator("main").innerText()).replace(/\s+/g, " ").slice(0, 400));
  await shot(page, "dbg3-reset-after");
  await ctx.close();
}
await b.close();
