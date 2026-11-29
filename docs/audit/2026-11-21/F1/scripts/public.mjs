// Signed-out screens: landing (with the sample Quick check, FAQ open, reduced motion off), auth pages and their errors,
// legal pages, not-found, a signed-out visit to a guarded page.
import { chromium, Shooter, WIDTHS } from "./lib.mjs";

const browser = await chromium.launch();
const s = new Shooter(browser, { group: "public" });
const only = process.argv[2];
const want = (name) => !only || only.split(",").includes(name);

async function fresh(opts) {
  const ctx = await s.context(opts);
  return { ctx, page: await ctx.newPage() };
}

if (want("landing")) {
  const { ctx, page } = await fresh();
  await page.goto("/");
  await s.shot(page, "/", "populated", "visitor");
  // The sample Quick check: answer the three cards, then the result.
  await page.setViewportSize({ width: 1440, height: 900 });
  for (let i = 0; i < 3; i++) {
    const group = page.getByRole("group", { name: "Answers" }).first();
    await group.getByRole("button").first().click().catch(() => {});
    await page.waitForTimeout(400);
    if (i === 0) await s.shot(page, "/", "sample-answered", "visitor", { fullPage: false, axe: true });
    const next = page.getByRole("button", { name: /next|see|result|continue/i }).first();
    await next.click().catch(() => {});
    await page.waitForTimeout(400);
  }
  await s.shot(page, "/", "sample-result", "visitor", { fullPage: false });
  // FAQ open
  await page.goto("/#faq");
  await s.settle(page);
  const items = page.locator("#faq summary, #faq [aria-expanded]");
  const n = await items.count();
  for (let i = 0; i < Math.min(n, 3); i++) await items.nth(i).click().catch(() => {});
  await page.locator("#faq").scrollIntoViewIfNeeded().catch(() => {});
  await s.shot(page, "/", "faq-open", "visitor", { fullPage: false, axe: false });
  await page.goto("/#pricing");
  await s.shot(page, "/", "pricing-section", "visitor", { fullPage: false, axe: false });
  await ctx.close();
  // Pricing API down: what does the landing show?
  const b = await fresh();
  await b.page.route("**/api/public/pricing", (r) => r.fulfill({ status: 500, body: "{}" }));
  await b.page.route("**/api/public/testimonials", (r) => r.fulfill({ status: 500, body: "{}" }));
  await b.page.goto("/#pricing");
  await s.shot(b.page, "/", "pricing-api-error", "visitor", { widths: [WIDTHS[0], WIDTHS[2]], fullPage: false });
  await b.ctx.close();
  // Motion on (no reduced motion) and dark scheme, one width each
  const c = await fresh({ reducedMotion: "no-preference", colorScheme: "dark" });
  await c.page.goto("/");
  await s.shot(c.page, "/", "dark-motion", "visitor", { widths: [WIDTHS[0], WIDTHS[2]] });
  await c.ctx.close();
}

