# B3b — Backend security, slice b: Money I (credits, gate, holds, races, idempotency)

## 1. Header

- **Stage:** B3 (backend security), slice b (`00-scope-map.md` §4.2 row B3b: the paths of B1/B2 slice a) · **Agent:** `audit-backend-security`, Opus 5.5, effort normal
- **Baseline:** tag `audit-baseline-2026-11-21` → commit `c56dc680c3c238d948894a63bb2b21cc09182bcb` (`git rev-parse 'audit-baseline-2026-11-21^{commit}'`); HEAD equals it; the only untracked paths are `docs/audit/2026-11-21/` and `prompt` (plus the modified `docs/audit/AUDIT-RULES.md`, outside the code).
- **Date:** 2026-11-25/26 (resumed once after a rate limit) · **Mode:** code reading only. B3a owned the stack, so no Docker, no browser, no test run and no network call was made. **Live tokens / spend:** 0 / $0.00. No tracing setting was touched.
- **Read first:** `AUDIT-RULES.md`, `00-product-brief.md` (skimmed for rules), `00-scope-map.md`, then B2a, B3d, B2g-002/004/006/008, B1g-003, B3a-002 so nothing below repeats them.
- **Scratch and probes:** `docs/audit/2026-11-21/B3b/`: `test_b3b_proofs.py` (B3b-001, three tests), `test_b3b_expiry_proof.py` (B3b-002), `probe_retry_race_http.py` (B3b-001 over HTTP). None has been run: see §7.

## 2. Summary

The ledger itself is sound: every movement takes the wallet row lock, checks its key under the lock, refuses to go below zero (`PositiveIntegerField` on `balance_after`, `_take` refuses), holds keep their lines and allocations, commit and release race safely (wallet lock, then the hold row, then a status check), and a hold per action and subject is unique in the database. No learner endpoint writes a wallet, price, plan or exempt flag, and no request carries a price: every amount comes from the server's price rules. I found no IDOR in the nine credits routes (all filter by `request.user`).

The weak point is **the seam between runs and reserves**, where the credits are decided by *which run settles first*, and the release rules, which assume honest timing:

