// Pass 2: for every route and persona, list every interactive element, activate each one (spend/destructive ones are only
// listed, and covered by the journeys) and record: navigation, requests with status, a UI change, or NOTHING (a dead element).
// usage: node sweep.mjs <persona> [click|list] [routeFilter]
import { chromium, newContext, login, api, settle, shot, note, sleep, LOGS, BASE } from "./lib.mjs";
import { appendFileSync } from "node:fs";
import path from "node:path";
const persona = process.argv[2];
const mode = process.argv[3] ?? "click";
const filter = process.argv[4] ? new RegExp(process.argv[4]) : null;
const browser = await chromium.launch();
const ctx = await newContext(browser, { tag: `sweep-${persona}` });
const page = await ctx.newPage();
await page.goto("/auth").catch(() => {});
if (persona !== "visitor") await login(page, persona);

const SEL = 'a[href], button, input:not([type=hidden]), select, textarea, summary, [role=button], [role=tab], [role=menuitem], [role=switch], [role=checkbox], [role=radio], [role=combobox], [role=link], [tabindex]:not([tabindex="-1"])';
// Activating these would spend credits, change money or data, or end the session: listed but not clicked (the journeys cover them).
const DENY = /(buy for|make my|make a |start my|start the test|add (cheat|revision|both)|create a lesson|try again|retry|repair|get my|hand it in|delete|remove|erase|refund|adjust|approve|mark |unlock|resend|log ?out|sign out|stop building|restore|publish|save|apply|reorder|probe|export|download|pdf|send a new code|continue with google|google)/i;

async function ids() {
  const out = {};
  const ls = await api(page, "GET", "/lessons");
  const lessons = ls.body?.results ?? [];
  out.lesson = lessons.find((l) => l.stage === "ready")?.id ?? lessons[0]?.id;
  const qs = await api(page, "GET", "/quick-quizzes");
  out.quiz = (qs.body?.results ?? [])[0]?.id;
  if (out.lesson) {
    const att = await api(page, "GET", `/lessons/${out.lesson}/test/attempts`);
    out.attempt = att.body?.attempts?.[0]?.id;
  }
  return out;
}
const X = persona === "visitor" ? {} : await ids();
const PUBLIC = ["/", "/auth", "/auth?mode=register", "/auth/forgot", "/auth/reset", "/auth/verify", "/privacy", "/terms", "/contact", "/does-not-exist"];
const LEARNER = ["/onboarding", "/lessons", "/lessons/new", X.lesson && `/lessons/${X.lesson}`, X.lesson && `/lessons/${X.lesson}?tab=test`, X.lesson && `/lessons/${X.lesson}?tab=sheets`, X.lesson && `/lessons/${X.lesson}?tab=answers`, "/quizzes", "/quizzes/new", X.quiz && `/quizzes/${X.quiz}`, "/wallet", "/wallet/history", "/streak", "/buy", "/buy/return", "/profile"].filter(Boolean);
const CONSOLE = ["/console", "/console/usage", "/console/runs", "/console/models", "/console/routing", "/console/settings", "/console/learners", "/console/signups", "/console/abuse", "/console/credits", "/console/payments", "/console/testimonials", "/console/audit"];
const routes = persona === "visitor" ? PUBLIC : persona === "staff" ? [...CONSOLE, ...LEARNER.slice(1, 3), "/lessons"] : LEARNER;

async function enumerate() {
  return page.evaluate((sel) => {
    const out = [];
    const els = [...document.querySelectorAll(sel)];
    els.forEach((el, i) => {
      const r = el.getBoundingClientRect();
      const st = getComputedStyle(el);
      const visible = r.width > 0 && r.height > 0 && st.visibility !== "hidden" && st.display !== "none";
      const name = (el.getAttribute("aria-label") || el.innerText || el.getAttribute("placeholder") || el.getAttribute("name") || el.getAttribute("title") || el.value || "").trim().replace(/\s+/g, " ").slice(0, 60);
      out.push({ i, tag: el.tagName.toLowerCase(), role: el.getAttribute("role") || "", type: el.getAttribute("type") || "", name, href: el.getAttribute("href") || "", disabled: el.disabled === true || el.getAttribute("aria-disabled") === "true" || el.hasAttribute("data-disabled"), visible, w: Math.round(r.width), h: Math.round(r.height) });
    });
    return out;
  }, SEL);
}
async function snapshotDom() {
  return page.evaluate(() => ({ len: document.body.innerText.length, text: document.body.innerText.slice(0, 4000), open: document.querySelectorAll("details[open]").length, dialogs: document.querySelectorAll('[role=dialog],[role=alertdialog],[data-slot=dialog-content],[role=menu],[role=listbox],[data-slot=popover-content]').length, inputs: [...document.querySelectorAll("input,textarea,select")].map((e) => e.value + (e.checked ? "!" : "")).join("|"), aria: [...document.querySelectorAll("[aria-selected],[aria-checked],[aria-expanded],[aria-pressed]")].map((e) => e.getAttribute("aria-selected") + e.getAttribute("aria-checked") + e.getAttribute("aria-expanded") + e.getAttribute("aria-pressed")).join("") }));
}

