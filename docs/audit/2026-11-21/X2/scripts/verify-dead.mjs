import { chromium, newContext, login, api, shot, settle, sleep } from "./lib.mjs";
const b = await chromium.launch(); const ctx = await newContext(b); const page = await ctx.newPage(); await page.goto("/auth"); await login(page, "history");
await page.goto("/profile"); await settle(page, 1200);
for (const name of [/^School/, /^Class 6$/, /^Class 11$/, /^Doing it/, /^Interview prep/, /^English$/, /^Español/, /^Deutsch/]) {
  const r = page.getByRole("radio", { name }).first();
  const before = await r.getAttribute("aria-checked").catch(() => "?");
  await r.click({ timeout: 4000 }).catch((e) => console.log("click failed", String(name), String(e).split("\n")[0].slice(0, 80)));
  await sleep(300);
  const after = await r.getAttribute("aria-checked").catch(() => "?");
  console.log(String(name).padEnd(22), "aria-checked", before, "->", after);
}
await page.goto("/lessons"); await settle(page, 1000);
const link = page.getByRole("link", { name: /Binary search/ }).first();
console.log("lesson link visible", await link.isVisible(), "box", JSON.stringify(await link.boundingBox()));
await link.click({ timeout: 4000 }).then(() => console.log("lesson link click ok ->", page.url().replace("http://localhost:7400", ""))).catch((e) => console.log("lesson link click:", String(e).split("\n").slice(0, 4).join(" | ").slice(0, 300)));
await page.goto("/lessons"); await settle(page, 1000);
const more = page.getByRole("button", { name: /More options for Binary search/ });
await more.click({ timeout: 4000 }).then(async () => { console.log("more options ok; menu:", (await page.getByRole("menuitem").allInnerTexts()).join("|")); await shot(page, "verify-more-options"); }).catch((e) => console.log("more options:", String(e).split("\n").slice(0, 5).join(" | ").slice(0, 300)));
await b.close();
