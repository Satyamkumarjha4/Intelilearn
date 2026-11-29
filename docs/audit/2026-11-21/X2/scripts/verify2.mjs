import { chromium, newContext, login, settle, sleep } from "./lib.mjs";
const b = await chromium.launch();
const ctx = await newContext(b); const page = await ctx.newPage(); await page.goto("/auth"); await login(page, "staff");
const tests = [
  ["/console", () => page.getByRole("link", { name: "All runs" }).first(), "url"],
  ["/console", () => page.getByRole("link", { name: "Review" }).first(), "url"],
  ["/console", () => page.getByRole("button", { name: "Show as table" }).first(), "text"],
  ["/console", () => page.getByRole("button", { name: "Today" }), "text"],
  ["/lessons/new", () => page.getByRole("button", { name: "Binary search" }).first(), "topic"],
  ["/lessons/new", () => page.getByText("Study sheets").first(), "text"],
  ["/console/settings", () => page.locator("input[type=checkbox], [role=switch]").first(), "aria"],
  ["/lessons", () => page.getByRole("link", { name: "New lesson" }), "url"],
];
for (const [route, loc, kind] of tests) {
  await page.goto(route); await settle(page, 1000);
  const el = loc(); const before = page.url(); const t0 = (await page.locator("main").innerText().catch(() => "")).length;
  const e = await el.click({ timeout: 4000 }).then(() => "").catch((x) => String(x).split("\n")[0].slice(0, 70));
  await sleep(700);
  const topic = await page.locator("#topic").inputValue().catch(() => null);
  console.log(route.padEnd(18), String(await el.innerText().catch(() => "?")).slice(0, 20).padEnd(22), "err:", e || "-", "| url:", page.url().replace("http://localhost:7400", ""), "| topic:", topic, "| text delta:", (await page.locator("main").innerText().catch(() => "")).length - t0);
}
await b.close();
