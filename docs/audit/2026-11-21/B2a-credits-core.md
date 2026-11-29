# B2a — Backend functionality, slice a: Money I (credits core and the metering seam)

- **Stage:** B2 (backend functionality), slice a · **Agent:** `audit-backend-functionality` (general-purpose agent following the B2 brief), Opus 5.5, effort normal
- **Baseline:** tag `audit-baseline-2026-11-21` → commit `c56dc680c3c238d948894a63bb2b21cc09182bcb`. `git diff --stat audit-baseline-2026-11-21` is empty; the only untracked paths are `docs/audit/2026-11-21/` and `prompt`.
- **Date:** 2026-11-21/22 (resumed once after a usage limit; this is the first and only report file) · **Mode:** none (no stack, no browser). Docker was used only for the throwaway test database (`db-test`) and one-off `backend` test containers.
- **Live tokens / spend:** 0 / $0.00
- **Scratch:** [`B2a/`](B2a/): `coverage-slice.txt` (slice tests), `coverage-wide.txt` (credits, lessons, quizzes, payments, console tests), `test_b2a_proofs.py` (the proof tests, run from a throwaway worktree).

## Summary

The credits core is careful and well tested. The ledger is append-only and runs every movement under the wallet lock. Holds keep the lines they charged, so a price edit never changes what is settled or refunded. Settlement is idempotent under a run-row lock. The reconciler never releases a paused or running reserve by age. The completion-point table matches the spec. The slice's own tests (1,299) cover the slice at 97–100% per file. I found **no Critical or High defect** in holds, settle, release, refunds of credits, the 3+7 staged charge, the perfect-score half price, the IST day boundary, streak bonuses or repair limits.

The real defects sit at the edges:
- A plan edited to 0 credits or 0 days is accepted, and a 0-credit period then breaks every wallet movement of its buyer (Confirmed).
- Account erasure leaves queued plan periods, which later grant credits to the erased account (Confirmed).
- The two decided dead settings (PR-19, SK-01) are confirmed by test.
- The price cache can keep an old price for up to 5 minutes after an edit.
- A few money branches have no test.

**The `credits.spec.ts` flake.** The reported `TypeError … reading 'stage'` cannot come from any refusal of `POST /lessons`. Every refusal the credit gate or the idempotency layer can produce is JSON. With a JSON refusal, `lesson_id` is `undefined`, the follow-up `GET /api/lessons/undefined` is a JSON `404`, and the test would have timed out with "the lesson did not get there". It would not have thrown this error. The error requires a `GET /lessons/{id}` reply whose body is **not JSON**: Django's HTML debug 500 page (the e2e stack runs `DJANGO_DEBUG=true`) or a body cut off mid-stream. On top of that, the harness drops the status and aborts the poll on the first such reply. The root cause is **not proven**, because the failed run's logs and trace no longer exist. B2a-006 lists what to capture; B2a-007 gives the strongest code-level hypothesis.

**Counts:** Critical 0 · High 0 · Medium 6 (B2a-001, 003, 004, 006, 007, 008) · Low 7 (B2a-002, 005, 009, 010, 011, 012, 013) · Info 5 (B2a-014 to 018).

## Spec-compliance table

Rules from the digest (00-product-brief.md §3) that touch this slice. Settled rules use the user's decision as the oracle.

