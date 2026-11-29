// X2 helpers: persona sign-in, API calls with CSRF, ledger snapshots, fake-LLM control, event capture, screenshots.
// Playwright comes from the project's e2e install. The persona password is read from personas.local and never printed.
// Nothing leaves this machine: every request that is not to localhost is aborted (and noted in logs/blocked.txt).
import { readFileSync, appendFileSync, mkdirSync } from "node:fs";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import path from "node:path";

const require = createRequire("/home/satyamkumarjha/WebDev/Lesson Crafter/e2e/package.json");
export const { chromium, devices } = require("playwright");
export const HERE = path.dirname(fileURLToPath(import.meta.url));
export const X2 = path.resolve(HERE, "..");
export const RUN = path.resolve(X2, "..");
export const BASE = process.env.X2_BASE ?? "http://localhost:7400";
export const FAKE_LLM = process.env.X2_FAKE_LLM ?? "http://localhost:7420";
export const SCREENS = path.join(X2, "screens");
export const TRACES = path.join(X2, "traces");
export const LOGS = path.join(X2, "logs");
for (const d of [SCREENS, TRACES, LOGS]) mkdirSync(d, { recursive: true });

export function password() {
  const text = readFileSync(path.join(RUN, "personas.local"), "utf8");
  const m = text.match(/^AUDIT_PERSONA_PASSWORD=(.+)$/m);
  if (!m) throw new Error("no persona password");
  return m[1].trim();
}
export const email = (slug) => `audit-${slug}@example.test`;
export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

export function note(file, obj) {
  appendFileSync(path.join(LOGS, file), JSON.stringify({ t: new Date().toISOString(), ...obj }) + "\n");
}

export async function fakeLlm(action, body = {}) {
  const r = await fetch(`${FAKE_LLM}/_control/${action}`, { method: "POST", body: JSON.stringify(body), headers: { "Content-Type": "application/json" } });
  return r.json().catch(() => ({}));
}

// A browser context that blocks everything off-machine and records console/page errors, failed requests and 4xx/5xx.
export async function newContext(browser, { tag = "x", trace = false, video = false, mobile = false, extra = {} } = {}) {
  const opts = {
    baseURL: BASE,
    viewport: mobile ? { width: 360, height: 800 } : { width: 1440, height: 900 },
    reducedMotion: "reduce",
    locale: "en-IN",
    timezoneId: "Asia/Kolkata",
    ...(mobile ? { hasTouch: true, isMobile: true, deviceScaleFactor: 2 } : {}),
    ...(video ? { recordVideo: { dir: path.join(TRACES, "video"), size: { width: 720, height: 450 } } } : {}),
    ...extra,
  };
  const ctx = await browser.newContext(opts);
  ctx.x2 = { tag, console: [], pageerrors: [], failed: [], http: [], requests: [] };
  await ctx.route(/^(?!http:\/\/(localhost|127\.0\.0\.1)[:/]).*/, (route) => {
    const url = route.request().url();
    if (url.startsWith("data:") || url.startsWith("blob:")) return route.continue();
    appendFileSync(path.join(LOGS, "blocked.txt"), `${tag}\t${url}\n`);
    return route.abort();
  });
  ctx.setDefaultTimeout(10_000);
  ctx.on("page", (page) => hook(ctx, page));
  if (trace) await ctx.tracing.start({ screenshots: true, snapshots: true, sources: false });
  return ctx;
}

function hook(ctx, page) {
  const s = ctx.x2;
  page.on("console", (m) => {
    if (["error", "warning"].includes(m.type())) s.console.push({ type: m.type(), text: m.text().slice(0, 300), url: page.url().replace(BASE, "") });
  });
  page.on("pageerror", (e) => s.pageerrors.push({ text: String(e).slice(0, 300), url: page.url().replace(BASE, "") }));
  page.on("requestfailed", (r) => r.url().includes("_rsc=") || s.failed.push({ m: r.method(), url: r.url().replace(BASE, "").slice(0, 160), why: r.failure()?.errorText, page: page.url().replace(BASE, "") }));
  page.on("response", (r) => {
    const u = r.url().replace(BASE, "");
    if (r.status() >= 400) s.http.push({ m: r.request().method(), status: r.status(), url: u.slice(0, 160), page: page.url().replace(BASE, "") });
  });
}

export async function stopTrace(ctx, name) {
  await ctx.tracing.stop({ path: path.join(TRACES, `${name}.zip`) }).catch(() => {});
}

