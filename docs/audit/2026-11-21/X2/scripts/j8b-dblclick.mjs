// Pass 3: double and rapid clicks on every spend/submit action, counting what the server made (lessons, runs, holds, attempts).
import { chromium, shot, settle, writeResult, stopTrace, dump, summarize, fakeLlm } from "./lib.mjs";
import { newLearner, createLessonUI, ledger, compact, runDeck, nextBtn, topUp, api, poll, sleep } from "./flow.mjs";
const browser = await chromium.launch();
const [mail, id] = process.argv.slice(2);
const { newContext } = await import("./lib.mjs");
const { PW } = await import("./flow.mjs");
const ctx = await newContext(browser, { tag: "j8b", trace: true });
const page = await ctx.newPage(); await page.goto("/auth"); await api(page, "POST", "/auth/login", { email: mail, password: PW });
const steps = [];
const check = (n, pass, extra = "") => { steps.push({ n, pass, extra }); console.log(pass ? "PASS" : "FAIL", n, extra); };
const C = () => ledger(mail, 6);
const hc = (g, k) => g.counts.holds[k] ?? 0;
try {
  let g;
  const atts = (await api(page, "GET", `/lessons/${id}/test/attempts`)).body.attempts;
  const open = atts.find((a) => a.status === "in_progress");
  const sub = await api(page, "POST", `/lessons/${id}/test/attempts/${open.id}/submit`, {});
  console.log("  submit blank attempt:", sub.status);
  // 5. sheets
  await page.goto(`/lessons/${id}?tab=sheets`); await settle(page, 1500);
  await page.getByRole("button", { name: /add cheat sheet/i }).dblclick();
  await sleep(3000);
  g = C(); check("dblclick on 'Add cheat sheet': one sheet hold (3)", hc(g, "sheet.generate:held") + hc(g, "sheet.generate:committed") === 1, JSON.stringify(g.counts.holds) + " runs=" + JSON.stringify(g.counts.runs));
  await poll(page, `/lessons/${id}/materials`, (x) => JSON.stringify(x).includes("cheat_sheet") && !/generating|queued|running/.test(JSON.stringify(x)), 240_000, 2000);
  // 6. follow-up Foundation: double-click in the dialog
  await page.goto(`/lessons/${id}?tab=test`); await settle(page, 2000);
  await page.getByRole("button", { name: /foundation lesson/i }).first().click().catch(() => {});
  await page.waitForTimeout(1500);
  const fd = page.getByRole("dialog").getByRole("button", { name: /make a foundation lesson/i });
  if (await fd.count()) await fd.dblclick(); else console.log("  no foundation dialog");
  await sleep(4000);
  g = C(); check("dblclick on 'Make a Foundation lesson': one follow-up (5), 2 lessons", hc(g, "lesson.followup:held") + hc(g, "lesson.followup:committed") <= 1 && g.counts.lessons === 2, JSON.stringify(g.counts));
  // 7. quiz: Make my quiz dblclick
  await page.goto("/quizzes/new"); await settle(page, 800);
  await page.getByText("A topic", { exact: true }).click();
  await page.locator("#quiz-topic").fill("Fractions");
  await page.getByRole("button", { name: "Next", exact: true }).click();
  await page.getByRole("button", { name: "5", exact: true }).click();
  await page.getByRole("button", { name: "Next", exact: true }).click();
  await sleep(1500);
  await page.getByRole("button", { name: "Next", exact: true }).click();
  await sleep(600);
  await page.getByRole("button", { name: /make my quiz/i }).dblclick();
  await sleep(4000);
  g = C(); check("dblclick on 'Make my quiz': one quiz, one hold", g.counts.quizzes === 1 && hc(g, "quiz.create:held") + hc(g, "quiz.create:committed") === 1, JSON.stringify(g.counts));
  console.log("  final", compact(g));
  writeResult("j8b-dblclick", { mail, steps });
} catch (e) {
  check("EXCEPTION", false, String(e).slice(0, 500));
  await shot(page, "j8b-exception");
}
dump(ctx, "browser-events.jsonl");
console.log(JSON.stringify(summarize(ctx)));
await stopTrace(ctx, "j8b-dblclick");
await browser.close();
