// J3 (Google via the stand-in provider), forgot/reset password (UI), J4 onboarding (UI) and profile time zone, wallet pages, streak page.
import { chromium, newContext, shot, settle, writeResult, stopTrace, dump, summarize, outboxCode, api, sleep, login, email, password } from "./lib.mjs";
import { newLearner, ledger, compact, PW, stamp } from "./flow.mjs";
const browser = await chromium.launch();
const steps = [];
const check = (n, pass, extra = "") => { steps.push({ n, pass, extra }); console.log(pass ? "PASS" : "FAIL", n, extra); };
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
writeResult("j7-reset", { steps });
await browser.close();
