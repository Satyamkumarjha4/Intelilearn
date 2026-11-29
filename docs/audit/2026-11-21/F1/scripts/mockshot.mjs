// Screenshot of the approved landing mockup (file://, no network) for side-by-side comparison.
import { chromium, SCREENS } from "./lib.mjs";
import path from "node:path";
const b = await chromium.launch();
const ctx = await b.newContext({ viewport: { width: 1440, height: 900 } });
await ctx.route(/^https?:/, (r) => r.abort());
const p = await ctx.newPage();
await p.goto("file:///home/satyamkumarjha/WebDev/Lesson%20Crafter/docs/design/mockups/landing-page-mockup.html");
await p.waitForTimeout(800);
await p.screenshot({ path: path.join(SCREENS, "mockup-landing__reference__none__1440.png"), fullPage: true });
await b.close();
