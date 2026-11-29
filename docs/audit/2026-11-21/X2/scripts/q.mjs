import { chromium, newContext, api, login } from "./lib.mjs";
const [slug, ...paths] = process.argv.slice(2);
const b = await chromium.launch(); const ctx = await newContext(b); const page = await ctx.newPage(); await page.goto("/auth");
if (slug.includes("@")) { const { PW } = await import("./flow.mjs"); const r = await api(page, "POST", "/auth/login", { email: slug, password: PW }); console.log("login", r.status); } else await login(page, slug);
for (const p of paths) { const r = await api(page, "GET", p); console.log(p, r.status, JSON.stringify(r.body).slice(0, 1500)); }
await b.close();
