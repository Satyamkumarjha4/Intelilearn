// Hand checks, scripted: keyboard-only walk (focus order, visible focus ring, traps), skip link, form error
// announcements, and running animations with and without reduced motion. Writes F1/a11y-keyboard.json.
import { writeFileSync } from "node:fs";
import path from "node:path";
import { chromium, Shooter, F1 } from "./lib.mjs";

const browser = await chromium.launch();
const s = new Shooter(browser, { group: "a11y" });
const out = {};

async function walk(page, n, label) {
  const steps = [];
  for (let i = 0; i < n; i++) {
    await page.keyboard.press("Tab");
    await page.waitForTimeout(120);
    steps.push(
      await page.evaluate(() => {
        const el = document.activeElement;
        if (!el || el === document.body) return { el: "body" };
        const cs = getComputedStyle(el);
        const ring = (cs.outlineStyle !== "none" && parseFloat(cs.outlineWidth) > 0) || (cs.boxShadow && cs.boxShadow !== "none");
        const r = el.getBoundingClientRect();
        const name = (el.getAttribute("aria-label") || el.innerText || el.getAttribute("placeholder") || el.getAttribute("name") || "").trim().replace(/\s+/g, " ").slice(0, 40);
        return { el: el.tagName.toLowerCase() + (el.getAttribute("role") ? `[${el.getAttribute("role")}]` : ""), name, ring, visible: r.width > 0 && r.bottom > 0 && r.top < innerHeight + 2000 };
      }),
    );
  }
  out[label] = steps;
  return steps;
}

{
  const ctx = await s.context();
  const page = await ctx.newPage();
  await page.goto("/");
  await s.settle(page, 1500);
  await walk(page, 14, "landing");
  await page.screenshot({ path: Shooter.file("/", "keyboard-focus-step14", "visitor", 1440) });
  await page.goto("/auth");
  await s.settle(page, 1500);
  await walk(page, 10, "auth-signin");
  await page.screenshot({ path: Shooter.file("/auth", "keyboard-focus", "visitor", 1440) });
  // submit empty with Enter from the email field and read how the errors are exposed
  await page.locator("input[type=email], input[name=email]").first().focus();
  await page.keyboard.press("Enter");
  await page.waitForTimeout(800);
  out["auth-errors"] = await page.evaluate(() =>
    [...document.querySelectorAll("input")].map((i) => ({
      name: i.name, invalid: i.getAttribute("aria-invalid"), describedby: i.getAttribute("aria-describedby"),
      described: (i.getAttribute("aria-describedby") || "").split(" ").map((id) => document.getElementById(id)?.innerText).filter(Boolean),
      focused: document.activeElement === i,
    })).concat([{ alerts: [...document.querySelectorAll("[role=alert],[aria-live]")].map((a) => `${a.getAttribute("role") || "live=" + a.getAttribute("aria-live")}: ${a.innerText.slice(0, 60)}`) }]),
  );
  // animations with motion allowed vs reduced
  for (const motion of ["no-preference", "reduce"]) {
    await page.emulateMedia({ reducedMotion: motion });
    await page.goto("/");
    await page.waitForTimeout(1500);
    out[`landing-animations-${motion}`] = await page.evaluate(() => document.getAnimations().map((a) => `${a.constructor.name}:${a.animationName || a.transitionProperty || ""}:${a.effect?.target?.className?.toString().slice(0, 50)}`).slice(0, 20));
  }
  await ctx.close();
}

{
  const ctx = await s.context();
  const page = await ctx.newPage();
  await page.goto("/auth");
  await Shooter.login(page, "history");
  await page.goto("/lessons/new");
  await s.settle(page, 2000);
  await walk(page, 18, "lessons-new");
  await page.screenshot({ path: Shooter.file("/lessons/new", "keyboard-focus", "history", 1440), fullPage: true });
  await page.goto("/lessons");
  await s.settle(page, 2000);
  await walk(page, 12, "lessons");
  await page.screenshot({ path: Shooter.file("/lessons", "keyboard-focus", "history", 1440) });
  await page.goto("/buy");
  await s.settle(page, 2000);
  await walk(page, 16, "buy");
  await page.screenshot({ path: Shooter.file("/buy", "keyboard-focus", "history", 1440), fullPage: true });
  await ctx.close();
}

writeFileSync(path.join(F1, "a11y-keyboard.json"), JSON.stringify(out, null, 1));
await browser.close();
