// Signed-in learner screens for the seeded personas: every learner route in its populated / empty / zero-credit form,
// loading (API held back) and error (API 500) states, the ready lesson's tabs and pages, the quiz result, menus and toasts.
import { execSync } from "node:child_process";
import { chromium, Shooter, WIDTHS } from "./lib.mjs";

const browser = await chromium.launch();
const s = new Shooter(browser, { group: "learner" });
const only = process.argv[2];
const want = (name) => !only || only.split(",").includes(name);
const [W360, W768, W1440] = WIDTHS;
const REPO = "/home/satyamkumarjha/WebDev/Lesson Crafter";
const COMPOSE = "docker compose -p socra-audit -f docker-compose.yml -f docker-compose.audit.yml -f docker-compose.audit-mock.yml --profile e2e";

export function djangoShell(code) {
  execSync(`${COMPOSE} exec -T backend python manage.py shell`, { cwd: REPO, input: code, stdio: ["pipe", "pipe", "pipe"] });
}

async function as(slug, opts) {
  const ctx = await s.context(opts);
  const page = await ctx.newPage();
  await page.goto("/auth");
  await Shooter.login(page, slug);
  return { ctx, page };
}

const list = (body) => body?.results ?? body?.items ?? body?.lessons ?? body?.quizzes ?? (Array.isArray(body) ? body : []);

const ROUTES = ["/lessons", "/lessons/new", "/quizzes", "/quizzes/new", "/wallet", "/wallet/history", "/streak", "/buy", "/profile"];

if (want("personas")) {
  const plan = {
    history: ROUTES,
    "zero-credits": ["/lessons", "/lessons/new", "/quizzes", "/quizzes/new", "/wallet", "/wallet/history", "/streak", "/buy"],
    weekly: ["/wallet", "/wallet/history", "/buy"],
    monthly: ["/wallet", "/buy"],
    "pro-plus": ["/wallet", "/buy"],
    streak: ["/streak", "/wallet"],
    hindi: ["/lessons", "/lessons/new", "/profile"],
    google: ["/lessons", "/profile"],
  };
  for (const [slug, routes] of Object.entries(plan)) {
    const { ctx, page } = await as(slug);
    for (const route of routes) {
      await page.goto(route);
      await s.shot(page, route, slug === "history" ? "populated" : slug === "zero-credits" ? "empty-zero" : "populated", slug);
    }
    await ctx.close();
  }
}

if (want("states")) {
  // Loading: every API call held for 6 s, shot at 1.2 s. Error: the route's API calls answer 500.
  const { ctx, page } = await as("history");
  for (const route of ROUTES) {
    await page.route("**/api/**", async (r) => {
      if (/\/api\/(auth|session|credits\/balance)/.test(r.request().url())) return r.continue();
      await new Promise((res) => setTimeout(res, 6000));
      return r.continue().catch(() => {});
    });
    for (const size of [W360, W1440]) {
      await page.setViewportSize({ width: size.w, height: size.h });
      await page.goto(route, { waitUntil: "commit" });
      await page.waitForTimeout(1500);
      await page.screenshot({ path: Shooter.file(route, "loading", "history", size.w), fullPage: false });
    }
    await page.unrouteAll({ behavior: "ignoreErrors" });
    await page.route("**/api/**", (r) => {
      const url = r.request().url();
      if (/\/api\/(auth|session|csrf)/.test(url) || r.request().method() !== "GET") return r.continue();
      return r.fulfill({ status: 500, contentType: "application/json", body: JSON.stringify({ error: { code: "server_error", message: "boom" } }) });
    });
    await page.goto(route);
    await s.shot(page, route, "api-error", "history", { widths: [W360, W1440], wait: 2500 });
    await page.unrouteAll({ behavior: "ignoreErrors" });
  }
  console.log("loading/error done");
  await ctx.close();
}

