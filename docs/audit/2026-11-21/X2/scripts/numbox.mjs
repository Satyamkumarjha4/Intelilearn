import { chromium, newContext, shot, settle, sleep, api } from "./lib.mjs";
import { sh, PW, nextBtn, advance, pick } from "./flow.mjs";
const row = sh(`
from accounts.models import User
from quizzes.models import QuickQuiz
u = User.objects.filter(email__startswith='x2-j4b-').order_by('-date_joined').first()
q = QuickQuiz.objects.filter(owner=u).order_by('created_at').first()
print('WHO', u.email, q.id)
`).split("\n").find((l) => l.startsWith("WHO")).split(" ");
const b = await chromium.launch(); const ctx = await newContext(b); const page = await ctx.newPage(); await page.goto("/auth"); await api(page, "POST", "/auth/login", { email: row[1], password: PW });
await page.goto(`/quizzes/${row[2]}`); await nextBtn(page).waitFor({ timeout: 30000 });
const reqs = []; page.on("request", (r) => { if (r.method() === "PUT" && /answers/.test(r.url())) reqs.push(r.postData()); });
for (let i = 0; i < 12; i++) {
  const radios = page.getByRole("radiogroup", { name: "Answers" }).getByRole("radio");
  if (await radios.count()) { await pick(page, radios.first()); await advance(page); continue; }
  const box = page.getByRole("textbox").first();
  if (await page.locator("textarea").count()) { await page.locator("textarea").first().fill("x"); await advance(page); continue; }
  console.log("number card found; inputmode:", await box.getAttribute("inputmode"), "type:", await box.getAttribute("type"));
  for (const v of ["1,5", "½", "−3", "-3", "1e3", "٣", "12abc", " 12 ", "1/2", "0,5"]) {
    await box.fill(v); await sleep(150);
    console.log(`  typed ${JSON.stringify(v).padEnd(8)} -> box shows ${JSON.stringify(await box.inputValue())}; continue enabled ${await nextBtn(page).isEnabled()}; hint: ${(await page.locator("main").innerText()).replace(/\s+/g, " ").match(/(whole number|decimal|digits|number only|invalid)[^.]*\./i)?.[0] ?? "-"}`);
  }
  await box.fill("1,5"); await advance(page); await sleep(800);
  console.log("  the PUT body sent for '1,5':", JSON.stringify(reqs.slice(-1)));
  await shot(page, "numbox");
  break;
}
await b.close();
