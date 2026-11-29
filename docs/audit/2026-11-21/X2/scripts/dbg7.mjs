import { chromium, newContext, api, shot, settle } from "./lib.mjs";
import { PW } from "./flow.mjs";
const [mail] = process.argv.slice(2);
const b = await chromium.launch(); const ctx = await newContext(b, { mobile: true }); const page = await ctx.newPage(); await page.goto("/auth"); await api(page, "POST", "/auth/login", { email: mail, password: PW });
const ls = (await api(page, "GET", "/lessons")).body.results; const long = ls.find((l) => l.topic.startsWith("AAAA")); const rtl = ls.find((l) => /evil/.test(l.topic));
for (const route of ["/lessons", `/lessons/${long.id}`, `/lessons/${long.id}?tab=test`, "/quizzes", "/wallet/history"]) {
  await page.goto(route); await settle(page, 1200);
  const r = await page.evaluate(() => { const vw = document.documentElement.clientWidth; const bad = []; for (const el of document.querySelectorAll("body *")) { const r = el.getBoundingClientRect(); if (r.right > vw + 1 && r.width > 0 && getComputedStyle(el).position !== "fixed") { let p = el.parentElement, clipped = false; while (p) { if (/(hidden|auto|scroll|clip)/.test(getComputedStyle(p).overflowX)) { clipped = true; break; } p = p.parentElement; } if (!clipped) bad.push(el.tagName.toLowerCase() + ":" + String(el.className?.baseVal ?? el.className).slice(0, 50) + " right=" + Math.round(r.right)); } if (bad.length > 3) break; } return { sw: document.documentElement.scrollWidth, cw: vw, bad }; });
  console.log(route.replace(/[0-9a-f-]{36}/, "{id}"), JSON.stringify(r));
  if (route === "/lessons" || route === `/lessons/${long.id}`) await shot(page, "dbg7" + route.replace(/[^a-z]+/gi, "_").slice(0, 30));
}
await b.close();
