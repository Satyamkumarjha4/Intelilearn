import { chromium, newContext, shot, settle, sleep } from "./lib.mjs";
import { api, PW } from "./flow.mjs";
const [mail, lid] = process.argv.slice(2);
const b = await chromium.launch(); const ctx = await newContext(b); const page = await ctx.newPage(); await page.goto("/auth"); await api(page, "POST", "/auth/login", { email: mail, password: PW });
await page.goto(`/lessons/${lid}?tab=lesson`); await settle(page, 4000);
const pageNo = async () => (await page.locator("main").innerText()).match(/Page \d of \d/)?.[0] + " | url " + page.url().replace(/.*\?/, "?");
console.log("start:", await pageNo());
// click the page body first (focus into the document), then tab to the tab list with the keyboard
await page.getByRole("tab", { name: /^Lesson/ }).click(); await sleep(500);
console.log("after clicking the Lesson tab:", await pageNo(), "| active element:", await page.evaluate(() => document.activeElement?.getAttribute("role") + ":" + document.activeElement?.textContent?.trim().slice(0, 20)));
await page.keyboard.press("ArrowRight"); await sleep(800);
console.log("after ArrowRight:", await pageNo(), "| active element:", await page.evaluate(() => document.activeElement?.getAttribute("role") + ":" + document.activeElement?.textContent?.trim().slice(0, 20)), "| selected tab:", await page.getByRole("tab", { selected: true }).innerText());
await page.keyboard.press("ArrowRight"); await sleep(800);
console.log("after 2nd ArrowRight:", await pageNo(), "| selected tab:", await page.getByRole("tab", { selected: true }).innerText());
await b.close();
