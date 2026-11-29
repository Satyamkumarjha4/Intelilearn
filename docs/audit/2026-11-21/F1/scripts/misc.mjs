// Odd cases: the header with a long balance at 360 and 400 px (balance answer replaced in the browser only),
// long topic titles on cards, and the 400 px rule from CLAUDE.md on the main learner pages.
import { chromium, Shooter } from "./lib.mjs";

const browser = await chromium.launch();
const s = new Shooter(browser, { group: "misc" });
const ctx = await s.context();
const page = await ctx.newPage();
await page.goto("/auth");
await Shooter.login(page, "pro-plus");
await page.route("**/api/credits/balance", async (r) => {
  const res = await r.fetch();
  const body = await res.json();
  return r.fulfill({ response: res, json: { ...body, balance: 12345 } });
});
for (const w of [360, 400]) {
  await page.setViewportSize({ width: w, height: 800 });
  await page.goto("/lessons");
  await s.settle(page, 2000);
  await page.screenshot({ path: Shooter.file("/lessons", "balance-12345", "pro-plus", w) });
  const c = await s.checks(page);
  console.log(w, "overflow", c.overflow, c.offenders.slice(0, 2));
}
await page.unrouteAll({ behavior: "ignoreErrors" });
// the 400 px rule on every learner page, with the real balance (750+)
for (const route of ["/lessons", "/lessons/new", "/quizzes", "/quizzes/new", "/wallet", "/wallet/history", "/streak", "/buy", "/profile"]) {
  await page.setViewportSize({ width: 400, height: 800 });
  await page.goto(route);
  await s.settle(page, 1500);
  const c = await s.checks(page);
  console.log("400", route, "overflow", c.overflow);
}
await browser.close();
