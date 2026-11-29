// Prices through the API with ledger: quiz-result lesson (9), recommended lesson (9), lessons-sourced quiz (+1), sheets-only (3 now / 4 rated), duplicate requests with the same Idempotency-Key.
import { chromium, newContext, api, writeResult, sleep } from "./lib.mjs";
import { PW, sh, ledger, compact, poll } from "./flow.mjs";
const row = sh(`
from accounts.models import User
from quizzes.models import QuickQuiz
u = User.objects.filter(email__startswith='x2-j4b-').order_by('-date_joined').first()
q = QuickQuiz.objects.filter(owner=u).order_by('created_at').first()
a = q.attempts.filter(attempt_no=1).first()
print('WHO', u.email, q.id, a.id)
`).split("\n").find((l) => l.startsWith("WHO")).split(" ");
const [, mail, qid, aid] = row;
const b = await chromium.launch(); const ctx = await newContext(b); const page = await ctx.newPage(); await page.goto("/auth"); await api(page, "POST", "/auth/login", { email: mail, password: PW });
const steps = [];
const check = (n, pass, extra = "") => { steps.push({ n, pass, extra }); console.log(pass ? "PASS" : "FAIL", n, extra); };
const bal = () => ledger(mail, 3).buckets;
let b0 = bal();
const k = () => "x2-" + Math.random().toString(36).slice(2);
const r1 = await api(page, "POST", `/quick-quizzes/${qid}/create-lesson`, { attempt_id: aid }, { "Idempotency-Key": k() });
await sleep(2500); let b1 = bal();
console.log("  create-lesson from quiz result:", r1.status, JSON.stringify(r1.body).slice(0, 120), "cost", b0 - b1);
check("lesson from a topic-quiz result costs 9", b0 - b1 === 9, `${b0}->${b1} (${r1.status})`);
// same key twice
const key = k();
b0 = bal();
const a1 = await api(page, "POST", "/lessons", { topic: "Idempotent topic", entry: "diagnostic" }, { "Idempotency-Key": key });
const a2 = await api(page, "POST", "/lessons", { topic: "Idempotent topic", entry: "diagnostic" }, { "Idempotency-Key": key });
await sleep(2000); b1 = bal();
console.log("  same Idempotency-Key twice:", a1.status, a1.body?.lesson_id?.slice(0, 8), "|", a2.status, a2.body?.lesson_id?.slice(0, 8), "cost", b0 - b1);
check("the same Idempotency-Key twice makes one lesson and takes 3 once", a1.body?.lesson_id === a2.body?.lesson_id && b0 - b1 === 3, `${a1.status}/${a2.status} cost ${b0 - b1}`);
// no key twice (what the frontend sends, X1-003)
b0 = bal();
const n1 = await api(page, "POST", "/lessons", { topic: "No key topic", entry: "diagnostic" });
const n2 = await api(page, "POST", "/lessons", { topic: "No key topic", entry: "diagnostic" });
await sleep(2000); b1 = bal();
console.log("  no key twice:", n1.status, n2.status, "cost", b0 - b1);
check("(X1-003 effect) two identical creates with no key charge twice", b0 - b1 === 6, `cost ${b0 - b1}`);
// sheets-only
b0 = bal();
const s1 = await api(page, "POST", "/lessons", { topic: "Sheets only topic", entry: "diagnostic", intent: "sheets", sheets: ["cheat_sheet", "revision_sheet"] }, { "Idempotency-Key": k() });
await sleep(2000); b1 = bal();
console.log("  sheets-only (quick check route, both sheets):", s1.status, "cost now", b0 - b1);
check("sheets-only by Quick check: 3 now", b0 - b1 === 3, String(b0 - b1));
b0 = bal();
const s2 = await api(page, "POST", "/lessons", { topic: "Sheets rated", entry: "self_rating", self_rating: 3, intent: "sheets", sheets: ["cheat_sheet", "revision_sheet"] }, { "Idempotency-Key": k() });
await sleep(2000); b1 = bal();
console.log("  sheets-only self-rated, both sheets:", s2.status, "cost now", b0 - b1);
check("sheets-only self-rated: 2 per sheet = 4 at once", b0 - b1 === 4, String(b0 - b1));
// lessons-sourced quiz
const lessons = (await api(page, "GET", "/lessons")).body.results.filter((l) => l.stage === "ready");
b0 = bal();
const lq = await api(page, "POST", "/quick-quizzes", { source: { type: "lessons", lesson_ids: lessons.slice(0, 1).map((l) => l.id) }, num_questions: 5, types: ["mcq"], level: { mode: "self_rating", rating: 3 } }, { "Idempotency-Key": k() });
await sleep(2000); b1 = bal();
console.log("  lessons-sourced quiz (5 q):", lq.status, JSON.stringify(lq.body).slice(0, 100), "cost", b0 - b1, "ready lessons:", lessons.length);
check("quiz from lessons, 5 questions: tier 1 + 1 = 2", b0 - b1 === 2, `${lq.status} cost ${b0 - b1}`);
// insufficient credits: 402 with nothing stored
const g = ledger(mail, 4); console.log("  final", compact(g));
check("ledger consistent after all", g.consistent && g.held.length >= 0, compact(g));
writeResult("j18-prices", { steps });
await b.close();
