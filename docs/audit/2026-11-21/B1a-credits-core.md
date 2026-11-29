# B1a: Backend quality, Money I (credits core and the metering seam)

- **Stage:** B1 (backend quality), slice a · **Agent:** backend-quality reviewer (general-purpose, staff Python/Django lens) · **Model:** Opus 5.5, effort default
- **Baseline:** tag `audit-baseline-2026-11-21` = `c56dc680c3c238d948894a63bb2b21cc09182bcb`. `git diff --stat audit-baseline-2026-11-21` is empty; the only untracked paths are `docs/audit/2026-11-21/` and `prompt`.
- **Date:** 2026-11-21/22 (resumed after a usage-limit stop; there was no earlier report, so this one starts fresh). **Continuation, 2026-11-22:** every test and support file in the slice read in full (B1a-024 to B1a-033, the amendments marked "(continuation)" in B1a-001, -004, -008, -011, -018 and -021, and the completed coverage ledger) · **Mode:** none (read-only code review: no Docker, no browser, no network) · **Live tokens / spend:** 0 / $0.00
- **Scope:** `backend/credits/**` (58 files) and `backend/lessons/{metering,effects,idempotency,runner,subjects,stop_point,activity}.py`, plus their tests (scope map §4.1, row a). B2a covers behaviour and B3b security. Where a point here touches theirs, this report cross-references it and does not repeat it.
- Scratch: `docs/audit/2026-11-21/B1a/complexity.txt` (a McCabe approximation; radon could not be fetched offline).

## Summary

The credits core is well built and stays honest. Money is integer credits everywhere. One `Ledger` facade does all the locking, idempotency and expiry. The append-only rule is enforced three ways. The `ActionGate` / `ActivitySink` seams keep `lessons` and `quizzes` free of any import of `credits` (verified by grep). Pure rules (`SpendPlanner`, `PlanChain`, `StreakCalculator`, `RepairPolicy`, `NoticePolicy`) are table-tested, and ruff is clean. The weak spots are where the design's own promises ("the ledger is the one place credits move", "the quote and the charge are the same code", "the chip and the wallet cannot disagree") are kept by duplicated or private-reaching code rather than by one owner:

- plan periods write ledger rows through the ledger's private `_Books`;
- the price of a Retry is decided twice;
- staff credit adjustments are implemented twice;
- the wallet view re-derives the balance.

Operationally, the hourly `credits.tick` has no time limit or single-flight guard, and it does an unindexed JSON lookup on `GraphRun` once per held reserve, plus a full-ledger audit every hour. Account erasure sits in `credits` and creates an app-level cycle with `console`. The runner's failure message sends model-registry internals to learners. Nothing here creates or loses credits (that is B2a/B3b's question), so there are no Critical or High findings.

The tests (about 12,400 lines, all read) are strong at the ledger layer: real-thread races, a seeded random walk over the invariant, a pricing matrix shared by the rules, the quote and the gate, and almost no mocking. One layer up they are weaker. The metering seam's races (a Stop arriving at the completion point, the reconciler meeting the runner, a double Repair) are only tested one call after another (B1a-024). Some service hints are checked against hand-copied sizes. One erasure assertion survives only inside a comment. A cluster of weak, tautological or environment-dependent assertions remains (B1a-025 to B1a-032).

**Findings: Critical 0 · High 0 · Medium 9 · Low 21 · Info 3 (33 total).**

## Findings

### Architecture

### B1a-001 — Plan periods write ledger rows through the ledger's private `_Books`, in a two-way coupling between `Ledger` and `PeriodActivator`
- Severity: Medium
- Confidence: Likely (clear from code)
- Category: design
- Where: `backend/credits/ledger.py:35,95,283-299` (`Ledger.__init__`, `_locked`); `backend/credits/plans/activator.py:50-97` (`start_due`, `_start`, `sweep`)
- Evidence:
  ```python
  # ledger.py _locked
  self.periods.start_due(books, self._new_bucket)       # hands its private books and a private method out
  # activator.py
  def start_due(self, books, new_bucket) -> None:       # untyped duck-typed access to ledger internals
      ...
      books.post(Type.GRANT, period.credits, f"period:{period.pk}", allocations=[...], meta={...})
  def sweep(self, ledger) -> SweepReport:               # and calls back into Ledger.activate_periods
  ```
- Impact: The module docstring says "The ledger: the one place credits move", but `plans/activator.py` writes `CreditTransaction` grant rows and creates buckets itself. It does this through an underscore class (`_Books`) and an underscore method (`Ledger._new_bucket`), with no type, and it skips the key check every other movement goes through (`_seen`/`KeyReused`). It only avoids a duplicate `period:<id>` key because a row lock happens to make `status == QUEUED` true once. The dependency runs both ways: `Ledger` builds a `PeriodActivator`, and `PeriodActivator.sweep` needs a `Ledger`. Anyone who changes `_Books.post` or the bucket shape (for example a new invariant in `post`) has to know about a second writer in another package. This is the kind of hidden coupling that produces the next ledger break.
- Recommended fix:
  1. In `credits/ledger.py`, make `_Books` a typed, documented collaborator (`LedgerBooks`). Give it one public method for a grant inside a locked movement: `grant_bucket(source, amount, key, *, expires_at, purchase_id, meta) -> CreditBucket`. It creates the bucket and posts the row, and asserts the key is unused (or relies on `seen`).
  2. Have `PeriodActivator` depend on a small `typing.Protocol`, `PeriodBooks` (`user_id`, `now`, `grant_bucket`, counters). Delete the `new_bucket` parameter.
  3. Change `PeriodActivator.sweep(ledger)` to take a `PeriodStepper` Protocol (`activate_periods(user) -> tuple[int, int]`), or move `sweep` to `HourlyTick`. Either way the plans package does not depend on the concrete `Ledger`.
  4. Update design.md §4.26 (Plans and periods) and its class diagram.
  5. Tests: `tests/credits/test_period_activator.py` keeps passing, except `TestStartDueItself`, which imports `_Books` and `Ledger._new_bucket` and cannot survive the refactor unchanged (continuation, B1a-030). Rewrite that class against the `PeriodBooks` fake in the same change. Add `test_a_period_grant_goes_through_the_books_grant` with a recording `PeriodBooks` fake, and `test_a_period_key_already_on_the_ledger_is_not_posted_twice` (it fails today if the status guard is removed).
- Fix size: M
- Related: test-audit G2 (concurrent period start, now covered by `test_plan_tick.py`); design.md §4.26 T14.

### B1a-007 — Account erasure lives in `credits` and makes an app-level import cycle with `console`
- Severity: Medium
- Confidence: Likely
- Category: design
- Where: `backend/credits/erasure.py:1-299` (`UserDataMap`, `AccountTraces`, `AccountErasure`); `backend/credits/admin.py:18`; `backend/console/services/erasure.py:19-21`, `console/services/wallets.py:16-18`, `console/services/credit_config.py:17-18`
- Evidence: `credits/erasure.py` imports `accounts.models` (8 models), `console.audit.AuditTrail`, `console.models.AuditEntry`, `lessons.services.LessonService`, `quizzes.services.QuickQuizService`, `token_blacklist`, `sessions`, `admin.LogEntry`. Meanwhile `console.services.{erasure,wallets,credit_config}` import `credits.*`, and `credits.admin` / `credits.erasure` import `console.*`.
- Impact: Most of the 299 lines are about accounts, sessions, mail, sign-in identities and the change log, not credits. The ledger app has become the hub that depends on every other app, and `credits` ↔ `console` is a two-way dependency. It works today only because the modules involved don't import each other at load time. Adding an app that stores personal data means editing `credits/erasure.py`: `UserDataMap.TABLES` and the `_close` body. That fails the project's Open/Closed rule, although `test_account_erasure_traces` at least catches a forgotten relation.
- Recommended fix:
  1. Move `AccountErasure`, `AccountTraces` and `UserDataMap` to `accounts/erasure.py`, or to a small orchestration module (for example `core/erasure.py`).
  2. Model each app's share as an `ErasurePart` Protocol (`count(user) -> dict`, `erase(user) -> dict`), registered in an `ErasureParts` list. Planned parts: `CreditsErasure` in `credits` (release holds, `Ledger.forfeit`, streak rows), `LessonsErasure`, `QuizzesErasure`, `AccountTracesPart`, `AuditScrub` in `console`. `AccountErasure` runs the parts in order and anonymises last.
  3. `credits` then no longer imports `console`, `lessons.services` or `quizzes.services`. The admin's `AuditTrail` use can move behind the shared adjust service in B1a-003.
  4. Update design.md §4.26 ("Closing an account", "Every trace") and the console §4.16 diagram.
  5. Tests: move `tests/credits/test_account_erasure*.py` to the new path unchanged. Add a guard test that `credits` imports nothing from `console` (an `importlib`/AST walk over `backend/credits`).
- Fix size: M
- Related: B3f (erasure endpoint), RT-04.

### SOLID

### B1a-008 — The runner's failure message sends model-registry internals and raw exception text to the learner
- Severity: Medium
- Confidence: Likely (the message is stored on the subject and run, and both serializers expose `error`)
- Category: code-quality (error handling), with privacy and copy aspects
- Where: `backend/lessons/runner.py:31-48` (`FailureMessage.of`), used at `runner.py:163,238-243`; exposed by `backend/lessons/serializers.py` (lesson detail `fields` include `"error"`; the `GraphRun` serializer has `"error"`) and by the SSE `error` event (`runner.py:243`)
- Evidence:
  ```python
  if isinstance(exc, AllModelsFailed):
      return (f"Every AI model for the step '{exc.node_key}' failed. Check the model registry in the admin "
              f"and the API keys, then press Retry. Details: {exc}")
  if isinstance(exc, NodeDisabled):
      return f"A step is switched off: {exc}. Bind a model to it in the model registry, then press Retry."
  if isinstance(exc, SandboxError):
      return f"The code sandbox could not run: {exc}"
  ```
