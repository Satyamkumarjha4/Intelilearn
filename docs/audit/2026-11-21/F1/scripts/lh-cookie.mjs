// Signs the history persona in and writes a Lighthouse --extra-headers file (Cookie header) to the path given.
// The file holds a session for a synthetic persona on the throwaway stack; it lives in the scratch folder and is
// deleted after the run. Its contents are never printed.
import { writeFileSync } from "node:fs";
import { chromium, Shooter } from "./lib.mjs";

const out = process.argv[2];
const browser = await chromium.launch();
const s = new Shooter(browser, { group: "lh" });
const ctx = await s.context();
const page = await ctx.newPage();
await page.goto("/auth");
await Shooter.login(page, "history");
const cookies = (await ctx.cookies()).map((c) => `${c.name}=${c.value}`).join("; ");
writeFileSync(out, JSON.stringify({ Cookie: cookies }), { mode: 0o600 });
const lessons = (await Shooter.api(page, "GET", "/lessons")).body;
console.log((lessons.results ?? lessons.items ?? lessons)[0].id);
await browser.close();
