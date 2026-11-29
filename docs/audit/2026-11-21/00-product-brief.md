# 00 — Product brief (Stage 0)

- **Stage:** 0, product brief and business-rules digest
- **Agent:** `audit-product-brief` (run as a general-purpose agent following `.claude/agents/audit-product-brief.md`), Opus, effort high
- **Baseline:** tag `audit-baseline-2026-11-21`, SHA `c56dc680c3c238d948894a63bb2b21cc09182bcb` (working tree matches the tag: `git diff --stat audit-baseline-2026-11-21` is empty; the only untracked paths are `docs/audit/2026-11-21/` and `prompt`)
- **Date:** 2026-11-21 · **Mode:** none (no stack, no browser, no live calls) · **Live tokens / spend:** 0 / $0.00
- Companion file: [`00-scope-map.md`](00-scope-map.md) (inventory, endpoint list, route list, slice plan, L1 live-call matrix, agent-run count).

This brief is the starting context for every later stage. It is not a findings report: things that look wrong are listed under **8. Early warnings** for the stage that owns them. Rules where a doc and the code disagree are marked **CONFLICT** in the digest (section 3) and are deliberately **not settled** here; the user corrects the digest at Checkpoint 2.

---

## 1. The product in one page

**Socra** (formerly "Lesson Crafter") is an AI tutor for school and college students in India (Classes 6–12, undergraduate, postgraduate, professional, self-learners). A learner names a topic; Socra first finds out what they already know, then writes only what they still need, at their level, in their language (`en`, `hi`, `es`, `fr`, `de`).

What a learner can do:

- **Get a lesson.** Find the level by a 10-question **Quick check** (2 MCQs in each of five difficulty bands, every question with an "I don't know" option) or by **rating themselves** (0.5–5 stars). By the result: 0–2 right → a 5-question **Basics check** and a lesson that teaches the missing prerequisites first; 3–9 → a lesson at their level; 10/10 → a choice between an **Expert lesson** and **both study sheets**. A lesson is three pages (Introduction, Core, Advanced) with interactive widgets, real openly-licensed images (or SVG fallbacks), formulas (KaTeX) and code, compiled to TSX, security-scanned, test-rendered headless and shown in a sandboxed iframe.
- **Take the lesson's Test** (10 objective questions, 2 per difficulty, 18 or 20 marks, graded the moment it is handed in), and **take it again** any number of times with new questions (each retake 2 credits). Results show a trend, a band (Fail / Normal / Excellent) and "topics to revisit" with deep links to the page that teaches them.
- **Follow-ups**: a failed Test offers a **Foundation** lesson, an excellent one an **Advanced** lesson (only when the result contradicts the expected level).
- **Study sheets** (cheat sheet, revision sheet) for any ready lesson, or on their own from a topic; once per kind, no versions. PDF export in the browser.
- **Quick quizzes**: 5–30 questions on a topic or on up to 10 of their own lessons, MCQ / MSQ / numerical / short / long (code allowed for programming topics), level by stars, a 5-question adaptive warm-up (calibration) or their lessons' scores; written answers are AI-graded against per-criterion rubrics; retakes get new questions; a topic quiz can become a lesson ("Create a lesson for this", 9 credits).
- **Credits**: every generating action costs credits; 30 on sign-up (never expire), 1 a day for real study, +10 per 7-day streak and +10 more per 28 days, streak repair for 1 credit; buy one-time credits (₹2 each, min 10) or prepaid plans (Weekly Pro ₹147/100, Monthly Pro ₹597/500, Pro Plus ₹837/750) through **Stripe** or **Razorpay**; failures and Stop give the credits back automatically.
- **Accounts**: email + password with a 6-digit emailed code (nothing exists before the code), password reset by code, **Sign in with Google** with account linking, a 5-step setup (education, goal, preferences, language, first-topic suggestions), a time zone that sets "the learner's day". No self-service account deletion (by email; staff erase).

Staff use the **Socra Console** (`/console`, staff-only, 404 for anyone else): usage and cost, lesson runs (retry/cancel), model registry and routing, lesson settings, learners (wallet, verification, erasure), sign-ups waiting, abuse board and Turnstile switch, credits and prices, payments and refunds, revenue vs model cost, testimonials, the change log. The Django admin remains for the registry, `FlowSettings`, wallets (give/take, give a plan) and order refunds.

Stack: Next.js 16 (bun, App Router, Tailwind v4, shadcn/base-ui) → same-origin `/api/*` route-handler proxy → Django 5.2 + DRF on uvicorn (uv) → Celery worker + **one** beat → LangGraph (Postgres checkpointer) → model gateway (Gemini, Groq; OpenAI/Anthropic profiles exist, no keys) → Postgres (docker `db`, or Supabase when `SUPABASE_DATABASE_URL` is set) and Redis (broker, results, pub/sub, cache, rate limits). Deployment is **out of scope** of the roadmap ("a complete project that runs locally"); public launch is blocked on the launch checklist (section 7).

---

## 2. Personas and journeys

### 2.1 Personas