- Impact: A learner's lesson `error` and the run's SSE `error` event can contain node keys, "model registry", "admin", "API keys" and whatever text the provider or sandbox put in the exception. CLAUDE.md forbids those terms in anything a learner sees. Provider error strings can carry model names, quota details or request ids. The class docstring itself says "details may be internal". Staff need the detail, and learners need a warm, plain sentence.
- Recommended fix:
  1. Split `FailureMessage` in two:
     - `FailureMessage.for_learner(exc) -> str`: a fixed, plain sentence per failure class. Keep it a registry keyed by exception type (Open/Closed), for example "We couldn't finish this lesson. Your credits are back. Press Retry."
     - `FailureMessage.for_staff(exc) -> str`: today's text.
  2. Store the staff text on `GraphRun.error` only. That is what the console reads. Change the run serializer the learner sees (`/api/runs/{id}`) to a learner field, or strip `error` there.
  3. Store the learner text on `Lesson.error`/`QuickQuiz.error` and in the SSE event.
  4. Tests in `tests/lessons/test_runner.py`: `test_a_learner_never_sees_a_node_key_or_the_word_model_in_a_failure` (parametrised over `AllModelsFailed`, `NodeDisabled`, `SandboxError`, a bare `RuntimeError`), and `test_staff_still_see_the_detail_on_the_run`. The fail-without proof is the current code, which fails the first test.
  5. (continuation) Today's tests pin the leak, so they change in the same commit. `test_runner.py:252-253` (`test_a_model_failure_fails_the_run_with_a_friendly_message…`) asserts `"model registry" in run.error` and `stored.error == run.error`, which means the learner's lesson carries the staff text. `TestFailureMessage.test_a_model_failure_names_the_step_and_points_at_the_registry` (`:643-646`) asserts `"gemini: 429" in message`. `test_a_grading_that_cannot_finish…` (`:631-632`) asserts `"test.grade" in run.error` and `submission.error == run.error`, so the learner's test submission carries a node key. Split those assertions into the staff side (`run.error`) and the learner side (`lesson.error`, `submission.error`, the SSE `error` event).
- Fix size: S
- Related: B3d (lessons API leaks), F2b (failed-lesson card), CLAUDE.md "Copy".

### Duplication

### B1a-002 — The price of a Retry is decided twice (quote and charge), and three places re-query "the last flow run"
- Severity: Medium
- Confidence: Likely
- Category: design (duplication on a money rule)
- Where: `backend/credits/retry.py:23-29` (`RetryQuote.of`); `backend/lessons/metering.py:288-298` (`ActionMetering.ask_again`); `backend/lessons/stop_point.py:54-58` (`StopPoint.of`)
- Evidence:
  ```python
  # retry.py (the quote)
  last = GraphRun.objects.for_subject(lesson).filter(graph=GraphRun.Graph.FLOW).order_by("-created_at").first()
  stored = self.authorizations.read(last) if last else None
  if stored is None or stored.settled is RunOutcome.SUCCEEDED: return QuoteAnswer.free(...)
  # metering.py ask_again (the charge): the same three lines, then authorize(asked.action, size=asked.size, ...)
  ```
- Impact: For every other action, the design's rule is "one question, one answer": `PriceQuoter` is shared by the gate and the quote, and `test_quote_equals_gate.py` holds them together. The Retry button breaks that rule. Which run counts, and when a Retry is free, are copied between `credits/retry.py` and `lessons/metering.py`, and no test compares `GET /credits/retry-quote` with what `POST /lessons/{id}/retry` actually reserves. `tests/credits/test_retry_quote.py` compares the retry quote only with the quote endpoint, for hand-made stored authorizations. If someone changes `ask_again`, for example to also look at `carry`-ed prerequisite runs or to skip repair runs, the card shows one price while another is charged.
- Recommended fix:
  1. Add `AuthorizationLedger.last_flow(subject) -> GraphRun | None` and use it in all three places.
  2. Add `ActionMetering.retry_ask(lesson) -> StoredAuthorization | None`, which returns what a Retry would ask, or None when it is free. `ask_again` calls it before it settles and authorizes, and `RetryQuote.of` calls it to price.
  3. Test in `tests/credits/test_gate_call_sites.py`: `test_the_retry_card_shows_what_retry_then_charges`. Fail a lesson at each stage (Quick check, `lesson.continue`, sheets-only, self-rated), GET the retry-quote, POST retry, and assert `quote["due_now"] == reserve.amount`. The fail-without proof: change only one of the two copies in a worktree and see the test fail.
- Fix size: S
- Related: ST-06, PR-16, design.md §4.26 "Notices, the light balance and the price of a Retry".

### B1a-003 — "Staff gives or takes credits" is implemented twice (Django admin action and the console), and the audited "before" balance is read outside the wallet lock
- Severity: Medium
- Confidence: Likely
- Category: design (duplication on money and audit)
- Where: `backend/credits/admin.py:77-115` (`adjust_credits`); `backend/console/services/wallets.py:59-76` (`WalletPanel.adjust`, slice b)
- Evidence: both read `before = ledger.balance(...)`, call `ledger.adjust(...)`, record `AuditTrail("credits.adjust", "wallet", ..., before={"balance": before}, after={"balance": ledger.balance(...), "amount": ..., "reason": ...})` only `if moved.created`, and differ in the key prefix (`admin:` and `console:`), in error mapping, and in whether `reason` is stripped before it reaches the audit entry.
- Impact: The money-moving, audited path exists twice and has already drifted. The admin copy audits the raw reason and the console copy audits `reason.strip()`. The two key namespaces also mean the same token used in both places moves the credits twice. In both copies `before` is read before `Ledger.adjust` takes the wallet lock, so a concurrent movement (a hold placed in the same instant) makes the audited before/after pair wrong. The same pattern repeats for "Give a plan" (`admin.give_plan`) against the console's plan gift, if there is one (B1b to confirm).
- Recommended fix:
  1. Add `credits/adjustments.py: CreditAdjustment(ledger, trail).apply(user, amount, reason, token, origin) -> Movement`. It reads `before` and `after` inside `ledger.exclusive(user)`, so the pair is consistent, uses one key namespace (`adjust:{token}:{user}`), and audits once.
  2. Make both `adjust_credits` (admin) and `WalletPanel.adjust` thin callers of it.
  3. Do the same for `give_plan` (`PlanGift`).
  4. Tests in `tests/credits/test_adjustments.py`:
     - the same token through the admin and the console moves once;
     - the audit's before + amount == after under a concurrent hold (`transaction=True`, two threads);
     - the reason is stored stripped.
- Fix size: M
- Related: GR-07; B1b (console money screens).

### B1a-004 — The wallet view re-derives the balance and spend order, and the credits views build their response dicts by hand
- Severity: Medium
- Confidence: Likely
- Category: design
- Where: `backend/credits/views.py:58-77` (`WalletView.get`), `:210-255` (`StreakView.get`, `_last_28`, `_next_bonus`), `:297-342` (`PlansView.get`); `backend/credits/serializers.py` (describe only); `backend/credits/pricing/public.py:75-96` (a second hand-built plan shape)
- Evidence:
  ```python
  rows = CreditBucket.objects.filter(user=request.user, revoked_at__isnull=True, amount_remaining__gt=0)
  ...
  "balance": sum(row.amount_remaining for row in ordered),        # WalletView: its own balance
  "balance": ledger.balance(request.user),                        # BalanceView: the ledger's
  credits = settings.weekly_streak_bonus + (settings.monthly_streak_bonus if day % milestones.MONTH == 0 else 0)
  ```
- Impact: design.md §4.26 promises that "the chip and the wallet cannot disagree" because they use "the same `Ledger` reads". They don't. `WalletView` filters the buckets and sums them itself, and `BalanceView` calls `Ledger.balance()`. If someone changes what counts as spendable (a "frozen" bucket, a dispute hold), only one of them changes. `StreakView._next_bonus` re-implements what a milestone pays, which `StreakBonuses.pay` owns. Three views assemble 10 to 30 lines of response dicts inline, while the serializers exist only for the schema, so the OpenAPI shape and the real body can drift with no test noticing. "Views parse and format, services decide" is bent here.
- Recommended fix:
  1. Add `Ledger.spendable(user) -> list[CreditBucket]` in spend order (it uses `SpendPlanner.in_order`), and define `balance()` as its sum.
  2. Add a `WalletSummary.of(user, ledger)` value object (frozen dataclass: balance, reserved, buckets, next_expiry, exempt) and a `StreakOutlook.of(user)` that includes `StreakBonuses.next_bonus(current)`.
  3. Render with the existing serializers (`WalletSerializer(summary).data`).
  4. Move the plan payload to one `PlanOffer.as_json(plan)` used by `PlansView` and `PublicPricing._plan`.
  5. Tests:
     - `tests/credits/test_views.py::test_the_wallet_and_the_chip_agree` on a wallet with a lapsed, a revoked and a held bucket. (continuation) `test_notices_view.py::TestBalance::test_it_agrees_with_the_wallet` exists, but only on a signup bucket, a live daily bucket and a hold, so it cannot see the two sums drift. Extend that test rather than adding a second one;
     - a schema test that validates each credits response against its serializer (`Serializer(data=body).is_valid()`);
     - `test_streak.py::test_the_next_bonus_is_what_the_bonus_payer_would_pay` at days 6, 27 and 55.
- Fix size: M
- Related: B2a (wallet numbers), F2f (wallet screen).

### Complexity

### B1a-013 — `TransactionWords._say` is a `match` over ledger types (the slice's most complex function, CC ≈ 18) and is not on the refactor backlog
- Severity: Low
- Confidence: Confirmed (complexity measured)
- Category: design
- Where: `backend/credits/words.py:86-122`
- Evidence: `match row.type: case Type.GRANT … case Type.REFUND …` with nested conditionals, plus `_grant` branching on `source`. Complexity C (18) in `B1a/complexity.txt`. It is the only function in the slice rated above C 11.
- Impact: A new ledger type or bucket source means editing this switch (the catch-all `return "used", f"{n}"` hides a forgotten case). It is the same smell the backlog lists for `lessons/events.py` and `reports.py`.
- Recommended fix: Make a `RowWording` per `Type` (Strategy), registered in `TransactionWords.BY_TYPE: dict[Type, RowWording]`. Add a test that every `CreditTransaction.Type` and every `CreditBucket.Source` has a wording (it fails when a member is added without one). Add the row to design.md's refactor backlog.
- Fix size: S
- Related: design.md refactor backlog (the `if kind ==` chains row).

