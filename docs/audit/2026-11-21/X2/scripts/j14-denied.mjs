// Pass 3: direct URLs of another persona's lesson, quiz, attempt, order, material; console routes as a non-staff learner and as a visitor.
import { chromium, newContext, login, api, shot, settle, writeResult, dump, email } from "./lib.mjs";
import { PW, newLearner, ledger, compact } from "./flow.mjs";
const browser = await chromium.launch();
const steps = [];
const check = (n, pass, extra = "") => { steps.push({ n, pass, extra }); console.log(pass ? "PASS" : "FAIL", n, extra); };
// owner: history persona
const o = await newContext(browser, { tag: "owner" }); const op = await o.newPage(); await op.goto("/auth"); await login(op, "history");
const lessons = (await api(op, "GET", "/lessons")).body.results; const lid = lessons[0].id;
const quizzes = (await api(op, "GET", "/quick-quizzes")).body.results; const qid = quizzes[0].id;
const att = (await api(op, "GET", `/lessons/${lid}/test/attempts`)).body.attempts[0].id;
const qatt = (await api(op, "GET", `/quick-quizzes/${qid}`)).body;
const qaid = qatt.open_attempt?.id ?? qatt.latest_attempt?.id ?? null;
// the owner buys? use the weekly persona's order
const w = await newContext(browser, { tag: "weekly" }); const wp = await w.newPage(); await wp.goto("/auth"); await login(wp, "weekly");
const orderId = (await api(wp, "GET", "/payments/orders")).body?.results?.[0]?.id ?? (await api(wp, "GET", "/payments/orders")).body?.[0]?.id;
console.log("ids", { lid, qid, att, qaid, orderId });
const bad = await newContext(browser, { tag: "intruder", trace: false }); const bp = await bad.newPage(); await bp.goto("/auth"); await login(bp, "monthly");
const probes = [
  ["GET", `/lessons/${lid}`], ["GET", `/lessons/${lid}/document`], ["GET", `/lessons/${lid}/test`], ["GET", `/lessons/${lid}/test/attempts`], ["GET", `/lessons/${lid}/test/attempts/${att}`],
  ["GET", `/lessons/${lid}/materials`], ["GET", `/lessons/${lid}/quizzes/diagnostic/review`], ["GET", `/quick-quizzes/${qid}`], ["GET", `/quick-quizzes/${qid}/attempts/${qaid}`],
  ["POST", `/lessons/${lid}/test/attempts`], ["POST", `/lessons/${lid}/followups`, { level: "foundation" }], ["POST", `/lessons/${lid}/materials`, { kinds: ["cheat_sheet"] }], ["DELETE", `/lessons/${lid}`], ["DELETE", `/quick-quizzes/${qid}`],
  ["GET", `/payments/orders/${orderId}`], ["GET", `/console/overview`], ["GET", `/console/learners`], ["GET", `/dev/outbox?email=audit-history@example.test`],
];
const rows = [];
for (const [m, p, body] of probes) {
  const r = await api(bp, m, p, body, m === "POST" ? { "Idempotency-Key": "x2-intruder-" + Math.random() } : {});
  rows.push({ m, p: p.replace(/[0-9a-f-]{36}/g, "{id}"), status: r.status, body: JSON.stringify(r.body).slice(0, 80) });
  console.log(m, p.replace(/[0-9a-f-]{36}/g, "{id}"), r.status, JSON.stringify(r.body).slice(0, 90));
}
check("another learner gets 403/404 on every lesson/quiz/order URL (no 200, no 5xx)", rows.filter((r) => !/outbox|console/.test(r.p)).every((r) => [403, 404].includes(r.status)), JSON.stringify(rows.filter((r) => ![403, 404].includes(r.status)).map((r) => `${r.m} ${r.p} ${r.status}`)));
check("console API is 404 for a non-staff learner", rows.filter((r) => /console/.test(r.p)).every((r) => r.status === 404), JSON.stringify(rows.filter((r) => /console/.test(r.p)).map((r) => r.status)));
const o2 = ledger("audit-history@example.test", 2); console.log("owner ledger", compact(o2));
// in the browser: the pages
for (const route of [`/lessons/${lid}`, `/lessons/${lid}?tab=test`, `/quizzes/${qid}`, "/console", "/console/learners", `/buy/return?order=${orderId}`, "/lessons/00000000-0000-0000-0000-000000000000", "/quizzes/not-a-uuid", "/lessons/not-a-uuid"]) {
  const resp = await bp.goto(route, { waitUntil: "domcontentloaded" }); await settle(bp, 1200);
  const txt = (await bp.locator("body").innerText()).replace(/\s+/g, " ").slice(0, 160);
  console.log("PAGE", route.replace(/[0-9a-f-]{36}/g, "{id}"), resp?.status(), bp.url().replace("http://localhost:7400", "").replace(/[0-9a-f-]{36}/g, "{id}"), "|", txt);
  await shot(bp, "j14-" + route.replace(/[^a-z0-9]+/gi, "_").slice(0, 40));
}
// visitor on learner and console pages
const v = await newContext(browser, { tag: "visitor" }); const vp = await v.newPage();
for (const route of ["/lessons", `/lessons/${lid}`, "/wallet", "/buy", "/console", "/console/payments", "/profile", "/streak", "/quizzes"]) {
  await vp.goto(route, { waitUntil: "domcontentloaded" }); await settle(vp, 600);
  console.log("VISITOR", route.replace(/[0-9a-f-]{36}/g, "{id}"), "->", vp.url().replace("http://localhost:7400", "").replace(/[0-9a-f-]{36}/g, "{id}"));
}
const vr = await vp.request.get("/api/lessons"); console.log("visitor GET /api/lessons", vr.status());
const vm = await vp.request.get("/api/dev/outbox?email=audit-history@example.test"); console.log("visitor GET /api/dev/outbox (test stack only)", vm.status());
writeResult("j14-denied", { steps, rows });
await browser.close();
