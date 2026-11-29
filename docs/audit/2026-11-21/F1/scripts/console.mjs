// The staff console: every page at three widths, plus the open states (run drawer, a learner, a learner's sign-in,
// the testimonial form, the refund form), and a learner's visit to /console (404).
import { chromium, Shooter, WIDTHS } from "./lib.mjs";

const browser = await chromium.launch();
const s = new Shooter(browser, { group: "console" });
const [W360, W768, W1440] = WIDTHS;
const ROUTES = ["/console", "/console/usage", "/console/runs", "/console/models", "/console/routing", "/console/settings", "/console/learners", "/console/signups", "/console/abuse", "/console/credits", "/console/payments", "/console/testimonials", "/console/audit"];

const ctx = await s.context();
const page = await ctx.newPage();
await page.goto("/auth");
await Shooter.login(page, "staff");
for (const route of ROUTES) {
  await page.goto(route);
  await s.shot(page, route, "populated", "staff", { wait: 2500 });
}
// a learner and their sign-in page
const learners = (await Shooter.api(page, "GET", "/console/learners?q=audit-history")).body;
const row = (learners?.results ?? learners?.learners ?? learners ?? [])[0];
if (row?.id) {
  await page.goto(`/console/learners/${row.id}`);
  await s.shot(page, "/console/learners/[id]", "populated", "staff", { wait: 2500 });
  await page.goto(`/console/learners/${row.id}/verification`);
  await s.shot(page, "/console/learners/[id]/verification", "populated", "staff", { widths: [W360, W1440], wait: 2500 });
}
// a run's detail drawer
await page.goto("/console/runs");
await s.settle(page, 2000);
const firstRow = page.locator("table tbody tr").first();
if (await firstRow.count()) {
  await firstRow.click().catch(() => {});
  await page.waitForTimeout(1500);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.screenshot({ path: Shooter.file("/console/runs", "drawer-open", "staff", 1440) });
  await page.setViewportSize({ width: 360, height: 800 });
  await page.waitForTimeout(600);
  await page.screenshot({ path: Shooter.file("/console/runs", "drawer-open", "staff", 360) });
}
// the sidebar at phone width (menu)
await page.goto("/console");
await page.setViewportSize({ width: 360, height: 800 });
await s.settle(page, 1500);
const menu = page.getByRole("button", { name: /menu|navigation|open/i }).first();
if (await menu.count()) {
  await menu.click().catch(() => {});
  await page.waitForTimeout(600);
  await page.screenshot({ path: Shooter.file("/console", "menu-open", "staff", 360) });
}
await ctx.close();

// A learner who opens /console
const l = await s.context();
const lp = await l.newPage();
await lp.goto("/auth");
await Shooter.login(lp, "weekly");
await lp.goto("/console");
await s.shot(lp, "/console", "learner-404", "weekly", { widths: [W360, W1440], wait: 2500 });
await l.close();
await browser.close();
