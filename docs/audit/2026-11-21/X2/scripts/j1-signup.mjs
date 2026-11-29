// J1/J2/J3/J4: landing, sign-up with emailed code (through the UI), onboarding, profile; ledger after signup.
import { chromium, newContext, api, outboxCode, snap, shot, settle, writeResult, stopTrace, dump, summarize, email as em, password } from "./lib.mjs";
const browser = await chromium.launch();
const ctx = await newContext(browser, { tag: "j1", trace: true });
const page = await ctx.newPage();
const mail = `x2-${Date.now().toString(36)}@example.test`;
const steps = [];
const ok = (n, pass, extra = "") => { steps.push({ n, pass, extra }); console.log(pass ? "PASS" : "FAIL", n, extra); };
try {
  await page.goto("/");
  await settle(page);
  ok("landing renders", (await page.locator("h1").first().innerText()).length > 0, await page.locator("h1").first().innerText());
  await shot(page, "j1-landing");
  await page.goto("/auth");
  await page.getByRole("tab", { name: /create/i }).click();
  await page.locator("#name").fill("  X2 Tester  ");
  await page.locator("#email").fill(mail);
  await page.locator("#password").fill("X2-strong-pass-2026!");
  await page.locator('input[name="accept_terms"]').check();
  await shot(page, "j1-register-filled");
  await page.locator("form button[type=submit]").click();
  await page.waitForURL(/\/auth\/verify/, { timeout: 15000 });
  ok("register -> verify page", true, page.url().replace(/email=[^&]*/, "email=..."));
  const code = await outboxCode(page, mail, "signup_code");
  // first a wrong code
  const box = page.locator("input").first();
  await shot(page, "j1-verify");
  await page.locator('input[autocomplete="one-time-code"]').fill("000000");
  await settle(page, 800);
  ok("wrong code shows an error", /code|wrong|not right|try again/i.test(await page.locator("main").innerText()), (await page.locator("main").innerText()).replace(/\s+/g, " ").slice(0, 200));
  await shot(page, "j1-verify-wrong");
  // correct code
  await page.locator('input[autocomplete="one-time-code"]').fill(code);
  await page.locator("form button[type=submit]").click({ timeout: 3000 }).catch(() => {});
  await page.waitForURL(/\/onboarding/, { timeout: 20000 }).catch(() => {});
  ok("verify -> onboarding", /onboarding/.test(page.url()), page.url());
  const s1 = await snap(page, "after-signup");
  ok("30 signup credits", s1.balance === 30, JSON.stringify(s1));
  await shot(page, "j1-onboarding1");
  writeResult("j1-signup", { mail, steps });
  // keep for next script
  await page.context().storageState({ path: "/home/satyamkumarjha/WebDev/Lesson Crafter/docs/audit/2026-11-21/X2/logs/state-new.json" });
} catch (e) {
  ok("EXCEPTION", false, String(e).slice(0, 400));
  await shot(page, "j1-exception");
}
dump(ctx, "browser-events.jsonl");
console.log(JSON.stringify(summarize(ctx)));
await stopTrace(ctx, "j1-signup");
await browser.close();