| Rule ID | Verdict | Evidence | Finding |
|---|---|---|---|
| PR-01 | OK | `pricing/rules.py:LessonCreatePrice._keys` → `lesson.check`; `LessonContinuePrice.keys` → `lesson.rest`; seed 3/7. `test_price_rules.py`, `test_quote_equals_gate.py` | — |
| PR-02 | OK | `LessonService.size_of` sends `covers:"all"` for self-rating; `CompletionPoints.of` → READY; `test_metering.py::test_a_lesson_that_covers_everything_completes_when_it_is_ready` | — |
| PR-03 | OK | `QuizService.authorization_for` asks nothing on MASTERY; `MaterialService.size_of` → `lesson.rest` 7 or `sheets.after_check` 2 | — |
| PR-04 | OK | `_keys`: `lesson.check_recommended` / `lesson.full_recommended`; sheets-only ignores origin | — |
| PR-05 | OK | `_keys` → `lesson.full_from_quiz` (one line, covers all) | — |
| PR-06 | OK (seam) | `TestRetakePrice` (`attempt_no` ≥ 2); `RunStarters.METERED["AttemptService.start"]`; the attempt-1 branch is slice g | — |
| PR-07 | OK | `QuizCreatePrice.keys`: tier + one `quiz.extra` for `lessons` **or** `calibration` | — |
| PR-08 | OK | `QuizRetakePrice.keys`: extra only for lessons-sourced | — |
| PR-09 | OK | `SheetGeneratePrice.keys`: `sheet.each`×n + `sheet.grounded_extra` iff `grounding=="lesson"` | — |
| PR-10 | OK | `_keys` (diagnostic sheets → `lesson.check`; otherwise `sheet.each`×n); continue by number of sheets, `perfect` read and ignored | — |
| PR-11 | OK | `LessonFollowupPrice.keys` → `followup.<level>` | — |
| PR-12 | OK (seam) | `MaterialService.request_extra` raises `AlreadyExists` before `authorize`, under the lesson lock | — |
| PR-13 | PARTIAL | Versioned rows, `PriceUnavailable` 503, 0 is a price: OK. Cache-aside race can re-cache an old table for 300 s | B2a-005 |
| PR-14 | OK | `CreditGate.authorize` stores `quote.as_json()` on the hold; commit moves 0; release returns `hold.allocations`. `test_credit_gate.py::test_an_edit_afterwards_changes_neither_the_hold_nor_what_comes_back` | — |
| PR-15 | OK | `HintReader` refuses unknown, missing or ill-typed hints; `QuoteView` → 400 | — |
| PR-16 | OK | `QuoteView` → `JourneyQuote` → the same `PriceQuoter`/`PriceRules` the gate uses | — |
| PR-17 | OK | `InsufficientBalance` → `InsufficientCredits` (402, `required`/`available`); asked before rows exist (`LessonService.create`, `QuizService.submit`). `test_credit_gate.py::test_too_few_credits_refuses_with_both_numbers_and_writes_nothing` | — |
| PR-18 | OK | `ExemptPolicy` reads only `Wallet.credits_exempt`; exempt hold 0 with lines | — |
| PR-19 | WRONG (per decision) | `StreakRepairService.outlook` reads `CreditSettings.repair_cost`; `streak.repair` is read by nothing. Proof `test_editing_the_streak_repair_price_changes_nothing` passes | B2a-003 |
| ST-01 | PARTIAL | Ledger keys and gate keys are idempotent. The HTTP `Idempotency-Key` claim lapses after 60 s, so a slow first request plus a retry can create a second lesson and a second hold | B2a-011 |
| ST-02 | OK | `CompletionPoints.TABLE` matches CS §3; `AuthorizationSettlement.on_finished` | — |
| ST-03 | OK | The START run pauses at `awaiting_diagnostic` → `on_finished` → commit | — |
| ST-04 | OK | `CompletionPoint.reached`: stage or run end only; `test_a_calibration_pause_is_not_the_end_of_a_quiz_run` | — |
| ST-05 | OK | `RunEffects.on_stopped` → release; `settle_open` on delete; an older open hold whose runs were deleted becomes an orphan and is released after its deadline | — |
| ST-06 | OK | `ActionMetering.ask_again`: releases a stray hold first, then a resume key `:resume<n>`; nothing is asked when the work was kept | — |
| ST-07 | OK | `CreditGate._reserve` (`#n` keys), `Ledger._held_for` + partial unique index; `test_ledger_concurrency.py` | — |
| ST-08 | OK | `Ledger._give_back` (returned / refund bucket for `refund_valid_days` / forfeited) | — |
| ST-09 | OK | `HoldReconciler._reconcile`; `test_hold_reconciler.py` (12 tests). The "settlement lost half way" branch has no test | B2a-012 |
| ST-10 | OK (seam) | Runner continues from the checkpoint; `tasks.py` (`acks_late`) is slice g. A redelivered paused START run is resumed with `True` | B2a-009 |
| ST-11 | OK | `CreditGate.settle` ignores `HoldNotFound`/bad ids; `test_switch_on.py` | — |
| GR-01 | OK | `SignupGrant.on_account_ready` (key `signup:<user>`, never expires); `send_robust`. Edge: `signup_credits=0` raises and logs an error on every sign-up | B2a-010 |
| GR-02 | OK | `SignupGrant.backfill` skips inactive and unverified accounts | — |
| GR-03 | OK | `CreditsActivitySink.record` (one day row, one key `daily:<user>:<day>`); the gate reports at `hold.created_at` and only when the commit was new | — |
| GR-04 | OK | `LocalDay.of` (zoneinfo, DST); `LearnerZone` defaults to Asia/Kolkata; `test_activity_sink.py::test_in_india_the_day_changes_at_18_30_utc` | — |
| GR-05 | OK | `StreakMilestones.reached`; `StreakBonuses.pay` key `streak:<user>:<run start>:<n>:<kind>`; `test_28_continuous_days_earn_78` | — |
| GR-06 | OK | `MONTH=28`, `RepairPolicy.MONTH_DAYS=28` | — |
| GR-07 | OK | `Ledger.adjust` requires a reason; admin key `admin:<token>:<wallet>`; positive grants never expire | — |
| PL-01 | OK | `PlanPricing._one_time` (min/max, whole numbers), 365 d bucket | — |
| PL-02 | PARTIAL | Seed numbers right. A staff edit to `credits=0` or `period_days=0` is accepted and breaks fulfilment or the wallet | B2a-001 |
| PL-03 | OK | `PeriodActivator.start_due` inside every movement, `sweep` hourly; bucket expires at `ends_at` | — |
| PL-04 | OK | `PlanChain.periods`, `PurchaseDesk._check_room` under the wallet lock (overshoot by pending orders is documented) | — |
| PL-05 | OK | No renewal code | — |
| EX-01 | OK | `_expire_lapsed` (`<=`), planner and balance (`>`), refund bucket 30 d | — |
| EX-02 | OK | `SpendPlanner._order` | — |
| EX-03 | OK | `AppendOnlyQuerySet`, model `save`/`delete`, `LedgerAudit`; trigger migration `0002` not re-read here (B1a/B3b) | — |
| EX-04 | OK | `ExpiryNotices`/`NoticePolicies`; same-day parcels summed, refund parcels included in a sum (Info) | B2a-015 |
| SK-01 | PARTIAL (per decision) | Previous day only: right. `repair_window_hours` read by nothing; proof `test_repair_window_hours_changes_nothing` passes | B2a-004 |
| SK-02 | OK | `RepairPolicy.outlook` (rolling windows from `repaired_on`); `test_breaking_the_streak_does_not_reset_the_limits` | — |
| SK-03 | OK | `StreakRepairService.repair` under `Ledger.exclusive`; no daily credit; bonus once | — |
| SK-04 | see PR-19 | | B2a-003 |
| RL-03 | PARTIAL | `IdempotentRequest`: replay, 409 in flight, scoped by user, endpoint and body: OK; claim TTL 60 s | B2a-011 |
| RT-04 | PARTIAL | `AccountErasure` releases holds and forfeits the balance. Queued and active plan periods are left; they grant credits after the forfeit | B2a-002 |

## Findings

### B2a-001 — A plan edited to 0 credits or 0 days is accepted; a 0-credit period then breaks every movement of the buyer's wallet
- Severity: Medium
- Confidence: Confirmed (proof test in a throwaway worktree)
- Category: correctness
- Where:
  - `backend/credits/plans/activator.py:62-73` (`PeriodActivator._start`);
  - `backend/credits/models.py:187-219` (`Plan.credits`, `period_days`: `PositiveIntegerField`, 0 allowed);
  - `backend/credits/plans/chain.py:45-46` (`PlanChain.periods` raises `ValueError` on 0 days);
  - edit paths: `console/serializers_credits.py:14-18` (`ConsolePlanSerializer`, no bounds), `credits/admin.py:232` (`PlanAdmin`).
