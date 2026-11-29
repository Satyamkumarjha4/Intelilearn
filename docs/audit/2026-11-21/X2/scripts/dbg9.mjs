import { chromium, newContext, shot, settle } from "./lib.mjs";
const b = await chromium.launch(); const ctx = await newContext(b); const page = await ctx.newPage();
await page.goto("/auth?mode=register"); await settle(page, 1500);
console.log("buttons:", (await page.getByRole("button").allInnerTexts()).join(" | ").replace(/\s+/g, " "), "| links:", (await page.getByRole("link").allInnerTexts()).join(" | ").replace(/\s+/g, " "));
console.log("main:", (await page.locator("main").innerText()).replace(/\s+/g, " ").slice(0, 400));
await shot(page, "dbg9-auth-throttled");
await b.close();
