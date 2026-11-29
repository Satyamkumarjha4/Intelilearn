// F2b-001 (follow-up lesson shows quick-check UI), F2b-003 (arrow keys turn the book page from the tab bar), F2b-005 (benign iframe error starts an LLM repair),
// F2b-006 (repair overlay has no way out).
import { chromium, newContext, shot, settle, writeResult, stopTrace, dump, summarize, sleep, fakeLlm } from "./lib.mjs";
import { ledger, compact, api, poll, PW } from "./flow.mjs";
const [mail, lid, fid] = process.argv.slice(2);
const browser = await chromium.launch();
const ctx = await newContext(browser, { tag: "j16", trace: true });
const page = await ctx.newPage(); await page.goto("/auth"); await api(page, "POST", "/auth/login", { email: mail, password: PW });
const steps = [];
const check = (n, pass, extra = "") => { steps.push({ n, pass, extra }); console.log(pass ? "PASS" : "FAIL", n, extra); };
// F2b-001
await page.goto(`/lessons/${fid}`); await settle(page, 2500);
const f = (await api(page, "GET", `/lessons/${fid}`)).body;
console.log("  followup lesson: entry", f.entry, "stage", f.stage, "followup_of", f.followup_of);
const stepper = (await page.locator("main").innerText()).replace(/\s+/g, " ").slice(0, 260);
const tabs = (await page.getByRole("tab").allInnerTexts()).join(" | ");
console.log("  stepper/text:", stepper); console.log("  tabs:", tabs);
await shot(page, "j16-followup-lesson");
check("F2b-001: a follow-up lesson (no quick check) does not show a Quick check step or tab", !/Quick check answers/i.test(tabs) && !/Diagnose/i.test(stepper), `tabs=${tabs}`);
// F2b-003
await page.goto(`/lessons/${lid}?tab=lesson`); await settle(page, 3000);
const heading0 = (await page.locator("main").innerText()).match(/Page \d of \d/)?.[0];
await page.getByRole("tab", { name: /^Lesson/ }).focus();
await page.keyboard.press("ArrowRight");
await sleep(800);
const afterKey = page.url().replace("http://localhost:7400", "");
const heading1 = (await page.locator("main").innerText()).match(/Page \d of \d/)?.[0];
const activeTab = await page.getByRole("tab", { selected: true }).first().innerText().catch(() => "?");
console.log(`  F2b-003: page before ${heading0}, after ArrowRight on the focused Lesson tab: ${heading1}; selected tab "${activeTab}"; url ${afterKey}`);
check("F2b-003: ArrowRight on the focused tab moves the tab focus, not the book page", heading0 === heading1, `${heading0} -> ${heading1}`);
await shot(page, "j16-arrow");
// F2b-005
await page.goto(`/lessons/${lid}?tab=lesson`); await settle(page, 3500);
const reqs = []; page.on("request", (r) => { if (/\/repair$/.test(r.url())) reqs.push(r.method() + " " + r.url().replace("http://localhost:7400/api", "")); });
const frame = page.frames().find((fr) => fr !== page.mainFrame());
console.log("  iframes/frames:", page.frames().length, "sandbox attr:", await page.locator("iframe").first().getAttribute("sandbox"));
await frame.evaluate(() => window.dispatchEvent(new ErrorEvent("error", { message: "ResizeObserver loop completed with undelivered notifications." })));
await sleep(3000);
console.log("  repair requests after a benign ResizeObserver error inside the lesson:", JSON.stringify(reqs));
const overlay = (await page.locator("main").innerText()).match(/Fixing[^.]*\./i)?.[0];
console.log("  overlay text:", overlay);
await shot(page, "j16-repair-overlay");
check("F2b-005: a benign ResizeObserver message does not start an automatic repair", reqs.length === 0, JSON.stringify(reqs));
console.log("  ledger", compact(ledger(mail, 3)));
// F2b-006: slow the repair and watch the overlay
await fakeLlm("reset"); await fakeLlm("fail", { mode: "timeout", schema: "text", times: 3, delay_s: 50 });
await page.goto(`/lessons/${lid}?tab=lesson`); await settle(page, 3500);
const fr2 = page.frames().find((fr) => fr !== page.mainFrame());
reqs.length = 0;
await fr2.evaluate(() => window.dispatchEvent(new ErrorEvent("error", { message: "Synthetic crash from X2", error: new Error("Synthetic crash from X2") })));
await sleep(5000);
console.log("  repair requests:", JSON.stringify(reqs));
const ov1 = await page.locator("main").innerText();
console.log("  at 5 s:", /Fixing/i.test(ov1) ? "overlay visible" : "no overlay");
await shot(page, "j16-repair-slow-5s");
const buttons = await page.getByRole("button").allInnerTexts();
console.log("  buttons while the overlay is up:", buttons.join(" | ").replace(/\s+/g, " ").slice(0, 200));
await page.keyboard.press("Escape"); await page.keyboard.press("Tab"); await page.keyboard.press("Tab");
const focused = await page.evaluate(() => document.activeElement?.tagName + ":" + (document.activeElement?.getAttribute("aria-label") || document.activeElement?.textContent || "").trim().slice(0, 40));
console.log("  keyboard focus (Tab x2) lands on:", focused);
await sleep(30000);
const ov2 = await page.locator("main").innerText();
console.log("  at 35 s:", /Fixing/i.test(ov2) ? "overlay still visible" : "overlay gone");
await fakeLlm("reset");
const run = (await api(page, "GET", `/lessons/${lid}`)).body;
console.log("  lesson stage", run.stage, "ledger", compact(ledger(mail, 3)));
writeResult("j16-lessonui", { steps });
dump(ctx, "browser-events.jsonl"); await stopTrace(ctx, "j16-lessonui");
await browser.close();
