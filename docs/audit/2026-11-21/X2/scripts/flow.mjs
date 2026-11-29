// Shared flow helpers for the journey scripts (UI-driven where the UI is the subject, API where it is not).
import { execFileSync } from "node:child_process";
import { api, outboxCode, sleep, poll, note, newContext, snap } from "./lib.mjs";

export const nextBtn = (page) => page.locator("[data-deck-continue]");
const HERE = "/home/satyamkumarjha/WebDev/Lesson Crafter/docs/audit/2026-11-21/X2/scripts";

export function ledger(mail, n = 8) {
  const out = execFileSync("python3", [`${HERE}/ledger.py`, mail, String(n)], { encoding: "utf8" });
  try { const j = JSON.parse(out); note("ledger.jsonl", { ...j, via: "db" }); return j; } catch { return { error: out.slice(0, 300) }; }
}
export function sh(code) {
  return execFileSync("bash", [`${HERE}/x2c.sh`, "exec", "-T", "backend", "python", "manage.py", "shell", "-c", code], { encoding: "utf8" });
}
export const compact = (l) => `bal=${l.buckets} txsum=${l.txsum} ${l.consistent ? "consistent" : "INCONSISTENT"} held=${JSON.stringify(l.held)} last=${l.rows?.slice(0, 5).map((r) => `${r.type}${r.amt >= 0 ? "+" : ""}${r.amt}@${r.action}${r.hold ? "(" + r.hold + ")" : ""}`).join(" ")}`;

export const PW = "X2-strong-pass-2026!";
export const stamp = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 5);

// A fresh learner through the API (the UI sign-up is exercised in j1), signed in on a new context.
export async function newLearner(browser, tag, { onboard = true, ctxOpts = {} } = {}) {
  const ctx = await newContext(browser, { tag, ...ctxOpts });
  const page = await ctx.newPage();
  await page.goto("/auth");
  const mail = `x2-${tag}-${stamp()}@example.test`;
  const reg = await api(page, "POST", "/auth/register", { name: "Asha Learner", email: mail, password: PW, accept_terms: true });
  if (reg.status !== 202) throw new Error(`register ${reg.status} ${JSON.stringify(reg.body)}`);
  const code = await outboxCode(page, mail, "signup_code");
  const v = await api(page, "POST", "/auth/verify", { email: mail, code, purpose: "signup" });
  if (v.status !== 200) throw new Error(`verify ${v.status}`);
  if (onboard) await api(page, "PUT", "/profile", { education_level: "school", grade_or_year: "7", field_of_study: "", learning_preference: "mixed", goal: "exam_prep", preferred_language: "en", notes: "" });
  return { ctx, page, mail };
}

export async function pick(page, locator) {
  for (let i = 0; i < 20; i++) {
    if ((await locator.getAttribute("aria-checked").catch(() => null)) === "true") return;
    await locator.click({ timeout: 5000 }).catch(() => {});
    await page.waitForTimeout(250);
  }
}

// "right" picks the option containing "true statement" (the fake LLM's marker), "dk" the don't-know option.
export async function answerCard(page, how) {
  if (how === "dk") {
    const b = page.getByRole("button", { name: /don.t know/i }).or(page.getByRole("radio", { name: /don.t know/i })).first();
    await b.waitFor({ timeout: 120_000 });
    for (let i = 0; i < 10; i++) { await b.click({ timeout: 4000 }).catch(() => {}); await page.waitForTimeout(250); if ((await b.getAttribute("aria-checked").catch(() => null)) === "true" || (await b.getAttribute("aria-pressed").catch(() => null)) === "true") return; if (await nextBtn(page).isEnabled().catch(() => false)) return; }
    return;
  }
  const group = page.getByRole("radiogroup", { name: "Answers" }).first();
  await group.waitFor({ timeout: 120_000 });
  const radios = group.getByRole("radio");
  const texts = await radios.allInnerTexts();
  let idx = texts.findIndex((t) => (how === "right" ? /true statement/.test(t) : how === "wrong" ? /Wrong/.test(t) : /don.t know/i.test(t)));
  if (idx < 0) idx = 0;
  await pick(page, radios.nth(idx));
}
export async function advance(page) {
  const b = nextBtn(page);
  const label = (await b.innerText().catch(() => "")) || "";
  await b.click({ timeout: 10_000 }).catch(() => {});
  await page.waitForTimeout(500);
  return label;
}
export async function runDeck(page, how, max = 14) {
  for (let i = 0; i < max; i++) {
    await answerCard(page, how);
    const label = await advance(page);
    if (/finish|hand in|send/i.test(label)) return label;
  }
  return "?";
}
export async function createLessonUI(page, topic) {
  await page.goto("/lessons/new");
  await page.locator("#topic").fill(topic);
  await page.locator("form button[type=submit]").click();
  await page.waitForURL(/\/lessons\/[0-9a-f-]{36}/, { timeout: 30_000 });
  return /\/lessons\/([0-9a-f-]{36})/.exec(page.url())[1];
}
export const stageOf = async (page, id) => (await api(page, "GET", `/lessons/${id}`)).body;
export { api, poll, sleep, snap };

export function topUp(mail, amount) {
  return sh(`
from accounts.models import User
from credits.ledger import Ledger
import uuid
u = User.objects.get(email=${JSON.stringify(mail)})
Ledger().adjust(u, ${amount}, "x2-" + uuid.uuid4().hex, reason="x2 top-up", actor="x2")
print("TOPPED")
`);
}
