import { chromium, newContext } from "./lib.mjs";
const b = await chromium.launch(); const ctx = await newContext(b); const page = await ctx.newPage(); await page.goto("/auth");
const r = await page.request.get(`/api/dev/outbox?email=${encodeURIComponent(process.argv[2])}`);
console.log(JSON.stringify((await r.json()).messages.map((m) => ({ kind: m.kind, t: (m.text || "").slice(0, 60), at: m.created_at ?? m.sent_at }))));
await b.close();