### Errors

### B1a-017 — `CreditGate.settle` catches bare `ValueError` around the ledger calls, not only around the id parse
- Severity: Low
- Confidence: Likely
- Category: code-quality
- Where: `backend/credits/gate.py:73-84`
- Evidence: `try: hold_id = uuid.UUID(authorization.id); … self.ledger.commit(hold_id) … self.ledger.release(hold_id) … except (HoldNotFound, ValueError): logger.warning("… has no reserve here; … ignored.")`
- Impact: A `ValueError` from inside a commit or release, for example `SpendPlanner.plan` ("A spend cannot be negative") or a future validation, is logged as "no reserve here" at warning level. The caller (`settle_once`) then marks the run settled while the hold stays held. `HoldReconciler` later notices and retries (`reconcile.py:69-71`), so nothing is lost, but the real error is misreported for up to an hour.
- Recommended fix: Parse the id first, in its own `try` (`except ValueError: log and return`), and keep only `HoldNotHeld`/`HoldNotFound` around the ledger calls. Test in `test_credit_gate.py`: `test_an_unexpected_error_while_settling_is_raised_not_swallowed`, with a ledger fake whose `release` raises `ValueError`.
- Fix size: S

### Data and transactions

### B1a-005 — The hourly reserve reconciler finds each reserve's run with an unindexed JSON lookup, and the hourly audit scans the whole ledger
- Severity: Medium
- Confidence: Likely (no index on `GraphRun.payload` exists; the queries are in the code)
- Category: performance
- Where: `backend/credits/reconcile.py:47,56` (`HoldReconciler.run`, `_reconcile`); `backend/credits/audit.py:37-61` (`LedgerAudit.check_all`); `backend/lessons/models.py` (`GraphRun`: indexes and constraints, nothing on `payload`)
- Evidence:
  ```python
  for hold in CreditHold.objects.filter(status=CreditHold.Status.HELD)...:      # every live reserve
      latest = GraphRun.objects.filter(payload__authorization__id=str(hold.pk))... # payload -> 'authorization' ->> 'id', no index
  # audit: learners = every user who ever had a row; then three aggregates with user_id__in=<all of them>
  ```
- Impact: Each held reserve costs one sequential scan of `lessons_graphrun`, a table that gains several rows per lesson, test retake and quiz and is never pruned. Reserves held for days are normal (a quiz paused at its warm-up holds `quiz.create`), so every hour the tick runs N seq scans over a growing JSON table. `LedgerAudit.check_all` then builds a Python set of every learner who ever had credits and sends it back as an `IN (...)` list in three queries, aggregating the entire ledger each hour. Neither matters at launch scale. Both grow without bound, and they share one task with no time limit (B1a-006).
- Recommended fix:
  1. Store the reserve id in an indexed column: `GraphRun.authorization_id = UUIDField(null=True, db_index=True)`, written by `AuthorizationLedger.payload`. Use `AddIndexConcurrently` in a non-atomic migration, plus a backfill from `payload`. Alternatively, add a functional index on `(payload->'authorization'->>'id')` and query it with `KeyTextTransform`.
  2. Have `HoldReconciler` fetch all candidate runs in one query (`authorization_id__in=[held ids]`).
  3. In `LedgerAudit.check_all`, aggregate with one `GROUP BY user_id` per table (no `IN` list), or audit only learners with a movement since the last tick, plus a full nightly pass.
  4. Tests: `tests/credits/test_hold_reconciler.py::test_one_query_finds_the_runs_of_every_held_reserve` (`django_assert_max_num_queries`), and `test_audit.py::test_check_all_uses_a_fixed_number_of_queries`.
- Fix size: M
- Related: ST-09; B1a-006.

### B1a-016 — Fulfilling a purchase locks the shared `Plan` row too (`select_for_update` with `select_related`)
- Severity: Low
- Confidence: Likely (Django locks every joined row unless `of=` is given)
- Category: performance
- Where: `backend/credits/plans/fulfilment.py:42`
- Evidence: `PlanPurchase.objects.select_for_update().select_related("plan").get(pk=purchase.pk)`
- Impact: On PostgreSQL, `FOR UPDATE` without `OF` locks the joined `credits_plan` row. Every fulfilment of, say, Weekly Pro takes the same row lock and waits for the others, and a staff edit of that plan waits too. That breaks the stated invariant "two learners never wait for each other" (design.md §4.26 T2) for the duration of each fulfilment transaction. The same method raises a bare `ValueError` for a void purchase, where the rest of the package uses named errors.
- Recommended fix: `select_for_update(of=("self",))`, and a `PurchaseNotPending` error in `plans/errors.py`. Test: `test_plan_fulfilment.py::test_two_learners_fulfilling_the_same_plan_do_not_wait_for_each_other` (`transaction=True`, a barrier, a short `lock_timeout`).
- Fix size: S

### Celery

### B1a-006 — `credits.tick` has no time limit and no single-flight guard, and under `acks_late` it is redelivered after 10 minutes
- Severity: Medium
- Confidence: Likely
- Category: deploy / code-quality (Celery)
- Where: `backend/credits/tasks.py:6-9`; `backend/config/settings.py:143,152-153,171-172` (`CELERY_TASK_ACKS_LATE = True`, beat every 3,600 s, `visibility_timeout = FLOW_RUN_LOCK_TTL_S` = 600 s); `backend/credits/tick.py:56-82`
- Evidence: `@shared_task(name="credits.tick")` with no `time_limit`/`soft_time_limit`, no lock, and no `CELERY_TASK_TIME_LIMIT` in settings. The tick runs four whole-population passes in sequence (period sweep, expiry, reconciler, audit).
- Impact: If one tick takes longer than the broker's 600 s visibility timeout (likely with B1a-005's scans at scale, or with one slow lock wait), Redis redelivers it while the first copy is still running, so two ticks run at once. Each part is "harmless to repeat", and the parallel-tick test (test-audit G2) is now in `test_plan_tick.py`, so this is wasted load and lock contention rather than double grants. Nothing stops a hung tick either: no time limit, so a stuck DB wait holds a worker slot (of 4) indefinitely and blocks lesson runs. The correctness guarantee ("correctness never waits for it") is real, which is why this is Medium and not High.
- Recommended fix:
  1. In `credits/tasks.py`, set `@shared_task(name="credits.tick", acks_late=False, soft_time_limit=1500, time_limit=1800)` (ack early: a lost tick is retried by the next hour, by design).
  2. Wrap `HourlyTick().run()` in a Redis single-flight lock (`cache.add("credits:tick", ..., timeout=1800)`, the same idiom as `RunLock`), and return `{"skipped": "running"}` when the lock is held.
  3. Consider a global `CELERY_TASK_SOFT_TIME_LIMIT` with the flow tasks overriding it.
  4. Tests in `tests/credits/test_tick.py`: `test_a_second_tick_while_one_runs_does_nothing`, and `test_the_task_has_a_time_limit` (reads `tick.soft_time_limit`).
- Fix size: S
- Related: B1a-005; B1e/B4 (Celery settings); `payments.reconcile` likely needs the same (B1b).

### B1a-033 — The hourly tick's report drops the per-learner failures of its parts, so the task says `failed: []` while learners failed
- Severity: Low
- Confidence: Confirmed (from the code; the per-part reports carry `failures` and `TickReport` reads none of them)
- Category: code-quality (observability)
- Where: `backend/credits/tick.py:25-73` (`TickReport`, `HourlyTick.run`); the part reports `credits/expiry.py:23` (`ExpiryReport.failures`), `credits/reconcile.py:34` (`ReconcileReport.failures`), `credits/plans/activator.py:36` (`SweepReport.failures`); and the test that has to work around it, `tests/credits/test_plan_tick.py:86`
- Evidence:
  ```python
  failed: list = field(default_factory=list)   # in a frozen dataclass: only parts that raised as a whole
  ...
  released_holds=(reconciled.released_failed + reconciled.released_orphans) if reconciled else 0,
  # expired.failures, reconciled.failures, stepped.failures: never read
  ```
  ```python
  # test_plan_tick.py: the only way to see a per-learner sweep failure is to match the log text
  stepping_failed = [r.getMessage() for r in caplog.records if "Could not step the plan periods" in r.getMessage()]
  ```
- Impact: A reserve that cannot be released, or a learner whose expiry or plan period keeps failing, is logged once per hour as an exception and is otherwise invisible. The task's return value, and anything a monitor or the console builds from it, reports a clean tick. The concurrency guard test for G2 depends on the exact wording of a log message: reword it and the "neither tick fails" half of the test passes without checking anything. `failed` is a mutable `list` on a frozen dataclass.
- Recommended fix: Give `TickReport` a `stuck: dict[str, tuple]` (part name → the ids its report listed as failures), filled from the three part reports, and log one `logger.error` summary line when it is not empty. Make `failed` a `tuple`. Keep `as_dict()` as it is (`test_the_tasks_answer_keeps_its_shape` pins it), or add a `stuck` count to it on purpose and update that test. Change `test_plan_tick.py::test_two_ticks_at_the_same_moment_start_the_period_once` to assert `report.stuck == {}` for both reports instead of matching log text. Add `test_tick.py::test_a_reserve_that_cannot_be_released_is_reported_by_the_tick` (a `Flaky` gate, as in `test_hold_reconciler.py`).
- Fix size: S
- Related: B1a-006; test-audit G2.

### LLM layer

Not applicable to this slice: `runner.py` only streams graphs, and B1c covers the gateway. The runner's error text is B1a-008.

### Tests