| Persona | Who | Seeded for the audit (`manage.py audit_seed`, `audit-<name>@example.test`, one shared password in `personas.local`) |
|---|---|---|
| Visitor | signed-out; landing page, pricing, legal pages, sample Quick check | — |
| New learner | just signed up (30 signup credits), blank profile | yes (blank profile) |
| Learner, no credits | balance 0 | yes |
| Plan holders | Weekly Pro, Monthly Pro, Pro Plus | yes (bought through the order endpoint and the fake gateway's signed callback) |
| Streak learner | a streak with yesterday missed and repairable | yes |
| History learner | a built lesson, two test attempts, a cheat sheet, a quick quiz | yes (skipped in live mode unless `AUDIT_HISTORY=1`) |
| Hindi learner | `preferred_language=hi` | yes |
| Google learner | linked through the stand-in provider | yes (`AUTH_PROVIDERS_ENABLED=fake`) |
| Staff | `is_staff`; console and Django admin | yes |
| Operator | runs `manage.py` commands (`erase_account`, `grant_signup_credits`, `require_reverification`, `seed_registry`, `backfill_concept_index`, `credits_audit`, `stranded_threads`, `probe_models`, `probe_forwarded_header`) | — |
| Payment provider | Stripe / Razorpay webhooks; the fake gateway on test stacks | — |

All API paths are under `/api` (no trailing slash) and reach Django through `frontend/app/api/[...path]/route.ts`. "SSE" below is `GET /api/runs/{run_id}/events`; `GET /api/runs/{id}` is its polling twin.

### 2.2 Journeys (numbered steps: page route → API calls)

**J1. Landing and pricing (visitor).**
1. `/` (`app/page.tsx`): `GET /api/session` (Next route: is `lc_session` present), `GET /api/public/pricing`, `GET /api/public/testimonials` (published + consented + not sample only; maker's note when none). The sample Quick check runs client-side (no network).
2. FAQ, pricing cards (every number from `/public/pricing`), CTA → `/auth?…`; a signed-in visitor sees "Go to my lessons".
3. `/privacy`, `/terms`, `/contact` (static, from `frontend/content/legal/`).

**J2. Sign-up with the email code.**
1. `/auth` (register tab): `GET /api/auth/csrf`, `GET /api/auth/providers`, `GET /api/auth/captcha`.
2. `POST /api/auth/register {email, password, name, accept_terms, timezone?, captcha_token?}` → `202 verification_required` + `lc_signup` ticket; a `PendingSignup` and a hashed `VerificationCode` (6 digits, 10 min); same reply for an existing address (its owner gets a notice). Disposable domains refused (`400`).
3. `/auth/verify`: `POST /api/auth/verify {email, code, purpose:"signup"}` (needs the ticket) → creates `User` (verified `code`), `Profile`, `SignupRecord`, sends `account_ready` → **30 signup credits**; session cookies `lc_access`, `lc_refresh`, `lc_session`. Resend: `POST /api/auth/verify/resend`. On test stacks the code is read from `GET /api/dev/outbox?email=` (404 elsewhere).
4. → `/onboarding` (J4).
- Sign-in later: `POST /api/auth/login` (`200`, or `403 verification_required` + a login code → `/auth/verify?purpose=login`), silent `POST /api/auth/refresh`, `GET /api/auth/me`, `POST /api/auth/logout`.
- Forgot: `/auth/forgot` → `POST /api/auth/password/forgot` (always `202`); `/auth/reset` → `POST /api/auth/password/reset` (sets password, blacklists all refresh tokens, counts as proof of inbox, may grant the never-given signup credits, signs in).

**J3. Google sign-in and account linking.**
1. `/auth` → `GET /api/auth/oauth/google/start?next=` (302 to Google with state, nonce, PKCE S256; `lc_oauth` cookie).
2. Google → `GET /api/auth/oauth/google/callback`: an account whose email its owner proved (`code`, `google`, `microsoft`) is **linked** (`ExternalIdentity` by provider subject) and signed in; an account nobody proved (`legacy`, `staff`, `operator`, unverified) is **taken over** (password made unusable, refresh tokens blacklisted, marked `google`, linked); a new person gets `lc_finish` → `/auth/finish`. Staff accounts are refused (`REFUSE_STAFF`); `email_verified` must be `true`.
3. `/auth/finish`: `GET /api/auth/oauth/finish` (`{email, name}`), `POST /api/auth/oauth/finish {name, accept_terms, timezone?}` → account (no password) + 30 credits once.
- Audit stacks use the stand-in provider `fake` (`AUTH_ALLOW_FAKE_PROVIDER`, refused outside DEBUG by `accounts.E005`/`E006`).

**J4. Setup (onboarding) and profile.**
1. `/onboarding` (5 steps): `GET /api/profile/options`, `POST /api/onboarding/topic-suggestions` (curated catalogue; `onboarding.suggest_topics` model only when no match or for translation; 4 s, never 5xx), `PUT /api/profile` at step 4 (sets `lc_onboarded`; page sets `lc_setting_up` so a refresh on step 5 stays), first-topic pick → `/lessons/new` with `socra.pendingTopic`.
2. `/profile`: `GET/PATCH /api/profile` (time zone: first value free, a change at most once per 30 days → `409 timezone_locked`).

**J5. First Quick check and level placement.**
1. `/lessons/new`: `POST /api/credits/quote` (cost label beside each button; `QuoteClient` caches 30 s), `POST /api/lessons {topic, entry:"diagnostic"|"self_rating", self_rating?, intent?, sheets?, origin?, recommended_from?}` with `Idempotency-Key` → gate `lesson.create` (Quick check path **3**, recommended 2; self-rating **10**, recommended 9) → `202 {lesson_id, run_id}`; `402 insufficient_credits` / `503 price_unavailable` / `409 action_in_progress` before anything exists.
2. `/lessons/[id]`: `GET /api/lessons/{id}`, SSE; `generate_diagnostic` → `validate_diagnostic` (+ optional `diagnostic.review`) → `publish_diagnostic` → interrupt; **the 3 credits are committed when the Quick check is served** (stage `awaiting_diagnostic`).
3. `GET /api/lessons/{id}/quizzes/diagnostic` (no answers), `POST …/quizzes/diagnostic/attempt {answers}` → graded synchronously; gate `lesson.continue` (**7**; sheets-only 0 or 2) held **before** the attempt is stored (a `402` stores nothing; the browser keeps the answers in `sessionStorage`), `resume_flow`.
4. Route: ≤2 right → `awaiting_prerequisite` (`GET/POST …/quizzes/prerequisite[/attempt]`), 3–9 → `assess_learner` → lesson, 10/10 → `awaiting_choice` (`POST /api/lessons/{id}/choice {choice:"lesson"|"sheets"}`, `lesson.continue` with `perfect:true`: Expert lesson 7, both sheets 2 → total 5). Review: `GET …/quizzes/{kind}/review`.
5. Self-rating: `assess_from_source` (no model), Beginner → `prerequisites.plan`; whole 10 credits held at start, committed at `ready`.

**J6. Generating a lesson and its modular parts.**
1. Build runs in the worker (stage `generating_lesson`): plan → pages ×3 ‖ test batches → interactive plan → media agent ‖ widget code → alignment judge (targeted fixes) → compile ×3 → static + security check → assemble → headless render check → repair → `persist_lesson` (`ready`). Progress over SSE.
2. `GET /api/lessons/{id}/document` → iframe sandbox (`LessonSandbox`, CSP, postMessage); media through `GET /api/media/{asset_id}?exp=&sig=` (HMAC, 6 h).
3. Stop: `POST /api/runs/{id}/cancel` (hold released). Retry: `GET /api/credits/retry-quote?lesson=`, `POST /api/lessons/{id}/retry` (asks the gate again as a resume).
4. Runtime crash: `POST /api/lessons/{id}/repair {error, code_version}` (≤ `max_auto_runtime_repairs`=2, not charged); `GET …/versions`, `POST …/versions/{n}/restore`.
5. `/lessons`: `GET /api/lessons?q=&stage=&cursor=`; delete `DELETE /api/lessons/{id}` (cancels runs, releases holds, erases checkpoints and `ModelCall` rows).

**J7. The Test and marking.**
1. `/lessons/[id]?tab=test`: `POST /api/lessons/{id}/test/attempts` (attempt 1 = the lesson's first set, free, `201`), `GET …/test` (open attempt's questions without keys, saved answers).
2. Per card: `PUT …/test/attempts/{aid}/answers/{qid}` (saves and **locks**: forward-only on the server; `409 locked`).
3. `POST …/attempts/{aid}/submit {answers?}` → sealed and graded in the request (MCQ, MSQ partial, numerical tolerance) → `{awarded, available, band, followup, result}`; activity reported (daily credit/streak) unless all blank.
4. History/trend: `GET …/test/attempts`, `GET …/test/attempts/{aid}` (`revisit_links`). Legacy attempts with open answers: `grade_test` run, `POST …/regrade` on failure.

**J8. A retest.**
1. `POST /api/lessons/{id}/test/attempts` for attempt ≥ 2 → gate `test.retake` (**2**) → `202 status:"generating"` + `question_bank` run (exclusion list of every stem asked); committed when the run ends (the attempt becomes `in_progress`); a failed/stopped run deletes the attempt and releases.
2. Then J7 steps 2–4.

**J9. Quick quizzes and marking.**
1. `/quizzes/new`: `POST /api/quick-quizzes/topic-traits` (cheap, cached, never fails), `POST /api/credits/quote`, `POST /api/quick-quizzes {source, num_questions, types, level}` → gate `quiz.create` (tier 1/2/3, +1 once for lessons-sourced or calibration) → `202 {quiz_id, run_id}`.
2. `/quizzes/[id]`: `GET /api/quick-quizzes/{id}`; calibration `GET …/calibration`, `POST …/calibration/answer` (forward-only, 5 steps, no model per step; one resume run at the end).
3. Attempt: `GET …/attempts/{aid}`, `PUT …/answers/{qid}` (lock), `POST …/submit` → objective graded in request; written answers → `grade_quiz` run (`test.grade`, per-criterion whole marks, "AI-graded"); `POST …/regrade` on failure.
4. Retake: `POST …/attempts` → `quiz.retake` (tier, +1 for lessons-sourced). Recommendations: lessons-sourced → "Study this" links; topic → `POST …/create-lesson {attempt_id}` (`entry: quiz_result`, **9**). Delete: `DELETE /api/quick-quizzes/{id}`. List `/quizzes`: `GET /api/quick-quizzes`.

**J10. Study sheets.**
1. Ready lesson `?tab=sheets`: `GET /api/lessons/{id}/materials`, `POST …/materials {kind|kinds}` → `sheet.generate` (2 each, +1 once when grounded in the lesson's pages; `409 already_exists` with `kinds`, nothing charged) → `study_material` run → `GET …/materials/{kind}`.
2. Sheets-only from a topic: `POST /api/lessons {intent:"sheets", sheets:[…], entry}` (Quick check: 3 now + 0/2 later; rating: 2 per sheet at once); no pages, no test, no follow-ups (`400 sheets_only`).
3. Legacy practice sheet: `GET …/materials/practice_sheet?reveal=`, `POST …/materials/practice_sheet/grade` (nothing stored). PDF export client-side (`lib/pdf`, `@react-pdf/renderer`).

**J11. Follow-ups and recommended lessons.**
1. A graded attempt carries `followup` (`FollowupPolicy`): Foundation offer on Fail until passed once (not for low raters, who get an inline note; nothing for an all-blank attempt); Advanced on Excellent (not for high raters).
2. `POST /api/lessons/{id}/followups {level}` → `lesson.followup` (Foundation **5**, Advanced **7**); `409 already_exists {lesson_id}`; names "Foundations of X" / "Advanced X" (+ " (2)" on a clash).
3. Recommended lesson from a result: `POST /api/lessons {origin:"recommendation", recommended_from:{attempt_id, topic}}` (server-verified; **9**: 2 + 7 or 9 self-rated; no discount on sheets-only).
4. Quiz "Study this" deep links `/lessons/[id]?tab=lesson&page=<key>`.

**J12. Credits, holds and refunds (learner view).**
1. Header chip: `GET /api/credits/balance` on page change, focus and each minute; `GET /api/credits/notices` when the balance says there are some (dismiss per day in the browser).
2. `/wallet`: `GET /api/credits/wallet` (balance, reserved, buckets in spend order, next expiry, exempt). `/wallet/history`: `GET /api/credits/transactions?cursor=`.
3. Any `402 insufficient_credits` anywhere → toast with **Buy credits** (`CreditsProvider` observes `ApiClient`).
4. Holds: placed at the ask, committed at the completion point, released on failure / Stop / deletion (`HoldReconciler` hourly as backstop; orphan after 30 min with no run).

**J13. Buying a plan through each gateway.**
1. `/buy`: `GET /api/credits/plans`, `GET /api/payments/gateways` (picker only with ≥ 2 enabled), `POST /api/payments/orders {plan, quantity | credits, gateway?}` + `Idempotency-Key` (`409 too_many_pending` > 3, `409 queue_full` > 12 periods, `400 invalid_plan|invalid_amount`, `502 gateway_unavailable`).
2. Checkout: **Stripe** redirect to Checkout Session (23 h expiry); **Razorpay** on-page window (`checkout.razorpay.com/v1/checkout.js` loaded on demand, retry on); **fake** (test stacks) redirect to the return page.
3. Provider → `POST /api/payments/webhooks/{gateway}` (no auth, no CSRF, ≤ 256 KB, signature verified before any DB work; Stripe `Stripe-Signature` ±5 min, Razorpay `X-Razorpay-Signature` + `X-Razorpay-Event-Id`, fake `X-Fake-Signature`).
4. `/buy/return?order=`: `GET /api/payments/orders/{id}` (asks the provider when waiting > 30 s); grants only when the server says `fulfilled`. `payments.reconcile` every 5 min settles late/lost webhooks and refunds.
5. Refund (staff only): console `POST /api/console/payments/{order_id}/refund` or admin action; credits taken back only on the provider's refund event (or the refund sweep).

**J14. Streaks and repair.**
1. `/streak`: `GET /api/credits/streak` (count, best, last 28 days, next bonus, repairs left).
2. **Repair yesterday**: `POST /api/credits/streak/repair` (1 credit; `409 nothing_to_repair`, `409 repair_limit`, `402`).

**J15. Account erasure.**
1. Learner: no self-service; the Privacy page says to email (`CONTACT_EMAIL`).
2. Staff: `/console/learners/[id]` → `GET /api/console/learners/{id}/erasure` (preview) → `DELETE …/erasure {confirm_email}` (`AccountErasure`: anonymise in place, erase lessons/quizzes/checkpoints/model calls, forfeit balance, scrub traces; one `learner.erase` audit entry). Operator: `manage.py erase_account IDENTIFIER [--dry-run]`.

**J16. Staff console.** (All `/api/console/*`: `ConsolePermission` (staff, 404 otherwise), `console` throttle 120/min, every change audited in the same transaction.)
1. `/console`: `GET /api/console/overview` (health, worker count, spend vs `CONSOLE_MONTHLY_BUDGET_USD`, funnel, attention rules).
2. `/console/usage`: `GET /api/console/usage`, `…/usage/export.csv`, `GET /api/console/revenue`.
3. `/console/runs`: `GET /api/console/runs`, `GET …/runs/{id}` (timeline, last 20 calls, rejected outputs), `POST …/retry`, `POST …/cancel`.
4. **Model registry** `/console/models`: `GET/POST /api/console/models`, `PATCH/DELETE …/models/{id}` (409 `model_in_use`), `POST …/models/{id}/probe` (real provider calls, 20 s), `GET /api/console/providers`, `PATCH …/providers/{key}`.
5. **Routing** `/console/routing`: `GET /api/console/nodes`, `PUT …/nodes/{key}`, `GET /api/console/profiles`, `POST …/profiles/{name}/preview`. **Lesson settings** `/console/settings`: `GET/PATCH /api/console/flow-settings`.
6. **Learners** `/console/learners`, `/console/learners/[id]`, `/console/learners/[id]/verification`: `GET /api/console/learners`, `GET/PATCH …/wallet` (exempt), `POST …/wallet/adjust {amount, reason, token}`, verification `GET`, `POST resend|unlock|mark-verified`, erasure (J15).
7. **Sign-ups** `/console/signups`: `GET /api/console/signups`, `POST …/{id}/resend|unlock|approve`. **Abuse** `/console/abuse`: `GET /api/console/abuse`, `GET/PUT /api/console/auth-settings` (Turnstile switch; refuses without keys).
8. **Credits & prices** `/console/credits`: `GET /api/console/credits`, `PATCH …/credits/prices/{key}` (new versioned row), `PATCH …/credits/plans/{key}`, `PATCH …/credits/settings`.
9. **Payments** `/console/payments`: `GET /api/console/payments`, `GET …/payments/shortfalls`, `POST …/payments/{order_id}/refund`, `POST /api/console/refunds/{attempt_id}/mark-failed`.
10. **Testimonials** `/console/testimonials`: `GET/POST /api/console/testimonials`, `POST …/reorder`, `PATCH/DELETE …/{id}` (publish needs consent and not-sample: model + DB constraint).
11. **Change log** `/console/audit`: `GET /api/console/audit`.
12. Django admin `/admin/` (session auth): registry (Test model, export), `FlowSettings`, `CreditSettings`, wallets (Give or take credits…, Give a plan…), orders (Refund action with per-submission token), read-only ledger/abuse records.

**J17. Health.** `GET /api/health` (database, Redis, Celery worker; 200/503).

---

## 3. Business-rules digest (the oracle)

> **Checkpoint 2, 2026-11-21:** the user settled all nine CONFLICT rows (PR-19, SK-01, MK-06, LS-07, LS-08, AU-08, RL-02, LLM-01, DOC-01) and confirmed BD-01; each is marked `SETTLED 2026-11-21` in its row. Every outdated-doc case (LS-07, LS-08, AU-08, RL-02, DOC-01 and early warning 9) goes into ONE Low finding, "outdated docs", listing each file and line.

Status column: **OK** = the doc(s) and the code read the same; **CONFLICT** = they disagree (both sides written, not settled); **Doc-only** = stated in a doc, implementation not located by this stage (B2 to confirm). "Tests" names test files (under `tests/` unless stated) that this stage saw targeting the rule; B2 confirms coverage.

Abbreviations: **CS** = `docs/architecture/credits-system.md`, **ML** = `docs/architecture/modular-lessons.md`, **LG** = `lesson-graph.md`, **MR** = `model-registry.md`, **DM** = `data-model.md`, **API** = `docs/reference/api.md`, **CP** = `docs/archive/credits-implementation-plan.md`, **SP** = `docs/archive/signin-implementation-plan.md`, **DS** = `design.md`.

### 3.1 Action prices and staged charging

| Rule ID | Rule (number) | Source (doc §) | Where implemented (file:function) | Tests | Status |
|---|---|---|---|---|---|
| PR-01 | Full lesson by Quick check: **3** at `lesson.create`, **7** at `lesson.continue` (total 10) | CS §2.1, CP §5.4 | `credits/pricing/rules.py:LessonCreatePrice._keys`, `LessonContinuePrice.keys`; `credits/pricing/seed.py:PriceSeed.PRICES` (`lesson.check` 3, `lesson.rest` 7) | `credits/test_price_rules.py`, `test_quote_equals_gate.py`, `support/pricing_matrix.py` | OK |
| PR-02 | Self-rated lesson: **10** at once (`lesson.full`), held at start, committed at `ready` | CS §2.1 | `LessonCreatePrice._keys`; `lessons/metering.py:CompletionPoints.of` (`covers:"all"` → READY) | same | OK |
| PR-03 | Perfect Quick check: Expert lesson **7** (total 10) or both sheets **2** (total **5**, "half your credits back"); no refund row; never 100% | CS §2.1, A26 | `LessonContinuePrice.keys` (`choice` lesson/sheets_only) | same | OK |
| PR-04 | Recommended lesson **9**: stage one 2 (`lesson.check_recommended`) + 7; self-rated recommended 9 (`lesson.full_recommended`); no discount on sheets-only; does not stack with follow-ups | CS §2.3, A15, CP D8 | `LessonCreatePrice._keys` | same | OK |
| PR-05 | "Create a lesson for this" from a topic quiz result **9** (`lesson.full_from_quiz`), one charge | CS §2.3, A4/A12 | `LessonCreatePrice._keys` (`entry=quiz_result`) | same | OK |
| PR-06 | Lesson Test attempt 1 free; every retake **2** (`test.retake`) | CS §2.1, §2.3 | `TestRetakePrice.keys`; `lessons/metering.py:RunStarters.METERED` (`AttemptService.start`) | same; `lessons/test_attempts.py` | OK |
| PR-07 | Quick quiz tiers: 5 q → **1**, 10–15 → **2**, 20–30 → **3**; **+1 once** for lessons-sourced **or** calibration (never both) | CS §2.2 | `QuizCreatePrice.keys`, `QUIZ_TIERS` | same | OK |
| PR-08 | Quick quiz retake: tier price, +1 only for lessons-sourced (warm-up not repeated) | CS §2.2, A13 | `QuizRetakePrice.keys` | same; `quizzes/test_retake_hint.py` | OK |
| PR-09 | Sheet on a ready lesson **2 each**, **+1 once** when grounded in the lesson's pages; both = 2+2+1 | CS §2.3 | `SheetGeneratePrice.keys` (`sheet.each`, `sheet.grounded_extra`) | same | OK |
| PR-10 | Sheets-only lesson: Quick check 3 + 0 (one sheet) or 3 + 2 (both), **any score**; self-rated or from a quiz result 2 per sheet at once; a sheet later added to a Quick-check sheets-only lesson 2 (no +1) | CS §2.3 table, A14/A26/A27, CP D7 | `LessonCreatePrice._keys`, `LessonContinuePrice.keys` (`sheets.after_check` 2, `sheets.after_check_single` 0) | same | OK |
| PR-11 | Follow-up: Foundation **5**, Advanced **7** | CS §2.3 | `LessonFollowupPrice.keys` | same; `lessons/test_followups.py` | OK |
| PR-12 | Sheets cannot be regenerated: a repeat is `409 already_exists`, costs nothing | CS §2.3, DM | `lessons/views.py:MaterialRequestView`, `lessons/sheet_requests.py` | `lessons/test_views.py` (B2 confirm) | OK |
| PR-13 | Prices live in the DB (`ActionPrice`, versioned: an edit adds a row; one live row per key); a key with no live row is `503 price_unavailable`, never free; 0 is a valid price | CS §1, §9; DS §4.26 | `credits/pricing/book.py:PriceBook`, `PriceCatalog.revise`; `credits/models.py:ActionPrice` | `test_price_book.py`, `test_price_admin.py`, `console/test_credit_config.py` | OK |
| PR-14 | A reserve stores the lines it charged; a price edit never changes work in flight or what a failure gives back | DS §4.26 | `credits/gate.py:CreditGate.authorize` (meta `lines`) | `test_credit_gate.py` | OK |
| PR-15 | Hints read strictly: unknown/missing/wrong-type hint → `UnknownHints` → `400` on quote | DS §4.26 | `credits/pricing/hints.py:HintReader` | `test_price_rules.py` | OK |
| PR-16 | Every button shows its cost before the click; quote = charge (same `PriceQuoter`) | CS §2.4, DS §4.26 | `credits/pricing/quoter.py`, `credits/views.py:QuoteView`; `frontend/lib/credits/cost-sizes.ts`, `quote-client.ts` | `test_quote_equals_gate.py`; `frontend/lib/credits/*.test.ts` | OK |
| PR-17 | Insufficient credits: **`402 insufficient_credits`** (`required`, `available`) **before any row exists**; a refused Quick check stores nothing and the browser keeps the answers | CS §2.4, A7, CP D21 | `credits/refusals.py:InsufficientCredits`; `CreditGate.authorize` | `test_credit_gate.py`, `test_gate_call_sites.py`; e2e `credits.spec.ts`, `payments.spec.ts` | OK |
| PR-18 | Staff/admin charged like anyone; only an explicit `credits_exempt` flag exempts; exempt actions still write ledger rows at 0 (with the lines they would have paid) | CS §9, A18, CP D11 | `credits/exempt.py:ExemptPolicy`; `Wallet.credits_exempt` | `test_credit_gate.py`, `console/test_wallet_panel.py` | OK |
| PR-19 | Streak repair costs **1** credit; the price is editable like every action price | CS §4.4, §9 ("Prices are stored in an `ActionPrice` table; nothing is hardcoded") | **Two sources:** `ActionPrice` `streak.repair`=1 (`pricing/seed.py`, shown in the console price list) **and** `CreditSettings.repair_cost`=1; `credits/earning/repair.py:StreakRepairService.outlook` reads **only** `CreditSettings.repair_cost`; no code reads `streak.repair` | `credits/test_streak_repair.py` | **CONFLICT**  **SETTLED 2026-11-21: the versioned `ActionPrice` `streak.repair` (1) is the source of truth; `CreditSettings.repair_cost` should be removed. B2a: Medium (a staff price edit that does nothing).** |

### 3.2 Completion points, failure, Stop, Retry and refunds of credits

| Rule ID | Rule | Source | Where | Tests | Status |
|---|---|---|---|---|---|
| ST-01 | Hold → commit → release; every charge has an idempotency key (reload/double-click never charges twice) | CS §3, DS §4.26 (T8) | `credits/ledger.py:Ledger.place_hold/commit/release`; `lessons/metering.py:ActionMetering.authorize` (key `action:subject[:resumeN][:client]`) | `test_ledger.py`, `test_ledger_concurrency.py`, `lessons/test_metering.py`, `lessons/test_idempotency.py` | OK |
| ST-02 | Completion points: `lesson.create` (Quick check) at Quick check served (`awaiting_diagnostic`); `lesson.create` covers-all, `lesson.continue`, `lesson.followup` at `ready`; `test.retake`, `quiz.create`, `quiz.retake`, `sheet.generate` at run end | CS §3 table | `lessons/metering.py:CompletionPoints.TABLE`, `AuthorizationSettlement.on_finished` | `lessons/test_metering.py`, `credits/test_gate_call_sites.py` | OK |
| ST-03 | Abandoning before answering keeps the 3 (committed at serve); the 7 is committed at `ready` even if the lesson is never opened | CS §2.1 | as ST-02 | as ST-02 | OK |
| ST-04 | A pause (Basics check, calibration warm-up) is not a settlement | CS A6 | `CompletionPoint.reached` (stage or run end only) | as ST-02 | OK |
| ST-05 | Backend failure → **full automatic refund** (release); Stop before the completion point → release; deleting a lesson/quiz releases anything held | CS §3 | `AuthorizationSettlement.on_stopped`; `ActionMetering.settle_open` (delete) | `test_gate_call_sites.py`, `lessons/test_services.py` | OK |
| ST-06 | Retry = ask again as a **resume**: never charged twice; may be refused (lesson stays failed) | CS §3, CP D6 | `ActionMetering.ask_again`; `credits/retry.py`, `views.py:RetryQuoteView` | `test_retry_quote.py`, `test_gate_call_sites.py` | OK |
| ST-07 | A repeated ask while held returns the same authorization; a settled key + new work → `key#n`; another open reserve for the same action+subject → `409 action_in_progress`; one live hold per (action, subject) (partial unique) | DS §4.26 | `CreditGate.authorize`; `CreditHold` constraint | `test_credit_gate.py` | OK |
| ST-08 | Release returns credits to their source buckets; a lapsed source → new `refund` bucket valid **30 days**; a bucket revoked by a refund → forfeited | DS §4.26 (T6–T9), CS A25 | `Ledger.release`; `CreditSettings.refund_valid_days` | `test_ledger.py` | OK |
| ST-09 | `HoldReconciler` (hourly): failed/cancelled unsettled → release; succeeded → commit; queued/running/**paused → never by age**; no run → release after `orphan_minutes` **30** | DS §4.26 (T13) | `credits/reconcile.py:HoldReconciler.run` | `test_hold_reconciler.py` | OK |
| ST-10 | Frontend/network failure → "reload, not retry": no refund, no second charge (generation is server-side Celery, independent of the client) | CS §3 | `lessons/tasks.py` (`acks_late`, `reject_on_worker_lost`), `lessons/runner.py:FlowRunner` | `lessons/test_runner.py`, `test_tasks.py` | OK |
| ST-11 | A run started before the switch-on carries no authorization: finishing/stopping/retrying it neither charges nor refunds | DS §4.26 (switch-on) | `CreditGate.settle` (unknown authorization ignored) | `credits/test_switch_on.py` | OK |

### 3.3 Grants and earning

| Rule ID | Rule | Source | Where | Tests | Status |
|---|---|---|---|---|---|
| GR-01 | Signup grant **30**, **never expires**, given once on `account_ready` (= email proved by code, Google finish, or a reset of a never-announced account), keyed `signup:<user>` | CS §4.1, A3, A22; SP D4 | `credits/earning/signup.py:SignupGrant.on_account_ready`; `accounts/verification/activation.py:AccountActivation` (only sender of `account_ready`); `CreditSettings.signup_credits` | `credits/test_signup_grant.py`, `accounts/verification/test_account_ready.py` | OK |
| GR-02 | Existing accounts get the 30 once before credits switch on; the backfill **skips unverified** accounts | CS A17, CP D10, roadmap launch checklist | `manage.py grant_signup_credits [--dry-run]` (`SignupGrant.backfill`) | `test_signup_grant.py`, `test_switch_on.py` | OK |
| GR-03 | Daily credit **1** for the first meaningful action of the learner's local day (a sealed test / quick quiz / Quick check with ≥ 1 real answer, or a metered action that **succeeded**, dated at the instant its reserve was made); visiting doesn't count; blank attempt / all "I don't know" doesn't count; bucket `daily`, **90 days** | CS §4.2, A28 | `credits/activity.py:CreditsActivitySink.record`; `credits/earning/daily.py:DailyCredit.grant_for`; `CreditGate.settle` (reports success) | `test_activity_sink.py`, `test_gate_records_activity.py`, `test_earning_through_the_services.py` | OK |
| GR-04 | Day boundary = learner's local midnight; zone `Profile.timezone` (IANA, from the browser at sign-up), default **Asia/Kolkata**; a change at most **once per 30 days** (`409 timezone_locked`; first value free) | CS §4.2, A16, CP D9 | `credits/earning/localday.py:LocalDay`, `earning/zone.py:LearnerZone`; `accounts/timezones.py:ProfileTimezone` | `test_local_day.py`, `accounts/test_timezones.py`, `test_views_timezone.py`; e2e `timezone.spec.ts` | OK |
| GR-05 | Streak bonus **+10** at every multiple of 7, **+10 more** at every multiple of 28, each once per run (keyed `streak:<user>:<run start>:<n>:<kind>`); counting continues past 28; max free per 28-day run 28+40+10 = **78** (+30 signup in the first cycle); bonus buckets 90 days | CS §4.3, A27 | `credits/earning/streak.py:StreakMilestones.reached`, `earning/bonuses.py:StreakBonuses.pay` | `test_streak.py`, `test_streak_models.py` | OK |
| GR-06 | A "month" is 28 days throughout | CS §4.3 | `StreakMilestones.MONTH`, `RepairPolicy.MONTH_DAYS`, plan `period_days` 28 | as above | OK |
| GR-07 | Admin give/take credits needs a **reason**, writes a ledger row (`admin_adjust`), a token makes a double submit move credits once; admin grants never expire | CS §9, DS §4.26 | `Ledger.adjust`; `credits/forms.py`, `console/services/wallets.py:WalletPanel.adjust` | `credits/test_admin.py`, `console/test_wallet_panel.py` | OK |

### 3.4 Plans, prices, payments

| Rule ID | Rule | Source | Where | Tests | Status |
|---|---|---|---|---|---|
| PL-01 | One-time credits **₹2/credit** (200 paise), **min 10** (₹20), max **5,000**, valid **1 year** (365 d), no volume discount, buyable on top of any plan | CS §5.1, A29 | `credits/models.py:Plan` (seed migration 0007, raised by `0009_raise_plan_prices`), `CreditSettings.min/max_one_time_credits`, `purchased_valid_days`; `credits/plans/pricing.py:PlanPricing.price` | `test_plan_pricing.py`, `test_plan_price_change.py`, `test_public_pricing.py` | OK |
| PL-02 | Weekly Pro **₹147** (14,700 paise) for **100**/week, 7 days, up to **12** weeks per purchase; Monthly Pro **₹597**/**500**/28 d; Pro Plus **₹837**/**750**/28 d; tax-inclusive | CS §5.1, A1, A29 | `Plan` rows; `0009_raise_plan_prices` (only where still original) | `test_plan_models.py`, `test_plan_price_change.py` | OK |
| PL-03 | Several weeks **drip** one week at a time (never all at once); a period's credits are a `subscription` bucket expiring at its end, made when the period starts (inside any wallet movement, or the hourly sweep) | CS §5.2, DS §4.26 (T14) | `credits/plans/chain.py:PlanChain.periods`, `plans/activator.py:PeriodActivator.start_due`, `.sweep` | `test_plan_chain.py`, `test_period_activator.py`, `test_plan_tick.py` | OK |
| PL-04 | One plan active at a time; a different (or the same) plan **queues** behind the current one; no upgrades/downgrades; open periods ≤ **12** (`409 queue_full`) | CS §5.3, DS §4.26 (T19) | `PlanChain`; `CreditSettings.max_queued_periods` | `test_plan_chain.py`, `test_plan_fulfilment.py` | OK |
| PL-05 | Prepaid only, no auto-renewal | CS §5 | (no renewal code exists) | — | OK |
| PL-06 | Credits only from a **verified provider event**, never from the browser's return; amount and currency must match the order exactly for a success | CS §5.4, overview §Security | `payments/events.py:OrderEvents.apply`, `WebhookProcessor.handle`; `payments/views.py:WebhookView` | `payments/test_order_events.py`, `test_webhook_view.py`; e2e `payments.spec.ts` | OK |
| PL-07 | Webhook: no auth/CSRF; body ≤ **256 KB** (`413`); signature verified before any DB work (`400`, no query); unknown gateway `404`; an event id takes effect once (unique (gateway, event id)) | overview, DS §4.26 (T22, T23) | `WebhookView.MAX_BYTES`; `PaymentEventLog` constraint | `test_webhook_view.py`, `test_concurrency.py` | OK |
| PL-08 | Stripe signature: HMAC-SHA256 over `t.body`, any `v1`, timestamp within **5 min**; refund counted from the refund object (`refund:<id>`), not `charge.refunded` | DS §Stripe | `payments/stripe_gateway.py` (`StripeSignature`), `stripe_events.py` | `test_stripe_gateway.py`, `test_stripe_events.py` | OK |
| PL-09 | Razorpay: HMAC of raw body with the **webhook** secret, no timestamp, replay stopped by `X-Razorpay-Event-Id` (missing id refused); `payment.failed` = one attempt (order stays open, retry on); order ends on success or our **24 h** deadline | DS §Razorpay | `payments/razorpay_gateway.py`, `razorpay_events.py` | `test_razorpay_events.py`, `test_razorpay_flow.py` | OK |
| PL-10 | Price computed by the server from the plan table, never from the client; ≤ **3** pending orders (`409 too_many_pending`); checkout made outside any transaction; unreachable provider → order failed, purchase void, `502` | DS §Payments | `payments/checkout.py:CheckoutService.start`; `CreditSettings.max_pending_orders` | `test_checkout.py`, `test_orders_api.py` | OK |
| PL-11 | A success after the order expired/failed still grants (money was taken) | DS §Payments | `OrderEvents.apply`, `payments/fulfilment.py` | `test_order_events.py` | OK |
| PL-12 | Reconciler: `GET /payments/orders/{id}` refreshes a waiting order older than **30 s**; the 5-min task asks about orders waiting > **15 min**, expires unpaid ones past the deadline, fulfils `paid`-but-unfulfilled | DS §Payments (T24) | `payments/reconcile.py:OrderReconciler` | `test_reconciler.py` | OK |
| PL-13 | Default gateway Stripe (from env); picker only with ≥ 2 enabled; API's optional `gateway` checked against the enabled list (`400 gateway_not_enabled`) | CS §5.4, A20, CP D13 | `payments/registry.py:PaymentGateways`; settings `PAYMENT_DEFAULT_GATEWAY`=`stripe`, `PAYMENT_GATEWAYS_ENABLED`=[] (buying closed by default) | `test_gateway_port.py`, `test_orders_api.py` | OK |
| PL-14 | Live key (`sk_live_`, `rk_live_`, `pk_live_`, `rzp_live_`) without `PAYMENTS_LIVE_MODE=true`, or the fake gateway outside DEBUG, stops the app (`payments.E004`, `E005`) | DS §Stripe | `payments/checks.py:PaymentSafety` | `test_safety_checks.py` | OK |

### 3.5 Refunds and chargebacks

| Rule ID | Rule | Source | Where | Tests | Status |
|---|---|---|---|---|---|
| RF-01 | No self-service refunds; an admin refunds through the provider; credits are taken back **only when the provider's refund event arrives** (or the refund sweep confirms it) | CS §5.5, A21, CP D14 | `payments/refunds.py:RefundDesk.refund`; `payments/refund_reconcile.py:RefundReconciler` | `test_admin_refund_token.py`, `test_refund_reconcile.py`, `console/test_payments_board.py` | OK |
| RF-02 | Take back only **unspent** credits of that purchase, **proportional** to the amount refunded (`credits*after/amount − credits*before/amount`, parts add up exactly), first from **unstarted periods**, never below 0; shortfall logged (event + ledger row) | CS §5.5, DS §Payments (T32) | `payments/clawback.py:ClawbackService.on_refund`; `Ledger.claw_back` | `test_order_events.py`, `credits/test_ledger.py` | OK |
| RF-03 | A dispute = a refund of the disputed amount | DS §Payments | `OrderEvents.apply` | `test_order_events.py` | OK |
| RF-04 | Refund token: the same form twice refunds once; never more than remains (incl. asked-not-confirmed); a provider-refused refund leaves no mark; refunds `pending` > **10 min** are asked about by the 5-min sweep | DS §Stripe/§10.9 | `RefundDesk`, `RefundAttempt` (unique token+order), `RefundReconciler` | `test_admin_refund_token.py`, `test_refund_status.py` | OK |
| RF-05 | A shortfall has no "resolved" state (listed only) | roadmap Open work | `console/services/payments.py:PaymentsBoard.shortfalls` | `console/test_payments_board.py` | OK (accepted, open item) |

### 3.6 Expiry, spend order and notices

| Rule ID | Rule | Source | Where | Tests | Status |
|---|---|---|---|---|---|
| EX-01 | Expiry: one-time 365 d; subscription at period end; bonus (daily, weekly, monthly streak) **90 d**; signup **never**; admin grant never; refund bucket 30 d; a bucket is lapsed at `expires_at` itself | CS §6, DM | `CreditSettings`; `Ledger` (lapsed excluded at once, `expire` row on next movement), `credits/expiry.py:ExpiryService` (hourly) | `test_expiry_service.py`, `test_ledger.py` | OK |
| EX-02 | Spend order: soonest expiry first, never-expiring last, then older bucket, then lower id (in practice subscription → bonus → purchased → signup) | CS §6 | `credits/planner.py:SpendPlanner.plan` | `test_spend_planner.py`, `test_ledger_invariant.py` | OK |
| EX-03 | Ledger invariant: Σ amount = Σ buckets' remaining = last `balance_after` per learner; ledger append-only three ways (model, queryset, Postgres trigger migration `0002`) | DM §credits, DS §4.26 (T5) | `credits/models.py:CreditTransaction`, `AppendOnlyQuerySet`; `credits/audit.py:LedgerAudit`; `manage.py credits_audit` | `test_ledger_invariant.py`, `test_audit.py`, `test_models.py`, `test_migrations.py` | OK |
| EX-04 | Notices (in-app only): weekly sub from **2** days before, daily to the last day; monthly/Pro Plus last **7** days; bonus last **7**; purchased at **30** days left (shown **3** days) and again last **7**; signup/admin/refund never; same-day lapses summed into one message ("This is your last day to use 40 credits.") | CS §7, A23, CP D16 | `credits/notices.py:ExpiryNotices`, `NoticePolicies`; `CreditSettings.*_notice_days` | `test_expiry_notices.py`, `test_notices_view.py`; e2e `credits.spec.ts` | OK |

### 3.7 Streak repair

| Rule ID | Rule | Source | Where | Tests | Status |
|---|---|---|---|---|---|
| SK-01 | Repair fixes **the previous day only**: on local day T, T−1 if missing and T−2 is a streak day ("within 48 hours") | CS §4.4, A2, CP D2 | `credits/earning/streak.py:RepairPolicy.outlook` (hard-coded T−1/T−2). `CreditSettings.repair_window_hours`=48 (help text "A missed day can be repaired within this", editable in admin/console) **is read by no code** | `test_streak_repair.py`, `test_streak.py` | **CONFLICT** (the setting says it governs the window; the code ignores it)  **SETTLED 2026-11-21: repair = the previous day only (the code is right). `CreditSettings.repair_window_hours` is unused and misleading: recommend removing it. B2a: Medium.** |
| SK-02 | Limits **1 per 7 days**, **3 per 28 days**, counted from the day each repair was **made** (`repaired_on`) over rolling windows; breaking the streak resets nothing | CS §4.4, A25 | `RepairPolicy.outlook`; `CreditSettings.repair_limit_week/month` | `test_streak_repair.py` | OK |
| SK-03 | A repaired day earns no daily credit; a bonus the repair completes is paid then, once; repair under the wallet lock; `402` if short | CS §4.4, DS §4.26 | `StreakRepairService.repair` | `test_streak_repair.py` | OK |
| SK-04 | Cost 1 (see PR-19) | CS §4.4 | see PR-19 | — | see PR-19 |

### 3.8 Score bands, thresholds and pop-ups

| Rule ID | Rule | Source | Where | Tests | Status |
|---|---|---|---|---|---|
| BD-01 | Bands from **whole marks**: `< 30%` Fail, `30–90%` Normal (**both edges Normal**), `> 90%` Excellent; integer arithmetic (`awarded*100` vs `pct*available`); thresholds in `FlowSettings` (`band_fail_below` 30 < `band_excellent_above` 90, refused otherwise) | ML §3.2; DM FlowSettings | `graph/scoring.py:Thresholds`, `ScoreBand.of`; `lessons/models.py:FlowSettings.clean` | `graph/test_scoring.py`, `console/test_flow_settings.py` | OK  **SETTLED 2026-11-21: KEEP: exactly 90% is Normal, Excellent needs more than 90%, exactly 30% passes.** |
| BD-02 | Quick check routing: ≤ `prereq_trigger_max_correct` (**2**) of 10 → Basics check (5 q); all 10 (if `mastery_requires_all_correct`, else 9 with both hard right) → mastery choice; else lesson; sheets-only skips Basics and choice | LG §Routing, overview | `graph/grading.py:RoutingPolicy.route_for` | `graph/test_grading.py`, `graph/nodes/test_routers.py` | OK |
| BD-03 | Foundation pop-up: on every Fail until the learner has **passed (≥ 30%) once** on this lesson; generate if none exists, else revisit; **not for low raters** (inline "revisit or related" note); an all-blank attempt gets nothing | ML §3.3; DM `all_blank` | `graph/followups.py:FollowupPolicy.decide`, `_fail`; `lessons/outcome.py:AttemptOutcome` | `graph/test_followups.py` (the spec's six worked examples), `lessons/test_offers.py`; e2e `followups.spec.ts` | OK |
| BD-04 | Advanced pop-up: on any attempt **> 90%** (even after fails); generate or open; **not for high raters**; cross cases (low rater excellent → Advanced; high rater fail → Foundation) | ML §3.3 | `FollowupPolicy._excellent` | as BD-03 | OK |
| BD-05 | Rater category: low ≤ 1.5 stars, high ≥ 4.5; for a Quick-check lesson the level stands in (Beginner low, Expert high); follow-ups are Beginner/Expert so chains stop | ML §2.2, API §followups | `graph/levels.py:RaterCategory.of`, `StarRating.rater_category` | `graph/test_levels.py` | OK |
| BD-06 | One follow-up of each level per parent (partial unique `one_followup_per_level`); a concurrent double request makes one; `409 already_exists {lesson_id}` | ML §3.4, DM | `lessons/followups.py:FollowupService`; `Lesson` constraints | `lessons/test_followups.py`, `test_followup_views.py`; e2e `followups.spec.ts` | OK |
| BD-07 | Follow-up name "Foundations of X" / "Advanced X", " (2)"… on a clash (never linked to an existing lesson); parent's note carried, none of its concepts; level fixed (Foundation = Beginner, Advanced = Expert) | ML §3.4 ("reuse that lesson **or** add a suffix") | `lessons/followups.py:FollowupNames.TEMPLATES` | `lessons/test_followups.py` | OK (code picks the suffix branch) |

### 3.9 Levels and stars

| Rule ID | Rule | Source | Where | Tests | Status |
|---|---|---|---|---|---|
| LV-01 | Stars 0.5–5 in half steps, stored as halves 1–10 (check constraint); `true`, `0`, `5.5`, `2.3` refused | ML §2.2, API | `graph/levels.py:StarRating`; `Lesson.self_rating_halves` | `graph/test_levels.py`, `lessons/test_views.py` | OK |
| LV-02 | 0.5–1.5 Beginner, 2–3.5 Foundation, 4 Proficient, 4.5–5 Expert; shapes Beginner: Prereqs→Intro→Core; Foundation: Intro→Core→light Advanced; Proficient: recap→Core→Advanced; Expert: Core→Advanced→Expert depth | ML §2.2 | `StarRating.level`; `graph/shapes.py:LessonShapes` | `graph/test_levels.py`, `test_shapes.py` | OK |
| LV-03 | The ten approved star sentences (0.5 "This is completely new to me." … 5 "I could explain it to someone else.") | ML §2.2 | `frontend/lib/star-scale.ts` (B2/F2 confirm the exact text) | `frontend/lib/star-scale.test.ts` | Doc-only (text not compared here) |
| LV-04 | Perfect-score Expert choice sets the level to **Expert** whatever the model said; `prerequisites_to_cover` must equal the deterministic result (LLM cannot change gaps) | LG §assess_learner | `graph/assessment.py:DiagnosticSource`, `graph/validators/diagnostic.py:AssessmentGuard` | `graph/test_assessment.py` | OK |
| LV-05 | Quiz-result lesson level = quiz level moved one step (excellent up, fail down, clamped Beginner..Expert) | LG §entry, API | `graph/assessment.py` (`QuizResultSource`, `BandShift`) | `graph/test_quiz_assessment.py` | OK |

### 3.10 Marking

| Rule ID | Rule | Source | Where | Tests | Status |
|---|---|---|---|---|---|
| MK-01 | Integer marks only; no negative marking (0 at worst); percent from marks, not counts | ML §6 | `graph/questions/base.py:Score`; `graph/scoring.py` | `graph/questions/test_types.py`, `test_scoring.py` | OK |
| MK-02 | Marks table (Normal = easy/basic/standard; Difficult = difficult/expert): MCQ 1/2, MSQ 2/3, numerical 2/3, short 2/3, long 5/6; marks never from a model, fixed at creation | ML §6.1, LG | `graph/questions/types.py:*.marks`; `questions/marks.py:MarksPolicy.marks`; `questions/finisher.py:QuestionFinisher` | `graph/questions/test_marks.py`, `test_finisher.py` | OK |
| MK-03 | MCQ: exactly 4 options, right = full, else 0 | ML §6.2 | `McqType.score` | `test_types.py` | OK |
| MK-04 | MSQ (≥ 2 correct options, 4–6 options): none or any wrong → 0; all right → full; ≥ 50% of right → full−1; ≥ 1 but < 50% → 1 (2-mark 2/1/1/0, 3-mark 3/2/1/0) | ML §6.3 | `MsqType.score` (`len(chosen)*2 >= len(correct)`) | `graph/questions/test_msq.py` | OK |
| MK-05 | Numerical: answer computed from `answer_expr` by an `ast` whitelist evaluator (never `eval`/sympy); within `tolerance` (absolute, inclusive) → full, else 0 | ML §6.4 | `questions/expressions.py:ExpressionEvaluator`; `NumericalType.score` | `test_expressions.py`, `test_types.py` | OK |
| MK-06 | `decimal_precision`: **spec** "how many decimal places are accepted (or integer-only)"; **code and API.md**: a hint and the rounding of the stored answer, "it never rejects an input, only the tolerance decides"; the input also accepts "4 steps" (spec: "accepts a number only") | ML §6.4 vs API §Kinds of question | `NumericalType` docstring, `.score`, `.number` | `test_types.py` | **CONFLICT**  **SETTLED 2026-11-21: the tolerance decides; `decimal_precision` is a hint (the code is right; update ML §6.4). A trailing unit ("4 steps") is fine. B2i/B3 must test inputs with several numbers ("3 4 5", "between 3 and 5", "3, 4", "3 or 4", "-3 3"): if any can score full marks, High.** |
| MK-07 | Short/long (incl. code): LLM-graded per criterion of a rubric made with the question, whole marks per criterion, written feedback, labelled "AI-graded", code read not run; awards bounded (`GradeReportValidator`), card caps again; learner answer delimited as data (prompt-injection guard) | ML §6.5, LG §grading | `graph/nodes/grading.py`, `graph/validators/grading.py`, `graph/prompts/grading.py`; `questions/criteria.py:CriteriaRebalancer` (criteria that don't add up are rebalanced, ≥ 1 each) | `graph/test_grade_graph.py`, `test_grade_quiz_graph.py`, `graph/questions/test_rebalancer.py` | OK |
| MK-08 | Lesson Test fixed blueprint: 10 cells, 2 per difficulty, objective only; quantitative topic MCQ/MSQ/numerical = **20** marks, other topics MCQ/MSQ = **18**; same every attempt | ML §3.1, LG §fixed test | `graph/questions/blueprint.py:LessonTestBlueprint` | `graph/questions/test_blueprint.py` | OK |
| MK-09 | Every attempt immutable once submitted; answers locked per question on the server (forward-only); `seal()` is the only exit from `in_progress`; one open attempt per lesson/quiz (partial unique) | ML §4, DM | `lessons/gradable.py:GradableAttempt.seal`; `lessons/attempts.py:AttemptService`; `quizzes/attempts.py:QuizAttemptService` | `lessons/test_attempts.py`, `test_attempt_models.py`, `quizzes/test_attempts.py` | OK |
| MK-10 | A blank answer scores 0; a missing answer at submit is blank; an all-blank attempt is stored, scores 0, is flagged and not reported as activity | ML, DM, CS A28 | `AttemptService.submit` | `lessons/test_attempts.py`, `credits/test_activity_sink.py` | OK |
| MK-11 | Quick check "I don't know" scores as wrong; answers never reach the browser before submission (`correct_index`, `explanation` stripped) | LG §Diagnostic | `lessons/serializers.py`, `lessons/views.py:QuizView` | `lessons/test_views.py` (leak tests) | OK |
| MK-12 | A retake never repeats a stem asked before: exact (normalised hash) or near (Jaccard ≥ **0.80** of words) | ML §4 (plan D20), roadmap (0.80 kept on purpose) | `graph/questions/dedupe.py:QuestionDeduper.NEAR` | `graph/questions/test_dedupe.py` (seven "kept" pairs pinned) | OK (accepted: live run found 64–71% overlap repeats; threshold decision deferred) |

### 3.11 Quick quiz rules

| Rule ID | Rule | Source | Where | Tests | Status |
|---|---|---|---|---|---|
| QZ-01 | Counts are presets **5, 10, 15, 20, 25, 30** (default 10) | CS §2.2, ML §5.1 | `graph/quiz_config.py:QuizConfig`; `pricing/rules.py:QUIZ_COUNTS` | `graph/test_quiz_config.py` | OK |
| QZ-02 | Short/long answers only for ≥ **10** questions; calibration is MCQ only; numerical refused for a topic judged not about calculation; code only for programming topics | CS §2.2, ML §5.1 | `QuizConfig` (`QuizPresets.SUBJECTIVE_FROM`); `quizzes/traits.py` | `test_quiz_config.py`, `quizzes/test_topic_traits.py`; e2e `quizzes.spec.ts` | OK |
| QZ-03 | Batches of `question_batch_size` (default **5**, range 5–10); at most **1 long and 2 short** per batch (cap off when only short or long were picked); never all questions in one call | CS §2.2, ML §5.2, A8 | `graph/questions/planner.py:BatchPlanner`; `FlowSettings.question_batch_size/batch_max_*` | `graph/questions/test_planner.py` | OK |
| QZ-04 | Source lessons ≤ **10** (`quiz_max_source_lessons`), with pages; count ≥ number of lessons; questions split evenly, remainder to the most recent; summaries from the concept index within **1,500** tokens/lesson (chars/4) | ML §5.1–5.2 | `graph/quiz_sources.py:SourceSplit`, `ConceptSummaries` | `graph/test_quiz_sources.py` | OK |
| QZ-05 | Calibration: **5** questions (3–7), adaptive (middle band first; harder after right, easier after wrong), MCQ, pool of 2 per band written once by `diagnostic.generate`, kept server-side | ML §5.1 | `graph/ladder.py:AdaptiveLadder`; `quizzes/services.py:CalibrationService` | `graph/test_ladder.py`, `quizzes/test_calibration.py` | OK |
| QZ-06 | Existing-score level: each lesson's own level moved by its latest test; level difficulty mix per level (largest remainder, ties to easier) | ML §5.1 | `graph/difficulty_mix.py:DifficultyMix`; `graph/assessment.py` (`TestScoreSource`) | `graph/test_difficulty_mix.py` | OK |
| QZ-07 | Lenient quiz join: unfilled cells after the last round are dropped with a warning (a quiz with none fails); a lesson Test is strict (fails the run) | LG §quick_quiz | `graph/nodes/questions.py` (`QuestionRound(strict=False)`) | `graph/nodes/test_questions.py` | OK |
| QZ-08 | Attempts compared only within the same configuration (`config_hash`); config immutable | ML §5.1, DM | `quizzes/models.py:QuickQuiz.save` | `quizzes/test_models.py` | OK |
| QZ-09 | A failed/stopped quiz generation deletes the waiting attempt (number not used up) and releases; a lessons-quiz whose source was deleted refuses a retake (`409 source_missing`) | LG, DM | `lessons/effects.py` (`AttemptGenerationEffect`); `quizzes/services.py` | `quizzes/test_runner.py`, `test_services.py` | OK |

### 3.12 Lesson flow limits

| Rule ID | Rule | Source | Where | Tests | Status |
|---|---|---|---|---|---|
| LS-01 | Quick check 10 q (2 per band × 5), 4 options, unique concepts and options, no "all/none of the above", no question revealing another's answer; ≤ 3 attempts (`diagnostic.generate`), one in-place option repair per question for ≤ 3 questions | LG §Diagnostic, roadmap live follow-ups | `graph/validators/diagnostic.py`, `graph/option_repair.py`, `graph/normal.py`; `NodeSpec.default_max_attempts=3` | `graph/validators/*`, `test_option_repair.py`, `test_normal.py` | OK |
| LS-02 | Basics check 5 q, one per prerequisite; result → `prerequisites_to_cover` (0/5 all, 5/5 none, partial the missed) | LG §Prerequisite | `RoutingPolicy.prerequisites_to_cover` | `test_grading.py` | OK |
| LS-03 | Beginner with no Quick check: `prerequisites.plan` 3–6 prerequisites | LG §way in | `graph/nodes/entry.py` | `graph/nodes/test_entry.py` | OK |
| LS-04 | `max_interactives_per_page` 3; `alignment_min_score` 3/5, `alignment_max_rounds` 2; `render_check_max_rounds` 2; `max_auto_runtime_repairs` 2 (each request counts) | DM FlowSettings, LG | `lessons/models.py:FlowSettings`; `graph/alignment.py:AlignmentPolicy` | `graph/test_alignment.py`, `test_repair.py` | OK |
| LS-05 | Media: https only, never private hosts, only URLs returned by a tool this session; licences cc0/pdm/cc-by/cc-by-sa; sources wikimedia+openverse (giphy optional); else SVG fallback; served by signed URL (HMAC with `DJANGO_SECRET_KEY`, **6 h**) | LG, DM, overview | `graph/media/downloader.py` (`UrlGuard`), `media/licenses.py`; `lessons/media_urls.py:MediaUrlSigner` | `graph/media/*`, `lessons/test_media_urls.py` | OK |
| LS-06 | Generated code contained four ways (AST scan + scope allow-list, headless render with network blocked, `sandbox="allow-scripts"` iframe, strict CSP) | overview §Security, LG §code_fix_loop | `sandbox/scripts/check.mjs`, `render-check.mjs`; `graph/sandbox.py`; `components/lessons/lesson-sandbox.tsx` | `graph/test_sandbox.py` (fixtures `sandbox/fixtures/bad`) | OK |
| LS-07 | Django never calls an LLM inside a learner's request (one exception: the console's model probe) | overview §Components | **Code also calls models synchronously in two learner requests:** `onboarding/topic_model.py:GatewayTopicModel` (`POST /onboarding/topic-suggestions`) and `quizzes/traits.py:GatewayTopicTraits` (`POST /quick-quizzes/topic-traits`), 4 s, 1 attempt (MR documents this as intended) | `onboarding/*`, `quizzes/test_topic_traits.py` | **CONFLICT** (overview vs code/MR)  **SETTLED 2026-11-21: allowed exception: `topic.traits` and `onboarding.suggest_topics` may call a model inside the request (4 s, 1 attempt, cached, safe fallback, never a 5xx). Update overview.md. B3e: check their per-user cost limits.** |
| LS-08 | Mastery path (10/10): **overview.md and README** say "offers a cheat sheet, revision sheet, **or practice sheet**"; **code** offers exactly two: Expert lesson or both sheets; a practice sheet cannot be asked for (phase 9.8) | overview §What the product does, README vs LG §Mastery, API §choice | `lessons/views.py:MaterialChoiceView`; `graph/nodes/sheets.py:ChoiceRouter`, `graph/nodes/mastery.py` | `graph/nodes/test_mastery.py`; e2e `self-rating.spec.ts` | **CONFLICT**  **SETTLED 2026-11-21: the code is right (Expert lesson 7 stars, or both sheets 2; the practice sheet is retired).** |

### 3.13 Sign-in, codes and limits

| Rule ID | Rule | Source | Where | Tests | Status |
|---|---|---|---|---|---|
| AU-01 | Code: **6** digits, valid **10 min**, **5** wrong tries kill it, a new code cancels the old, only a keyed hash stored, at most one live code per (purpose, canonical email) | SP D10, DM | settings `AUTH_CODE_*`; `accounts/verification/issuer.py:CodeIssuer`, `checker.py:CodeChecker`, `hasher.py`; partial unique `one_live_code_per_purpose_and_email` | `accounts/verification/test_locks_issuer_checker.py`, `test_hasher_and_ticket.py`, `test_concurrency.py` | OK |
| AU-02 | **3** dead codes within an hour lock the email for **60 min** (with or without an account) | SP D10, DM | `accounts/verification/locks.py:EmailLocks`; `AUTH_LOCK_STRIKES`, `AUTH_LOCK_MINUTES` | `test_locks_issuer_checker.py` | OK |
| AU-03 | Send limits per canonical email: cooldown **1/min**, **5/hour**; per address **20/hour**; check limits **15/hour** per email, **60/hour** per address; `429` + `Retry-After` | SP D10, API | `accounts/throttling.py:CodeLimits` | `accounts/test_throttling.py` | OK |
| AU-04 | Pending sign-up lives **24 h**; the `lc_signup` ticket **1,440 min**; a second register deletes the first pending row (old ticket dead); the code must be entered by the browser that registered | SP D4, DM | `accounts/verification/signup.py:SignupVerification`, `ticket.py`; `PENDING_SIGNUP_HOURS`, `SIGNUP_TICKET_MINUTES` | `accounts/test_views_verify.py` | OK |
| AU-05 | Same reply for known and unknown addresses (register `202`, resend/forgot `202`, every code failure `400 invalid_code`); a weak password spends no try | SP D5, D11; API | `accounts/views.py` | `accounts/test_views*.py` | OK |
| AU-06 | One account per canonical email: lowercased, `+tag` dropped for **every** domain, dots dropped for gmail/googlemail | SP D7 | `accounts/emailrules/canonical.py:EmailCanonicalizer`; `User.email_canonical` unique | `accounts/emailrules/test_canonical.py` | OK |
| AU-07 | Disposable domains refused from a vendored list (+ our allow-list) | CS §4.1, SP D8 | `accounts/emailrules/disposable.py:DisposableDomains`, `policy.py:NotDisposable`; `accounts/data/*.txt` | `test_disposable.py`, `test_policy.py` | OK |
| AU-08 | Sign-in methods at launch | **CS §4.1:** Google, **Apple**, **Microsoft**, email + OTP; **SP D1 + code:** email with a code and Google only (no Apple; Microsoft optional 11.5, not built) | `accounts/identity/registry.py` (providers `google`, `fake`) | `accounts/identity/test_checks_and_registry.py` | **CONFLICT** (CS stale vs SP/code)  **SETTLED 2026-11-21: the code is right (email code + Google; Microsoft optional).** |
| AU-09 | Google linking by provider subject, never by email; refuse `email_verified` ≠ true; link to an owner-proved account; take over an unproved one; new person → "one last step" before account/grant; staff never linked (`REFUSE_STAFF`) | SP D6, D12; API | `accounts/identity/signin.py`, `linking.py`, `tokens.py` (`IdTokenValidator`) | `accounts/identity/test_linking.py`, `test_tokens.py`, `test_google_provider.py`; e2e `signin.spec.ts` | OK |
| AU-10 | JWT access **30 min**, refresh **7 days**, rotated with the old blacklisted; httpOnly `SameSite=Lax` cookies; `Secure` when `AUTH_COOKIE_SECURE` | API §Conventions | settings `SIMPLE_JWT`; `accounts/cookies.py:AuthCookies` | `accounts/test_cookies.py` | OK |
| AU-11 | Login limits: **20/min** per address (`auth`), **10/min** per email (`auth_account`); refresh **60/min**; OAuth **30/min** | API | settings `DEFAULT_THROTTLE_RATES`; `accounts/throttling.py` | `accounts/test_throttling.py` | OK |
| AU-12 | Turnstile on register/resend/forgot only while the console switch is on (refuses to switch on without keys); fails closed; same answer for every address | SP D14, API | `accounts/abuse/captcha.py`; `AuthSettings.captcha_enabled` | `accounts/test_views_captcha.py`, `abuse/test_captcha.py` | OK |
| AU-13 | Registration requires `accept_terms` (18+ or guardian), stamping `terms_accepted_at`, `terms_version` "2026-10-25" | DM User | `accounts/serializers.py` | `accounts/test_views.py` | OK |

### 3.14 Rate limits on paid work (abuse guards, not product rules)

| Rule ID | Rule | Source | Where | Tests | Status |
|---|---|---|---|---|---|
| RL-01 | `lesson_create` **30/hour** per user (also follow-ups and quiz-result lessons); `test_attempt` **30/hour**; `quiz_create` **30/hour** (create and retake); `topic_traits` **60/min**; `topic_suggestions` **30/min**; `credits_quote` **120/min**; `credits_balance` **240/min**; `payment_order` **10/hour**; `payment_status` **60/min**; `payment_webhook` **600/min** per address; `public_pages` **60/min**; `console` **120/min** | API §Conventions, CS A19 | settings `DEFAULT_THROTTLE_RATES`; views' `get_throttles` | `accounts/test_throttling.py`, per-view tests (B2 confirm) | OK |
| RL-02 | `retakes_per_day` retired (credits are the limit); hourly throttles and one-open-attempt stay | CS A19, CP D12, API | (column dropped in 10.9) — **but `.env.example` still says "`retakes_per_day` in the lesson settings caps them per lesson as well"** (under `TEST_ATTEMPT_THROTTLE_RATE` and `QUIZ_CREATE_THROTTLE_RATE`) | `credits/test_switch_on.py` | **CONFLICT** (.env.example vs code)  **SETTLED 2026-11-21: retired; `.env.example` is out of date.** |
| RL-03 | Idempotency-Key on creation endpoints: 1–128 printable chars; replay within **24 h** returns the first 2xx with `Idempotent-Replayed: true`; in-flight repeat `409 request_in_progress` | API | `lessons/idempotency.py:IdempotentRequest`, `CacheIdempotencyStore`; `IDEMPOTENCY_TTL_S` | `lessons/test_idempotency.py` | OK |

### 3.15 Retention and purge windows

| Rule ID | Rule | Source | Where | Tests | Status |
|---|---|---|---|---|---|
| RT-01 | Daily `accounts.purge`: mail log **30 d**; pending sign-ups at expiry (24 h) with their codes; spent/dead/expired codes **7 d**; signup records **30 d**; auth events **30 d**; refused model outputs emptied after **14 d** (row kept) | DM, roadmap launch checklist (Privacy update) | `accounts/purge.py:AccountsPurge.run`; `llm_registry/rejections.py:RejectedOutputs.forget_before` | `accounts/test_purge.py`, `llm_registry/test_rejections.py` | OK |
| RT-02 | Refused outputs stored ≤ **20,000** chars, secrets masked, staff-only | DM ModelCall | `RejectedOutputs` | `test_rejections.py`, `graph/test_rejected_outputs.py` | OK |
| RT-03 | Onboarding suggestion cache and topic-traits cache **30 days**; idempotency answers 24 h | settings | `ONBOARDING_SUGGESTION_TTL_S`, `TOPIC_TRAITS_TTL_S` | `onboarding/*`, `quizzes/test_topic_traits.py` | OK |
| RT-04 | Account erasure anonymises in place (`deleted-<id>@erased.invalid`), erases lessons, quizzes, checkpoints, model calls, streak, tokens, sessions, admin log rows about the account; scrubs change-log free text; keeps ledger/purchases/orders without identity; one `forfeit` row; `UserDataMap` checked against the models | DM §Erasing an account, DS §4.26 | `credits/erasure.py:AccountErasure`, `UserDataMap`, `AccountTraces`; `console/services/erasure.py` | `credits/test_account_erasure.py`, `test_account_erasure_traces.py`, `console/test_learner_erasure.py` | OK |
| RT-05 | Deleting a lesson removes its checkpoints (`<lesson id>`, `<lesson id>:<run id>`) and `ModelCall` rows; the ledger is untouched (plain subject ids) | DM §Deleting a lesson | `lessons/erasure.py:LessonErasure`; `quizzes/erasure.py` | `lessons/test_erasure.py` | OK |

### 3.16 LLM gateway rules

| Rule ID | Rule | Source | Where | Tests | Status |
|---|---|---|---|---|---|
| LLM-01 | Invalid structured output → **one in-place repair** on the same model (parse error appended), then the next model | LG §Retry table ("One in-place retry with the parse error attached"), MR §Structured output, roadmap Phase 2, `llm_registry/gateway.py` module docstring | `Gateway._try_model` repairs only when the adapter **returns** `parsing_error` (`StructuredOutputAdapter.interpret/repair_messages`); **testing.md §6.1c and the Stage −1 observation:** on the OpenAI-compatible client path a non-JSON reply **raises** inside the client, is logged `fatal_error` and goes straight to the next layer with no repair. Real Gemini/Groq adapters not yet checked (L1/B1) | `llm_registry/test_gateway.py`, `test_outputs.py`, `tests/e2e/test_fake_llm_failure_modes.py` | **CONFLICT**  **SETTLED 2026-11-21: the DOCS are right (one in-place repair on the same model, then the next layer); the code is wrong on the paths that raise. B1c: design finding; L1a: measure on the real Groq adapter (L1b on google_genai); severity from the measurements.** |
| LLM-02 | Transient errors (timeout, 429, 5xx, connection) retried with backoff honouring `Retry-After` (binding `max_retries` default **2**); a 429 naming a daily quota, or a wait over the cap, is fatal → next model at once; 401/402 **3× in a row** trips the provider breaker for **300 s** | MR §Algorithm, model-strategy §3.2 | `llm_registry/retry.py:ExponentialBackoffPolicy`, `breaker.py:ProviderBreaker(failures=3, cooldown_s=300)` | `test_retry.py`, `test_breaker.py` | OK |
| LLM-03 | A layer whose provider has no key is skipped at resolve time; a binding that fails its spec (capabilities, min output/context, `max_request_tokens` 6,000 on Groq) is skipped | MR | `llm_registry/resolver.py:RegistryResolver`; `NodeModelBinding.problems` | `test_resolver_layers.py`, `test_resolver.py` | OK |
| LLM-04 | Every lesson snapshots the registry and `FlowSettings` at creation; resumes use the snapshot | MR §Snapshots | `RegistryResolver().snapshot()`; `Lesson.config_snapshot` | `test_resolver.py`, `lessons/test_services.py` | OK |
| LLM-05 | Per-provider/per-model rpm windows in Redis: a call over the limit **waits** (up to 120 s per MR) instead of failing | MR §Provider | `llm_registry/ratelimit.py:CacheWindowRateLimiter` | `test_ratelimit.py` | OK |
| LLM-06 | Cost of an attempt from the `ModelPrice` row of the day (cached and cache-write at their prices; thinking = output), else legacy price, else null (console shows 0); an invalid-output reply is billed; USD→INR at **90** | MR §ModelPrice/ModelCall | `llm_registry/costing.py`, `recorder.py`, `prices.py:PriceBook` | `test_costing.py`, `test_model_price.py`, `test_prices.py` | OK |
| LLM-07 | The fake LLM is refused outside DEBUG (`llm_registry.E001` provider is the fake, `E002` `FAKE_LLM_API_KEY` set) | testing §6.1c, DS §4.27 | `llm_registry/checks.py:FakeLLMSafety` | `test_fake_llm_safety.py` | OK |

### 3.17 Doc-vs-doc / doc-vs-code drift that misleads reviewers

| Rule ID | Rule | Source | Where | Tests | Status |
|---|---|---|---|---|---|
| DOC-01 | Whether credits are switched on | **DM §credits** "Nothing writes these tables yet (the gate, earning and plans arrive in 10.2 to 10.4)"; **DS §4.26 intro** "`ACTION_GATE` is still `OpenGate`, so no learner is charged yet"; **docker-compose.yml** beat comment "The schedule is empty until the credits phases add their housekeeping" — vs **code**: `ACTION_GATE` default `credits.gate.CreditGate`, `ACTIVITY_SINK` default `CreditsActivitySink`, `CELERY_BEAT_SCHEDULE` has `credits.tick` (1 h), `payments.reconcile` (5 min), `accounts.purge` (1 d) | `config/settings.py` | `credits/test_switch_on.py` | **CONFLICT** (stale docs; code is on)  **SETTLED 2026-11-21: the code is right (credits are on).** |

**CONFLICT count: 9** (PR-19, SK-01, MK-06, LS-07, LS-08, AU-08, RL-02, LLM-01, DOC-01).

### 3.18 Numbers at a glance (defaults)

`CreditSettings`: signup 30 · daily 1 · weekly bonus 10 · monthly bonus 10 · bonus valid 90 d · purchased valid 365 d · refund bucket 30 d · repair cost 1 · repair window 48 h (unused) · repair limits 1/7 d, 3/28 d · notices weekly 2 d, monthly 7 d, bonus 7 d, purchased 30 d (show 3 d) + final 7 d · one-time 10–5,000 credits · max queued periods 12 · max pending orders 3 · orphan hold 30 min.
`FlowSettings`: diagnostic 2/band (10) · prerequisite 5 · prereq trigger ≤ 2 · mastery requires all correct · interactives ≤ 3/page · alignment min 3, rounds 2 · render rounds 2 · runtime repairs 2 · bands 30/90 · batch 5 (5–10), ≤ 1 long, ≤ 2 short · quiz sources ≤ 10 · source budget 1,500 tokens (200–6,000) · calibration 5 (3–7) · media sources wikimedia, openverse · licences cc0, pdm, cc-by, cc-by-sa.
`ActionPrice` (18 keys): lesson.check 3 · lesson.check_recommended 2 · lesson.full 10 · lesson.full_recommended 9 · lesson.full_from_quiz 9 · lesson.rest 7 · sheets.after_check 2 · sheets.after_check_single 0 · sheet.each 2 · sheet.grounded_extra 1 · followup.foundation 5 · followup.advanced 7 · test.retake 2 · quiz.tier_5 1 · quiz.tier_10 2 · quiz.tier_20 3 · quiz.extra 1 · streak.repair 1 (unused, PR-19).
`Plan`: one_time 200 paise/credit (365 d) · weekly_pro 100 cr / 7 d / 14,700 paise / max 12 · monthly_pro 500 / 28 d / 59,700 · pro_plus 750 / 28 d / 83,700.

---

## 4. Architecture map

### 4.1 Apps and responsibilities

| App | Responsibility | Key models |
|---|---|---|
| `config` | settings (all from env), URLs, ASGI, Celery app, `DatabaseConfig` (docker Postgres or Supabase; tests never Supabase) | — |
| `core` | health (`HealthService`: DB, Redis, worker), DRF exception handler, deploy checks (`core.E001` dev secret key, `E002` `TRUSTED_PROXY_COUNT` unset), local→Supabase insert-only sync (`bootstrap`, `sync_to_supabase`), forwarded-header probe, **audit tooling** (`core/audit/`: personas, `audit_seed`, `audit_spend`) | — |
| `accounts` | `User` (email login, UUID, canonical email, verification fields), `Profile`, cookie JWT auth, register/verify/login/reset, Google (OIDC + PKCE) and the stand-in, mailer port (Brevo, console, outbox, recording), abuse (disposable list, counters, Turnstile), time zones, daily purge | User, Profile, AuthSettings, OutboundMail, PendingSignup, VerificationCode, EmailLock, SignupRecord, ExternalIdentity, AuthEvent |
| `llm_registry` | providers, models, node specs (19), node configs and bindings, resolver + Redis cache + per-lesson snapshot, **gateway** (Facade, Chain of Responsibility), output adapters, provider profiles (reasoning/params), strict schemas, retry, breaker, rate limiter, recorder/costing (`ModelPrice`), redaction, rejected outputs, probes, tracing, seed profiles | Provider, LLMModel, ModelPrice, NodeConfig, NodeModelBinding, ModelCall |
| `lessons` | lesson aggregate, stages and transitions, services (create/retry/cancel/delete), Quick check/Basics endpoints, materials, follow-ups, attempts (TestSubmission), question record (`QuestionBank`), metering seam (`ActionGate`, `ActionMetering`, completion points, settlement), idempotency, runner (`FlowRunner`), Celery tasks, SSE events, documents, signed media, erasure | Lesson, Quiz, QuizAttempt, StudyMaterial, MediaAsset, LessonVersion, Question, TestSubmission, GraphRun, FlowSettings |
| `graph` | LangGraph graphs (7) and 78 nodes, prompts, validators, schemas, grading/scoring/levels/shapes, questions pipeline (types, marks, blueprint, batches, dedupe, expressions), media agent and downloader, sandbox adapter, code generation/assembly/repair | — (state in checkpoints) |
| `quizzes` | quick quiz aggregate, sources, attempts, calibration walk, topic traits, recommendations, erasure | QuickQuiz, QuickQuizSource, QuickQuizAttempt |
| `credits` | wallet, buckets, append-only ledger, holds, spend planner, prices and rules, `CreditGate`, `HoldReconciler`, expiry, notices, earning (sink, daily, streak, repair, signup grant), plans and periods, hourly tick, account erasure, views | Wallet, CreditBucket, CreditTransaction, CreditHold, Plan, PlanPurchase, PlanPeriod, StreakDay, StreakState, ActionPrice, CreditSettings |
| `payments` | gateway port + registry (Stripe, Razorpay, fake), checkout, webhook processor, order events, fulfilment, clawback, lifecycle, reconciler, refunds (desk, reconciler), safety checks | PaymentOrder, PaymentEventLog, RefundAttempt |
| `console` | staff API (overview, usage, runs, registry, routing, settings, learners, wallet, verification, sign-ups, abuse, credits, payments, revenue, testimonials, audit), `AuditTrail` | AuditEntry |
| `marketing` | testimonials (consent + not-sample constraint), public pricing/testimonials endpoints, sample seeding (DEBUG) | Testimonial |
| `onboarding` | first-topic suggestions: curated catalogue, router, reasons, model fallback/translation, cache | — |
| `media` | (directory holds stored lesson media files only; no Python) | — |
| `sandbox/` (Node) | lesson runtime (browser), `check.mjs` (esbuild + Babel AST security scan + scope contract), `render-check.mjs` (headless Chromium, network blocked) | — |
| `frontend/` | Next.js pages, `/api` proxy (`ClientAddress` picks the forwarded address), `proxy.ts` route guard (`RouteGuard`), `lib/` domain classes (bun-tested), components | — |

### 4.2 Key invariants

- **Ledger append-only** three ways (model `save`/`delete`, queryset `update`/`delete`, Postgres trigger migration `credits/0002`); Σ ledger = Σ buckets = last `balance_after` (`LedgerAudit`, hourly and `manage.py credits_audit`).
- **One lock order:** order row (payments) → wallet row (`INSERT … ON CONFLICT DO NOTHING` then `SELECT … FOR UPDATE`) → buckets by id; a learner's movements never interleave.
- **One live hold** per (action, subject) (partial unique); idempotency key unique on transactions and holds; `KeyReused` for another learner's key.
- **User FKs from credits/payments are `PROTECT`**: accounts are anonymised, never deleted.
- **One open attempt** per lesson/quiz; `seal()` only exit; answers locked per question; `Question` rows immutable (retired, never edited).
- **`GraphRun` belongs to exactly one subject** (`a_run_belongs_to_one_subject`); one follow-up per level per parent; testimonial published ⇒ consent ∧ ¬sample (DB check).
- `PaymentEventLog` unique (gateway, event id); `PaymentOrder.refunded_paise ≤ amount_paise` (DB check); `RefundAttempt` unique (token, order).
- Answers/keys never serialised before submission; calibration pool server-side only; provider keys never serialised (registry stores env var **names**).
- No `ON DELETE` in the database (Django cascades in code); choice columns are plain varchar (no DB CHECK) except where a constraint is named.

### 4.3 Adapters and registries (Strategy + registry, Open/Closed)

| Port | Registry / selector | Implementations |
|---|---|---|
| `PaymentGateway` (ABC) | `PaymentGateways` (`PAYMENT_GATEWAYS_ENABLED`, `PAYMENT_DEFAULT_GATEWAY`) | `StripeGateway` (httpx, pinned `Stripe-Version`), `RazorpayGateway`, `FakeGateway` (only with `PAYMENT_ALLOW_FAKE_GATEWAY`); tests: `ScriptedGateway` |
| Checkout (frontend) | `CheckoutAdapters` | `RedirectCheckout`, `RazorpayCheckout` (`ScriptLoader`), `UnknownCheckout` |
| Mailer | `accounts/mail/registry.py` (`MAIL_BACKEND`) | `brevo`, `console` (DEBUG only), `outbox` (`MAIL_ALLOW_OUTBOX`, DEBUG only), recording (tests); delivery via Celery `accounts.send_mail` on commit |
| Sign-in provider | `accounts/identity/registry.py` (`AUTH_PROVIDERS_ENABLED`) | `google` (OIDC, PKCE, `IdTokenValidator`), `fake` (DEBUG + `AUTH_ALLOW_FAKE_PROVIDER`) |
| LLM provider kind | `ProviderProfiles` (`llm_registry/profiles.py`) | `google_genai`, `groq`, `openai`, `openai_compatible` (the fake), `anthropic`, `ollama` |
| Output mode | `OutputAdapters` | structured, tools, text |
| Strict schema rules | `StrictSchemas.RULES` | per kind (Groq strict JSON: nullable-required) |
| Action gate | `ACTION_GATE` (dotted path) | `credits.gate.CreditGate` (default), `lessons.metering.OpenGate` (tests) |
| Activity sink | `ACTIVITY_SINK` | `credits.activity.CreditsActivitySink` (default), `NullActivity` |
| Price rule | `PriceRules.RULES` | 7 rules (one per `MeteredAction`) |
| Notice policy | `NoticePolicies` | Weekly, Monthly, Bonus, Purchased, Never |
| Question type | `QuestionTypes` | mcq, msq, numerical, short_answer, long_answer, code (legacy) |
| Assessment source | `AssessmentSources` | Diagnostic, SelfRating, Followup, QuizResult, TestScore, Calibration |
| Media source | `FlowSettings.media_sources` | Wikimedia, Openverse, Giphy (key) |
| Seed profile | `SEED_PROFILES` | default, cheap, balanced, quality |
| Graph | `GraphRegistry` | flow, study_material, runtime_repair, grade_test, grade_quiz, question_bank, quick_quiz |
| Tracing | `TracingProviders` (`LLM_TRACING`) | none, langsmith, langfuse |
| Captcha | `CAPTCHA_VERIFIER` | Turnstile |

### 4.4 Celery tasks and schedule

| Task | Trigger | What | Idempotency |
|---|---|---|---|
| `lessons.start_flow(run_id)`, `lessons.resume_flow(run_id)` | API (`CeleryTaskQueue.enqueue`) | `FlowRunner.execute`: feeds the thread what it needs (resume, continue, first input, nothing if finished) | `acks_late`, `reject_on_worker_lost`; per-run Redis lock TTL `FLOW_RUN_LOCK_TTL_S` (600 s, = broker `visibility_timeout`); checkpoint-driven, a redelivery finds the thread where it is |
| `credits.tick` | beat every **3,600 s** | `HourlyTick`: `PeriodActivator.sweep`, `ExpiryService`, `HoldReconciler`, `LedgerAudit` (each part isolated) | each part harmless to repeat (keys, locks) |
| `payments.reconcile` | beat every **300 s** | `OrderReconciler.run` + `RefundReconciler` | applies answers through `OrderEvents` with synthetic event ids (`status:<order>:<kind>`, `refund:<ref>`) |
| `accounts.purge` | beat every **86,400 s** | `AccountsPurge.run` | deletes by age |
| `accounts.send_mail` | on transaction commit | `MailDelivery.deliver` | `max_retries = MailDelivery.MAX_ATTEMPTS`; row status |
| `core.ping` | health | worker liveness | — |

Exactly **one** beat (compose comment; two would double-queue). The worker runs `--concurrency 4` (2 on the audit stack).

### 4.5 Graphs, LLM nodes, tiers and fallback layers

Seven graphs (`graph/registry.py`), 78 node classes (`graph/nodes/`), 19 LLM node keys (`llm_registry/node_specs.py`). Default seed profile (`llm_registry/seed.py:DefaultRegistry`); tiers from the seed (`T0` gpt-oss-20b, `T1` gpt-oss-120b / Flash-Lite 3.5 / 3.1, `T2` Gemini 3.6 Flash / Gemini 4 Hydrogen, unbound). Groq layers get an output cap so one request stays under 6,000 tokens (`GROQ_REQUEST_TOKENS`; the 8K TPM design assumption, unresolved vs Groq's 250K page).

| Node key | Stage / output | Default effort · attempts | Optional | Default chain (L1 → L2 → L3) | Groq output cap |
|---|---|---|---|---|---|
| `diagnostic.generate` | diagnose · structured `DiagnosticBundle` | low (seed) · **3** | | gpt-oss-120b (T1) → Gemini 3.6 Flash (T2) | 4,500 |
| `diagnostic.review` | diagnose · `QuizReview` | low · 2 | ✓ | gpt-oss-20b (T0) → Flash | 3,400 |
| `learner.assess` | diagnose · `LearnerAssessment` | medium · 2 | | gpt-oss-20b → Flash | 4,400 |
| `prerequisites.plan` | diagnose · `PrerequisiteList` | low · 2 | | gpt-oss-20b → Flash | 5,100 |
| `study.generate` | diagnose · sheets | medium · 2 | | Flash → Flash-Lite 3.5 (T1) | — |
| `lesson.plan` | author · `LessonPlan` | high · 2 | | Flash → gpt-oss-120b → Flash-Lite 3.5 | 5,000 |
| `page.generate` | author · `PageContent` | medium · 2 | | Flash → Flash-Lite | — |
| `test.generate` | author · `QuestionBatch` | medium · 2 | | Flash → Flash-Lite | — |
| `interactive.plan` | author · `InteractivePlan` | medium · 2 | | gpt-oss-20b → Flash | 4,700 |
| `media.search` | author · tools (≤ 6 steps) | low · 2 | | gpt-oss-20b → Flash | 5,100 |
| `media.verify` | author · `MediaVerdict` (vision) | none · 2 | ✓ | Flash → Flash-Lite | — |
| `interactive.generate` | author · `InteractiveComponent` | medium · 2 | | Flash → Flash-Lite | — |
| `alignment.judge` | author · `AlignmentReport` (≥ 64K ctx, ~10K in) | high · 2 | | Flash → Flash-Lite (no Groq) | — |
| `page.compile` | build · text TSX | medium · 2 | | Flash → Flash-Lite | — |
| `code.repair` | build · text | medium · 2 | | Flash → Flash-Lite | — |
| `runtime.repair` | post · text | medium · 2 | | Flash → Flash-Lite | — |
| `test.grade` | post · `GradeReport` | medium · 2 | | gpt-oss-120b → Flash | 4,400 |
| `topic.traits` | quiz · `TopicTraitsJudgement` | low · **1**, 4 s, 0 retries | ✓ | gpt-oss-20b → Flash-Lite 3.5 | 5,700 |
| `onboarding.suggest_topics` | onboarding · `TopicSuggestions` | low · **1**, 4 s, 0 retries | ✓ | gpt-oss-20b → Flash-Lite 3.5 | 5,500 |

Fallback layers per call: transport retries on a layer (`max_retries` 2, 0 for the two quick nodes) → next layer (immediately on daily quota / fatal / breaker open) → `AllModelsFailed` (node raises → run fails → Retry re-runs the node). Graph-level: validators retry the node with feedback up to `max_attempts` (always restarting at L1: model-strategy finding 4), then give up in-graph (`mark_failed` → `await_retry`). Optional judges never fail a lesson. Mock stacks load `tests/e2e/fake_registry.json` (one fake provider at `fake-llm.lan`, OpenAI-compatible). Other profiles: `cheap` (Groq-led nodes: 20b → Lite 3.5 → Lite 3.1; others Lite 3.5 → 3.1; low effort), `balanced`, `quality` (one effort step up). The roadmap's M3 profiles (`Demo`, `Economy`, `Quality`) are not built.

### 4.6 External services

Gemini API (key `GEMINI_API_KEY`, present in `.env`), Groq (`GROQ_API_KEY`, present), OpenAI / Anthropic (keys absent; profiles and prices exist, unbound), Wikimedia Commons API and Openverse (anonymous; roadmap: Wikimedia answers 403 to the product's user agent, Openverse times out), Giphy (optional key), Brevo (mail; launch blocker: no sending domain), Google OAuth/OIDC (no production client yet), Cloudflare Turnstile (optional), Stripe (test keys expired per roadmap), Razorpay (test keys never supplied; `checkout.js` from `checkout.razorpay.com`), Supabase Postgres (optional; RLS not in place), LangSmith / Langfuse (optional tracing; off by default). Fonts/CDNs: none checked here (F3).

---

## 5. Configuration inventory (names only, never values)

"Req" = needed for a production deployment (all have development defaults). "Prod" = what must be true in production. Values come from the root `.env` (template `.env.example`), compose and `next.config.ts`.

| Name | Req | Default | What it does | Prod note |
|---|---|---|---|---|
| `DJANGO_SECRET_KEY` | **yes** | `dev-insecure-secret-key-change-me` | Django key; signs JWTs and media URLs | `core.E001` only rejects the built-in dev value (see Early warnings) |
| `DJANGO_DEBUG` | yes | `False` (`.env.example`: `true`) | debug; gates every fake (gateway, mailer outbox, Google, LLM) | must be false |
| `DJANGO_ALLOWED_HOSTS` | yes | `localhost,127.0.0.1,backend` | host header allow-list | set to the real hosts |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | yes | `http://localhost:{FRONTEND_PORT},…{BACKEND_PORT}` | CSRF origins | https origins |
| `LOG_LEVEL` | no | `INFO` | root log level | |
| `JWT_ACCESS_MINUTES` / `JWT_REFRESH_DAYS` | no | 30 / 7 | token lifetimes | |
| `AUTH_COOKIE_SECURE` | **yes** | `false` | `Secure` on auth, session and CSRF cookies | must be true over HTTPS |
| `TRUSTED_PROXY_COUNT` | **yes** | 1 (explicitness checked by `core.E002`) | DRF `NUM_PROXIES` | set on purpose for the real edge |
| `EDGE_PROXY_HOPS` | yes | 1 | which `X-Forwarded-For` entry the Next proxy forwards | match the edge |
| `BIND_ADDRESS`, `BACKEND_PORT`, `FRONTEND_PORT`, `POSTGRES_PORT`, `REDIS_PORT` | no | `127.0.0.1`, 8000, 3000, 5432, 6379 | compose publishing | keep API/DB/Redis off public interfaces |
| `DJANGO_API_ORIGIN` | no | `http://localhost:{BACKEND_PORT}` (compose `http://backend:8000`) | where the Next proxy sends `/api` | |
| `NEXT_PUBLIC_BACKEND_URL`, `NEXT_PUBLIC_DJANGO_ADMIN_URL` | no | localhost backend, `/admin` | browser-facing links (console → admin) | inlined at build |
| `POSTGRES_HOST/DB/USER/PASSWORD` | yes | `localhost`/`lessoncrafter` ×3 | local Postgres | real password |
| `DB_CONN_MAX_AGE` | no | 60 | persistent connections | |
| `SUPABASE_DATABASE_URL` | no | empty | switches `default` to Supabase (+ sync) | RLS not in place (open item) |
| `SYNC_LOCAL_TO_SUPABASE` | no | true | insert-only copy on start | |
| `REDIS_HOST`, `REDIS_PASSWORD` | yes | `localhost`, empty | broker/cache/pub-sub | set a password |
| `GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` | yes (≥ 1 bound) | empty | provider keys (registry names them) | paid tier for real learners (Gemini free tier trains on content) |
| `FAKE_LLM_API_KEY` | no | empty | enables the fake registry's key check | must be empty (`llm_registry.E002`) |
| `LLM_REASONING_BUDGET_LOW/MEDIUM/HIGH` | no | 2048 / 8192 / 24576 | thinking budgets | |
| `LLM_TRACING` | no | `none` | none / langsmith / langfuse | traces hold learner text |
| `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST` | no | — / `lesson-crafter` | tracing SDK keys | |
| `FLOW_RUN_LOCK_TTL_S` | no | 600 | run lock and Redis `visibility_timeout` | ≥ longest step |
| `ACTION_GATE` | no | `credits.gate.CreditGate` | who authorises paid work | never `OpenGate` in prod |
| `ACTIVITY_SINK` | no | `credits.activity.CreditsActivitySink` | earning | |
| `IDEMPOTENCY_TTL_S` | no | 86400 | replay window | |
| `SSE_HEARTBEAT_S` | no | 15 | SSE keep-alive | |
| `ONBOARDING_SUGGESTION_TTL_S`, `TOPIC_TRAITS_TTL_S` | no | 2,592,000 each | caches | |
| `SANDBOX_DIR`, `NODE_BINARY`, `SANDBOX_CHECK_TIMEOUT_S`, `SANDBOX_RENDER_TIMEOUT_S`, `SANDBOX_PAGE_TIMEOUT_MS` | no | `<repo>/sandbox`, `node`, 30, 180, 8000 | sandbox checks | |
| `WIKIMEDIA_API_URL`, `OPENVERSE_API_URL`, `GIPHY_API_URL` | no | public services | media search | |
| `GIPHY_API_KEY` | no | empty | GIF search | |
| `MEDIA_ALLOW_PRIVATE_HOSTS` | no | false | allow private media hosts (fake) | must be false (SSRF) |
| `MEDIA_ROOT`, `MEDIA_URL_TTL_S` | no | `backend/media`, 21600 | media storage, signed URL life | durable storage needed |
| `CONSOLE_MONTHLY_BUDGET_USD` | no | 25 | overview budget line (no cut-off) | |
| `PAYMENT_GATEWAYS_ENABLED` | yes to sell | empty (buying closed) | gateways offered | `stripe`/`razorpay` |
| `PAYMENT_DEFAULT_GATEWAY` | no | `stripe` | default/first | |
| `STRIPE_PUBLISHABLE_KEY`, `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET` | if Stripe | empty | Stripe | live keys only with live mode |
| `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET` | if Razorpay | empty | Razorpay | |
| `PAYMENT_RETURN_BASE_URL` | yes | `http://localhost:{FRONTEND_PORT}` | return URLs | https site |
| `PAYMENTS_LIVE_MODE` | yes for real money | false | allows live keys (`payments.E005`) | true only with live keys |
| `PAYMENT_ALLOW_FAKE_GATEWAY`, `PAYMENT_FAKE_GATEWAY_SECRET` | no | false, `fake-gateway-dev-secret` | fake gateway (e2e/audit) | must be false (`payments.E004`) |
| `USD_INR_RATE` | no | 90 | cost display | |
| `AUTH_THROTTLE_RATE`, `AUTH_ACCOUNT_THROTTLE_RATE`, `AUTH_REFRESH_THROTTLE_RATE`, `AUTH_OAUTH_RATE` | no | 20/min, 10/min, 60/min, 30/min | auth limits | |
| `AUTH_CODE_SEND_EMAIL_RATE`, `AUTH_CODE_SEND_IP_RATE`, `AUTH_CODE_COOLDOWN_RATE`, `AUTH_CODE_CHECK_EMAIL_RATE`, `AUTH_CODE_CHECK_IP_RATE` | no | 5/h, 20/h, 1/min, 15/h, 60/h | code limits | |
| `LESSON_CREATE_THROTTLE_RATE`, `TEST_ATTEMPT_THROTTLE_RATE`, `QUIZ_CREATE_THROTTLE_RATE`, `TOPIC_TRAITS_THROTTLE_RATE`, `TOPIC_SUGGESTIONS_THROTTLE_RATE`, `PUBLIC_PAGES_THROTTLE_RATE`, `CONSOLE_THROTTLE_RATE`, `CREDITS_QUOTE_THROTTLE_RATE`, `CREDITS_BALANCE_THROTTLE_RATE`, `PAYMENT_ORDER_THROTTLE_RATE`, `PAYMENT_STATUS_THROTTLE_RATE`, `PAYMENT_WEBHOOK_THROTTLE_RATE` | no | see RL-01 | per-scope limits | the e2e stack raises them; the audit stack keeps defaults |
| `MAIL_BACKEND` | **yes** | `console` | brevo / console / outbox | `brevo` (console refused without DEBUG, `accounts.E00x`) |
| `MAIL_FROM` | yes | `Socra <no-reply@localhost>` | sender | authenticated domain |
| `MAIL_ALLOW_OUTBOX` | no | false | outbox for tests | must be false |
| `BREVO_API_KEY` | if brevo | empty | Brevo API | prod env only |
| `MAIL_TIMEOUT_S`, `MAIL_LOG_RETENTION_DAYS` | no | 10, 30 | mail | |
| `CONTACT_EMAIL` | no | `satyamjha4@gmail.com` | contact in account emails | |
| `AUTH_CODE_DIGITS`, `AUTH_CODE_TTL_MINUTES`, `AUTH_CODE_MAX_ATTEMPTS`, `AUTH_LOCK_STRIKES`, `AUTH_LOCK_MINUTES`, `PENDING_SIGNUP_HOURS`, `SIGNUP_TICKET_MINUTES` | no | 6, 10, 5, 3, 60, 24, 1440 | code rules | |
| `CODE_LOG_RETENTION_DAYS`, `SIGNUP_RECORD_RETENTION_DAYS`, `AUTH_EVENT_RETENTION_DAYS`, `REJECTED_OUTPUT_RETENTION_DAYS` | no | 7, 30, 30, 14 | retention | privacy policy must match |
| `AUTH_PROVIDERS_ENABLED` | no | empty | `google` | `fake` refused without DEBUG |
| `AUTH_ALLOW_FAKE_PROVIDER` | no | false | stand-in Google | must be false (`accounts.E005/E006`) |
| `AUTH_PUBLIC_BASE_URL` | yes for Google | `http://localhost:{FRONTEND_PORT}` | OAuth redirect base | https site |
| `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET` | if Google | empty | OAuth client | prod env only |
| `OAUTH_STATE_MINUTES`, `OAUTH_FINISH_MINUTES` | no | 10, 15 | cookie lives | |
| `TURNSTILE_SITE_KEY`, `TURNSTILE_SECRET_KEY` | no | empty | captcha keys (switch in console) | optional at launch |
| `E2E_FRONTEND_PORT`, `E2E_BACKEND_PORT`, `E2E_STAFF_EMAIL`, `E2E_STAFF_PASSWORD`, `E2E_WORKERS`, `E2E_PAYMENT_GATEWAYS`, `E2E_PAYMENT_DEFAULT` | no | 7100, 7110, …, 4 | e2e stack (Makefile/compose) | n/a |
| `AUDIT_FRONTEND_PORT`, `AUDIT_BACKEND_PORT`, `AUDIT_FAKE_LLM_PORT`, `AUDIT_RUN`, `AUDIT_PROFILE`, `AUDIT_HISTORY`, `AUDIT_FAKE_GATEWAY_SECRET`, `AUDIT_PERSONA_PASSWORD`, `LIVE_MAX_COST_USD` | no | 7200, 7210, 7220, date, `default`, —, `audit-fake-gateway-secret`, — (generated), 2.00 | audit stack (`AUDIT_FAKE_LLM_PORT`, `AUDIT_RUN`, `AUDIT_PROFILE`, `AUDIT_HISTORY`, `AUDIT_FAKE_GATEWAY_SECRET` are not in `.env.example`) | n/a |
| `PYTEST_WORKERS`, `BASE`, `MODE`, `PLAN`, `FILE`, `URL` | no | 8, `main`, `mock`, … | Makefile parameters | n/a |

Keys present in the root `.env` (checked by name only, `grep -cE '^NAME=.+'`): `GEMINI_API_KEY` yes, `GROQ_API_KEY` yes, `OPENAI_API_KEY` no, `ANTHROPIC_API_KEY` no, `DJANGO_SECRET_KEY` yes, `LIVE_MAX_COST_USD` no (so the 2.00 default applies). Billing tier of the two keys: **unknown** (Checkpoint 3 must state it; see the L1 matrix).

---

## 6. Known decisions and accepted risks (do not report as bugs)

From the specs' changelogs, the archived plans' Decisions sections and the roadmap. Cite these when a behaviour looks odd.

- **Prices and plans:** CS A1–A29 (prices tripled for subscriptions, ₹2 one-time, 2026-11-15, A29; edited plan prices left alone by `0009`); CP D1–D21. One-time credits have **no volume discount on purpose** (CS §5.1). Prepaid, no renewal, no upgrades.
- **Sheets-only priced by number of sheets, whatever the score** (A26, D7); half-price only for the mastery choice. Sheets never regenerated, no versions (ML §7, D16 of the phase 9 plan).
- **Retry is a resume**, may be refused (A6, D6); `retakes_per_day` retired (A19, D12, T33).
- **Users never pay for our failures**; **Socra never absorbs costs** (no action starts without the full stage cost).
- **Refund semantics** (A21, D14): admin-only through the provider; credits back only on the provider's event; shortfall only listed (no resolve action: open item).
- **Signup credits never expire** (A3); **existing accounts** get 30 once (A17, D10); grant on verified email (A22, D15, SP D4); **unverified/legacy accounts are skipped by the backfill**.
- **Staff not exempt** unless `credits_exempt` (A18, D11).
- **Time zone**: change once per 30 days (A16, D9); a day is 23/25 h on DST days.
- **Blank attempts are not activity** (A28).
- **Sign-in:** email code + Google only (SP D1, no Apple); Brevo (D2); **no sending domain yet = launch blocker** (D3); nothing exists before the code (D4); identical replies (D5); link by subject, take-over of unproved accounts (D6); `+tag` dropped for every domain (D7) — which is why audit personas use a hyphen; changing email out of scope (D17). **Turnstile off at launch** (launch checklist).
- **Forwarded header:** with nothing in front of Next a client chooses its own address; a deployment needs an edge that overwrites/appends (`core.E002`, `make probe-proxy`) — documented limitation.
- **Gemini free tier** uses content for training; real learners must never use it (roadmap launch checklist; model-strategy decision 5); the Demo profile is for synthetic content only.
- **Groq TPM**: the design assumes 8K TPM (6,000-token request cap) until the owner checks the console (model-strategy decision 3).
- **`QuestionDeduper.NEAR` stays 0.80** (live follow-ups decision 2; seven "kept" pairs pinned); proposed content-word fix awaits a decision.
- **`diagnostic.generate` gets 3 attempts** (decision 1); an existing registry keeps 2 until `seed_registry --force`.
- **Optional judges never fail a lesson** (`diagnostic.review`, `media.verify`); generated layout never fails a lesson (template fallback).
- **Media**: Wikimedia 403 on the product's user agent and Openverse timeouts are known; lessons fall back to SVG with a warning (roadmap live follow-ups 4; no change made).
- **No self-service account deletion** (Privacy page → email; staff erasure).
- **Console answers 404** to non-staff (on purpose, not 403).
- **Deployment is out of scope** of the roadmap; compose files are development stacks (`--reload`, `watchfiles`, `next dev`).
- **Legacy readers** (old level names, legacy tests/questions) kept on purpose until removed together with their tests (roadmap "Test speed").
- **Razorpay retry on** (10.9): `payment.failed` is one attempt; our 24 h deadline ends the order; a late success wins.
- **Stripe India onboarding / RBI rules** are a risk, not a product decision (D20); Razorpay is a config change.
- **Webhooks never tested on a public address yet**; the return page and 5-min sweep settle payments meanwhile.
- **`next dev` strict-mode double walk** of the warm-up quiz is dev-only (roadmap).
- **Audit stack keeps production throttles and credit settings** (testing §6.1c), unlike the e2e stack.

---

## 7. Known open items (roadmap and launch checklist)

**Launch checklist (owner):** buy a domain (**blocks launch**); Brevo sender domain with SPF/DKIM/DMARC, test deliverability; Brevo key in prod env only; Google Cloud OAuth client in production with the exact redirect URI and a real PKCE check; update the Privacy Policy (Brevo, Google, Turnstile, 30-day sign-up records, 14-day refused outputs, model providers' retention) and bump its version; set `TRUSTED_PROXY_COUNT`/`EDGE_PROXY_HOPS` and run `make probe-proxy`; optional Turnstile; optional `mail_live`/`auth_live` markers (never built). On the prod DB: `require_reverification --keep-staff`, `grant_signup_credits --dry-run`. Last look: abuse board empty, Turnstile off; **staff two-factor before a second staff account exists**.

**Open work:** Supabase RLS script (`scripts/enable_rls.sql`, not in place, including checkpoint tables) and Supabase verification; staff 2FA; `make payments-live` / `make e2e-payments` with fresh test keys (Stripe key expired, Razorpay never supplied; provider-page selectors unverified); Stripe India/RBI re-check, default gateway at launch; first real webhook on a public address; GST registration and invoicing; lawyer review of Terms and Privacy; shortfall "resolved" state; shared `ProviderApi` for Stripe/Razorpay (refactor backlog); webhook throttle behind a real host; remove the iframe `test_submit` path; frontend use of `title_en`/`source` and binding `onboarding.suggest_topics` in existing registries; console apply-profile-in-one-request and a budget pause/alert; tighten `FlowSettings.clean()` (unknown media sources/licences accepted); `make e2e` in CI (needs a browser).

**Phase M (model strategy):** M3 profiles `Demo`/`Economy`/`Quality` and golden runs; M4 mechanical steps (template `page.compile`, direct media search, ≤ 2 interactives/page, escalate on retry); add `OPENAI_API_KEY` before launch (L4 layers); staff-added dated `ModelPrice` rows in the console; remove legacy cost columns.

**Refactor backlog (design.md):** module-level helper functions holding logic (`public_question`, `component_name`, `sources_of`, `strip_html`, `has_active_run`, `parse_id`, `channel`, `plural`, `money`, `language_name`); `if kind ==` chains in `lessons/events.py` and `lessons/reports.py`; `ProviderApi` extraction.

**Test gaps left (roadmap "Test speed"):** `payments/clawback.py` refund share rounding to 0 credits; `credits/erasure.py` a list in scrubbed data; `credits/ledger.py` a hold key reused for something else; `accounts/views.py` sign-out with a dead refresh token; `accounts/throttling.py` login with no usable email; `sync_to_supabase` untested (0%). Sandbox render tests slow (browser per call). Legacy-reader tests to remove with the readers.

**Live-suite follow-ups awaiting decisions:** quick-check repair step for repeated failures; catch `NaN` SVG coordinates statically; derive `quantitative` from `topic.traits`; a contact-bearing media user agent.

**Mockups:** `docs/design/pending-screens.md` lists every phase 9–11 screen built without a mockup (11 groups: asking, lesson page, test and retries, after a result, sheets, quick quizzes, credits/wallet/buying, console, the mockup itself, landing (done), sign-in) — F1 should treat those as "no approved design" rather than "deviates from design".

**Later (not now):** deployment (hosting, managed Redis, production settings, media on Supabase Storage); a circuit breaker per model; redo the diagnostic after a lesson.

---

## 8. Early warnings

For the stage named; none is a finding of this stage.

1. **LLM-01 (L1, B1):** invalid JSON on the OpenAI-compatible path skips the promised in-place repair and falls to the next layer; with the free-tier quotas this burns the fallback layer and can fail a Quick check. Measure on real Gemini (`google_genai` kind) and Groq (`groq` kind) adapters — they are different LangChain clients from the fake's `openai_compatible`.
2. **L1 budget and quota (Checkpoint 3):** the requested live matrix is estimated at **$2.3–3.3 notional** against `LIVE_MAX_COST_USD` = $2.00 — **it does not fit** (details and a reduced matrix in the scope map). `audit_spend` prices calls at the **paid** `ModelPrice` rates whatever tier the key is on, so on free keys the cap is notional but still stops the run. If the Gemini key is **free tier**, the default profile's ~20 Gemini calls per lesson against the ~20 requests/day per model observed in the phase 9.8 runs make even one full matrix take **days**, not hours; and free-tier Gemini trains on content (synthetic only, already a rule).
3. **PR-19 / SK-01 (B2, B1):** dead credit settings exposed to staff: the `streak.repair` price and `CreditSettings.repair_window_hours` can be edited and change nothing.
4. **Deploy (B4, D1):** `core.E001` compares `DJANGO_SECRET_KEY` only with the built-in dev value, so the `.env.example` placeholder `change-me-to-a-long-random-string` passes `check --deploy`; `.env.example` also sets `DJANGO_DEBUG=true`. There is no production compose/Dockerfile/settings path (compose runs `uvicorn --reload`, `watchfiles` Celery, `next dev`), consistent with "deployment out of scope" but central to D1.
5. **Public schema (B3, B4):** `/api/schema`, `/api/docs`, `/api/redoc` are `AllowAny` (the full API map is public in production).
6. **Unthrottled paid or model-touching POSTs (B3):** `POST /lessons/{id}/materials` (sheet.generate), `/choice`, `/retry`, `/quizzes/{kind}/attempt` and `/repair` have no view-level throttle (they are metered by credits or capped per lesson; confirm abuse bounds).
7. **Flaky money e2e (B2 + X2):** `credits.spec.ts` "too few credits for the rest of a lesson" once read a null lesson body after `POST /lessons` (passed on rerun/alone). The completion-point settle (`AuthorizationSettlement.on_finished`, `HoldReconciler`) and `POST /lessons` idempotency are the places to look; do not dismiss as flakiness without evidence.
8. **Environment-dependent tests (B2):** PR #3 fixed 27 `llm_registry` tests that passed only with real keys in the shell; `llm_registry/models.py:Provider` reads `os.environ` at call time and `settings.py` reads the root `.env` on the host, so any test touching providers, mail backends or identity checks can depend on the machine. Run with a CI-like minimal environment.
9. **Stale docs that mislead (all stages):** DOC-01 (credits "not on yet" in data-model.md/design.md §4.26 intro/compose comment), LS-08 (practice sheet in README/overview), AU-08 (Apple/Microsoft in CS §4.1), RL-02 (`retakes_per_day` in `.env.example`). Reviewers should trust the code and the newer decisions.
10. **Disk:** `/` has 27 GB free (82% used) at the start of Stage 0 — above the 15 GB stop line, but F1 (`next build` to a temp dir), L1 and X2 build images; re-check before each.

---

## Stage 0 reading ledger

| Unit | Status |
|---|---|
| `CLAUDE.md`, `README.md`, `Makefile`, `docker-compose.yml`, `docker-compose.e2e.yml`, `docker-compose.audit.yml`, `docker-compose.audit-mock.yml`, `.github/workflows/ci.yml`, `.env.example` | reviewed |
| `docs/README.md`, `architecture/credits-system.md`, `modular-lessons.md`, `overview.md`, `data-model.md`, `lesson-graph.md`, `model-registry.md`; `process/roadmap.md`, `testing.md`; `audit/RUNBOOK.md`, `AUDIT-RULES.md`, run `STATUS.md` | reviewed |
| `architecture/design.md` | partial — §4.26, §4.27, §5 and the refactor backlog read fully; other module sections (§1–§4.25, 2,800 lines) used through targeted reads; B1 must read its module's section |
| `docs/to_be_developed/model-strategy.md` | partial — §2 (live numbers, nodes, calls per flow), §3.1–3.4 read; §1 catalogue, §4 tables and appendices skimmed by search |
| `reference/api.md` | partial — lines 1–199 (conventions, auth, landing, onboarding, lessons, quizzes) read; runs/credits/payments/console sections taken from the URLconf and design.md |
| `reference/frontend.md`, `design/pending-screens.md`, `process/test-audit.md`, `process/ci.md`, `getting-started/local-setup.md` | partial — headings and the parts used here (pages table, test-audit §E–F); F1/F2 read `frontend.md` fully |
| Archived plans (`credits-implementation-plan.md`, `signin-implementation-plan.md`) | partial — Decisions tables only; `modular-lessons-implementation-plan.md` not read (decisions cited through the spec and roadmap) |
| `docs/design/mockups/*.html` | not reviewed — visual source of truth for F1 |
| `backend/config/settings.py` (incl. beat schedule), `core/checks.py`, `llm_registry/gateway.py`, `outputs.py`, `node_specs.py`, `seed.py`, `prices.py`, `credits/pricing/rules.py`, `pricing/seed.py`, `earning/streak.py`, `earning/repair.py`, `graph/questions/types.py`, `graph/scoring.py`, `frontend/proxy.ts`, `next.config.ts`, `package.json`, `app/api/[...path]/route.ts`, `lib/route-guard.ts` | reviewed |
| Every app's `urls.py` (through the resolver walk), `tasks.py`, system checks (ids and messages), `models.py` (class lists, `CreditSettings`/`FlowSettings` fields), `apps.py` (registration only), `lessons/metering.py` (actions, completion points, metering, run starters), `graph/registry.py`, node names, `graph/levels.py`, `graph/grading.py`, `graph/followups.py`, `accounts/purge.py`, `accounts/views.py` (throttles, outbox) | partial — the parts named; the stage slices read them fully |
