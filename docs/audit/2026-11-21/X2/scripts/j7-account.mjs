// J3 (Google via the stand-in provider), forgot/reset password (UI), J4 onboarding (UI) and profile time zone, wallet pages, streak page.
import { chromium, newContext, shot, settle, writeResult, stopTrace, dump, summarize, outboxCode, api, sleep, login, email, password } from "./lib.mjs";
import { newLearner, ledger, compact, PW, stamp } from "./flow.mjs";
const browser = await chromium.launch();
const steps = [];
const check = (n, pass, extra = "") => { steps.push({ n, pass, extra }); console.log(pass ? "PASS" : "FAIL", n, extra); };
// ---- Google, new person ----
if (!process.env.SKIP_GOOGLE) {
  const ctx = await newContext(browser, { tag: "j7g", trace: true });
  const page = await ctx.newPage();
  const sub = "x2-g-" + stamp();
  const who = { subject: sub, email: `x2-g-${sub}@example.test`, name: "Gita Google" };
  await page.goto("/auth"); await settle(page);
  await shot(page, "j7-auth-providers");
  console.log("  auth buttons:", (await page.getByRole("button").allInnerTexts()).join(" | ").replace(/\s+/g, " ").slice(0, 200), "| links:", (await page.getByRole("link").allInnerTexts()).join(" | ").replace(/\s+/g, " ").slice(0, 200));
  await page.goto(`/api/auth/oauth/fake/start?fake=${encodeURIComponent(JSON.stringify(who))}`);
  await settle(page, 1500);
  console.log("  after provider:", page.url().replace("http://localhost:7400", ""));
  check("new Google person is sent to /auth/finish", /\/auth\/finish/.test(page.url()), page.url());
  await shot(page, "j7-finish");
  console.log("  finish text:", (await page.locator("main").innerText()).replace(/\s+/g, " ").slice(0, 300));
  const before = ledger(who.email).error;   // no account yet
  await page.locator("input[name=accept_terms], input[type=checkbox]").first().check().catch(() => {});
  await page.locator("form button[type=submit]").click();
  await page.waitForURL(/\/onboarding|\/lessons/, { timeout: 15000 }).catch(() => {});
  check("finish -> signed in (onboarding)", /\/onboarding/.test(page.url()), page.url());
  let g = ledger(who.email); check("Google sign-up: 30 credits once", g.buckets === 30, compact(g));
  await ctx.clearCookies();
  await page.goto(`/api/auth/oauth/fake/start?fake=${encodeURIComponent(JSON.stringify(who))}`); await settle(page, 1500);
  console.log("  second Google sign-in:", page.url().replace("http://localhost:7400", ""));
  g = ledger(who.email); check("second Google sign-in: still 30 (no second grant), signed in", g.buckets === 30 && !/\/auth/.test(page.url()), page.url() + " " + compact(g));
  // staff via Google refused
  await ctx.clearCookies();
  await page.goto(`/api/auth/oauth/fake/start?fake=${encodeURIComponent(JSON.stringify({ subject: "x2-staff", email: email("staff"), name: "Staff" }))}`); await settle(page, 1500);
  console.log("  staff via Google ->", page.url().replace("http://localhost:7400", ""), (await page.locator("main").innerText()).replace(/\s+/g, " ").slice(0, 160));
  check("staff account refused through Google", /\/auth/.test(page.url()) || /error|can.t|not allowed/i.test(await page.locator("body").innerText()), page.url());
  // takeover: an unverified/legacy account? (not seeded) -> skipped
  dump(ctx, "browser-events.jsonl"); await stopTrace(ctx, "j7-google"); await ctx.close();
}
// ---- forgot / reset password through the UI ----
{
  const { ctx, page, mail } = await newLearner(browser, "j7p", { ctxOpts: { trace: true } });
  await ctx.clearCookies();
  await sleep(62_000);
  await page.goto("/auth/forgot"); await settle(page);
  await page.locator("#email").fill(mail);
  await page.locator("form button[type=submit]").click();
  await page.waitForURL(/\/auth\/reset/, { timeout: 15000 }).catch(() => {});
  console.log("  after forgot:", page.url().replace(/email=[^&]*/, "email=..."));
  const code = await outboxCode(page, mail, "reset_code");
  await page.locator('input[autocomplete="one-time-code"]').fill(code);
  await page.locator("#new_password").fill("Brand-new-pass-2026!");
  await shot(page, "j7-reset");
  await page.locator("form button[type=submit]").click();
  await page.waitForURL(/\/onboarding|\/lessons/, { timeout: 15000 }).catch(() => {});
  check("reset by code signs the learner in", !/\/auth/.test(page.url()), page.url());
  const old = await api(page, "POST", "/auth/login", { email: mail, password: PW });
  check("old password no longer works", old.status === 400 || old.status === 401 || old.status === 403, String(old.status));
  const nw = await api(page, "POST", "/auth/login", { email: mail, password: "Brand-new-pass-2026!" });
  check("new password works", nw.status === 200, String(nw.status));
  // same reply for an unknown address
  const unk = await api(page, "POST", "/auth/password/forgot", { email: "nobody-x2@example.test" });
  const kn = await api(page, "POST", "/auth/password/forgot", { email: mail });
  check("forgot answers the same for a known and an unknown address", unk.status === kn.status, `${unk.status} vs ${kn.status}`);
  dump(ctx, "browser-events.jsonl"); await stopTrace(ctx, "j7-reset"); await ctx.close();
}
// ---- onboarding UI + profile time zone ----
{
  const { ctx, page, mail } = await newLearner(browser, "j7o", { onboard: false, ctxOpts: { trace: true } });
  await page.goto("/onboarding"); await settle(page, 1200);
  const tiles = (label) => page.getByRole("radiogroup", { name: label }).getByRole("radio");
  await tiles("Where are you in your studies?").first().click();
  const grade = page.locator('[role=radiogroup][aria-labelledby="grade-question"] [role=radio]');
  if (await grade.count()) await grade.nth(1).click();
  await page.getByRole("button", { name: "Continue" }).click();
  await tiles("How do you learn best?").first().click();
  await page.getByRole("button", { name: "Continue" }).click();
  await tiles("What's your main goal?").first().click();
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByRole("radiogroup", { name: "Lesson language" }).waitFor();
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByRole("radiogroup", { name: "Topics picked for you" }).waitFor({ timeout: 30000 });
  await shot(page, "j7-onboarding-topics");
  const prof = (await api(page, "GET", "/profile")).body;
  check("profile saved by onboarding", !!prof?.education_level, JSON.stringify(prof).slice(0, 200));
  await page.reload(); await settle(page, 1200);
  check("refresh on step 5 stays on setup (lc_setting_up)", /onboarding/.test(page.url()), page.url());
  await page.getByRole("radiogroup", { name: "Topics picked for you" }).getByRole("radio").first().click();
  await page.getByRole("button", { name: /continue|start|go|make/i }).last().click().catch(() => {});
  await page.waitForURL(/\/lessons\/new/, { timeout: 10000 }).catch(() => {});
  check("first topic pick -> /lessons/new with the topic filled", /\/lessons\/new/.test(page.url()) && (await page.locator("#topic").inputValue().catch(() => "")).length > 0, page.url() + " topic=" + (await page.locator("#topic").inputValue().catch(() => "")));
  // time zone: first change free, second blocked 30 days
  const t1 = await api(page, "PATCH", "/profile", { timezone: "Asia/Kolkata" });
  const t2 = await api(page, "PATCH", "/profile", { timezone: "Europe/London" });
  const t3 = await api(page, "PATCH", "/profile", { timezone: "America/New_York" });
  console.log("  timezone changes:", t1.status, t2.status, t3.status, JSON.stringify(t3.body).slice(0, 120));
  check("time zone: a second change within 30 days is refused (409)", t3.status === 409, `${t1.status}/${t2.status}/${t3.status}`);
  dump(ctx, "browser-events.jsonl"); await stopTrace(ctx, "j7-onboarding"); await ctx.close();
}
writeResult("j7-account", { steps });
await browser.close();