### B1a-024 — The metering seam's races are only tested one call after another: no real-thread test for `settle_once`, a Stop at the completion point, the reconciler against the runner, or a double Repair
- Severity: Medium
- Confidence: Likely (the lock exists in the code; no test in the repository runs it from two threads)
- Category: test-gap
- Where:
  - `backend/lessons/metering.py:235-246` (`AuthorizationLedger.settle_once`, the run row lock) and its callers: `AuthorizationSettlement.on_finished` / `on_stopped` (from the runner and from `LessonService.cancel`), `HoldReconciler` (`credits/reconcile.py`), `ActionMetering.settle_open` (delete) and `ask_again` (Retry);
  - `backend/credits/earning/repair.py` (`StreakRepairService.repair`);
  - the tests, all sequential: `tests/lessons/test_metering.py`, `test_action_gate.py`, `tests/credits/test_gate_call_sites.py`, `test_hold_reconciler.py`, `test_streak_repair.py`.
- Evidence:
  ```python
  def settle_once(self, run_id, outcome, settle) -> bool:
      with transaction.atomic():
          run = GraphRun.objects.select_for_update().get(pk=run_id)   # the whole guard
          stored = self.read(run)
          if stored is None or stored.settled is not None:
              return False
          settle(stored.authorization, outcome)
  ```
  `grep -rl "Barrier\|threading" tests/` finds real-thread tests only for the ledger, the plan tick, the price book, payments, follow-ups and one graph node. The metering tests call the two sides in turn, for example `test_a_failed_run_settles_failed_and_a_run_that_was_stopped_settles_cancelled_once` calls `cancel` and then `on_stopped`. The ledger's own concurrency test explains why that cannot catch a lost lock: "A single-threaded test cannot tell a lock from no lock".
- Impact: Retry decides what to charge from the run's `settled` mark (`ask_again`, and `RetryQuote.of` in B1a-002): a run marked `failed` or `cancelled` is asked again as a resume. Suppose the row lock or the re-read regresses, and a Stop lands just as the run reaches its completion point (or the hourly reconciler meets the runner). One side commits the hold. The other side's `release` raises `HoldNotHeld`, which `CreditGate.settle` logs and swallows (B1a-017), and then it marks the run `failed`. The learner's next Retry takes the credits a second time for work already paid for. Every test in the suite would still pass. Two Repair clicks at once, and two `authorize` calls for one subject with different client keys, are in the same position: the ledger's partial unique index is tested concurrently, but the `409 action_in_progress` mapping through `ActionMetering` is not. Early warning 7 (the flaky `credits.spec.ts` around `POST /lessons` and the completion-point settle) points at this layer. B2a owns that investigation.
- Recommended fix: add `tests/lessons/test_metering_concurrency.py` (`django_db(transaction=True)`, `support.threads.together`, `CreditGate(ledger=Ledger(clock=FakeClock()))`). Each case loops about 10 times inside the test, so that an interleaving is actually hit. Use cases:
  1. `on_finished` (run at its completion point) and `on_stopped` at once. Exactly one of commit or release happened, and the run's `settled` agrees with the hold: `committed` with `succeeded`, `released` with `failed` or `cancelled`. A following `ask_again` charges only if the hold was released.
  2. `on_stopped` of a failed run and `HoldReconciler().run()` at once: one `release` row, and `settled == "failed"`.
  3. `StreakRepairService.repair` twice at once: one `repair` row and one repaired day; the other call gets `NothingToRepair`.
  4. `ActionMetering.authorize(LESSON_CREATE, subject)` twice at once with different `client_key`s: one hold; the other gets `409 action_in_progress`.

  Fail-without proof, in a worktree: replace `select_for_update()` in `settle_once` with a plain `get()`, and case 1 fails.
- Fix size: M
- Related: B1a-002, B1a-017; ST-05, ST-06, ST-07; early warning 7; test-audit §6 F (G1 and G2 were the same kind of gap one layer down, closed with the same technique).

### B1a-021 — Small test-quality issues: a misleading "default" test, two tests with no assertion, and collaborators patched rather than injected
- Severity: Low
- Confidence: Confirmed
- Category: test-gap
- Where:
  - `tests/lessons/test_activity.py:61-65` (`test_the_default_is_the_one_the_setting_names_and_it_does_nothing`), and (continuation) the same "default" that is really the autouse pin in:
    - `tests/lessons/test_metering.py:171-173` (`TestSetting::test_the_default_gate_is_the_open_one`; the production default has been `CreditGate` since 10.9), with the stale header line "The default gate must leave the app exactly as it was" (`:7`);
    - `tests/credits/test_gate_records_activity.py:119-124` (`test_with_the_default_sink_nothing_is_reported`);
    - `tests/credits/test_earning_through_the_services.py:259-269` (`test_with_the_default_sink_none_of_it_earns_anything`). These two test real behaviour (a gate with no sink given), but their names promise the default, which is `CreditsActivitySink`. Rename them to "with the do-nothing sink";
  - `tests/credits/test_plan_fulfilment.py:251-254` (`test_one_learners_queue_does_not_count_for_another`);
  - `tests/lessons/test_runner.py:781-782` (`test_refreshing_a_lock_that_expired_is_harmless`);
  - `tests/credits/test_activity_sink.py:262-274` (patches `sink.daily.grant_for`);
  - `tests/lessons/test_runner.py:712-760` (patches `django.utils.timezone.now`).
- Evidence:
  - The "default" test asserts `settings.ACTIVITY_SINK == "lessons.activity.NullActivity"`, which is the autouse pin from `support/credits_fixtures.py`. The real default has been `CreditsActivitySink` since 10.9, and that is tested in `credits/test_switch_on.py::TestTheDefaults`. test-audit §6 A flagged the same pattern in `tests/config/test_credits_settings.py` but not this one.
  - The two tests have no assertion of their own (they pass if nothing raises).
  - `GraphRunRecorder` has no clock, so the timing tests patch the framework's `timezone.now`.
