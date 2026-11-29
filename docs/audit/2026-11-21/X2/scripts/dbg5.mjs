import { chromium, newContext, api } from "./lib.mjs";
import { PW } from "./flow.mjs";
const b = await chromium.launch(); const ctx = await newContext(b); const page = await ctx.newPage(); await page.goto("/auth");
const known = "audit-weekly@example.test";   // forgot only sends a code; it changes nothing until the code is used
const unknown = "nobody-x2b@example.test";
for (const m of [known, unknown, known, unknown]) { const r = await api(page, "POST", "/auth/password/forgot", { email: m }); console.log(m.slice(0, 12), r.status, JSON.stringify(r.body).slice(0, 100)); }
await b.close();