if (want("ready")) {
  const { ctx, page } = await as("history");
  const lessons = list((await Shooter.api(page, "GET", "/lessons")).body);
  const quizzes = list((await Shooter.api(page, "GET", "/quick-quizzes")).body);
  console.log("lessons", lessons.map((l) => `${l.id} ${l.stage} ${l.topic ?? l.title}`));
  console.log("quizzes", quizzes.map((q) => `${q.id} ${q.stage ?? q.status}`));
  const lesson = lessons.find((l) => l.stage === "ready") ?? lessons[0];
  if (lesson) {
    const base = `/lessons/${lesson.id}`;
    for (const [q, state] of [["?tab=lesson", "tab-lesson-intro"], ["?tab=lesson&page=core", "tab-lesson-core"], ["?tab=lesson&page=advanced", "tab-lesson-advanced"], ["?tab=test", "tab-test-results"], ["?tab=sheets", "tab-sheets"], ["?tab=answers", "tab-answers"]]) {
      await page.goto(base + q);
      await s.shot(page, "/lessons/[id]", state, "history", { wait: 3500 });
    }
    // Dark scheme of the lesson itself
    await page.emulateMedia({ colorScheme: "dark" });
    await page.goto(base + "?tab=lesson");
    await s.shot(page, "/lessons/[id]", "tab-lesson-dark", "history", { widths: [W360, W1440], wait: 3500 });
    await page.emulateMedia({ colorScheme: "light" });
  }
  for (const quiz of quizzes.slice(0, 2)) {
    await page.goto(`/quizzes/${quiz.id}`);
    await s.shot(page, "/quizzes/[id]", `result-${quiz.source_kind ?? quiz.source ?? "x"}`.replace(/[^a-z0-9-]/gi, ""), "history", { wait: 2500 });
  }
  await page.goto("/lessons/00000000-0000-4000-8000-000000000000");
  await s.shot(page, "/lessons/[id]", "not-found", "history", { widths: [W360, W1440], wait: 2500 });
  await page.goto("/quizzes/00000000-0000-4000-8000-000000000000");
  await s.shot(page, "/quizzes/[id]", "not-found", "history", { widths: [W360, W1440], wait: 2500 });
  // Account menu open
  await page.goto("/lessons");
  await page.setViewportSize({ width: 360, height: 800 });
  await s.settle(page);
  await page.getByRole("button", { name: "Account menu" }).click().catch(() => {});
  await page.waitForTimeout(500);
  await page.screenshot({ path: Shooter.file("/lessons", "account-menu-open", "history", 360) });
  await page.keyboard.press("Escape");
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.getByRole("button", { name: "Account menu" }).click().catch(() => {});
  await page.waitForTimeout(500);
  await page.screenshot({ path: Shooter.file("/lessons", "account-menu-open", "history", 1440) });
  await page.keyboard.press("Escape");
  // Delete dialog on a lesson card
  const del = page.getByRole("button", { name: /delete/i }).first();
  if (await del.count()) {
    await del.click().catch(() => {});
    await page.waitForTimeout(600);
    await page.screenshot({ path: Shooter.file("/lessons", "delete-dialog", "history", 1440) });
    await page.setViewportSize({ width: 360, height: 800 });
    await page.waitForTimeout(300);
    await page.screenshot({ path: Shooter.file("/lessons", "delete-dialog", "history", 360) });
    await page.keyboard.press("Escape");
  }
  // Dark /lessons, /wallet, /buy
  await page.emulateMedia({ colorScheme: "dark" });
  for (const r of ["/lessons", "/wallet", "/buy"]) {
    await page.goto(r);
    await s.shot(page, r, "dark", "history", { widths: [W360, W1440], axe: true });
  }
  await ctx.close();
}

