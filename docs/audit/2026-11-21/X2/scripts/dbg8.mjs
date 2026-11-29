import { chromium, newContext, api, shot, settle } from "./lib.mjs";
import { PW, sh } from "./flow.mjs";
const row = sh(`
from accounts.models import User
from quizzes.models import QuickQuiz
u = User.objects.filter(email__startswith='x2-j4b-').order_by('-date_joined').first()
q = QuickQuiz.objects.filter(owner=u).order_by('created_at').first()
print('WHO', u.email, q.id)
`).split("\n").find((l) => l.startsWith("WHO")).split(" ");
const b = await chromium.launch(); const ctx = await newContext(b); const page = await ctx.newPage(); await page.goto("/auth"); await api(page, "POST", "/auth/login", { email: row[1], password: PW });
const q = (await api(page, "GET", `/quick-quizzes/${row[2]}`)).body; console.log("quiz", JSON.stringify({ stage: q.stage, latest: q.latest_score, att: q.attempts_count }));
const atts = (await api(page, "GET", `/quick-quizzes/${row[2]}/attempts`)).body; console.log(JSON.stringify(atts).slice(0, 500));
await page.goto(`/quizzes/${row[2]}`); await settle(page, 2500); await shot(page, "dbg8-quiz-result", { full: true });
const t = (await page.locator("main").innerText()).replace(/\s+/g, " "); console.log(t.slice(0, 900));
console.log("AI-graded mentions:", (t.match(/AI[- ]graded/gi) ?? []).length, "| buttons:", (await page.getByRole("button").allInnerTexts()).join(" | ").replace(/\s+/g, " ").slice(0, 300));
await page.goto("/quizzes"); await settle(page, 1500);
console.log("list:", (await page.locator("main").innerText()).replace(/\s+/g, " ").slice(0, 300));
await b.close();