- Impact: The default test's name states a rule that has not been true since 10.9, so a reader trusts the wrong thing. The no-assert tests would pass on a change that, for example, silently returns a different learner's purchase. Patching `timezone.now` couples the tests to where the runner gets its time.
- Recommended fix:
  - Rename the default test to `test_the_root_fixture_pins_the_do_nothing_sink` (or delete it, since `test_switch_on.py` covers the pin).
  - Assert the returned purchase and periods in the queue test, and assert the key is still absent in the lock test.
  - Inject a `Clock` into `GraphRunRecorder(clock=...)` (credits' `Clock` port, or a `core` one) and pass a `FakeClock` instead of patching `timezone.now`.
  - Construct `CreditsActivitySink(daily=RaisingDaily())` rather than patching.
- Fix size: S
- Related: docs/process/test-audit.md §6 A (not repeated here).

### B1a-025 — The pricing matrix copies by hand the hints several services send, and no fast test prices those service paths
- Severity: Low
- Confidence: Likely
- Category: test-gap
- Where:
  - `tests/support/pricing_matrix.py:1-5`. The docstring says the matrix is "built from the hints the services really send (`size_of` of the real services where there is one)". Only `LessonService.size_of`, `MaterialService.size_of` and `FollowupService.size_of` are used.
  - Hand-written copies: `quiz_size()` (:27-28) of `quizzes/services.py:98-104`; the `quiz.retake` rows (:97-98) of `quizzes/services.py:190`; the sheets-only `continue_size(...)` rows (:60-73) of `lessons/services.py:364-370`; the `sheet.generate` rows (:79-84) of `lessons/services.py:491`; the `test.retake` rows of `lessons/attempts.py:200`.
- Evidence:
  - Every test runs on `OpenGate` (the autouse pin), which never prices a size. The real service sizes reach `PriceRules` only in tests that use `credits_on`.
  - `grep -rln credits_on tests/` lists no `tests/quizzes/` file.
  - `test_gate_call_sites.py` prices a topic quiz (create and retake) and an ungrounded extra sheet. It never prices a quiz from lessons, a calibration quiz, a retake of a lessons quiz, a sheets-only Quick check, or a sheet grounded on the lesson.
  - `test_action_gate.py` pins some of the same dicts on the service side, so a coordinated edit of a service and its test leaves the matrix behind.
- Impact: The hint reader is strict: an unknown or missing hint is `UnknownHints`. If a hint is renamed in `QuickQuizService` or `QuizService.submit` and the matching service test is updated, the fast suite stays green, while production answers 400 (or 503) on every quiz from lessons, calibration quiz or sheets-only Quick check. A drift is always loud, never a wrong price. `quizzes.spec.ts` in the full e2e run would probably catch it before a merge to `main`, but e2e is not in CI and is not run per commit.
- Recommended fix:
  - Give each metered call site a public size builder, and use it in the service and in the matrix: `QuickQuizService.size_of(config, source_type, sources)`, `QuizAttemptService.retake_size(quiz)`, `QuizService.continue_size(lesson, route)`, `MaterialService.extra_size(lesson, kinds)` and `AttemptService.retake_size(number)`.
  - Add a parametrised credits-on test, `test_gate_call_sites.py::test_each_way_into_a_quiz_or_sheet_is_charged_its_matrix_price`, covering a quiz from lessons, a calibration quiz, a retake of a lessons quiz, a one-sheet and a two-sheet sheets-only Quick check, and a grounded extra sheet. It asserts the live hold's amount.
  - Fail-without proof: rename `source_type` in `QuickQuizService.create` only; the new test fails with a 400.
- Fix size: S
- Related: PR-07, PR-08, PR-09, PR-10, PR-15, PR-16; B1a-015.

### B1a-026 — The lapsed-bucket erasure test's ledger audit lives inside a comment and never runs
- Severity: Low
- Confidence: Confirmed
- Category: test-gap
- Where: `tests/credits/test_account_erasure.py:330-338` (`TestTheMoney::test_the_forfeit_equals_the_balance_even_with_a_lapsed_bucket`), as written in commit `78732a4`
- Evidence:
  ```python
  assert (
      report.forfeited == 35 and ledger.balance(user) == 0
  )  # 30 that never lapse, 5 given back to a refund bucket and LedgerAudit().check(user).ok
  ```
- Impact: This is the one erasure case that writes an `expire` row, makes a refund bucket and then forfeits, and its books are never audited. The sibling `test_the_ledger_still_equals_the_buckets_and_no_row_was_edited` audits only the case with no lapse. A bug that forfeits the right total but leaves a bucket out of step with the rows would pass. The shape (a code-like clause in a trailing comment after a wrapped `assert`) is what an automatic re-wrap produces. A scan of the slice found no other case (`grep -nE "#.*(\(\)|==|\.ok\b)"`).
- Recommended fix: `assert report.forfeited == 35 and ledger.balance(user) == 0  # 30 that never lapse, 5 refunded to a refund bucket`, then `assert LedgerAudit().check(user).ok` on its own line. The fail-without proof is in a worktree: break `Ledger.forfeit` so it skips the refund bucket's allocation; today's test passes, and the fixed one fails.
- Fix size: S
- Related: RT-04; B1a-010 (the re-wrap).

### B1a-027 — `test_switch_on.py`'s "the defaults" test reads the environment-resolved settings, so a developer's `.env` can fail it
- Severity: Low
- Confidence: Likely
- Category: test-gap
- Where: `tests/credits/test_switch_on.py:46-50` (`TestTheDefaults::test_the_gate_is_the_credit_gate_and_the_sink_earns_credits`); `backend/config/settings.py:179,183` (`env("ACTION_GATE", default=...)`, `env("ACTIVITY_SINK", default=...)`); `.env.example:294,301` (both documented as overrides)
- Evidence: `module = importlib.import_module("config.settings"); assert module.ACTION_GATE == "credits.gate.CreditGate"`. The value is whatever the environment, or the root `.env` that settings reads on the host, says.
- Impact: A developer who switches the open gate on locally, which `.env.example` invites, gets a red test about a default that did not change. CI is green, because it has no `.env`. This is the environment dependence of brief early warning 8, in a money switch test. The test also cannot tell a changed default from a changed environment.
- Recommended fix: Name the defaults once, as `credits.switch.Defaults.GATE` and `Defaults.SINK` (class constants), and use them in `settings.py` (`env("ACTION_GATE", default=Defaults.GATE)`). The test then asserts the constants, plus `ACTION_GATE` and `ACTIVITY_SINK` only when the variables are unset (`monkeypatch.delenv` and a fresh `environ.Env` read of that one key). An alternative with no new class is to read the `default=` literal of those two `env(...)` calls with `ast`, as `TestEveryRunStarterIsClassified` reads the services.
- Fix size: S
- Related: brief early warning 8; B2e (the CI-like environment run).

### B1a-028 — Weak, tautological or vacuous assertions in money tests
- Severity: Low
- Confidence: Confirmed
- Category: test-gap
- Where and why each one cannot fail as its name promises:
  - `tests/credits/test_admin.py:111-112`: `assert "8" in page  # 10 granted, 2 held`. Any admin page contains an "8" (the CSRF token, ids, `2026-11-…`), so a wrong balance passes.
  - `tests/credits/test_tick.py:131`: `and clock.now() > clock.now() - timedelta(seconds=1)` is always true.
  - `tests/credits/test_plan_pricing.py:114-115`: `test_the_terms_are_made_from_a_plan_row_and_know_whether_they_are_one_time` asserts flags of the constants the test module built. `TestTermsOfAPlanRow` is the real test.
  - `tests/credits/test_plan_price_change.py:95-101`: `test_a_lesson_earns_these_rupees_on_each_plan` does arithmetic on the test's own `NEW` and `CREDITS` dicts and calls no code.
  - `tests/credits/test_streak.py:126-135`: `len(newly) * 10 == pays` and `daily + bonuses == 78` multiply by a 10 the test assumes. The real amounts come from the settings and are covered in `test_activity_sink.py`, so these are counting tests named as money tests.
  - `tests/credits/test_ledger_invariant.py:181-188`: `test_a_hold_settled_twice_the_other_way_is_always_refused` loops over the settled holds of an 80-step walk and asserts nothing about there being any. If the walk's weights change, it passes vacuously.
  - `tests/credits/test_period_activator.py:156-162`: `test_a_wallet_with_no_plan_is_not_slowed_by_a_query_per_period` has no periods, so it cannot see a per-period query, and its bound (12) is loose.
  - `tests/credits/test_plan_fulfilment.py:368-373`: `…credits_come_from_the_plan_table_when_each_period_starts` edits the plan before buying. The name claims the price is read at period start, which the test does not show (a period's credits are fixed when it is bought).
  - `tests/credits/test_signup_grant.py:203` pins the copy "1 active accounts were skipped…", an agreement bug of B1a-012's hand-rolled plurals.
- Impact: Each one is small, but they sit on balances, prices and the ledger invariant, where a reader trusts a green test most.
- Recommended fix:
  - `test_admin.py`: assert the rendered field, for example `'<div class="readonly">8</div>' in page` or the admin's `context["adminform"]`.
  - Drop the tautology in `test_tick.py`.
  - Delete the two self-referential tests, or make them call `PurchaseDesk.terms_of` and `PublicPricing`.
  - In `test_streak.py`, compute the money with `StreakBonuses` and `CreditSettings`.
  - Add `assert {"committed", "released"} <= {h.status for h in …}` before the loop in `test_ledger_invariant.py`.
  - Give the query test three queued periods and `django_assert_num_queries` equal to the no-plan count.
  - Rename the fulfilment test, or edit the plan between purchase and period start and assert the credits stored at purchase.
  - Fix the plural with B1a-012 and update the string.
- Fix size: S
- Related: B1a-012, B1a-021.

### B1a-029 — Test helpers copied between files, including a positional `ActionContext(...)` that would silently swap fields
- Severity: Low
- Confidence: Confirmed
- Category: code-quality (test duplication)
- Where:
  - `together()` is in `tests/credits/test_ledger_concurrency.py:38-52`, a verbatim copy of `tests/support/threads.py:together`. `test_plan_tick.py:65-93` and `test_price_book.py:123-151` hand-roll threads and a barrier with `t.join(30)` and never check `is_alive()`, so a hung thread surfaces as an unrelated assertion and leaves a connection open.
  - A `Silent` publisher class in six files: `test_gate_call_sites.py`, `test_earning_through_the_services.py`, `test_switch_on.py`, `test_account_erasure.py`, `test_account_erasure_traces.py` and `tests/lessons/test_action_gate.py`.
  - Quick-check setup and answers copied four times: `waiting_quiz`/`answers` in `test_gate_call_sites.py`, `make_quiz`/`answers_for` in `test_action_gate.py`, `make_checks`/`answers_for` in `test_activity.py`, `TestAQuickCheck.waiting` in `test_earning_through_the_services.py`.
  - `pause`/`paused` in three files.
  - The `buy` fixture in four (`test_period_activator.py`, `test_plan_tick.py`, `test_plan_fulfilment.py`, `test_plans_view.py`).
  - `real`/`in_days` in `test_views.py` and `test_notices_view.py`.
  - The reserve made with seven positional arguments, `ActionContext(user, CREATE, CHECK, subject, key, False, CompletionPoints.of(...))`, in `test_hold_reconciler.py:66-68,144-146,216-218`, `test_tick.py:62-64`, `test_gate_records_activity.py:56-58,99-101` and `test_quote_equals_gate.py:41,72`.
  - In `test_ledger.py`: `__import__("uuid").uuid4()` in 9 places, function-local `import uuid` in 8, and an import kept only "to document" (`BucketAllocation  # noqa: F401`).
- Impact: The copies drift. One of them already has (`test_plan_tick` and `test_price_book` lack `together`'s per-thread `connections.close_all()` and exception capture). If someone reorders `ActionContext`'s fields (`key` and `resume` are a `str` and a `bool`, so nothing complains), seven tests start building different reserves while still passing or failing for the wrong reason.
- Recommended fix:
  - Use `support.threads.together` everywhere, and give it a `timeout` that fails loudly.
  - Move `Silent`, `pause` and `buy` into `tests/support/` (for example `support/runs.py` and `support/credits_fixtures.py`).
  - Put one `support/checks.py` (`waiting_quiz(lesson, kind)`, `answers_for(quiz, right)`) in the lessons and credits tests.
  - Add `support/reserves.py: reserve(gate, user, action, size, subject=None, key=None)`, which builds `ActionContext` with keywords.
  - In `test_ledger.py`, import `uuid` once and drop the `noqa` import.
  - This is a behaviour-neutral refactor: the tests' assertions do not change.
- Fix size: S

### B1a-030 — `test_period_activator.py` drives the ledger's private `_Books` and `Ledger._new_bucket` directly, outside the wallet lock
- Severity: Low
- Confidence: Confirmed
- Category: test-gap / design
- Where: `tests/credits/test_period_activator.py:36,104-135` (`TestStartDueItself`, the G7 gap test)
- Evidence: `books = _Books(user.pk, clock.now(), ledger.balance(user), None); PeriodActivator().start_due(books, Ledger._new_bucket)` runs inside a plain `transaction.atomic()`, with no wallet row and no lock.
- Impact: The G7 test proves `start_due` against a state the production code never creates (the books without `Ledger._locked`). It therefore cannot catch a change that relies on the lock, and it hard-wires the private coupling that B1a-001 says to remove. That refactor cannot keep this test "unchanged", as a refactor commit must.
- Recommended fix: With B1a-001, test `start_due` through the `PeriodBooks` Protocol with a recording fake (it asserts the grant goes through `grant_bucket` with key `period:<id>` and the period's end as expiry). Keep one integration case through `ledger.activate_periods(user)`. Until then, at least run the two calls under `ledger.exclusive(user)`.
- Fix size: S
- Related: B1a-001; test-audit G7.

### B1a-031 — Test headers and tests out of step (the testing contract's "each use case has a test and each test belongs to a use case")
- Severity: Low
- Confidence: Confirmed
- Category: test-gap
- Where:
  - `tests/credits/test_audit.py:12-13`: the use case "a ledger row that is missing from the buckets' story (a row with no bucket change) is a break" has no test. The raw-SQL row in `test_a_last_row_whose_running_balance_is_not_the_sum_is_a_break` has amount 0 and tests only the running balance.
  - `tests/lessons/test_runner.py:26-27`: "…never both for one run". The cancel path, the one where the two could both fire, is not tested with `RecordingEffects`; only paused, ended and failed are (`:798-832`).
  - `tests/lessons/test_run_subject.py:4-9`: the Why says the port must not drift from `Lesson` or `QuickQuiz`, but only `Lesson` is checked against `RunSubject` (`TestPort`).
  - `tests/credits/test_tick.py:12`: the header omits the period part of the tick (it is in `test_plan_tick.py`; say so).
  - Tests with no use case: `test_gate_records_activity.py::test_an_exempt_learners_success_is_reported_too` and `test_signup_grant.py::TestTheBackfill::test_staff_get_the_credits_too`.
  - The stale "default" header lines are listed in B1a-021; the broken header wrapping is in B1a-010.
- Impact: The headers are how this team navigates its tests. A listed rule with no test reads as covered, and the audit-break case and the cancel-path case are both money rules.
- Recommended fix:
  - Add `test_a_row_with_no_bucket_change_is_a_break` (a raw `debit` row of −3 with no bucket change: `ledger_sum != bucket_sum`).
  - Add `test_a_run_that_was_stopped_is_reported_stopped_once_and_not_finished` (the `cancel_while_generating` script with `RecordingEffects`: `[("stopped", …)]`).
  - Add `assert isinstance(quiz, RunSubject)` in `TestPort`.
  - Add the two missing use-case lines and the period note to the headers.
- Fix size: S
- Related: B1a-010, B1a-021, B1a-024.

### B1a-032 — The guard that every run starter is classified scans a hard-coded list of five files
- Severity: Low
- Confidence: Confirmed
- Category: test-gap (hardening)
- Where: `tests/lessons/test_metering.py:353-377` (`TestEveryRunStarterIsClassified.SERVICES`)
- Evidence: `SERVICES = (services.__file__, attempts.__file__, followups.__file__, quiz_services.__file__, quiz_attempts.__file__)`. It looks for `.dispatch(` calls in top-level class methods of those files only. Today all 15 `dispatcher.dispatch(run)` calls are in those five files (`grep -rn "\.dispatch(" backend`).
- Impact: This is the guard behind "an unclassified costly entry point fails a test" (listed under What's good). A new module that starts runs (a console re-run, a new app, a sheet service split out of `lessons/services.py`) is never scanned, so it can start paid model work without asking the gate, and the guard stays green.
- Recommended fix: Walk every `backend/**/*.py` outside `migrations/` and `tests/`, collect the methods that call `.dispatch(` on anything named `dispatcher` (or that construct `RunDispatcher`), and keep the RunDispatcher exclusion. Add a test that a throwaway module with a dispatching class is found (write it to `tmp_path` and point the scanner at that directory).
- Fix size: S
- Related: ST-01; design.md §4.26 (`RunStarters`).

### Hygiene

### B1a-009 — Idempotency-key formats are a cross-module contract with no owner
- Severity: Low
- Confidence: Confirmed
- Category: design
- Where:
  - `credits/earning/daily.py:22` (`daily:{user}:{day}`);
  - `earning/bonuses.py:28,37` (`streak:{user}:{run}:{n}:{kind}`, also read back with `idempotency_key__startswith`);
  - `earning/repair.py:87` (`repair:{user}:{day}`);
  - `earning/signup.py:30,40` (`signup:{user}`, read back by prefix);
  - `plans/fulfilment.py:56` (`purchase:{id}`);
  - `plans/activator.py:65` (`period:{id}`);
  - `ledger.py:162,166,368` (`commit:`, `release:`, `expire:`);
  - `erasure.py:275` (`forfeit:`);
  - `admin.py:86` (`admin:`);
  - `console/services/wallets.py:62` (`console:`);
  - `lessons/metering.py:266-270` (`{action}:{subject}[:resumeN][:client]`);
  - `credits/gate.py:96` (`#n`).
- Impact: Several key formats are parsed back elsewhere (by prefix), and a collision between two writers raises `KeyReused` or silently returns another movement. The `place_hold` "key reused for something else" case is already a roadmap test gap. With no single list of key formats, a new writer can't check for clashes.
- Recommended fix: Add `credits/keys.py: LedgerKeys` with one classmethod per format (`daily(user, day)`, `streak_prefix(user, run_start)`, …) and a docstring table, and use it everywhere. Add a test that every format is distinct and that no format is a prefix of another (for example `signup:` against a future `signup_bonus:`).
- Fix size: S
- Related: roadmap "Test speed" gap (`credits/ledger.py` hold key reused).

### B1a-010 — Stale comments and docstrings contradict the code, and many docstrings are broken mid-sentence by a bad re-wrap
- Severity: Low
- Confidence: Confirmed
- Category: code-quality
- Where (stale):
  - `credits/__init__.py:3-4` ("Phase 10.1 is the ledger only … Nothing calls it yet");
  - `credits/activity.py:11` ("Not switched on yet: `ACTIVITY_SINK` stays on the do-nothing sink");
  - `credits/reconcile.py:10` ("Not scheduled yet");
  - `credits/errors.py:1-2` ("nothing calls the ledger from a view yet": `StreakRepairView` and the admin do);
  - `lessons/metering.py:6` ("The default gate (`OpenGate`)");
  - `lessons/activity.py:5` ("The default sink (`NullActivity`)");
  - `lessons/metering.py:171` (`ActionRefused`: "Its status is a placeholder");
  - `lessons/subjects.py:1` ("Today that is always a `Lesson`; a quick quiz joins in phase 9.6");
  - `credits/models.py:388` ("and later the console").

  Where (broken wrapping, sentences split across lines with a dangling line): `credits/models.py:138-141,188-192,227-230,263-265,295-297,344-348`, `pricing/{__init__,book,hints,rules,journey}.py`, `plans/*.py`, `earning/*.py`, `tick.py:1-11`, `gate.py:1-16`, `notices.py`, `words.py:3-7`, `exempt.py`, `erasure.py:3-15`, `admin.py:3-8,79-81,120-122,233-235`, `forms.py:42-44`, `refusals.py:1-3`, and the headers of several test files (for example `tests/credits/test_credit_gate.py:4-6,23-25`, `test_gate_call_sites.py:1-27`, `support/credits_fixtures.py:65-66`).
- Impact: A reviewer or agent who trusts the docstrings concludes that credits are off. The product brief already had to warn every stage about this (early warning 9). The broken wrapping makes the module docs, which are the main design narrative, harder to read, and it looks like a bulk re-wrap, which CLAUDE.md forbids.
- Recommended fix: Fix by hand in one `docs:`/`refactor:` commit, touching only comments. Update the module docstrings to the 10.9 state. Include this list in the single "outdated docs" Low finding the brief prescribes (DOC-01).
- Fix size: S
- Related: brief §3.17 DOC-01 and early warning 9 (the Checkpoint 2 instruction: one Low finding for outdated docs; this is the code-comment half of it).

### B1a-012 — A module-level logic function, `refusals.credits_word`, is used in five places, and pluralisation is re-done in the commands
- Severity: Low
- Confidence: Confirmed
- Category: design
- Where: `backend/credits/refusals.py:10-11`, imported by `credits/words.py:16`, `credits/notices.py:19` and `credits/management/commands/erase_account.py:11`, and used in `refusals.py:21`; hand-rolled plurals in `credits_audit.py:27-28` and `grant_signup_credits.py:19`
- Impact: CLAUDE.md says "No new module-level functions holding logic", and the refactor backlog lists the same kind of helpers (`plural`, `money`). A learner-facing word sits in the refusals module, and other modules import the refusals module just to get a plural.
- Recommended fix: Move it to `credits/wording.py: CreditsWord.of(count)` (or a shared `core` `Plural`), import that, and add the row to design.md's refactor backlog. The existing tests keep passing. Add one test for 0, 1 and 2.
- Fix size: S

### B1a-014 — Small rules duplicated across classes: whole-number checks, enum values written as literals, the 7/28-day constants, and hint vocabularies
- Severity: Low
- Confidence: Confirmed
- Category: code-quality (duplication)
- Where:
  - Whole-number checks: `credits/ledger.py:207,416-419` (`adjust`, `_whole`); `pricing/book.py:67`; `pricing/hints.py:48`; `plans/pricing.py:50-52`.
  - Literal source and type strings where the enums exist: `earning/daily.py:20` (`"daily"`), `earning/signup.py:33` (`"signup"`), `plans/fulfilment.py:56` (`"purchase"`), `earning/repair.py:87` (`type="repair"`), `earning/bonuses.py:16`, `admin.py:132` (`source="admin"`).
  - 7 and 28 declared twice: `earning/streak.py:58,87` (`StreakMilestones.WEEK, MONTH` and `RepairPolicy.WEEK_DAYS, MONTH_DAYS`).
  - Hint vocabularies re-declared: `pricing/public.py:21` (`QUIZ_LEVEL_MODES` duplicates the tuple in `QuizCreatePrice.keys`), `pricing/journey.py:37-39` (`"diagnostic"`, `"sheets_only"`), and inline tuples in `pricing/rules.py:68-72,100-104`.
- Impact: Each copy is small and each is tested, but they drift independently. For example, a new level mode added to `QuizCreatePrice` would be missing from the public price range without anyone noticing.
- Recommended fix:
  - One `WholeCredits.check(value, minimum)` used by all five sites.
  - Use `CreditBucket.Source.*` and `CreditTransaction.Type.*` everywhere.
  - One `Calendar` (or the `StreakMilestones` constants) shared by `RepairPolicy`.
  - Hint vocabularies as class constants on the rules (`QuizCreatePrice.LEVEL_MODES`), imported by `public.py` and `journey.py`.
  - Behaviour-neutral, so the existing tests are the guard.
- Fix size: S

### B1a-015 — `JourneyQuote._later` decides the second stage with an `if action !=` branch and hard-codes the continue hints
- Severity: Low
- Confidence: Likely
- Category: design
- Where: `backend/credits/pricing/journey.py:33-40`
- Evidence: `if action != MeteredAction.LESSON_CREATE: return PriceQuote()` … `after = {"choice": "lesson"} if facts.intent == "lesson" else {"choice": "sheets_only", "sheets": facts.sheets}`
- Impact: The "what follows" of a staged action lives outside the action's `PriceRule`, against the Template Method and registry design of `pricing/rules.py` ("a new action is a new rule and a line, never an `if` somewhere else"). It also duplicates how `QuizService.submit` and `MaterialService.choose` build the `lesson.continue` size. If those services ever send `perfect`, `intent` or `grounding` hints that change the price, the "later" figure on the new-lesson screen diverges from the later charge. `test_quote_equals_gate.py` covers the matrix today.
- Recommended fix: Add `PriceRule.later(size) -> tuple[MeteredAction, dict] | None` (default None), implemented by `LessonCreatePrice`. `JourneyQuote` calls it with no branch. Better still, have the lesson services build the continue size through the same helper. Add a test that `JourneyQuote` for each create size equals the gate's later `lesson.continue` charge in `test_gate_call_sites.py::test_the_whole_journey_of_a_lesson_charges_three_then_seven` (extended to the sheets-only rows).
- Fix size: S

### B1a-018 — Dependency-injection gaps and settings sprawl: untyped collaborators, constructors that build their own, and `CreditSettings.load()` in 15 places
- Severity: Low
- Confidence: Confirmed
- Category: design
- Where:
  - Untyped collaborators: `credits/reconcile.py:38` (`gate=None`, no type); `credits/tick.py:46-48` (`expiry=None, reconciler=None, periods=None`); `plans/activator.py:50` (`books, new_bucket`); `plans/activator.py:74` (`sweep(self, ledger)`).
  - Constructors that build their own: `credits/quotes.py:18` (`QuoteAnswer.of` builds `ExemptPolicy()`); `lessons/runner.py:51-97` (`GraphRunRecorder` uses `timezone.now()`); `lessons/metering.py:256-260,332-336` (two copies of the lazy-gate property). (continuation) The credits views build `Ledger()` on the system clock. Every view test (`test_views.py`, `test_notices_view.py`, `test_plans_view.py`, `test_streak_repair.py::TestTheEndpoints`, `test_period_activator.py::TestReadingStartsWhatIsDue`) therefore works around `datetime.now(UTC)` and rewrites stored timestamps instead of moving a `FakeClock`. That is not flaky today, because the default zone, Asia/Kolkata, has no daylight saving, and test-audit §6 E chose to watch the wall clock rather than act. It is still the same injection gap.
  - `CreditSettings.load()`, a `get_or_create` query per call: `ledger.py:148,344`, `earning/daily.py:15`, `earning/bonuses.py:26`, `earning/repair.py:68`, `earning/signup.py:33`, `plans/desk.py:40`, `plans/fulfilment.py:54`, `notices.py:141`, `views.py:252,299`, `forms.py:73`, `pricing/public.py:46`.
- Impact: Fakes can't be type-checked against the real collaborators (no mypy is configured). Some objects can't be fully injected (`QuoteAnswer`, `GraphRunRecorder`), which is why the tests patch. One request can read `CreditSettings` several times (for example, a repair reads it in `outlook`, and the debit's `_locked` reads it again through `place_hold`'s path), and a settings row created on first read inside a movement's transaction is created under the wallet lock.
- Recommended fix:
  - Add `Protocol` types (`HoldSettler`, `PeriodSweeper`, `ExpiryPass`) to these parameters.
  - Inject `ExemptPolicy` into `QuoteAnswer` (make it an instance) and a `Clock` into `GraphRunRecorder`.
  - Factor the lazy-gate property into one `GateHolder` mixin or a shared function-object.
  - Give the services that read settings a `settings: Callable[[], CreditSettings] = CreditSettings.load` parameter, cached per request, or cache `CreditSettings.load()` like `PriceBook`, cleared by the existing `post_save` receiver.
  - Optionally configure mypy for `credits/` and `lessons/metering.py`.
- Fix size: M

### B1a-019 — The wallet admin's changelist does two queries per row
- Severity: Low
- Confidence: Likely
- Category: performance
- Where: `backend/credits/admin.py:167,181-187` (`WalletAdmin.balance`, `reserved`)
- Impact: The changelist runs `Ledger().balance(...)` and `Ledger().reserved(...)` for every wallet on the page: 200 extra aggregate queries at 100 rows. It is staff-only and paginated, so it is slow rather than dangerous.
- Recommended fix: Annotate the queryset in `get_queryset` with `Subquery` sums of live buckets and held holds (the same filters as `Ledger.balance`/`reserved`, ideally exposed by `Ledger` as queryset expressions). Test: `django_assert_max_num_queries` on the changelist in `tests/credits/test_admin.py`.
- Fix size: S

### B1a-020 — The same `_learner` lookup is copied in two management commands, with an over-broad `except Exception`
- Severity: Low
- Confidence: Confirmed
- Category: code-quality
- Where: `backend/credits/management/commands/credits_audit.py:31-41`, `erase_account.py:58-68`
- Evidence: `try: found = User.objects.filter(pk=who).first()` / `except Exception:  # not a valid id`
- Impact: The copies drift, and the bare `Exception` hides a database outage as "No learner".
- Recommended fix: Add `accounts` `UserLookup.by_email_or_id(who)` (or `User.objects.find(who)`), catching `ValidationError`/`ValueError` only. Test both commands with a malformed id and with an email.
- Fix size: S

### B1a-011 — Info (decision already made): two sources for the repair price, and an unused repair window
- Severity: Info
- Confidence: Confirmed
- Category: design
- Where: `backend/credits/models.py:404-405` (`CreditSettings.repair_cost`, `repair_window_hours`); `backend/credits/pricing/seed.py:31` (`streak.repair`); `backend/credits/earning/repair.py:75`
- Impact: The behaviour (a staff edit that does nothing) is B2a's Medium, settled on 2026-11-21 (PR-19, SK-01). From the design side, the fix should make the repair a priced action like any other. That means a `StreakRepairPrice` rule read through `PriceBook.credits("streak.repair")`, so the repair cost goes through the same versioned table as every other price, not another settings field. Then drop both settings columns in one migration (and from `console/serializers_credits.py`).
- Recommended fix: As above. Test `test_streak_repair.py::test_the_repair_costs_the_live_price`. Revise `streak.repair` to 2 and assert that a debit of 2 is taken and that `/credits/streak` reports `cost: 2`. (continuation) Two tests pin the setting that is to be removed, and they go in the same change. `test_streak_repair.py::TestPaying::test_the_cost_is_a_setting` (`:272-282`, `repair_cost: 3`) becomes the live-price test above. `test_models.py::TestSettings::test_they_are_a_singleton_with_the_specs_amounts` (`:206-211`) asserts the `repair_cost` and `repair_window_hours` defaults.
- Fix size: S
- Related: PR-19, SK-01 (B2a owns the finding); early warning 3.

### B1a-022 — Info: linters and complexity
- Severity: Info
- Confidence: Confirmed
- Category: code-quality
- Where: the slice
- Evidence:
  - `ruff check` over all slice source and tests: **All checks passed (0 issues)**, with rules E, F, I, UP, B and DJ at line length 120.
  - mypy is not configured in `pyproject.toml`.
  - radon could not be fetched (no network), so `docs/audit/2026-11-21/B1a/complexity.txt` uses a stdlib McCabe approximation. Two functions are rated C: `TransactionWords._say` (18) and `Ledger.place_hold` (11). None is D or worse. No file exceeds 450 lines; the largest are `credits/models.py` (447), `ledger.py` (423) and `metering.py` (385).
- Impact: none. The code is small-function and flat. The one hotspot is B1a-013.
- Recommended fix: none needed. Consider mypy for the money modules (B1a-018).
- Fix size: n/a

### B1a-023 — Info: the metering port carries HTTP semantics
- Severity: Info
- Confidence: Confirmed
- Category: design
- Where: `backend/lessons/metering.py:170-175` (`ActionRefused(LessonError)`, a DRF `APIException` with `status_code`); `credits/refusals.py` (402, 503, 409 subclasses); `credits/earning/repair.py:30-39`, `credits/plans/errors.py` (APIExceptions raised from domain services)
- Impact: The gate port's refusal is an HTTP exception, so every non-HTTP caller (the console probe, a management command, Celery) receives a DRF type. This matches the codebase's convention (`LessonError`), so it is not a defect now. It becomes one if a second transport (a websocket or a CLI that charges) appears.
- Recommended fix: none now. If it is ever needed, use domain errors plus one translation in the DRF exception handler.
- Fix size: n/a

## What's good (keep these)

- **One `Ledger`, one lock order, keys checked under the lock** (`ledger.py:_locked`): `INSERT … ON CONFLICT DO NOTHING` then `SELECT … FOR UPDATE` on the wallet, then buckets in id order. Lapsed buckets are written off by the next movement, so correctness never waits for a job.
- **Append-only, three ways**: model `save`/`delete`, `AppendOnlyQuerySet`, and the Postgres trigger in `0002`. There is an audit (`LedgerAudit`) of Σ rows = Σ buckets = last `balance_after`, with random-walk invariant tests and real-thread concurrency tests.
- **Integer money everywhere.** Paise and credits are `int`, with booleans refused (`_whole`, `HintReader.whole`, `PlanPricing._whole`).
- **Pure, table-tested rules with an injected `Clock`**: `SpendPlanner`, `PlanChain`, `StreakCalculator`, `StreakMilestones`, `RepairPolicy`, `ExpiryNotices.of`, `LocalDay`. `credits` has no other source of "now".
- **The price is frozen on the reserve** (`CreditHold.lines`). Prices are versioned rows with one live row per key (partial unique index plus an advisory lock), and a missing price is a 503, never free.
- **`PriceRule` Template Method + `PriceRules` registry**, with strict hints (`UnknownHints`). `PriceQuoter` is shared by the gate and the quote endpoint, and `test_quote_equals_gate.py` runs the plan's whole matrix through both.
- **The seams hold**: `lessons` and `quizzes` never import `credits` (checked by grep). `ACTION_GATE`/`ACTIVITY_SINK` are Strategies with Null Objects, and `RunStarters` makes an unclassified costly entry point fail a test.
- **`AuthorizationLedger.settle_once`** settles under the run's row lock, inside the same transaction as the ledger movement, so the run's mark and the money commit or roll back together. `GuardedActivity` runs inside a savepoint (`CreditsActivitySink.record` uses its own `atomic`), so a broken sink cannot poison the settlement.
- **`HourlyTick` isolates its parts**: a failing part is logged and the rest still run, and the task is a one-line hook.
- **Tests that state behaviour**: the use-case headers are real, `test_credit_gate.py` and `test_gate_call_sites.py` assert what a learner would notice through the real services, and almost nothing is mocked: test gates, sinks and clocks are injected fakes (`support/gates.py`, `support/activity.py`, `support/clock.py`).
- (continuation) **Test patterns to copy, not replace**:
  - `test_ledger_invariant.py`: a seeded random walk over every movement, with refusals and repeated keys mixed in. It checks Σ rows = Σ buckets every 50 steps, plus `balance_after`, bucket bounds and hold accounting.
  - `test_ledger_concurrency.py`: real threads released by a barrier, asserting what must hold in every interleaving.
  - `support/pricing_matrix.py`: one table held by the rules, the quote endpoint and the gate (`test_price_rules.py`, `test_quote_equals_gate.py`).
  - `test_account_erasure_traces.py::TestEveryTableThatPointsAtAUserIsAccountedFor` and `test_metering.py::TestEveryRunStarterIsClassified`: guards that fail when a new table or entry point is added without a decision.
  - Small inline fakes that wrap the real object (`Flaky`, `FinishesFirst`, `Broken`), used instead of `mock.patch`.
  - `test_local_day.py` and `test_activity_sink.py`: the daylight-saving days tested to the minute.
  - `test_migrations.py`: the append-only trigger proven with raw SQL.

## Coverage ledger

Source (all read fully):

| Unit | Status |
|---|---|
| `credits/__init__.py`, `apps.py`, `urls.py`, `tasks.py`, `clock.py`, `exempt.py`, `quotes.py`, `retry.py`, `signals.py` | reviewed |
| `credits/models.py`, `ledger.py`, `gate.py`, `planner.py`, `reconcile.py`, `errors.py`, `refusals.py`, `activity.py`, `tick.py`, `expiry.py`, `audit.py` | reviewed |
| `credits/views.py`, `serializers.py`, `words.py`, `notices.py`, `admin.py`, `forms.py`, `erasure.py` | reviewed |
| `credits/pricing/{__init__,values,quoter,journey,hints,book,rules,seed,public}.py` | reviewed |
| `credits/earning/{__init__,zone,localday,days,daily,bonuses,streak,repair,signup}.py` | reviewed |
| `credits/plans/{__init__,errors,seed,chain,pricing,desk,fulfilment,activator}.py` | reviewed |
| `credits/management/commands/{credits_audit,erase_account,grant_signup_credits}.py` | reviewed |
| `credits/migrations/0001`–`0009` | partial: operations listed and `0002` (the trigger) read; data migrations `0004`, `0007` and `0009` not read line by line (B2a checks their numbers) |
| `lessons/metering.py`, `effects.py`, `idempotency.py`, `runner.py`, `subjects.py`, `stop_point.py`, `activity.py` | reviewed |
| Celery task `credits.tick` and its schedule (`config/settings.py:143-185`) | reviewed |
| Endpoints `GET /credits/{wallet,balance,notices,retry-quote,transactions,plans,streak}`, `POST /credits/{quote,streak/repair}` | reviewed (code quality; behaviour is B2a's, security B3b's) |

Tests and support:

| Unit | Status |
|---|---|
All 56 files (44 in `tests/credits/`, 7 in `tests/lessons/`, 5 in `tests/support/`; 902 test functions) were read in full. The first pass read 7 of them; the continuation read the other 49.

| Unit | Status |
|---|---|
| `tests/support/{credits_fixtures,clock,gates,activity}.py`, `tests/credits/conftest.py` | reviewed (first pass) |
| `tests/support/pricing_matrix.py` | reviewed (continuation): B1a-025 |
| `tests/credits/test_credit_gate.py`, `test_retry_quote.py` | reviewed (first pass) |
| `tests/credits/test_gate_call_sites.py`, `test_switch_on.py` | reviewed (continuation): B1a-024, B1a-025, B1a-027 |
| `tests/lessons/test_metering.py`, `test_action_gate.py`, `test_effects.py`, `test_run_subject.py`, `test_activity.py`, `test_idempotency.py` | reviewed (continuation): B1a-021, B1a-024, B1a-029, B1a-031, B1a-032 |
| `tests/lessons/test_runner.py` | reviewed (continuation, all 832 lines): B1a-008 (the tests that pin the leak), B1a-031 |
| `tests/credits/test_ledger.py`, `test_ledger_concurrency.py`, `test_ledger_invariant.py`, `test_ledger_forfeit.py`, `test_spend_planner.py`, `test_models.py`, `test_migrations.py`, `test_audit.py`, `test_expiry_service.py`, `test_admin.py` | reviewed (continuation): B1a-011, B1a-028, B1a-029, B1a-031 |
| `tests/credits/test_price_rules.py`, `test_price_book.py`, `test_price_admin.py`, `test_quote_equals_gate.py`, `test_public_pricing.py`, `test_views.py`, `test_notices_view.py`, `test_expiry_notices.py` | reviewed (continuation): B1a-004, B1a-018, B1a-029 |
| `tests/credits/test_hold_reconciler.py`, `test_tick.py`, `test_plan_tick.py`, `test_period_activator.py`, `test_plan_chain.py`, `test_plan_pricing.py`, `test_plan_fulfilment.py`, `test_plan_models.py`, `test_plan_admin.py`, `test_plan_price_change.py`, `test_plans_view.py` | reviewed (continuation): B1a-028, B1a-029, B1a-030, B1a-033 |
| `tests/credits/test_activity_sink.py`, `test_gate_records_activity.py`, `test_earning_through_the_services.py`, `test_streak.py`, `test_streak_models.py`, `test_streak_repair.py`, `test_local_day.py`, `test_signup_grant.py` | reviewed (continuation): B1a-011, B1a-021, B1a-028, B1a-031 |
| `tests/credits/test_account_erasure.py`, `test_account_erasure_traces.py` | reviewed (continuation): B1a-026 |
| Running the slice's tests | not run: needs the docker Postgres, and this stage is read-only with no Docker. Pass and fail status is B2a's |

Decided in `docs/process/test-audit.md` and deliberately not repeated: the wall-clock uses (§6 E, "watch"; noted in B1a-018 only as an injection gap), the `time.time` patch in `test_idempotency.py` (B6, done), the G5 test's `time.sleep(0.3)` inside a `pre_save` receiver (the stage-2 design of that test), and the A/B deletions (done; none of the deleted tests remain in this slice).

Business rules touched (design lens only): ST-01, ST-02, ST-05, ST-06, ST-07, ST-09, PR-07 to PR-10, PR-13 to PR-16, PR-19, SK-01, GR-03, GR-05, GR-07, EX-02, EX-03, PL-03, PL-04 and RT-04 were reviewed for structure and test coverage. Their correctness is B2a's.

## Commands run

- `git rev-parse HEAD 'audit-baseline-2026-11-21^{commit}'`, `git diff --stat audit-baseline-2026-11-21`, `git status --short`: confirmed the baseline.
- `find backend/credits -name '*.py' -not -path '*/migrations/*' | xargs wc -l` and `wc -l` on the lessons files and the tests: sizes.
- `backend/.venv/bin/ruff check credits lessons/{metering,effects,idempotency,runner,subjects,stop_point,activity}.py ../tests/credits ../tests/lessons/test_{metering,action_gate,effects,idempotency,runner,run_subject,activity}.py`: `All checks passed!` (exit 0).
- `uvx radon …` was refused (it needs the network). I used a stdlib AST McCabe approximation instead: `backend/.venv/bin/python -I <scratchpad>/cc.py 8 credits lessons/…`, with output in `docs/audit/2026-11-21/B1a/complexity.txt`.
- `grep` maps: cross-app imports (`credits` → others, others → `credits`); `CELERY_`/`ACTION_GATE` settings; `GraphRun` indexes; `PlanPurchase` lock sites; `mock.patch`/`monkeypatch`/`sleep` uses in the slice tests; the `error` field in `lessons/serializers.py`.
- A Python AST scan of the slice tests for tests with no assertion.
- (continuation) `git rev-parse HEAD`, `git diff --stat audit-baseline-2026-11-21` (empty) and `git status --short` (only `docs/audit/2026-11-21/` and `prompt` untracked): the baseline still holds.
- (continuation) `wc -l` over every test and support file in the slice, then a full `Read` of each.
- (continuation) `python3 -I <scratchpad>/noassert.py tests/credits/*.py tests/lessons/test_{metering,action_gate,effects,run_subject,activity,idempotency,runner}.py` (an AST scan for tests with no `assert`, `pytest.raises` or query-count block): 2 hits, both already in B1a-021.
- (continuation) `git log -S"LedgerAudit().check(user).ok" -- tests/credits/test_account_erasure.py` and `git log -L330,340:…`: the commented-out assertion dates from `78732a4` (B1a-026).
- (continuation) `grep` maps: `credits_on|earning_on|CreditGate` across `tests/` (which tests price real service sizes); `Barrier|threading` across `tests/` (real-thread tests); `.dispatch(`, `.delay(`, `apply_async(`, `.enqueue(` in `backend/` (run starters); `def size_of` and inline `size={` in `lessons/` and `quizzes/`; `ACTION_GATE|ACTIVITY_SINK` in settings, `.env.example` and compose (variable names only); `failures` in the tick's parts; `calibrat` and `lessons` sources in `e2e/tests/quizzes.spec.ts`; `#.*(\(\)|==|\.ok\b)` for code inside comments.
- (continuation) `.env` was only checked by name (`grep -c '^ACTION_GATE=\|^ACTIVITY_SINK=' .env`: 0); no value was read.
- No Docker, browser, network, live calls or secrets. `.env` was not read.