export async function csrf(page) {
  const read = async () => (await page.context().cookies()).find((c) => c.name === "csrftoken")?.value ?? "";
  return (await read()) || (await page.request.get("/api/auth/csrf").then(read));
}

// An API call through the page's own session (cookies + CSRF), like the app makes it.
export async function api(page, method, p, data, headers = {}) {
  const r = await page.request.fetch(`/api${p}`, {
    method,
    data,
    headers: { "X-CSRFToken": await csrf(page), "Content-Type": "application/json", ...headers },
  });
  let body = null;
  const text = await r.text().catch(() => "");
  try { body = text ? JSON.parse(text) : null; } catch { body = text.slice(0, 200); }
  return { status: r.status(), body };
}

export async function login(page, slug) {
  if (slug === "google") {
    const who = { subject: "audit-google", email: email("google"), name: "Gia Google" };
    await page.goto(`/api/auth/oauth/fake/start?fake=${encodeURIComponent(JSON.stringify(who))}`);
    await page.waitForLoadState("networkidle").catch(() => {});
    return;
  }
  const r = await api(page, "POST", "/auth/login", { email: email(slug), password: password() });
  if (r.status !== 200) throw new Error(`login ${slug} -> ${r.status} ${JSON.stringify(r.body)?.slice(0, 200)}`);
}

export async function outboxCode(page, mail, kind) {
  for (let i = 0; i < 40; i++) {
    const r = await page.request.get(`/api/dev/outbox?email=${encodeURIComponent(mail)}`);
    let msgs = ((await r.json().catch(() => ({}))).messages ?? []).filter((x) => x.text);
    if (kind) msgs = msgs.filter((x) => x.kind === kind);
    const hit = msgs.map((x) => x.text.match(/\b(\d{6})\b/)).filter(Boolean);
    if (hit.length) return hit[hit.length - 1][1];
    await sleep(500);
  }
  throw new Error("no code in outbox for " + mail);
}

// ---- ledger -----------------------------------------------------------------------------------------------------------
export async function wallet(page) {
  const w = await api(page, "GET", "/credits/wallet");
  return w.body;
}
export async function txns(page, n = 15) {
  const t = await api(page, "GET", "/credits/transactions");
  const rows = t.body?.results ?? t.body?.transactions ?? t.body ?? [];
  return Array.isArray(rows) ? rows.slice(0, n) : rows;
}
export async function snap(page, label) {
  const w = await wallet(page);
  const t = await txns(page, 8);
  const s = { label, balance: w?.balance, reserved: w?.reserved, rows: t.map((x) => `${x.kind ?? x.type}:${x.amount}${x.action ? "@" + x.action : ""}${x.status ? "/" + x.status : ""}`) };
  note("ledger.jsonl", s);
  return s;
}

export async function shot(page, name, opts = {}) {
  const file = path.join(SCREENS, `${name}.png`);
  await page.screenshot({ path: file, fullPage: opts.full ?? false, animations: "disabled", timeout: 30000, type: "png" }).catch(() => {});
  return file;
}

export async function settle(page, ms = 600) {
  await page.waitForLoadState("networkidle", { timeout: 12_000 }).catch(() => {});
  await page.waitForFunction(() => !document.querySelector('[data-slot="skeleton"], .animate-pulse'), null, { timeout: 8_000 }).catch(() => {});
  await page.waitForTimeout(ms);
}

export async function poll(page, p, done, ms = 150_000, every = 1000) {
  const end = Date.now() + ms;
  let last;
  while (Date.now() < end) {
    last = (await api(page, "GET", p)).body;
    if (done(last)) return last;
    await sleep(every);
  }
  throw new Error(`timeout ${p}: ${JSON.stringify(last)?.slice(0, 300)}`);
}

export function summarize(ctx) {
  const s = ctx.x2;
  return { console: s.console.length, pageerrors: s.pageerrors.length, failed: s.failed.length, http4xx5xx: s.http.length };
}
export function dump(ctx, file) {
  note(file, { tag: ctx.x2.tag, ...ctx.x2 });
}

export function writeResult(name, obj) {
  appendFileSync(path.join(LOGS, "results.jsonl"), JSON.stringify({ name, t: new Date().toISOString(), ...obj }) + "\n");
  console.log(name, JSON.stringify(obj).slice(0, 400));
}