- Evidence: `_start` makes the period's bucket with `amount=period.credits`. `CreditBucket` has `CHECK amount_granted > 0`, and `start_due` runs at the start of **every** `Ledger._locked`. Proof (`B2a/test_b2a_proofs.py`, passes):
  ```
  buy(ledger, user, "monthly_pro")
  Plan.objects.filter(key="weekly_pro").update(credits=0)   # what the console's plan PATCH allows
  buy(ledger, user, "weekly_pro")                           # queued behind the month: fulfilment succeeds
  clock.advance(days=29)
  with pytest.raises(IntegrityError): ledger.grant(user, "daily", 1, "proof-grant-1")
  with pytest.raises(IntegrityError): ledger.place_hold(user, 1, "lesson.create", "proof-hold-1")
  ```
  `test_zero_day_plan_cannot_be_fulfilled_after_payment`: a `weekly_pro` with `period_days=0` opens a purchase, which can be paid, and then `fulfil` raises `ValueError`.
- Impact:
  - One staff edit (for example "set credits to 0" to retire a plan, instead of switching `active` off) sells a plan for money and gives nothing.
  - Once the 0-credit period is due, every movement of that learner raises a 500 until a developer edits the database: holds, releases of failed work, daily credits, refunds and clawbacks. Their held credits cannot be returned.
  - A 0-day plan takes the payment and then fails fulfilment on every webhook and reconcile.
  - Reach: one bad edit, then every buyer of that plan.
- Recommended fix:
  - Validate plans in one place, a `PlanRules` class used by `ConsolePlanSerializer.validate`, `PlanAdmin` (form `clean`) and `Plan.clean`: a recurring plan needs `credits ≥ 1`, `period_days ≥ 1` and `max_quantity ≥ 1`; one-time credits need `price_paise ≥ 1`.
  - Add DB check constraints `credits>0 OR key='one_time'` and `period_days>0`.
  - Defensive layer: `PeriodActivator._start` skips the bucket and ledger row for a 0-credit period (marks it active or ended), so old data cannot break a wallet.
  - Tests: console PATCH `credits=0` and `period_days=0` refused (400); admin form refused; a 0-credit period already in the DB does not break `Ledger.grant`. The proof above is the fail-without test.
- Fix size: S
- Related: PL-02, PL-03; slice b (console money screens) owns the serializer.

### B2a-003 — PR-19: the `streak.repair` price can be edited and changes nothing; repair cost comes from `CreditSettings.repair_cost`
- Severity: Medium (user decision, Checkpoint 2)
- Confidence: Confirmed
- Category: spec-mismatch
- Where: `backend/credits/earning/repair.py:69-76` (`StreakRepairService.outlook`, `cost=settings.repair_cost`); `backend/credits/models.py:404` (`repair_cost`); `backend/credits/pricing/seed.py:31,52` (`streak.repair` row, shown and editable in `/console/credits` and the admin).
- Evidence: `grep -rn "streak.repair"` finds only the seed. Proof `test_editing_the_streak_repair_price_changes_nothing`: after `PriceCatalog().revise("streak.repair", 5, …)` the outlook's `cost` is still 1. The existing test `tests/credits/test_streak_repair.py::test_the_cost_is_a_setting` pins the wrong source.
- Impact: staff change the listed price and learners keep paying the old one. The console shows a price that is not charged.
- Recommended fix:
  - `StreakRepairService` takes a `PriceBook` and reads `book.credits("streak.repair")`; a missing row is `PriceUnavailable` (503), like every action.
  - Keep the debit's `meta` with the line `{key, label, credits}`.
  - Remove `CreditSettings.repair_cost` (migration and the console settings form), and replace `test_the_cost_is_a_setting` with "the cost is the live `streak.repair` price" and "no live price → 503, nothing debited".
  - Update CS §4.4/§9.
- Fix size: S
- Related: PR-19, SK-04; B2a-004.

### B2a-004 — SK-01: `CreditSettings.repair_window_hours` is editable and read by no code
- Severity: Medium (user decision, Checkpoint 2)
- Confidence: Confirmed
- Category: dead-code
- Where: `backend/credits/models.py:405` (help text "A missed day can be repaired within this."); exposed by `CreditSettingsAdmin` and `console/serializers_credits.py:CreditSettingsSerializer` (`exclude=["id"]`, so every field).
- Evidence: no reader anywhere (grep). Proof `test_repair_window_hours_changes_nothing`: values 24, 48, 96 and 1000 give the same outlook. `RepairPolicy.outlook` hard-codes T−1/T−2, which is the decided rule.
- Impact: staff believe they can widen or narrow the repair window; nothing happens.
- Recommended fix: remove the field (migration), drop it from the console form and the frontend settings screen (slice F2e), and add a guard test that `CreditSettings` has no `repair_window_hours`. Update CS §4.4 and data-model.md.
- Fix size: S
- Related: SK-01; B2a-003.

