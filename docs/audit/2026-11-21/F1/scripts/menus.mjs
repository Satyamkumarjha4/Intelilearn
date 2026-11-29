// Open states: the lesson card's menu and its delete dialog, the lesson page "More" menu (history persona).
import { chromium, Shooter } from "./lib.mjs";
const browser = await chromium.launch();
const s = new Shooter(browser, { group: "menus" });
const ctx = await s.context();
const page = await ctx.newPage();
await page.goto("/auth");
await Shooter.login(page, "history");
for (const w of [360, 1440]) {
  await page.setViewportSize({ width: w, height: w === 360 ? 800 : 900 });
  await page.goto("/lessons");
  await s.settle(page, 1500);
  await page.locator("main button[aria-haspopup=menu]").first().click().catch((e) => console.log("menu", String(e).slice(0, 80)));
  await page.waitForTimeout(600);
  await page.screenshot({ path: Shooter.file("/lessons", "card-menu-open", "history", w) });
  await page.getByRole("menuitem", { name: /delete/i }).click().catch((e) => console.log("del", String(e).slice(0, 80)));
  await page.waitForTimeout(700);
  await page.screenshot({ path: Shooter.file("/lessons", "delete-dialog", "history", w) });
  await page.keyboard.press("Escape");
}
const lessons = (await Shooter.api(page, "GET", "/lessons")).body;
const id = (lessons.results ?? lessons.items ?? lessons)[0].id;
await page.setViewportSize({ width: 360, height: 800 });
await page.goto(`/lessons/${id}?tab=lesson`);
await s.settle(page, 3000);
await page.getByRole("button", { name: "More" }).first().click().catch((e) => console.log("more", String(e).slice(0, 80)));
await page.waitForTimeout(600);
await page.screenshot({ path: Shooter.file("/lessons/[id]", "more-menu-open", "history", 360) });
await browser.close();