const summary = [];
for (const route of routes) {
  if (filter && !filter.test(route)) continue;
  const ev0 = { c: ctx.x2.console.length, p: ctx.x2.pageerrors.length, f: ctx.x2.failed.length, h: ctx.x2.http.length };
  const resp = await page.goto(route, { waitUntil: "domcontentloaded" }).catch((e) => null);
  await settle(page, 700);
  const finalUrl = page.url().replace(BASE, "");
  const status = resp?.status();
  const els = (await enumerate());
  const vis = els.filter((e) => e.visible);
  // 360px overflow
  await page.setViewportSize({ width: 360, height: 800 });
  await sleep(300);
  const ov = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth }));
  await page.setViewportSize({ width: 1440, height: 900 });
  const rec = { persona, route, finalUrl, status, total: els.length, visible: vis.length, overflow360: ov.sw - ov.cw, results: [] };
  if (mode === "click") {
    for (const e of vis) {
      const label = `${e.tag}${e.role ? "[" + e.role + "]" : ""} "${e.name}"${e.href ? " -> " + e.href : ""}`;
      if (e.disabled) { rec.results.push({ ...e, outcome: "disabled" }); continue; }
      if (DENY.test(e.name) || (e.tag === "a" && /^(mailto:|http)/.test(e.href) && !e.href.startsWith(BASE))) { rec.results.push({ ...e, outcome: "listed-not-clicked" }); continue; }
      if (["input", "textarea", "select"].includes(e.tag) && !["checkbox", "radio", "button", "submit"].includes(e.type)) { rec.results.push({ ...e, outcome: "field" }); continue; }
      const before = await snapshotDom();
      const url0 = page.url();
      const reqs = [];
      const onReq = (r) => { const u = r.url().replace(BASE, ""); if (!/_rsc=|_next\/|\.(png|svg|css|js|woff2?)(\?|$)/.test(u)) reqs.push(`${r.method()} ${u.slice(0, 70)}`); };
      const resps = [];
      const onResp = (r) => { const u = r.url().replace(BASE, ""); if (!/_rsc=|_next\/|\.(png|svg|css|js|woff2?)(\?|$)/.test(u)) resps.push(`${r.status()} ${r.request().method()} ${u.slice(0, 60)}`); };
      page.on("request", onReq); page.on("response", onResp);
      let err = "";
      let popup = null;
      const onPage = (p) => { popup = p; };
      ctx.on("page", onPage);
      try {
        const h = page.locator(SEL).nth(e.i);
        await h.scrollIntoViewIfNeeded({ timeout: 2000 }).catch(() => {});
        await h.click({ timeout: 3000, force: false, noWaitAfter: true });
      } catch (x) { err = String(x).split("\n")[0].slice(0, 100); }
      await sleep(650);
      ctx.off("page", onPage);
      if (popup) { const pu = popup.url(); await popup.close().catch(() => {}); resps.push(`new tab ${pu.replace(BASE, "").slice(0, 50)}`); }
      page.off("request", onReq); page.off("response", onResp);
      const after = await snapshotDom();
      const url1 = page.url();
      const navigated = url1 !== url0;
      const changed = after.open !== before.open || after.text !== before.text || after.dialogs !== before.dialogs || after.inputs !== before.inputs || after.aria !== before.aria;
      const sameLink = e.tag === "a" && (e.href === "/" || e.href === route || e.href === finalUrl) ;
      const outcome = err ? `error: ${err}` : popup ? `opened a new tab` : navigated ? `navigated -> ${url1.replace(BASE, "")}` : resps.length ? `request ${resps.slice(0, 3).join("; ")}` : changed ? (after.dialogs > before.dialogs ? "opened a dialog/menu" : "UI changed") : (sameLink || e.role === "tab" && before.aria === after.aria ? "no-op (already here)" : "NOTHING");
      rec.results.push({ ...e, outcome, requests: resps.slice(0, 4) });
      if (navigated || after.dialogs > before.dialogs || err) {
        await page.keyboard.press("Escape").catch(() => {});
        if (navigated) { await page.goto(route, { waitUntil: "domcontentloaded" }).catch(() => {}); await settle(page, 500); }
        else if (await page.evaluate(() => !!document.querySelector('[role=dialog],[role=alertdialog]'))) { await page.keyboard.press("Escape").catch(() => {}); await sleep(200); }
      }
      // a change in page content that is not a dialog (a toggle etc.) is left as it is; reload the route if the text shrank a lot
      if (changed && !navigated && Math.abs(after.len - before.len) > 400) { await page.goto(route, { waitUntil: "domcontentloaded" }).catch(() => {}); await settle(page, 400); }
    }
  } else {
    for (const e of vis) rec.results.push({ ...e, outcome: "listed" });
  }
  rec.events = { console: ctx.x2.console.length - ev0.c, pageerrors: ctx.x2.pageerrors.length - ev0.p, failed: ctx.x2.failed.length - ev0.f, http: ctx.x2.http.length - ev0.h };
  appendFileSync(path.join(LOGS, `sweep-${persona}.jsonl`), JSON.stringify(rec) + "\n");
  const dead = rec.results.filter((r) => r.outcome === "NOTHING").length;
  console.log(`${persona} ${route} -> ${finalUrl} [${status}] els=${els.length} vis=${vis.length} dead=${dead} overflow360=${rec.overflow360} ev=${JSON.stringify(rec.events)}`);
}
note(`sweep-${persona}-events.jsonl`, { persona, console: ctx.x2.console, pageerrors: ctx.x2.pageerrors, failed: ctx.x2.failed, http: ctx.x2.http });
await browser.close();