1. **B3b-001 (Critical, Likely):** two parallel Retries of a failed lesson get **one** reserve on **two** runs (B1g-003's missing lock plus the resume key). Settlement is marked per run, not per reserve, so a Stop of the queued duplicate releases the reserve and the other run then builds the whole lesson; its commit is ignored as `HoldNotHeld` at INFO. A scripted learner gets every self-rated lesson for 0 credits, without any timing skill. This deepens B1g-003/B3d §5, which judged the race as "duplicated spend, no double charge".
2. **B3b-002 (High, Likely):** a reserve released after its credits' bucket has lapsed goes into a fresh 30-day refund bucket. Parking credits in a reserve across the expiry (a quick quiz paused at its calibration walk holds its credits indefinitely and is fully released on Delete) makes plan, bonus and purchased credits last for ever, in repeated 30-day steps, unseen by the ledger audit. Plan credits at ₹1.12 to ₹1.47 each then outlive their period, against ₹2 for one-time credits.
3. Lower: a plan's credits and days are read at fulfilment, not when the order is priced (B3b-003); several credits routes, including the one POST, have no throttle (B3b-004); the database guard of the ledger is the trigger only, which the app's own role can switch off, and nothing audits holds (B3b-005); plus three Info notes (erasure lets the same address earn the signup grant again, streak economics with farmed accounts, the existing findings re-judged from the attacker's side in §5).

| Severity | Count | IDs |
|---|---|---|
| Critical | 1 | B3b-001 |
| High | 1 | B3b-002 |
| Medium | 0 | |
| Low | 3 | B3b-003, B3b-004, B3b-005 |
| Info | 2 | B3b-006, B3b-007 |

Proof status: B3b-001 and B3b-002 are **Likely** (clear from the code); their proof tests and an HTTP probe are written and listed in §7 for the orchestrator to schedule.

## 3. Endpoint matrix

All nine routes: `CookieJWTAuthentication` (cookie or Bearer) and `IsAuthenticated` (DRF defaults). **CSRF:** enforced for cookie-authenticated unsafe methods by `CookieJWTAuthentication.enforce_csrf` (B3d §3); Bearer exempt; GET needs none. **Mass assignment:** no route accepts a model serializer; nothing a learner sends can set `credits`, `amount`, `price`, `plan`, `exempt` or `user`.

| Endpoint | Auth | Permission | Ownership check (where) | Throttle | CSRF | Input limits | Verdict |
|---|---|---|---|---|---|---|---|
| `GET /api/credits/wallet` | cookie/Bearer | IsAuthenticated | `CreditBucket.filter(user=request.user)`, `Ledger.reserved(request.user)` (`views.py:58-77`) | none | n/a | none | OK. Starts due plan periods (a write under the wallet lock) on a GET (B3b-004) |
| `GET /api/credits/balance` | same | same | `request.user` only | `credits_balance` 240/min | n/a | none | OK |
| `GET /api/credits/notices` | same | same | `request.user` only | `credits_balance` | n/a | none | OK |
| `GET /api/credits/retry-quote?lesson=` | same | same | `get_object_or_404(Lesson, pk=…, owner=request.user)` (`views.py:141`): another learner's id is 404 | `credits_quote` 120/min | n/a | `lesson` UUID | OK |
| `POST /api/credits/quote` | same | same | none needed (prices only; `exempt` of the caller) | `credits_quote` | yes | `action` ∈ 7, `size` read strictly by `HintReader` (unknown, missing or ill-typed hint → 400) | OK: a quote cannot be turned into a charge; the gate prices from server-built hints |
| `GET /api/credits/transactions` | same | same | `CreditTransaction.filter(user=request.user)`; titles looked up with `owner=user` (`words.py:SubjectTitles`) | none | n/a | cursor, `page_size` ≤ 100 | OK; unthrottled (B3b-004). Rows are worded (`TransactionWords`): no key, hold id, action or staff reason leaves |
| `GET /api/credits/plans` | same | same | own periods only (`PlanPeriod.filter(user=request.user)`) | none | n/a | none | OK; starts due periods on a GET (B3b-004) |
| `GET /api/credits/streak` | same | same | `request.user` only | none | n/a | none | OK |
| `POST /api/credits/streak/repair` | same | same | `request.user` only; rules checked under `Ledger.exclusive` | **none** | yes | no body | OK under concurrency (wallet lock serialises; `StreakDay` unique per day; repair key per day). Unthrottled POST (B3b-004) |

Routes of other slices that move this slice's money, judged here only for the reserve side: `POST /api/lessons/{id}/retry` (no lock, no throttle: **B3b-001**), `POST /api/runs/{id}/cancel` (no throttle: B3b-001, B3d-001), `DELETE /api/lessons/{id}` and `DELETE /api/quick-quizzes/{id}` (full release of the open reserve: B3b-002, B3d-003). The staff console's money routes are B3c's.

## 4. Findings

### Critical

### B3b-001 — Two parallel Retries share one reserve; Stopping one gives the credits back while the other builds the lesson: unlimited lessons for 0 credits
- Severity: Critical
- Confidence: Likely (clear from code; deterministic proof test and a real-thread proof written, not run: B3a owns Docker)
- Category: security (money)
- Where: `backend/lessons/services.py:244-263` (`LessonService.retry`: no lesson lock), `backend/lessons/metering.py:262-273` (`ActionMetering.authorize`, key `…:resume{count}`), `:288-298` (`ask_again`), `:235-246` (`settle_once` is per run, not per reserve), `backend/credits/gate.py:94-109` (`_reserve` returns the same held reserve for a repeated key), `:73-84` (`settle` swallows `HoldNotHeld` at INFO), `backend/lessons/services.py:265-274` (`cancel`), `backend/lessons/runner.py:100-117` (`RunLock` keyed by run id), `backend/lessons/views.py` (`LessonRetryView`, `RunCancelView`: no throttle)
- Evidence (code path):
  ```python
  # retry(): check, then create, with no lock; the view loaded the lesson as FAILED for both requests
  if has_active_run(lesson): raise RunInProgress()
  authorization = self.metering.ask_again(lesson)          # -> authorize(resume=True)
  #   key = f"{action}:{subject_id}:resume{self.ledger.count(subject_id)}"   both requests read the same count
  #   CreditGate._reserve: second place_hold sees the key, hold still HELD -> returns the SAME reserve
  run = GraphRun.objects.create(..., payload={**self.metering.payload(authorization)})   # two runs, one reserve id
  # settle_once(run_id, ...) marks the RUN's payload settled, so each run settles the shared reserve separately:
  # cancel(R1) -> settle_once(R1, CANCELLED) -> ledger.release(hold)          credits back
  # R2 reaches READY -> settle_once(R2, SUCCEEDED) -> ledger.commit(hold) -> HoldNotHeld -> logger.info(...), ignored
  ```
  B1g-003 found the missing lock and B3d §5 confirmed "K parallel Retry requests make K runs on one hold" but rated it as duplicated model spend only ("credits are not double-charged"). The missing step is that **each run settles the shared reserve on its own**, and the first settlement wins: a Stop of the duplicate releases the reserve for the work the survivor then delivers.
- Attack narrative:
  - Attacker: any signed-in learner with 10 credits (the 30 signup credits are enough, and they are never spent).
  - Steps: (1) `POST /api/lessons {topic, entry: "self_rating", self_rating: 3}` (10 credits held; committed only at `ready`); (2) at once `POST /api/runs/{run}/cancel` while it is queued (released, lesson `failed`, no model work); (3) send 5 to 10 `POST /api/lessons/{id}/retry` in parallel (unthrottled): two or more pass `has_active_run` before either creates its run and get the same reserve; (4) `POST /api/runs/{r1}/cancel` on every run but one, while they are still queued: the first Stop releases the shared reserve (balance back to 30), their workers do nothing (`begin` sees `cancelled`); (5) the last run builds the whole lesson (FAILED → GENERATING_LESSON is a legal move made by the first node), reaches `ready`, and its commit is ignored.
  - Gain: a complete self-rated lesson (the most expensive product, about $0.12 of the owner's model spend and Rs 20 of list price) for 0 credits, as many times as `lesson_create` (30/hour) allows, with a balance that never moves. The same works for `lesson.continue` (7 credits) on a lesson stopped during the build after the Quick check (Retry asks `lesson.continue` again as a resume). If no Stop is sent, the outcome is decided by whichever run **ends** first; a duplicate that fails (two workers on one LangGraph thread) releases the reserve just the same (PROOF_001b).
  - Not visible: `LedgerAudit` still balances (one hold, one release), the reconciler only looks at `held` reserves, and the ignored commit is an INFO log line.
- Impact: credits stop bounding model spend for anyone who scripts five requests; this is "credits can be stolen" (the work is the credits' value) and breaks the business model, so Critical. Effort: a 10-line script; no timing skill needed beyond "in parallel", because the race window spans several queries and a wallet-locked hold.
- Recommended fix:
  1. `LessonService.retry`: take `Lesson.objects.select_for_update().get(pk=…)` in one `transaction.atomic()` around the stage check, `has_active_run`, `ask_again` and the run create, like every sibling (B1g-003's fix).
  2. Make the settlement per reserve, not per run: `AuthorizationLedger.settle_once` should lock and mark every run that carries the same `authorization.id` (or the gate should refuse a second run for a reserve: store the run id on `CreditHold` when the run is created and refuse a second claim with `ActionInProgress`).
  3. `CreditGate.settle` on `HoldNotHeld` for a `SUCCEEDED` outcome whose reserve was `released` must not be silent: log at WARNING with the run id and count it on the console attention board (it means work was delivered unpaid).
  4. `RunLock` keyed by `FlowRunner.thread_id(run)`, so two runs never drive one thread.
  5. Throttle `POST /lessons/{id}/retry` and `POST /runs/{id}/cancel` (B3d-005).
  - Tests: `tests/lessons/test_services.py`, a real-thread test (`support.threads.together`, `django_db(transaction=True)`) of 6 Retries on one failed lesson: exactly one run is made, the others get `409 run_in_progress`; `tests/lessons/test_metering.py`: two runs with one authorization, settling one marks both; `tests/credits/test_credit_gate.py`: a success on a released reserve logs a warning. Fail-without: the three proofs in `B3b/test_b3b_proofs.py` pass on the baseline and must fail after the fix.
- Fix size: S (lock) + M (per-reserve settlement and tests)
- Related: B1g-003, B3d §5 (B1g-003 row), B3d-001, B3d-003, B3d-005, B1a-024 (no real-thread test of the seam), ST-05, ST-06, ST-07


### High

### B3b-002 — Credits can be kept past their expiry for ever: park them in a reserve across the expiry, then let it go, and they come back in a new 30-day refund bucket
- Severity: High
- Confidence: Likely (clear from code; ledger-level proof `B3b/test_b3b_expiry_proof.py` written, not run)
- Category: security (money)
- Where: `backend/credits/ledger.py:324-346` (`Ledger._give_back`: an allocation whose bucket lapsed goes to a new `refund` bucket valid `refund_valid_days` from **now**, whatever the release's cause); `backend/credits/gate.py:73-80` (`failed` and `cancelled` both release); `backend/lessons/metering.py:300-308` (`settle_open`: Delete releases the open reserve); `backend/lessons/metering.py:92-94` (`QUIZ_CREATE` completes at run end; "the calibration walk pauses the run, which is no end"); `backend/credits/reconcile.py:25` (a paused run's reserve is never released by age); `backend/quizzes/services.py:246-257` (`QuickQuizService.delete`)
- Evidence:
  ```python
  # Ledger._give_back
  elif bucket.expires_at is not None and bucket.expires_at <= books.now:
      pooled, outcome = pooled + amount, "refund_bucket"
  ...
  refund_id = str(self._new_bucket(books, Source.REFUND, pooled, books.now + timedelta(days=days), None).pk)
  ```
  The rule was written so that "a late failure" does not lose a learner's credits (T7). Nothing distinguishes a failure from a learner's own Stop or Delete, nothing limits how often credits pass through it, and a refund bucket that lapses inside a reserve is refunded into another refund bucket. The proof test parks 100 plan credits three times across their expiry and ends 97 days later with all 100 spendable and `LedgerAudit` clean.
- Attack narrative:
  - Attacker: a plan holder (or any learner with expiring credits: daily and streak credits last 90 days, purchases 365).
  - Steps: (1) buy Pro Plus (750 credits, 28 days, ₹837) or Monthly Pro (500, ₹597); (2) before the period ends, create quick quizzes from a topic with `level: {mode: "calibration"}` and 20 questions (4 credits each, 30 an hour): each one's start run writes the calibration pool and **pauses** at the walk, and its 4 credits stay reserved with no time limit. Spend order takes the plan's credits first, because they lapse soonest. A self-rated lesson started a few minutes before the expiry and Stopped after it does the same for 10 credits at a time; (3) after the period's end, `DELETE /api/quick-quizzes/{id}` each one: `settle_open` releases in full, the plan's bucket has lapsed, so the credits land in a new refund bucket valid 30 days; (4) repeat (2) and (3) every 30 days.
  - Gain: subscription credits stop expiring. At ₹837 for 750 (₹1.12 a credit) they become permanent credits at 56% of the one-time price (₹2 a credit, and those lapse after 365 days). A Weekly Pro holder (100 credits, ₹147) keeps every week's leftovers. The owner pays the calibration pool's model calls for each parked quiz (small), and the plan's "use it in the period" pricing is gone for anyone who reads the history screen ("Returned 4 credits").
  - Not visible: each step is a normal movement; the books balance; the refund bucket's `source` is the only trace.
- Impact: defeats the expiry of every kind of credit and so the price difference between plans and one-time credits. Effort is moderate (a script, or a lot of clicking), the gain is real money. It also inflates the "reserved" figure staff read as work in progress.
- Recommended fix (product decision on the exact rule; one of):
  1. In `_give_back`, pool a lapsed allocation into a refund bucket **only for a `failed` outcome** (the service's fault); for `cancelled` (Stop, Delete) the lapsed part expires: post it as an `expire` row in the same movement. The gate must then pass the outcome to `Ledger.release(hold_id, outcome=…)`.
  2. Whatever the outcome, a refund bucket whose source allocations were already refund parcels keeps the **earliest original expiry** plus a small grace (for example 1 day), so the step cannot repeat; store `meta.original_expiry` on the refund bucket.
  3. Optionally release a reserve of a run paused for the learner (calibration walk, Basics check) after N days, as B2g-008 suggests, so credits cannot be parked indefinitely.
  - Tests: `tests/credits/test_ledger.py`: a release after the bucket lapsed, outcome `cancelled`, writes the lapsed part off; outcome `failed` still pools it; a refund parcel released after its own expiry is not pooled again. `tests/credits/test_credit_gate.py`: the gate passes the outcome. Fail-without: `B3b/test_b3b_expiry_proof.py` passes on the baseline and must fail after the fix.
- Fix size: M
- Related: credits plan T7; ST-05, ST-08, EX-01; B2g-008 (paused reserves never expire), B3d-003 (Stop/Delete refund in full), B3b-001

### Low

### B3b-003 — A plan's credits and period are read when the payment is fulfilled, not when the order was priced, so a staff edit in between changes what a paid order gives
- Severity: Low
- Confidence: Likely (code reading)
- Category: correctness / spec-mismatch
- Where: `backend/credits/plans/desk.py:30-60` (`PurchaseDesk.open` stores `amount_paise`, `quantity`, `credits` (one-time only)); `backend/credits/plans/fulfilment.py:63-77` (`_plan` reads `plan.period_days` and `plan.credits` from the live `Plan` row at fulfilment); `backend/credits/models.py:187-192` (docstring: "A purchase stores what it cost, and a period what it grants, so an edit never changes what was already bought")
- Evidence: an order for Weekly Pro opened at ₹147 for "100 credits for 7 days" is paid minutes later; if staff edited the plan to 50 credits (or 3 days) in between, `PlanFulfilment._plan` makes periods of 50 credits (3 days). The reverse edit gives the buyer more than they paid for. Webhook redelivery and `payments.reconcile` fulfil later still (hours for a delayed Razorpay capture).
- Impact: a buyer gets something other than what the checkout showed and they paid for, with no trace on the purchase of what was promised. Rare (needs a staff edit while orders are pending), but it is a money promise. Not exploitable by a learner.
- Recommended fix: store the terms on the purchase when it is priced (`PlanPurchase.period_credits`, `period_days`, or a `terms` JSON from `PlanTerms`) and have `_plan` use them; migration backfills from the plan for pending rows. Test: open an order, edit the plan, fulfil: the periods have the original credits and days.
- Fix size: S
- Related: B2a-001 (0-credit plans), PL-02, PL-03; slice B3c (order creation, webhooks)

### B3b-004 — The credits routes that are not throttled include the one POST (streak repair) and the reads that take the wallet lock
- Severity: Low
- Confidence: Confirmed (code: no `throttle_classes` on these views and no `DEFAULT_THROTTLE_CLASSES`, B3d-005)
- Category: security (hardening)
- Where: `backend/credits/views.py:48-77` (`WalletView`), `:172-197` (`TransactionListView`), `:200-256` (`StreakView`), `:258-284` (`StreakRepairView`), `:287-342` (`PlansView`)
- Evidence: `BalanceView`, `NoticesView`, `RetryQuoteView` and `QuoteView` have scoped throttles; the other five have none. `WalletView` and `PlansView` call `Ledger.activate_periods`, which opens a transaction and takes the wallet row lock whenever a period is due; `StreakRepairView` takes the wallet lock on every call; `TransactionListView` serves up to 100 rows with four title queries.
- Impact: the money is safe (each call is serialised and idempotent); the cost is lock contention on one's own wallet (a flood of repair POSTs delays one's own lesson starts) and cheap database load. Part of the account-wide picture of B3d-005.
- Recommended fix: `credits_balance` (or a new `credits_read`) on the four reads, and a `streak_repair` scope (for example 10/hour) on the POST; add them to `.env.example`. Tests: the N+1th call is a 429.
- Fix size: S
- Related: B3d-005

### B3b-005 — The ledger's database guard is one trigger the app's own role can drop, TRUNCATE is allowed, and nothing audits reserves
- Severity: Low
- Confidence: Likely (code; the database role was not inspected: no stack)
- Category: security (integrity hardening)
- Where: `backend/credits/migrations/0002_ledger_append_only.py` (trigger on UPDATE/DELETE only; the docstring says TRUNCATE "needs a privilege the app's role does not need"); `backend/credits/audit.py` (checks rows = buckets = last balance, per learner); `backend/credits/models.py:97-134` (`CreditHold` and `CreditBucket` are ordinary mutable rows)
- Evidence: Django migrates with the same role it serves with (one `DATABASES` user, `config/databases.py`), so that role **owns** `credits_credittransaction` and can `ALTER TABLE … DISABLE TRIGGER`, `DROP TRIGGER` or `TRUNCATE`. The audit does not look at holds: a hold flipped from `held` to `released` with no ledger row (a stray `update()` in a future code path, a console fix by SQL), or a hold's `allocations` edited before release, changes what comes back without breaking the equation until the release is posted, and a hold flipped to `committed` by hand loses the learner's credits with the books still balanced.
- Impact: the append-only promise holds against the application code (both the model guard and the trigger), not against anyone with the app's database credentials or a SQL injection elsewhere. No exploit path from a learner was found (no raw SQL in the slice).
- Recommended fix: run the app with a non-owner role that has `INSERT, SELECT` only on the ledger table (migrations run as the owner); add `BEFORE TRUNCATE` to the trigger (the test suite can flush with the owner role); extend `LedgerAudit` with a reserve check: for each learner, the sum of `held` reserves equals minus the sum of `hold` rows plus the `release` and `commit` rows of those reserves, and every non-held reserve has exactly one settling row. Tests in `tests/credits/test_ledger_audit.py`.
- Fix size: M
- Related: EX-03; For B4/D1 (database role)

### Info

### B3b-006 — Erasure frees the address and deletes the sign-up record, so the same person can sign up again and get the signup grant again
- Severity: Info
- Confidence: Likely (code reading)
- Category: security (credit farming, small)
- Where: `backend/credits/erasure.py:269-299` (`_close` anonymises `email`/`email_canonical`, deletes `SignupRecord` and `EmailLock`); `backend/credits/earning/signup.py:31-35` (key `signup:<user id>`)
- Note: erasure is staff-only (console, `manage.py erase_account`), so a learner cannot loop it alone; but a learner who asks for erasure can register again with the same address and receive 30 new credits, and the abuse board loses the old record of where the account came from. A keyed hash of the canonical email kept on erasure (not personal data in the clear; a `SignupGrantGiven(email_hash)` table) would let the grant be refused to an address that already had it. This is a policy choice with privacy weight, so it is a note, not a defect.
- Related: B3a-002 (farming at scale), RT-04

### B3b-007 — With farmed accounts, earning beats spending: a 5-question quiz a day earns 78 credits per 28 days for 28 spent
- Severity: Info (decision to revisit)
- Confidence: Confirmed by the rules (`StreakMilestones`, `test_28_continuous_days_earn_78`, price `quiz.tier_5` = 1)
- Category: design
- Where: `backend/credits/activity.py:41-47`, `backend/credits/earning/{daily,bonuses,streak}.py`, `backend/credits/pricing/seed.py`
- Note: one sealed quiz attempt a day (1 credit) earns the daily credit (1) and keeps the streak: 28 + 40 + 10 = 78 credits per 28 days for 28 spent, so +50 a month per account, on top of the 30 signup credits, and each day's study costs the owner a 5-question generation. Alone it is the intended reward; combined with B3a-002 (unlimited verified accounts from a catch-all domain) it is a second, recurring source of free credits per farmed account. Credits cannot move between accounts, which bounds the harm to "free lessons per account". If farming stays possible at launch, consider paying streak bonuses only to accounts with a purchase or a minimum age, or making them smaller.
- Related: GR-03, GR-05, B3a-002

## 5. Existing findings, judged from the attacker's side (confirm or deepen; not repeated as findings)

| Finding | Verdict here |
|---|---|
| B1g-003 / B3d §5 (Retry has no lock: "K runs on one hold, no double charge") | **Deepened to Critical as B3b-001**: the runs settle the shared reserve one by one, so a Stop of a queued duplicate (or any duplicate that fails first) releases it and the survivor's work is free. |
| B1a-024 (no real-thread test of the seam) | Confirmed; B3b-001 is the race those tests would have caught. `B3b/test_b3b_proofs.py::…_THREADS` is the missing test. |
| B3d-001 (Stop after the last write: hold side) | Confirmed from the gate: `CreditGate.settle` releases for any outcome but `succeeded`, and `on_stopped` reads only the run's status. The same window exists for a **quick quiz's** start and retake runs (`AttemptGenerationEffect(QuickQuizAttempt)` deletes only `generating` attempts, so a Stop after the attempt opens keeps the quiz and returns its 1 to 4 credits): slice B3e. B3b-001 is the timing-free way to the same gain for a lesson. |
| B3d-003 (Stop/Delete refund in full, no cap on builds) | Confirmed; it is also the release half of B3b-002. Agree it is a decision to revisit, but with B3b-001 and B3b-002 open it is no longer only "spend for nothing": it is credits kept. |
| B2a-006 / B2a-007 (`credits.spec.ts` flake; holds/settle race) | From the reserve side: no race in authorize, hold, commit, release or settle produces a non-JSON body on `GET /lessons/{id}`; that GET reads no ledger row. I agree with B2a's deduction (a 500 HTML page or a cut body) and found nothing in this slice that would make one. Cause still unproven. |
| B2a-011 (claim TTL 60 s) | Confirmed, Low; moot in practice because the lesson front end never sends `Idempotency-Key` (F2a-003), so the gate's per-request subject ids give no protection against a double submit either. Idempotency keys cannot cross users (cache key hashes the user id; ledger keys embed a server-made subject id; `KeyReused` refuses another learner's key). |
| B2g-002 / B3d-009 (recommendation discount reusable, unlocked by a blank attempt) | Confirmed, Low: 1 credit a lesson. The quiz-result price (`lesson.full_from_quiz` 9 vs 10) has the same shape: any graded attempt of a topic quiz, reusable for that topic without limit (B3e to judge). |
| B2g-004 (untested release branches) | Agree; B3b-001's fix adds the per-reserve settlement that these branches will also need. |
| B2g-006 (`stranded_threads --mark-failed` keeps 7 credits held) | Agree, Low; no attacker gain. |
| B2g-008 (paused reserve never expires) | Decision to revisit **now has an attack**: it is one of the parking places of B3b-002 (the quick-quiz calibration walk is the cheaper one). |
| B2f-003 (console probe outside the gateway) | Staff-only spend, not credits; consistent with "credits do not bound spend" (provider budgets, B4). |
| B2f-005 (staff reads not logged) | Not a money issue; no change. |
| B2a-002 (erasure leaves queued periods) | Confirmed by reading; Low (inactive account). |
| B2a-005 (price cache can re-cache an old table) | Confirmed by reading; a learner cannot trigger it. Holds store their lines, so a price edit never changes work under way (PR-14): verified in `CreditGate.authorize` and `_give_back`. |

## 6. What's good (a fix must not break these)

- One lock order per movement (lesson row, then wallet row, then buckets in id order) and every movement in one transaction; idempotency keys checked under the lock; `KeyReused` for another learner's key.
- No negative balance is reachable: `_take` refuses, `claw_back` never goes below zero, `balance_after` is a `PositiveIntegerField`, and the bucket check constraint keeps `0 ≤ remaining ≤ granted`.
- Commit and release of one hold cannot both happen (wallet lock, hold row lock, status check); `settle_once` takes the run row lock; one held reserve per action and subject is a partial unique index.
- No client-supplied amount anywhere: the gate prices from hints the services build; `HintReader` refuses unknown or ill-typed hints; the quote endpoint shares the quoter; a missing price is `503`, never free; holds keep their priced lines, so price edits apply only to new actions (console edits are audited, `PriceCatalog` serialises them with an advisory lock).
- Streak repair checks and acts under the wallet lock with a per-day key; daily credit and bonuses are keyed per learner and day or run start.
- The credits views are owner-scoped by construction and the history never shows keys, hold ids or staff reasons.
- Celery uses JSON only (`CELERY_ACCEPT_CONTENT = ["json"]`); the only raw SQL in the slice is a parameterised `pg_advisory_xact_lock`.

## 7. Probes to run when the stack is free

All local, mock mode, no network beyond 127.0.0.1. Run in a throwaway worktree from the tag.

1. **B3b-001, service level (deterministic + real threads):**
   ```
   git worktree add ../socra-proof-B3b audit-baseline-2026-11-21
   sed '1,/^# ---- append from here/d' docs/audit/2026-11-21/B3b/test_b3b_proofs.py >> ../socra-proof-B3b/tests/credits/test_gate_call_sites.py
   cd ../socra-proof-B3b && PYTEST_WORKERS=4 make test-for FILE=tests/credits/test_gate_call_sites.py   # look for B3B lines with -s, or -k B3B
   ```
   Expected on the baseline: `PROOF_001` and `PROOF_001b` pass (balance back to 30 with the lesson `ready`); `PROOF_001_THREADS` prints `runs: ≥2 | reserves: 1` (if it prints `runs: 1`, the window was missed: rerun or raise the thread count; the deterministic tests still stand). If `bound_registry` does not bind `lesson.plan` for a self-rated 3-star lesson, use `entry="diagnostic"` and `lesson.check` (3 credits) instead; the shape is the same.
2. **B3b-002, ledger level:** `cp docs/audit/2026-11-21/B3b/test_b3b_expiry_proof.py ../socra-proof-B3b/tests/credits/ && make test-for FILE=tests/credits/test_b3b_expiry_proof.py` → passes; prints three cycles, balance 100 each time.
3. **B3b-001 over HTTP** (needs `make audit-up MODE=mock` and the worker): `uv run --no-project --with httpx python -I docs/audit/2026-11-21/B3b/probe_retry_race_http.py monthly` → expect several `202` among the retries, one reserve, balance back to the start after the duplicate Stops, and the final stage `ready` with the balance unchanged. Afterwards `git worktree remove ../socra-proof-B3b`.

## 8. For B4/D1 (deployment items)

- **Database role:** run the web and worker processes as a role that is not the owner of `credits_credittransaction` (INSERT/SELECT only on it), so the append-only trigger cannot be dropped, disabled or truncated around (B3b-005). Migrations run as the owner.
- **Redis cache uses pickle:** `django.core.cache.backends.redis.RedisCache` pickles values (idempotency answers, the price table, throttle counters). Anyone who can write to Redis DB 2 gets code execution in the web process. Keep Redis private (no public port, `requirepass`/ACL, TLS if remote), or switch the cache to a JSON serializer.
- **Provider spend limits:** credits do not bound model spend (B3b-001, B3b-002, B3d-003, B2f-003). Set hard monthly budgets at Groq/Gemini/OpenRouter before launch.
- **Single uvicorn process:** the parallel Retry race widens under thread contention; the fix (row lock) does not depend on it, but note it with B3d-002.

## 9. Coverage ledger

| Unit | Status |
|---|---|
| `credits/ledger.py`, `gate.py`, `planner.py`, `models.py`, `migrations/0002_ledger_append_only.py` | reviewed |
| `credits/reconcile.py`, `tick.py`, `expiry.py`, `audit.py`, `tasks.py`, `signals.py` | reviewed |
| `credits/views.py`, `urls.py`, `serializers.py` (request serializers and `QuoteRequestSerializer`; response-only shapes skimmed) | reviewed |
| `credits/earning/{repair,days,streak,zone,localday,daily,bonuses,signup}.py`, `credits/activity.py` | reviewed |
| `credits/pricing/{book,hints,quoter,journey,values,rules,seed}.py` | reviewed |
| `credits/pricing/public.py` | not reviewed: public price display (cache), no money movement; B3e/F2f read it |
| `credits/plans/{desk,fulfilment,activator,chain,pricing,seed}.py` | reviewed; `plans/errors.py` partial (names only) |
| `credits/erasure.py`, `admin.py`, `forms.py`, `management/commands/{erase_account,grant_signup_credits,credits_audit}.py` | reviewed |
| `credits/retry.py`, `quotes.py`, `exempt.py`, `refusals.py`, `errors.py`, `clock.py`, `words.py` | reviewed |
| `credits/notices.py` | partial: read for money effects only (none: reads); wording is B2a's |
| `credits/migrations/` other than 0002 | partial: names and the seed values only |
| `lessons/metering.py`, `effects.py`, `idempotency.py`, `runner.py`, `stop_point.py`, `subjects.py`, `activity.py` | reviewed |
| Seam call sites: `LessonService.create/retry/cancel/delete`, `QuizService.submit/authorization_for`, `MaterialService.choose/request_extra`, `AttemptService.start/_begin_retake`, `FollowupService.create`, `QuickQuizService.create/retake/delete`, `LessonRetryView`, `Lesson.advance_to/fail`, `StageTransitions`, `Node.__call__` stage move | reviewed for metering only (owned by B3d/B3e) |
| `CalibrationService.answer` (resume of a paused quiz) | partial: read to the resume; whether the resume run carries the same authorization was not traced (it does not change B3b-002) |
| Business rules: holds, settle, release, refund bucket, idempotency, streak repair limits, daily/bonus keys, signup grant, exempt, price versioning, plan fulfilment, erasure of money | reviewed |
| Tests (`tests/credits/**`, seam tests) | partial: `test_gate_call_sites.py` (helpers, Stop/Retry cases), `test_ledger_concurrency.py` (pattern), `support/{credits_fixtures,clock,threads}.py`; coverage figures are B2a's |
| Proofs and probes | written, **not run** (§7) |
| `pip-audit` / dependency advisories | not run: the B3 dependency check belongs to B3a/B3g's platform section and needs no repeat per slice |

## 10. Commands run

- `git rev-parse audit-baseline-2026-11-21 HEAD`, `git rev-parse 'audit-baseline-2026-11-21^{commit}'`, `git diff --stat audit-baseline-2026-11-21 -- backend tests`, `git status --short`
- `find credits -name "*.py" … | xargs wc -l`; `grep` over `backend/` and `frontend/lib`, `frontend/components` (idempotency header, `client_key`, `has_active_run`, `select_for_update`, throttle rates, `discount`, raw SQL, pickle and Celery serializer settings)
- `python3 -c "import ast; ast.parse(…)"` on the two proof files (syntax only)
- No Docker, no test run, no HTTP request, no network call.

## Probe results (run by the B3f agent, 2026-11-26, mock stack and a throwaway worktree)

Outputs: `docs/audit/2026-11-21/B3b/proofs_run.out`, `probe_retry_race_http_v2.out`, `probe_retry_race_http_final.out`. Method: worktree `../socra-proof-B3b` from the tag, the two proof files added as §7 says, run in the audit backend image against a separate in-memory Postgres and Redis on their own Docker network (the audit stack's database was not touched by the service-level proofs). HTTP probe against the audit backend on `127.0.0.1:7210` directly (the frontend was not started; only `probe_lib`'s base URL was changed, in `B3b/run_http_direct*.py`).

| # | Finding | Result | Evidence (trimmed) |
|---|---|---|---|
| 1 | B3b-001 service level | **Confirmed** | `PROOF_001`: `runs queued: 3 \| same reserve: True \| balance: 20`, then after Stop of the duplicates `lesson: ready \| balance: 30 \| holds: ['released','released']` (a built lesson, the credits all back). `PROOF_001b` passes. `PROOF_001_THREADS` with real threads: `runs: 6 \| reserves: 1`. `3 passed`. |
| 2 | B3b-002 expiry loop | **Confirmed** | `cycle 1: balance 100, now lapsing 2026-12-12`, `cycle 2: balance 100, now lapsing 2027-01-11`, `cycle 3: balance 100, now lapsing 2027-02-10`. `1 passed`. |
| 3 | B3b-001 over HTTP | **Confirmed end to end** | Persona `monthly`, balance 530. 10 parallel `POST /lessons/<id>/retry` on a stopped lesson: `[202 x 10]`, 10 runs, `balance/reserved (520, 10)` (one reserve). Stopping 9 of them: `(530, 0)`. The last run ran on and succeeded: lesson `ready`, `held` holds 0, balance **530 = the start** (a whole lesson for 0 credits). Ledger rows: `reserved -10 / returned 10` pairs only, no settle. |

Severity: no change. B3b-001 stays **Critical** (reproduced over HTTP on the production limits and prices, by one account, with no race window needed beyond the parallel requests; also reachable by staff through `POST /console/runs/<id>/retry`, B3f-010). B3b-002 stays **High**.

Notes for whoever fixes it:
- The HTTP probe as written (`probe_retry_race_http.py`) stops the first run immediately after creating the lesson. On the mock stack that left the lesson in `preparing_diagnostic` with a cancelled run and no active run, so all ten Retries were `409 wrong_stage` (2 of 2 attempts: lessons `1236eaa9`, `be36a182` of persona `monthly`; the worker took the task for 0.1 s and the run ended `cancelled`, but the lesson never became `failed`). The probe was rerun as `probe_retry_race_http_v2.py`, which waits 4 s before the Stop and for stage `failed`; the original is kept. **The stuck lesson (Stop within a second of create) is a separate functional bug for B3d/B2g**: the learner sees an endless "preparing" card, Retry is refused, only Delete remains.
- The probe's own final line reads `final stage: failed` because it stops polling at the first `failed` (the duplicates' Stops mark the lesson failed while the survivor still runs); polling on for ~20 s shows `ready`. Fix the probe's wait if it is reused (wait for `ready` or no active run).