if (want("auth")) {
  const { ctx, page } = await fresh();
  await page.goto("/auth");
  await s.shot(page, "/auth", "signin", "visitor");
  await page.setViewportSize({ width: 360, height: 800 });
  // empty submit and a wrong password
  await page.getByRole("button", { name: /^sign in$/i }).last().click().catch(() => {});
  await s.shot(page, "/auth", "signin-empty-submit", "visitor", { widths: [WIDTHS[0]] });
  await page.getByLabel(/email/i).first().fill("audit-weekly@example.test").catch(() => {});
  await page.getByLabel(/password/i).first().fill("not-the-password-1").catch(() => {});
  await page.getByRole("button", { name: /^sign in$/i }).last().click().catch(() => {});
  await page.waitForTimeout(1500);
  await s.shot(page, "/auth", "signin-wrong-password", "visitor", { widths: [WIDTHS[0], WIDTHS[2]] });
  // register tab
  await page.goto("/auth?mode=register");
  await s.settle(page);
  const tab = page.getByRole("tab", { name: /create/i }).or(page.getByRole("button", { name: /create an account|create account/i })).first();
  await tab.click().catch(() => {});
  await s.shot(page, "/auth", "register", "visitor");
  await page.setViewportSize({ width: 360, height: 800 });
  await page.getByRole("button", { name: /create account/i }).last().click().catch(() => {});
  await s.shot(page, "/auth", "register-empty-submit", "visitor", { widths: [WIDTHS[0]] });
  // weak password feedback
  await page.getByLabel(/password/i).first().fill("abc").catch(() => {});
  await s.shot(page, "/auth", "register-weak-password", "visitor", { widths: [WIDTHS[0]] });
  // a full sign-up to reach the code screen
  const addr = `f1-visitor-${Date.now()}@example.test`;
  await page.getByLabel(/name/i).first().fill("Fia Visitor").catch(() => {});
  await page.getByLabel(/email/i).first().fill(addr).catch(() => {});
  await page.getByLabel(/password/i).first().fill("Strong-pass-2026!").catch(() => {});
  const terms = page.getByRole("checkbox").first();
  await terms.check().catch(() => terms.click().catch(() => {}));
  await page.getByRole("button", { name: /create account/i }).last().click().catch(() => {});
  await page.waitForURL(/\/auth\/verify/, { timeout: 15_000 }).catch(() => {});
  await s.shot(page, "/auth/verify", "signup-code", "visitor");
  await page.setViewportSize({ width: 360, height: 800 });
  await page.getByLabel("6-digit code").fill("000000").catch(() => {});
  await page.waitForTimeout(2000);
  await s.shot(page, "/auth/verify", "wrong-code", "visitor", { widths: [WIDTHS[0], WIDTHS[2]] });
  await ctx.close();

  const f = await fresh();
  await f.page.goto("/auth/forgot");
  await s.shot(f.page, "/auth/forgot", "form", "visitor");
  await f.page.getByLabel(/email/i).first().fill("someone@example.test").catch(() => {});
  await f.page.getByRole("button").filter({ hasText: /send|reset|code/i }).first().click().catch(() => {});
  await f.page.waitForTimeout(2000);
  await s.shot(f.page, "/auth/forgot", "sent", "visitor", { widths: [WIDTHS[0], WIDTHS[2]] });
  await f.page.goto("/auth/reset?email=someone%40example.test");
  await s.shot(f.page, "/auth/reset", "form", "visitor");
  await f.page.setViewportSize({ width: 360, height: 800 });
  await f.page.getByRole("button").filter({ hasText: /password|save|reset|set/i }).last().click().catch(() => {});
  await f.page.waitForTimeout(1500);
  await s.shot(f.page, "/auth/reset", "empty-submit", "visitor", { widths: [WIDTHS[0]] });
  await f.page.goto("/auth/verify");
  await s.shot(f.page, "/auth/verify", "no-ticket", "visitor", { widths: [WIDTHS[0], WIDTHS[2]] });
  // Google: a new person ends on "One last step"; an unconfirmed email is refused
  const who = { subject: `f1-${Date.now()}`, email: `f1-google-${Date.now()}@example.test`, name: "Gopal New" };
  await f.page.goto(`/api/auth/oauth/fake/start?fake=${encodeURIComponent(JSON.stringify(who))}`);
  await f.page.waitForURL(/\/auth\/finish/, { timeout: 15_000 }).catch(() => {});
  await s.shot(f.page, "/auth/finish", "form", "visitor-google");
  const bad = { subject: `f1b-${Date.now()}`, email: `f1-bad-${Date.now()}@example.test`, email_verified: false };
  await f.page.goto(`/api/auth/oauth/fake/start?fake=${encodeURIComponent(JSON.stringify(bad))}`);
  await f.page.waitForTimeout(2000);
  await s.shot(f.page, "/auth", "google-refused", "visitor", { widths: [WIDTHS[0], WIDTHS[2]] });
  await f.ctx.close();
}

if (want("static")) {
  const { ctx, page } = await fresh();
  for (const route of ["/privacy", "/terms", "/contact"]) {
    await page.goto(route);
    await s.shot(page, route, "static", "visitor");
  }
  await page.goto("/this-page-does-not-exist");
  await s.shot(page, "/not-found", "visitor", "visitor");
  await page.goto("/lessons");
  await s.settle(page);
  await s.shot(page, "/lessons", "signed-out-redirect", "visitor", { widths: [WIDTHS[0]] });
  await page.goto("/console");
  await s.settle(page);
  await s.shot(page, "/console", "signed-out", "visitor", { widths: [WIDTHS[0]] });
  await ctx.close();
}

await browser.close();