if (want("zero")) {
  const { ctx, page } = await as("zero-credits");
  await page.goto("/lessons/new");
  await s.settle(page);
  await page.getByRole("textbox").first().fill("Photosynthesis in plants").catch(() => {});
  await s.shot(page, "/lessons/new", "zero-filled", "zero-credits");
  await page.setViewportSize({ width: 360, height: 800 });
  const go = page.getByRole("button", { name: /start|make|create|quick check/i }).last();
  await go.click().catch(() => {});
  await page.waitForTimeout(1200);
  await page.screenshot({ path: Shooter.file("/lessons/new", "402-toast", "zero-credits", 360), fullPage: false });
  await page.setViewportSize({ width: 1440, height: 900 });
  await go.click().catch(() => {});
  await page.waitForTimeout(1200);
  await page.screenshot({ path: Shooter.file("/lessons/new", "402-toast", "zero-credits", 1440), fullPage: false });
  await page.goto("/streak");
  await s.settle(page);
  const repair = page.getByRole("button", { name: /repair/i }).first();
  if (await repair.count()) { await repair.click().catch(() => {}); await page.waitForTimeout(1200); }
  await s.shot(page, "/streak", "repair-attempt", "zero-credits", { widths: [W360] });
  await ctx.close();
}

if (want("streak")) {
  // Credits about to run out, so the notices banner shows; then the repair.
  djangoShell(`
import uuid
from datetime import timedelta
from django.utils import timezone
from accounts.models import User
from credits.ledger import Ledger
user = User.objects.get(email="audit-streak@example.test")
Ledger().grant(user, "daily", 4, "f1-seed-" + uuid.uuid4().hex, expires_at=timezone.now() + timedelta(hours=10))
Ledger().grant(user, "purchase", 40, "f1-seed-" + uuid.uuid4().hex, expires_at=timezone.now() + timedelta(days=3))
`);
  const { ctx, page } = await as("streak");
  await page.goto("/lessons");
  await s.shot(page, "/lessons", "notices", "streak");
  await page.goto("/wallet");
  await s.shot(page, "/wallet", "notices", "streak");
  await page.goto("/streak");
  await s.shot(page, "/streak", "repairable", "streak");
  const repair = page.getByRole("button", { name: /repair/i }).first();
  if (await repair.count()) {
    await page.setViewportSize({ width: 360, height: 800 });
    await repair.click().catch(() => {});
    await page.waitForTimeout(800);
    await page.screenshot({ path: Shooter.file("/streak", "repair-confirm", "streak", 360), fullPage: false });
    const yes = page.getByRole("dialog").getByRole("button").filter({ hasText: /repair|yes|use/i }).first();
    if (await yes.count()) await yes.click().catch(() => {});
    await page.waitForTimeout(1500);
    await s.shot(page, "/streak", "repaired", "streak");
  }
  await ctx.close();
}

if (want("buy")) {
  const { ctx, page } = await as("weekly");
  await page.goto("/buy");
  await s.settle(page);
  // one-time amount box: pick a chip and type an odd amount
  await page.getByRole("radio", { name: /100/ }).first().click().catch(() => {});
  await s.shot(page, "/buy", "chip-picked", "weekly", { widths: [W360] });
  const box = page.getByRole("spinbutton").or(page.getByRole("textbox")).first();
  await box.fill("7").catch(() => {});
  await page.waitForTimeout(500);
  await s.shot(page, "/buy", "amount-below-min", "weekly", { widths: [W360, W1440] });
  await box.fill("100000").catch(() => {});
  await page.waitForTimeout(500);
  await s.shot(page, "/buy", "amount-huge", "weekly", { widths: [W360] });
  // Return page states without paying: an unknown order, and the confirming state.
  await page.goto("/buy/return?order=00000000-0000-4000-8000-000000000000");
  await s.shot(page, "/buy/return", "unknown-order", "weekly", { widths: [W360, W1440], wait: 3000 });
  await page.goto("/buy/return");
  await s.shot(page, "/buy/return", "no-order", "weekly", { widths: [W360, W1440], wait: 2000 });
  await ctx.close();
}

await browser.close();
