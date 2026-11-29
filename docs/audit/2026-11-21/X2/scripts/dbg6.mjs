import { chromium, newContext, login, shot, settle, sleep } from "./lib.mjs";
const b = await chromium.launch(); const ctx = await newContext(b); const page = await ctx.newPage(); await page.goto("/auth"); await login(page, "zero-credits");
await page.goto("/buy"); await settle(page, 800);
for (const v of ["1,000", "9", "abc"]) {
  await page.locator("#amount").fill(v); await sleep(300);
  console.log(JSON.stringify(v), "->", (await page.locator("section, main").first().innerText()).replace(/\s+/g, " ").match(/Or pick your own amount[^P]*/)?.[0]);
  console.log("   buttons:", (await page.getByRole("button", { name: /Buy|Enter|amount/i }).allInnerTexts()).join(" | "));
}
await shot(page, "dbg6-buy-1000");
// overflow of the long title
await page.goto("/lessons"); await settle(page, 1000);
await b.close();