### B2a-006 — `credits.spec.ts` flake: the null body came from a non-JSON `GET /lessons/{id}`, not from a credits refusal; the harness hides what it was
- Severity: Medium
- Confidence: Likely for the deduction below (from the code of the test, the helper and Playwright 1.64.1); root cause Suspected (the failed run's logs and trace are gone: `e2e/test-results/` is empty and no `socra-e2e` container remains)
- Category: test-gap
- Where:
  - `e2e/tests/credits.spec.ts:138-147`;
  - `e2e/support/api.ts:20-27` (`Api.call`), `:51-63` (`until`, `poll`);
  - Playwright `invokePollMatcher` (`node_modules/playwright/lib/matchers/expect.js:12982`): `const value = await actual();` is outside the `try`, so a throw in the read ends the poll at once.
- Evidence and reasoning:
  1. What `POST /lessons` can return (no `Idempotency-Key` is sent by `Api.call`, so `IdempotentRequest` just performs):
     - `202 {lesson_id, run_id}`;
     - `400` (body);
     - `402 insufficient_credits` (gate: balance < `lesson.check`);
     - `503 price_unavailable` (no live `lesson.check`);
     - `503 llm_not_configured` (registry);
     - `409 action_in_progress` (cannot happen: fresh `uuid4` subject);
     - `429` (throttle; 10000/h on this stack);
     - `500` on an unexpected error. Possible causes: `KeyReused`, a DB error, or `QueueUnavailable` re-raised by `RunDispatcher.dispatch` after the run is failed and the hold released.

     Every one except an unhandled 500 is a JSON body (`core/exceptions.py:ApiErrorFormatter`; the Next proxy turns an unreachable API into JSON `502`).
  2. For any JSON reply without `lesson_id`, `lessonId` is `undefined`. `GET /api/lessons/undefined` → `parse_id` → DRF `NotFound` → JSON `404 {detail, code}`. Then `lesson.stage === …` is merely `false`, and the test would fail after 120 s with "the lesson did not get there in 120000 ms". It would **not** throw this error.
  3. If the POST itself had a non-JSON body, the error would be `reading 'lesson_id'`, on the POST line.
  4. So the observed `Cannot read properties of null (reading 'stage')` means one `GET /api/lessons/{id}` reply on the poll path, at any iteration and not only the first, had a body that `response.json()` could not parse. `Api.call` turns that into `null` and drops the status; the predicate throws; `expect.poll` aborts.
  5. Non-JSON reply sources:
     - Django's HTML technical 500 page: the e2e stack sets `DJANGO_DEBUG: "true"`, and any unhandled exception in the view, authentication or middleware renders HTML;
     - a response body cut off after its headers (upstream stream error through `new Response(upstream.body…)`);
     - an HTML error from `next dev` itself.

     `LessonDetailView.get` and its serializer read only the lesson, runs, submissions, materials and follow-ups. No credits code runs on that GET, and I found nothing in it that raises on a lesson in `preparing_diagnostic`/`awaiting_diagnostic`. The most plausible unhandled exception is therefore a **database connection failure** (see B2a-007).
  6. Credits-side candidates checked and ruled out as this symptom:
     - hold or settle: the 3 credits are committed at serve, and nothing on the GET path reads the ledger;
     - `HoldReconciler`: never touches a running or paused run's hold;
     - idempotency: not used by `Api.call`;
     - the quote/hold on create: a refusal is JSON, see 2;
     - concurrent daily-credit earning: GR-03 is keyed per day and guarded;
     - `Seed.leave` racing the first study's credit: the test waits for the "studying today" row, which is written in the same transaction as the commit;
     - the price cache: a stale `lesson.check` is possible right after `console-credits.spec.ts` (which runs just before this spec in the serial `global` phase, edits `lesson.check` to 4 and back to 3). It would give a JSON `402` and a different failure message (B2a-005).
- Impact: a money e2e gate fails without saying why. Reruns pass, so a real 500 in the lesson read path would also be dismissed as flake.
- Recommended fix (test harness; X2 to run):
  - `Api.call`: read `response.text()`, try `JSON.parse`, and on failure throw `new Error(\`${method} ${path} → ${status}: ${text.slice(0, 300)}\`)` instead of returning `null`.
  - `until`: assert `reply.status === 200` inside the read, so a refusal of the POST shows as "POST /lessons → 402 insufficient_credits".
  - In the spec, `expect(created.status).toBe(202)` before polling.
- Evidence to collect (what to run, for X2):
  1. Re-run `make e2e` with `E2E_WORKERS=2` until it fails. Before `make e2e-down`, save `docker compose -p socra-e2e -f docker-compose.yml -f docker-compose.e2e.yml --profile e2e logs --timestamps backend worker db frontend` and copy `e2e/test-results/` (the `retain-on-failure` trace includes the `APIRequestContext` responses).
  2. During the run, sample `SELECT state, count(*) FROM pg_stat_activity GROUP BY state` every few seconds on the e2e `db` (default `max_connections` 100). Grep backend logs for `OperationalError`, `too many clients`, `Traceback`, `WatchFiles detected changes`/`Reloading`.
  3. Check that no file under `backend/` was written during the run: the e2e stack bind-mounts the working tree and runs `uvicorn --reload` and `watchfiles` Celery.
- Fix size: S (harness) + unknown (cause)
- Related: early warning 7; B2a-005; B2a-007; X2.

### B2a-007 — Persistent DB connections (`CONN_MAX_AGE=60`) under the ASGI server: Django runs each request in its own thread, so connections are not reused and can pile up (hypothesis for the flake)
- Severity: Medium
- Confidence: Suspected (needs the measurement in B2a-006 step 2)
- Category: deploy
- Where: `backend/config/databases.py:18,35-36` (`DB_CONN_MAX_AGE` default 60, `CONN_HEALTH_CHECKS`); `docker-compose.yml:115-117` (`uvicorn config.asgi:application`); Django `core/handlers/asgi.py:165` (`async with ThreadSensitiveContext()`, checked in the backend image, Django 5.2.17).
- Evidence:
  - Under ASGI, each request's sync code runs in a per-request thread (`ThreadSensitiveContext`). Django's connections are per thread.
  - `close_old_connections` at `request_finished` closes a connection only once it is older than `CONN_MAX_AGE`, so each request's connection outlives its request and is freed only when the thread's storage is garbage-collected.
  - Django's own guidance is to disable persistent connections under ASGI and use connection pooling (Django 5.1+ has `OPTIONS["pool"]` for psycopg). B4/slice e should confirm this against the docs.
  - The e2e `db` keeps the default `max_connections` (100); only `db-test` raises it to 300.
- Impact: under a burst of polling (the e2e specs poll every 250 ms to 1 s), idle connections can accumulate until Postgres refuses new ones. The refused request is an `OperationalError` → a 500 (an HTML page when DEBUG is on, which is exactly a null body for `Api.call`). The same would happen in production behind uvicorn.
- Recommended fix:
  - If the measurement shows connections growing with requests: set `CONN_MAX_AGE=0` for the ASGI process, or enable psycopg pooling (`OPTIONS={"pool": {...}}`), while keeping persistent connections for Celery workers.
  - Add a test in `tests/config/test_databases.py` that the web profile's `CONN_MAX_AGE` is 0 or a pool is configured.
- Fix size: S
- Related: B2a-006; slice e (config), B4 (deploy).

### B2a-008 — Test gaps in money branches: lost settlements, a failing gate, a key reused across movement types, and the learner's refund wording
- Severity: Medium
- Confidence: Confirmed (coverage run)
- Category: test-gap
- Where (uncovered by the slice tests and by the wider run over credits, lessons, quizzes, payments and console, 3,547 tests):
  - `credits/reconcile.py:71`: the "run already marked settled but the reserve is still open" branch (`self.gate.settle(...)` after `settle_once` returned False). This is the reconciler's only repair path for a half-done settlement.
  - `lessons/metering.py:307-308` (`settle_open` when the gate raises on delete), `319-320` (`guard` when the release itself raises), `358-359` (`AuthorizationSettlement._settle` when the gate raises). These are the "the gate failed, the learner's credits stay held for the reconciler" paths.
  - `credits/ledger.py:143`: `KeyReused` when a hold reuses a key that was used for another kind of movement (already on the roadmap "Test gaps left").
  - `credits/words.py:109-113`: the learner's wording of `forfeit` and `refund` (clawback) rows ("… taken back after a refund"), which `/wallet/history` shows.
  - `lessons/runner.py:222`: a redelivered task whose thread already finished (`NOTHING_TO_DO`). This is the path that keeps a redelivery from running a lesson twice. Lines 159-161 (Stop then raise) were covered in one run and not in the other: that test depends on timing.
- Impact: these branches carry the "credits are always returned" promise when a dependency fails. A regression in any of them would pass CI.
- Recommended fix: add to `tests/credits/test_hold_reconciler.py` a case where `settle_once` marks the run but the gate's settle is a no-op stub, then assert the reserve is released or committed by the second call. In `tests/lessons/test_metering.py`, inject a gate whose `settle` raises and assert the error is logged, the run is not marked, and a later `settle_once` settles it. In `test_ledger.py`, add `place_hold` with a key used by a grant → `KeyReused`. In `test_words.py`, add forfeit and refund rows. In `test_runner.py`, add a finished thread redelivered → `NOTHING_TO_DO`, status succeeded, settled once. Fail-without: delete line 71 in a worktree; the new reconciler test must fail.
- Fix size: M
- Related: ST-05, ST-09, ST-10.

### B2a-002 — Account erasure leaves queued and active plan periods: they later grant credits to the erased account
- Severity: Low
- Confidence: Confirmed (proof test)
- Category: correctness
- Where: `backend/credits/erasure.py:200-261` (`AccountErasure.erase`, `_close`); `backend/credits/plans/activator.py:129-152` (`sweep` grants for every learner with a due period).
- Evidence: proof `test_erased_account_is_granted_a_queued_period_after_its_forfeit` passes:
  ```
  buy monthly_pro (runs), buy pro_plus (queued) → erase: forfeited == 500, balance 0
  clock.advance(days=28, minutes=1); PeriodActivator().sweep(ledger).started == 1
  ledger.balance(user) == 750          # an anonymised, inactive account now holds 750 credits
  ```
  `UserDataMap` says `PlanPeriod` is "kept … a record of what a plan gave". Nothing ends the open periods, and the dry-run preview does not mention them.
- Impact: no one can spend these credits (the account is inactive), but the erasure's promise "credits left are written off" is not true. The ledger of an erased account keeps moving for up to 12 periods, and a later refund of that order claws back from it. Low reach (an erasure of a learner with a queued plan).
- Recommended fix:
  - In `_close`, under the wallet lock and before the forfeit, mark every `QUEUED` period of the user `ENDED` (or a new `CANCELLED` status) with `bucket=None`, and end `ACTIVE` ones.
  - Add `periods_ended` to `ErasureReport` and the console preview.
  - Test: the proof above, inverted (balance stays 0 after the sweep). Also show the state of open periods to staff at erasure: a refund for the unstarted periods is a staff decision (payments, slice b).
- Fix size: S
- Related: RT-04, PL-03, RF-02 (unstarted periods first).

### B2a-005 — The price cache can re-cache the old price table for up to 5 minutes after an edit
- Severity: Low
- Confidence: Likely (classic cache-aside race; not reproduced)
- Category: correctness
- Where: `backend/credits/pricing/book.py:43-49` (`PriceBook._table`); `backend/credits/models.py:375-383` (`ActionPrice._forget`: clear now and on commit).
- Evidence: a reader that misses the cache, reads the rows **before** the writer commits, and calls `cache.set(...)` **after** the writer's `on_commit` clear puts the old table back for `TTL_S = 300`. Nothing versions the cached value.
- Impact: for up to 5 minutes after a staff price edit, the gate charges (and the quote shows) the old price in every process. Quote and charge still agree with each other. In the e2e `global` phase this is the only credits-side way `credits.spec.ts` could see `lesson.check` = 4 right after `console-credits.spec.ts` restores 3 (a 402, which is a different failure than the one reported).
- Recommended fix: cache the table together with a version (for example `Max(ActionPrice.id)` or an `updated_at` counter row) and re-check the version cheaply on read, or set the cache only if the key is still absent (`cache.add`) and bump a version key on commit. Test: interleave a stale read and a commit with an injected cache and assert the next `line()` is the new price.
- Fix size: S
- Related: PR-13, B2a-006.

### B2a-009 — A redelivered START run that had already paused at the Quick check is resumed with `True` as the learner's answer
- Severity: Low
- Confidence: Suspected (window between the checkpoint and `recorder.finish(PAUSED)`; needs a worker kill in that window)
- Category: correctness
- Where: `backend/lessons/runner.py:208-216` (`FlowRunner._input`): `return Command(resume=run.payload.get("resume", True))`. A START run has no `resume`/`resume_for`.
- Evidence: if the worker dies after the graph checkpointed the `diagnostic` interrupt but before `finish(run, PAUSED)`, the run is still `RUNNING`. Celery `acks_late` redelivers it, `_input` sees an interrupt with no `resume_for` to compare, and resumes it with `True`.
- Impact: the Quick check node gets `True` instead of an attempt id. Most likely `AwaitNode.accept` raises, the lesson fails and the 3 credits are released (not a loss for the learner). But a served Quick check is then failed, against ST-03 "committed at serve". Rare (needs a crash in a short window).
- Recommended fix: in `_input`, when the thread waits at an interrupt and the run carries no `resume` (a START or RETRY run), return `NOTHING_TO_DO` and let `_execute` see the interrupt and finish as `PAUSED` (settling at the stage). Test in `test_runner.py`: a START run whose thread is already at the diagnostic interrupt ends `PAUSED`, its hold committed, and the graph is not resumed.
- Fix size: S
- Related: ST-03, ST-10.

### B2a-010 — `signup_credits = 0` makes every sign-up log an error and grant nothing
- Severity: Low
- Confidence: Likely
- Category: correctness
- Where: `backend/credits/earning/signup.py:233-234` → `Ledger.grant` → `_whole(amount, 1)` raises `InvalidAmount`; `accounts/verification/activation.py:142-147` (`send_robust`, logs `account_ready receiver … failed`).
- Evidence: `DailyCredit.grant_for` and `StreakBonuses.pay` both skip a 0 amount; `SignupGrant` does not. `signup_credits` is a `PositiveIntegerField` editable in the console and admin.
- Impact: no credits, which is what staff asked for, but every sign-up logs an ERROR with a traceback, which drowns real failures of the grant. A real failure of the grant (DB blip) also leaves the learner without the 30 until someone runs `grant_signup_credits`.
- Recommended fix: return `None` when `signup_credits == 0` (as `DailyCredit` does), with a test. Optionally retry a failed grant from the hourly tick (`SignupGrant.backfill` for accounts verified in the last day).
- Fix size: S
- Related: GR-01.

### B2a-011 — The `Idempotency-Key` claim expires after 60 s while the first request may still be running
- Severity: Low
- Confidence: Likely
- Category: correctness
- Where: `backend/lessons/idempotency.py:74,80-81` (`CLAIM_TTL_S = 60`, `cache.add`).
- Evidence: the claim is the only guard while the first request runs. The gate's key includes the subject id, which is a fresh `uuid4` per request (`LessonService.create`), so the gate cannot merge two creates. A first `POST /lessons` slower than 60 s (registry snapshot, a broker publish that retries, a lock wait), retried with the same key, performs again: a second lesson and a second hold.
- Impact: a double charge in a rare slow path (ST-01 "reload/double-click never charges twice").
- Recommended fix:
  - Refresh the claim while performing, or set the claim TTL to `IDEMPOTENCY_TTL_S` and delete it on completion (it already is deleted in `finally`).
  - Better still, derive the new subject id from the key (`uuid5(user, key)`) so the gate's own idempotency covers it.
  - Test: a perform that outlives the claim is still refused (`409 request_in_progress`).
- Fix size: S
- Related: ST-01, RL-03.

### B2a-012 — A run stuck in `queued` or `running` keeps its reserve forever
- Severity: Low
- Confidence: Likely
- Category: correctness
- Where: `backend/credits/reconcile.py:100,137-138` (`STILL_OWING` includes QUEUED and RUNNING, no age bound).
- Evidence: the reconciler is right never to release a **paused** run's reserve (ST-09). But a run whose task was lost (broker data loss, a message dropped by Redis eviction) stays `queued` with no age limit. Nothing in `stranded_threads` or `credits.tick` looks at it, so the reserve is held and the lesson spins.
- Impact: credits are shown as "being used for lessons being made" indefinitely. The learner can delete the lesson (which releases) or staff can cancel the run. Rare.
- Recommended fix: treat `queued` older than N× the broker `visibility_timeout`, or `running` with an expired `RunLock` and no checkpoint progress for N minutes, as dead. Fail the run through `RunEffects.on_stopped` (release), or report it on the console's attention board. Test in `test_hold_reconciler.py`.
- Fix size: M
- Related: ST-05, ST-09.

### B2a-013 — Dead code in the slice
- Severity: Low
- Confidence: Confirmed (vulture plus a manual grep)
- Category: dead-code
- Where and recommendation (vulture at 80% finds only framework-signature parameters, all false positives):

  | Item | Where | Read by | Recommendation |
  |---|---|---|---|
  | `CreditSettings.repair_window_hours` | `credits/models.py:405` | nothing | remove (B2a-004) |
  | `CreditSettings.repair_cost` | `credits/models.py:404` | `StreakRepairService` only, against the decision | remove after B2a-003 |
  | `ActionPrice` `streak.repair` | `pricing/seed.py:31` | nothing | make it the source (B2a-003) |
  | `PriceBook.credits()` | `pricing/book.py:30-31` | tests only | becomes used by B2a-003; otherwise remove |
  | `LocalDay.next_midnight`, `before`, `after` | `earning/localday.py:38-47` | tests only | remove with their tests, or keep if the notices need them (they do not today) |
  | `TickReport.periods_started/ended` | `credits/tick.py` | tests only (not in the task's answer, by design) | keep (logged nowhere): log them or drop |

- Impact: staff-visible settings that do nothing (two), and small unused API. No routes in the slice are unrouted; every Celery task (`credits.tick`) is scheduled; all three management commands are documented operator tools (brief §2.1).
- Fix size: S
- Related: B2a-003, B2a-004.

### B2a-014 — Stale statements in code docstrings (for the "outdated docs" finding in B2e)
- Severity: Info
- Confidence: Confirmed
- Category: code-quality
- Where:
  - `backend/credits/reconcile.py:10` ("Not scheduled yet (the hourly job arrives in 10.3)"; it is scheduled through `credits.tick`);
  - `backend/credits/activity.py:11` ("Not switched on yet: `ACTIVITY_SINK` stays on the do-nothing sink …");
  - `backend/credits/errors.py:1-2` ("nothing calls the ledger from a view yet");
  - `backend/lessons/metering.py:5-7` and `backend/lessons/activity.py:5` ("The default gate (`OpenGate`)" / "The default sink (`NullActivity`)": the settings defaults are `CreditGate` and `CreditsActivitySink`, DOC-01).
- Impact: misleads reviewers; no behaviour.
- Recommended fix: fix in the same change as the DOC-01 docs.
- Fix size: S
- Related: DOC-01; B2e.

### B2a-015 — An expiry notice's total includes credits of kinds that are never announced when they lapse the same day
- Severity: Info
- Confidence: Likely
- Category: spec-mismatch
- Where: `backend/credits/notices.py:155-168` (`ExpiryNotices.of`).
- Evidence: the day's message shows if **any** parcel's policy shows it, and `total` sums **all** parcels lapsing that day, including `refund` parcels (never announced on their own).
- Impact: "This is your last day to use 41 credits" is true (they all lapse), but differs from a strict reading of EX-04 "refund never". No action unless the spec wants announced kinds only.
- Fix size: S
- Related: EX-04.

### B2a-016 — Two activity reports on a learner's first study of the day take the wallet and streak-day locks in opposite orders
- Severity: Info
- Confidence: Likely
- Category: performance
- Where: the gate's report runs inside `settle_once` after `Ledger.commit` (wallet locked, then `StreakDay` insert): `credits/gate.py:77-92`. A seal's report (`QuizService.submit` and others → `CreditsActivitySink.record`) inserts `StreakDay`, then grants (wallet): `credits/activity.py:41-47`.
- Evidence: if both run at once for the same learner and day, Postgres detects a deadlock and aborts one. Both callers are wrapped in `GuardedActivity`, and the victim's savepoint is rolled back, so the day still earns exactly once. The cost is a one-second stall and an ERROR log.
- Impact: none for money; noisy logs.
- Recommended fix: in `CreditsActivitySink.record`, take `ledger.exclusive(user)` first, then write the day (one lock order: wallet, then streak day).
- Fix size: S
- Related: GR-03.

### B2a-017 — `HoldReconciler` scans `GraphRun.payload` JSON once per held reserve
- Severity: Info
- Confidence: Likely
- Category: performance
- Where: `backend/credits/reconcile.py:131` (`GraphRun.objects.filter(payload__authorization__id=str(hold.pk))`, no index).
- Impact: O(held reserves × runs) sequential scans each hour. Fine now; slow at scale.
- Recommended fix: a GIN or expression index on `(payload->'authorization'->>'id')`, or store the hold id in a column on `GraphRun`.
- Fix size: S

### B2a-018 — A repair can be bought for a day that a later-settled lesson would have counted anyway
- Severity: Info
- Confidence: Likely
- Category: correctness
- Where: `credits/gate.py:86-92` (the report is dated at `hold.created_at`); `credits/earning/repair.py:183-201`.
- Evidence: a lesson is asked at 23:50 on day D and is ready at 00:10 on D+1. A repair of D made at 00:05 (1 credit) wins the `StreakDay` row, so the commit's report finds the day taken: no daily credit for D, and the repair credit was not needed.
- Impact: 1 credit, in a narrow window. The `/streak` screen cannot know a lesson in flight will count. No action needed now.
- Fix size: —
- Related: GR-03, SK-03.

## Dead-code inventory

| Group | Item | Status | Recommendation |
|---|---|---|---|
| Settings never read | `CreditSettings.repair_window_hours` | dead (SK-01) | remove (B2a-004) |
| Settings read against the decision | `CreditSettings.repair_cost` | live, wrong source (PR-19) | remove after B2a-003 |
| Price rows never read | `ActionPrice` `streak.repair` | dead (PR-19) | make it the source (B2a-003) |
| Methods used only by tests | `PriceBook.credits`, `LocalDay.next_midnight`, `LocalDay.before`, `LocalDay.after` | test-only | remove or use (B2a-013) |
| Report fields never surfaced | `TickReport.periods_started/ended`, `SweepReport`, `ReconcileReport.failures` | only in the in-process result | log them in `credits.tick` |
| URL routes | `credits/urls.py` (9 routes) | all called by `frontend/lib/credits/credits-api.ts` (wallet, balance, notices, retry-quote, quote, transactions, plans, streak, repair) | keep |
| Celery tasks | `credits.tick` | scheduled hourly | keep |
| Management commands | `credits_audit`, `grant_signup_credits`, `erase_account` | operator tools in the launch checklist | keep |
| TODO / FIXME / XXX | none in the slice | — | — |
| Migrations | `makemigrations --check --dry-run`: "No changes detected". Data migrations `0004`, `0007` and `0009` all have reverse functions | — | — |

## Coverage summary

- **Slice tests** (`tests/credits/**` plus the seven `tests/lessons/test_{metering,action_gate,effects,idempotency,runner,run_subject,activity}.py`): **1,299 passed** in 48 s, `-n 4`.
  - Slice files at 100%: `gate`, `planner`, `audit`, `expiry`, `tick`, `notices`, `activity`, all of `earning/`, all of `plans/`, `pricing/{book,rules,quoter,journey,public,seed,values}`, `views`, `serializers`, `retry`, `quotes`, `refusals`, `signals`, `tasks`, all management commands, `lessons/{idempotency,activity,subjects}`.
  - Below 100%: `ledger` 99% (143), `reconcile` 98% (71), `erasure` 99% (215), `words` 91% (45, 109-113, 122), `hints` 93%, `admin` 99%, `forms` 96%, `models` 99% (`__str__` only), `lessons/metering` 97% (307-308, 319-320, 358-359), `runner` 99% (43, 222), `effects` 93% (49-50, `QuizAttemptEffect`), `stop_point` 90% (30, 33, 49).
- **Wider run** (credits, lessons, quizzes, payments, console: 3,547 passed in 84 s): slice total 99% (31 lines missed). The same money lines stay uncovered (B2a-008). `runner.py:159-161` was uncovered in this run though covered in the first, so the test for that path is timing-dependent.
- **Not run here:** the whole backend suite under a CI-like environment (orchestrator note: slice e owns it).
- Raw output: `B2a/coverage-slice.txt`, `B2a/coverage-wide.txt`.

## What's good (a fix must not break these)

- One lock order and one transaction per movement. Idempotency keys are checked under the lock, a key reused by another learner is refused, and holds are concurrency-tested (`test_ledger_concurrency.py`).
- Holds store their lines and allocations: price edits never change settled work or refunds. A release goes back to the source bucket, to a 30-day refund bucket if the source lapsed, or is forfeited if a refund revoked it.
- `settle_once` under a `GraphRun` row lock, plus `HoldNotHeld` tolerance: each authorization settles exactly once, and the gate reports study only for a commit that is new.
- The reconciler never releases paused or running work by age. Orphans (no run) are released after their own deadline, which is stored on the hold.
- Strict hint reading, the same quoter for quote and charge, and `503` (never free) for a missing price.
- Pure, table-tested rules (`SpendPlanner`, `StreakCalculator`, `RepairPolicy`, `PlanChain`, `NoticePolicies`, `LocalDay`) with an injected `Clock` everywhere.
- Tests read as the spec: the activity sink's IST and DST cases, `28_continuous_days_earn_78`, the repair limits' rolling windows, and the gate's 402 that writes nothing.

## Coverage ledger

| Unit | Status |
|---|---|
| `credits/ledger.py`, `gate.py`, `planner.py`, `reconcile.py`, `tick.py`, `expiry.py`, `audit.py`, `activity.py`, `models.py`, `errors.py`, `refusals.py`, `exempt.py`, `clock.py`, `quotes.py`, `retry.py`, `signals.py`, `apps.py`, `tasks.py`, `urls.py` | reviewed |
| `credits/pricing/{book,rules,quoter,values,journey,hints,seed,public}.py` | reviewed |
| `credits/earning/{daily,localday,zone,days,bonuses,streak,repair,signup}.py` | reviewed |
| `credits/plans/{chain,activator,fulfilment,desk,pricing,errors,seed}.py` | reviewed |
| `credits/notices.py`, `words.py`, `views.py`, `erasure.py`, `admin.py`, `forms.py` | reviewed |
| `credits/serializers.py` | partial: request serializers and the transaction/streak/plan shapes read; the response-only schema classes skimmed (no logic) |
| `credits/management/commands/{credits_audit,grant_signup_credits,erase_account}.py` | reviewed |
| `credits/migrations/*` | partial: list, reversibility of the data migrations, `makemigrations --check`; `0002` trigger SQL not re-read (B1a/B3b) |
| `lessons/metering.py`, `effects.py`, `idempotency.py`, `runner.py`, `subjects.py`, `stop_point.py`, `activity.py` | reviewed |
| Call sites of the seam (`LessonService.create/retry/cancel/delete`, `QuizService.submit/authorization_for`, `MaterialService.choose/request_extra`, `RunDispatcher`) | reviewed for metering only (slice g owns them) |
| `tests/credits/**` (44 files) | partial: test names of every file and the bodies of `conftest`, `test_hold_reconciler`, `test_credit_gate`, `test_streak_repair`, `test_activity_sink`, `test_ledger_concurrency` and `test_period_activator` read; the rest judged through names and coverage |
| `tests/lessons/test_{metering,action_gate,effects,idempotency,runner,run_subject,activity}.py`, `tests/support/{credits_fixtures,clock}.py` | partial: names and fixtures; strength judged by coverage |
| `tests/support/{gates,pricing_matrix,activity}.py` | not reviewed: time; used indirectly by the coverage run |
| `credits.spec.ts` flake (with `e2e/support/api.ts`, `seed.ts`, `phases.ts`, `playwright.config.ts`, `console-credits.spec.ts`, the Next proxy, `LessonDetailView`, serializers) | reviewed; root cause not proven (B2a-006, B2a-007) |
| Business rules PR-01…19, ST-01…11, GR-01…07, PL-01…05, EX-01…04, SK-01…04, RL-03, RT-04 | reviewed (table above) |
| Payments rules PL-06…14, RF-01…05 | not reviewed: slice b |

## Commands run

- `git rev-parse 'audit-baseline-2026-11-21^{commit}'`; `git diff --stat audit-baseline-2026-11-21`
- `uvx vulture credits lessons/{metering,effects,idempotency,runner,subjects,stop_point,activity}.py --min-confidence 80 --exclude "*/migrations/*"` (and at 60% for the manual pass)
- `uv pip install --python-version 3.12 --python-platform x86_64-manylinux_2_28 --target <scratchpad>/cov pytest-cov` (outside the project; mounted read-only into the throwaway container because the image has no pytest-cov and no pip)
- `docker compose up -d --wait db-test redis`
- `docker compose run --rm -v <scratchpad>/cov:/cov:ro,z -e POSTGRES_HOST=db-test backend sh -c "PYTHONPATH=/cov python -m pytest -c pyproject.toml -p pytest_cov -n 4 --dist worksteal --cov=credits --cov=lessons --cov-report=term-missing /tests/credits /tests/lessons/test_{metering,action_gate,effects,idempotency,runner,run_subject,activity}.py"` → 1,299 passed
- Same with `/tests/credits /tests/lessons /tests/quizzes /tests/payments /tests/console` and `--cov` on the slice modules → 3,547 passed
- `git worktree add ../socra-proof-B2a audit-baseline-2026-11-21`; `docker compose run --rm -v ../socra-proof-B2a/tests:/prooftests:ro,z -e POSTGRES_HOST=db-test backend python -m pytest -c pyproject.toml -p no:cacheprovider /prooftests/credits/test_b2a_proofs.py -v` → 5 passed (each proves a defect); worktree removed afterwards
- `docker compose run --rm --no-deps -e POSTGRES_HOST=db-test backend python manage.py makemigrations --check --dry-run` → "No changes detected"
- `journalctl` grep for OOM kills since 2026-11-14 (none found); `docker ps -a` (no e2e containers left to read logs from)
- `docker compose stop db-test redis` at the end
