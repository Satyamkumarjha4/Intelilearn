// F1 capture helpers: sign-in as a persona, full-page screenshots at three widths, layout checks, a copy scan and axe.
// Runs with node against the audit stack (http://localhost:7200). Playwright comes from the project's e2e install,
// axe from /tmp/f1-axe. The persona password is read from personas.local and never printed or written anywhere.
import { readFileSync, appendFileSync, mkdirSync, existsSync } from "node:fs";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import path from "node:path";

const require = createRequire("/home/satyamkumarjha/WebDev/Lesson Crafter/e2e/package.json");
export const { chromium } = require("playwright");
const axeRequire = createRequire("/tmp/f1-axe/package.json");
export const AxeBuilder = axeRequire("@axe-core/playwright").default;

export const HERE = path.dirname(fileURLToPath(import.meta.url));
export const F1 = path.resolve(HERE, "..");
export const RUN = path.resolve(F1, "..");
export const SCREENS = path.join(F1, "screens");
export const BASE = process.env.F1_BASE ?? "http://localhost:7200";
export const FAKE_LLM = process.env.F1_FAKE_LLM ?? "http://localhost:7220";
export const WIDTHS = [
  { w: 360, h: 800 },
  { w: 768, h: 1024 },
  { w: 1440, h: 900 },
];
mkdirSync(SCREENS, { recursive: true });
mkdirSync(path.join(F1, "axe"), { recursive: true });

export function password() {
  const text = readFileSync(path.join(RUN, "personas.local"), "utf8");
  const match = text.match(/^AUDIT_PERSONA_PASSWORD=(.+)$/m);
  if (!match) throw new Error("no persona password in personas.local");
  return match[1].trim();
}

export const email = (slug) => `audit-${slug}@example.test`;

// Copy that must never reach a learner (CLAUDE.md "Copy"), plus retired words. Reviewed by hand: some hits are fine.
const BANNED = /\b(hold|holds|held|settle[ds]?|settlement|ledger|bucket[s]?|reserve[ds]?|reservation|gateway|webhook|order state|node[s]?|pipeline|graph|LLM|model[s]?|stage[s]?|OTP|token[s]?|verification|verify|final test|one attempt|Lesson Crafter|null|undefined|NaN|\[object Object\])\b/gi;

export class Shooter {
  constructor(browser, { group }) {
    this.browser = browser;
    this.group = group;
    this.log = path.join(F1, `checks-${group}.jsonl`);
  }

  async context(opts = {}) {
    const ctx = await this.browser.newContext({
      baseURL: BASE,
      viewport: { width: 1440, height: 900 },
      reducedMotion: opts.reducedMotion ?? "reduce",
      colorScheme: opts.colorScheme ?? "light",
      locale: "en-IN",
      timezoneId: "Asia/Kolkata",
      ...opts.extra,
    });
    // Nothing may leave this machine: any request that is not to localhost is aborted and noted.
    await ctx.route(/^(?!http:\/\/(localhost|127\.0\.0\.1)[:/]).*/, (route) => {
      const url = route.request().url();
      if (url.startsWith("data:") || url.startsWith("blob:")) return route.continue();
      appendFileSync(path.join(F1, "blocked-requests.txt"), `${this.group}\t${url}\n`);
      return route.abort();
    });
    return ctx;
  }

  static async csrf(page) {
    const read = async () => (await page.context().cookies()).find((c) => c.name === "csrftoken")?.value ?? "";
    return (await read()) || (await page.request.get("/api/auth/csrf").then(read));
  }

  static async api(page, method, p, data) {
    const r = await page.request.fetch(`/api${p}`, {
      method,
      data,
      headers: { "X-CSRFToken": await Shooter.csrf(page), "Content-Type": "application/json" },
    });
    return { status: r.status(), body: await r.json().catch(() => null) };
  }

  static async login(page, slug) {
    if (slug === "google") {
      const who = { subject: "audit-google", email: email("google"), name: "Gia Google" };
      await page.goto(`/api/auth/oauth/fake/start?fake=${encodeURIComponent(JSON.stringify(who))}`);
      await page.waitForLoadState("networkidle").catch(() => {});
      return;
    }
    const r = await Shooter.api(page, "POST", "/auth/login", { email: email(slug), password: password() });
    if (r.status !== 200) throw new Error(`login ${slug} -> ${r.status} ${JSON.stringify(r.body)?.slice(0, 200)}`);
  }

