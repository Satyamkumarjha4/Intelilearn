// Broken-link crawl: every internal href seen in the sweeps is requested (with the cookies of a persona that saw it) and must answer < 400.
import { chromium, newContext, login, writeResult, BASE } from "./lib.mjs";
import { readFileSync } from "node:fs";
const hrefs = JSON.parse(readFileSync("../logs/hrefs.json", "utf8"));
const internal = Object.keys(hrefs).filter((h) => h.startsWith("/") && !h.startsWith("//"));
const b = await chromium.launch();
const ctxs = {};
async function get(p) { if (!ctxs[p]) { const c = await newContext(b, { tag: "crawl-" + p }); const pg = await c.newPage(); await pg.goto("/auth"); if (p !== "visitor") await login(pg, p); ctxs[p] = pg; } return ctxs[p]; }
const bad = []; let n = 0;
for (const h of internal) {
  const who = hrefs[h].includes("staff") ? "staff" : hrefs[h].includes("history") ? "history" : hrefs[h][0];
  const pg = await get(who);
  const r = await pg.request.get(BASE + h, { maxRedirects: 5 }).catch((e) => ({ status: () => 0, url: () => h }));
  n++;
  const s = r.status();
  if (s >= 400 || s === 0) bad.push({ h: h.replace(/[0-9a-f-]{36}/g, "{id}"), who, s });
}
console.log("crawled", n, "internal links; >=400:", JSON.stringify(bad));
writeResult("crawl", { n, bad });
await b.close();