  static file(route, state, persona, width) {
    const slug = route === "/" ? "landing" : route.replace(/^\//, "").replace(/[\/\[\]?=&]+/g, "_").replace(/_+$/, "");
    return path.join(SCREENS, `${slug}__${state}__${persona}__${width}.png`);
  }

  async settle(page, ms = 700) {
    await page.waitForLoadState("networkidle", { timeout: 15_000 }).catch(() => {});
    await page.evaluate(() => document.fonts?.ready).catch(() => {});
    // Wait out skeletons (the app's loading placeholders) for up to 10 s, so a "populated" shot is not a loading one.
    await page.waitForFunction(() => !document.querySelector('[data-slot="skeleton"], .animate-pulse'), null, { timeout: 10_000 }).catch(() => {});
    await page.waitForTimeout(ms);
  }

  // Layout checks at the current width: horizontal overflow (and who causes it), small tap targets, banned copy.
  async checks(page) {
    return page.evaluate((bannedSource) => {
      const vw = document.documentElement.clientWidth;
      const overflow = document.documentElement.scrollWidth - vw;
      const offenders = [];
      if (overflow > 1) {
        for (const el of document.querySelectorAll("body *")) {
          const r = el.getBoundingClientRect();
          if (r.right > vw + 1 && r.width > 0 && getComputedStyle(el).position !== "fixed") {
            let p = el.parentElement, clipped = false;
            while (p) { const s = getComputedStyle(p); if (/(hidden|auto|scroll|clip)/.test(s.overflowX)) { clipped = true; break; } p = p.parentElement; }
            if (!clipped) offenders.push(`${el.tagName.toLowerCase()}.${(el.className?.baseVal ?? el.className ?? "").toString().slice(0, 60)} right=${Math.round(r.right)}`);
          }
          if (offenders.length > 6) break;
        }
      }
      const small = [];
      const tiny = [];
      for (const el of document.querySelectorAll("a[href], button, input:not([type=hidden]), select, textarea, [role=button], [role=radio], [role=tab], [role=checkbox], [role=switch], summary")) {
        const r = el.getBoundingClientRect();
        const s = getComputedStyle(el);
        if (r.width === 0 || r.height === 0 || s.visibility === "hidden") continue;
        // inline text links inside a sentence are exempt from the target-size rule
        if (el.tagName === "A" && s.display === "inline" && el.parentElement && /^(P|LI|SPAN|SMALL)$/.test(el.parentElement.tagName)) continue;
        const label = (el.getAttribute("aria-label") || el.innerText || el.getAttribute("name") || el.tagName).trim().replace(/\s+/g, " ").slice(0, 40);
        if (r.width < 24 || r.height < 24) tiny.push(`${label} ${Math.round(r.width)}x${Math.round(r.height)}`);
        else if (r.width < 44 || r.height < 44) small.push(`${label} ${Math.round(r.width)}x${Math.round(r.height)}`);
      }
      const text = document.body.innerText;
      const banned = [...new Set((text.match(new RegExp(bannedSource, "gi")) || []).map((w) => w.toLowerCase()))];
      const ctx = [];
      for (const word of banned.slice(0, 8)) {
        const i = text.toLowerCase().indexOf(word);
        ctx.push(text.slice(Math.max(0, i - 50), i + 50).replace(/\s+/g, " "));
      }
      const imgsNoAlt = [...document.images].filter((i) => !i.hasAttribute("alt")).map((i) => i.src.slice(0, 80));
      return { overflow, offenders, small: small.length, smallEx: small.slice(0, 8), tiny: tiny.length, tinyEx: tiny.slice(0, 8), banned, bannedCtx: ctx, imgsNoAlt, height: document.documentElement.scrollHeight };
    }, BANNED.source);
  }

  // One state of one route: a full-page shot at each width (or the widths asked for), checks at each, axe once at 360.
  async shot(page, route, state, persona, { widths = WIDTHS, axe = true, before, fullPage = true, wait = 700 } = {}) {
    const results = {};
    for (const size of widths) {
      await page.setViewportSize({ width: size.w, height: size.h });
      await this.settle(page, wait);
      if (before) await before(page, size.w);
      const file = Shooter.file(route, state, persona, size.w);
      try {
        await page.screenshot({ path: file, fullPage, animations: "disabled", timeout: 30_000 });
      } catch (e) {
        results[size.w] = { error: String(e).slice(0, 200) };
        continue;
      }
      results[size.w] = await this.checks(page).catch((e) => ({ error: String(e).slice(0, 200) }));
      if (axe && size.w === 360) {
        try {
          const a = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"]).analyze();
          results.axe = a.violations.map((v) => ({ id: v.id, impact: v.impact, n: v.nodes.length, ex: v.nodes.slice(0, 3).map((n) => ({ t: n.target.join(" "), s: (n.failureSummary || "").slice(0, 200), h: n.html.slice(0, 160) })) }));
        } catch (e) {
          results.axe = { error: String(e).slice(0, 200) };
        }
      }
    }
    appendFileSync(this.log, JSON.stringify({ route, state, persona, url: page.url(), results }) + "\n");
    console.log(`shot ${route} ${state} ${persona}`);
    return results;
  }
}

export async function fakeLlm(action, body = {}) {
  const r = await fetch(`${FAKE_LLM}/_control/${action}`, { method: "POST", body: JSON.stringify(body), headers: { "Content-Type": "application/json" } });
  return r.json();
}

export function exists(file) {
  return existsSync(file);
}
