# B1b — Backend quality: Money II (payments and the console's money screens)

- **Stage:** B1 (backend quality), slice b · **Agent:** backend-quality reviewer (B1b; resumed once after a usage-limit stop, no report had been written before the stop) · **Model:** Claude Opus 5.5, default effort
- **Baseline:** tag `audit-baseline-2026-11-21` = `c56dc680c3c238d948894a63bb2b21cc09182bcb` (HEAD equals it; `git diff --stat audit-baseline-2026-11-21` empty; untracked only `docs/audit/2026-11-21/`, `prompt`)
- **Date:** 2026-11-21/22 · **Mode:** none (read-only review; no Docker, browser, network or live calls) · **Live tokens / spend:** 0 / $0.00
- **Lens:** design and code quality against `docs/architecture/design.md` (§2 layers, §4.26 Payments / Stripe / Razorpay / console 10.9, refactor backlog), CLAUDE.md, maintainability. Behaviour is B2b's and security is B3c's: where a finding touches either, it says so.

## Summary

The payments app is the best-structured code I've seen in this audit's slices so far. It has a real port (`PaymentGateway` ABC plus frozen value objects), a registry, adapters with no SDK and a single error translation, and one place where an event takes effect (`OrderEvents.apply`) under the order row lock and a unique event row. The tests are strong: real-thread concurrency, "no query before the signature" checks, and wire-level adapter tests over `httpx.MockTransport`. The problems are not in the structure. They sit at the edges where payments uses credits state it does not own.

- (1) Clawback and the order presenter work out "what the purchase gave" from the **live** `Plan` row. A staff plan edit in the console therefore changes the clawback for every earlier plan purchase. That breaks the "a plan edit never changes a purchase already made" rule.
- (2) The clawback ends queued plan periods without the wallet lock, which is the lock `PeriodActivator` uses to start them.
- (3) The five-minute reconciler has no per-order isolation, unlike `HourlyTick`. One bad order stops every later order and the refund sweep on every run.
- (4) The console credit-settings PATCH skips `CreditSettings.clean()`. This contradicts the service's own docstring.

The rest are Low items: string-built dispatch, error mapping by sniffing message text, an over-broad `IntegrityError` catch, an unindexed `payment_ref` lookup, weak assertions in two console tests, and duplicated test fixtures.

Ruff is clean over the slice (0 findings). Complexity is low: the highest McCabe score is 7, so no radon C-grade function, and no file is over 400 lines.

| Severity | Count |
|---|---|
| Critical | 0 |
| High | 1 |
| Medium | 3 |
| Low | 14 |
| Info | 4 |

Findings are grouped under the B1 headings (Data and transactions, Celery, Architecture, SOLID, Errors, Tests, Hygiene), and each group runs from most to least severe. Across all groups, by severity:
- **High:** B1b-001.
- **Medium:** B1b-002, B1b-003, B1b-007.
- **Low:** B1b-004, 005, 006, 008 to 018.
- **Info:** B1b-019 to 022.

The LLM-layer heading has no findings, because this slice makes no LLM calls.

---

## Findings

### Data and transactions

### B1b-001 — Clawback and the order view read the live `Plan`, so a console plan edit changes what earlier purchases give back on refund
- Severity: High
- Confidence: Likely (clear from code; no proof run in this read-only stage)
- Category: correctness / design
- Where: `backend/payments/clawback.py:55-57` (`ClawbackService.credits_of`), used by `clawback.py:33` (`on_refund`) and `backend/payments/presenters.py:17` (`OrderPresenter.of`). The same root cause is in `backend/credits/plans/fulfilment.py:62-68` (`PlanFulfilment._plan`, B1a's slice). The edit is enabled by `backend/console/services/credit_config.py:83-87` (`update_plan`) and `console/serializers_credits.py:15-19` (`credits`, `period_days`, `price_paise` are editable).
- Evidence:
  ```python
  # clawback.py
  total = self.credits_of(purchase)
  owed = total * after // order.amount_paise - total * before // order.amount_paise
  ...
  return purchase.credits if purchase.plan.is_one_time else purchase.plan.credits * purchase.quantity
  ```
  `PlanPurchase.credits` is "0 for a plan" (`credits/models.py`), so for plans the total is the plan row's **current** `credits` times the quantity. The periods were made with the credits of the time (`PlanPeriod.credits`).
- Impact:
  - design.md §4.26 (console 10.9) says "A plan edit changes what is bought next, never a purchase already made". So does credits-system.md.
  - Example: a learner bought 12 weeks of Weekly Pro at 100 credits a week, so 1,200 credits were granted. Staff later run a promotion and set Weekly Pro to 150. A full refund or dispute then computes `owed = 1,800`, takes back every unspent credit and records a phantom 600-credit shortfall.
  - Editing down to 50 does the reverse: `owed = 600` on a full refund, so the learner keeps up to 600 credits they no longer paid for. That is credits created.
  - The order API (`credits` in `GET /payments/orders`) also shows the new figure for old orders.
  - The window is long: refunds and disputes arrive weeks or months after a purchase. The trigger is a normal console action.
  - Fulfilment has the same flaw (B1a): a plan edit made between checkout and payment changes the periods that get granted.
- Recommended fix:
  1. Give the purchase its own terms. Add `credits_per_period` and `period_days` to `PlanPurchase`, set by `PurchaseDesk.open` from `PlanTerms`. Make it a migration with a data step that fills existing rows from their plan.
  2. Add `PlanPurchase.total_credits` (a property: `credits` for one-time, else `credits_per_period * quantity`).
  3. Make `ClawbackService.credits_of` and `OrderPresenter` use the property, and remove the static helper from `ClawbackService`.
  4. `PlanFulfilment._plan` (B1a) builds periods from the purchase's terms, not from `purchase.plan`.
  - Tests in `tests/payments/test_order_events.py::TestRefundingAPlan`: "a plan edit after the purchase does not change what a full refund takes back" (buy 4 weeks, edit `Plan.credits` to 150, full refund: balance 0, shortfall 0, ledger sound) and the same with an edit down to 50. Also replace the weak `tests/console/test_credit_config.py::test_what_was_already_bought_is_not_changed` (see B1b-016) with one that refunds an earlier purchase after an edit.
  - Fail-without proof: in a worktree, revert `credits_of` to read `purchase.plan`, and the new tests fail.
- Fix size: M
- Related: B1a (PlanFulfilment), B2b (behaviour), B3c (credits created on refund); CS §5.3/§5.5, DS §4.26 "Plans and periods" and "The console for credits"

### B1b-002 — The clawback ends queued plan periods without the wallet lock that `PeriodActivator` uses to start them
- Severity: Medium
- Confidence: Likely (by reading; needs a real-thread proof)
- Category: correctness / design
- Where: `backend/payments/clawback.py:37-44` (`ClawbackService.on_refund`, the queued-period loop), compared with `backend/credits/plans/activator.py:50-58` (`PeriodActivator.start_due`, under the wallet lock, `select_for_update`)
- Evidence:
  ```python
  queued = purchase.periods.filter(status=PlanPeriod.Status.QUEUED).order_by("-position")
  for period in queued:  # no select_for_update, no ledger.exclusive(user)
      if period.credits <= remaining:
          period.status = PlanPeriod.Status.ENDED
          period.save(update_fields=["status"])   # unconditional UPDATE … SET status='ended'
  ```
- Impact:
  - The codebase's invariant (design §4.2 and the activator docstring) is that periods move "inside every movement of the wallet, under the wallet's lock".
  - The clawback holds only the order lock, and it takes the wallet lock afterwards in `Ledger.claw_back`.
  - The race: a concurrent wallet movement (any metered action, the hourly sweep) can start a due queued period. That grants its subscription bucket and sets it `active`, between the clawback's read and its `save`.
  - The clawback then overwrites the status to `ended` and counts that period's credits as "taken". The granted bucket keeps its credits, because `remaining` already excluded them.
  - Result: after a refund the learner keeps up to one period's credits (100–750). The window is narrow: a refund that coincides with a period becoming due and some other movement.
- Recommended fix:
  1. Do the period cancellation inside `self.ledger.exclusive(order.user_id)`: the lock order stays order → wallet, as everywhere.
  2. Lock the rows with `purchase.periods.select_for_update().filter(status=QUEUED)`.
  3. Better still, move the step into the ledger as `Ledger.cancel_queued_periods(user, purchase_id, credits) -> int`, so period state changes only in credits code.
  - Test: `tests/payments/test_concurrency.py`, "a refund and a period that starts at the same moment leave the books balanced and take back the whole". Use real threads with a barrier: one thread runs `Ledger(clock=at_week_2).activate_periods(user)`, the other applies a full refund. Assert balance 0 and `LedgerAudit().check(user).ok`.
  - Fail-without proof: remove the lock in a worktree.
- Fix size: S–M
- Related: B3c (race), B1a (activator); DS §4.26 T14, T32

### B1b-003 — The console's credit-settings and plan PATCH skip `Model.clean()`, which contradicts "accepted exactly when the model's validators accept it"
- Severity: Medium
- Confidence: Likely (DRF's `ModelSerializer` runs field validators, not `Model.clean()` or model `CheckConstraint`s)
- Category: correctness / code-quality
- Where: `backend/console/services/credit_config.py:96-105` (`CreditConfig._update`), `backend/console/serializers_credits.py:15-25` (`ConsolePlanSerializer`, `CreditSettingsSerializer`); the rule is in `backend/credits/models.py:439-442` (`CreditSettings.clean`)
- Evidence: `CreditSettings.clean()` refuses `min_one_time_credits > max_one_time_credits`. `_update` calls `serializer.is_valid()` then `save()`, and nothing calls `full_clean()`. The module docstring (`credit_config.py:6-7`) and `serializers_credits.py:3-4` both say that a value is accepted "exactly when the model's own validators accept it".
- Impact:
  - A staff member can save min 6,000 with max 5,000 from `/console/credits`. `PurchaseDesk` then refuses every one-time purchase (`invalid_amount`) until someone notices.
  - The Django admin, which runs `clean()`, would have refused the same value.
  - The existing test only covers a field-level refusal (`min_one_time_credits: 0`).
- Recommended fix: in `CreditConfig._update`, after `is_valid`, build the instance with the validated data and call `instance.full_clean()` inside the transaction, mapping `django.core.exceptions.ValidationError` to DRF's `ValidationError(error.message_dict)`. Or add `validate()` to both serializers, which builds an unsaved instance and calls `full_clean(validate_unique=False)`.
  - Test: `tests/console/test_credit_config.py::TestSettings::test_a_minimum_above_the_maximum_is_refused_and_saves_nothing` (400, `min_one_time_credits` in `fields`, no `AuditEntry`). Add the same for any `Plan` cross-field rule.
  - Fail-without proof: drop the `full_clean` call.
- Fix size: S
- Related: B2b; DS §4.26 "Prices, plans and settings"

### B1b-004 — The event log stores the amount the provider *claimed*, not what was applied, so revenue can over-count refunds
- Severity: Low
- Confidence: Likely
- Category: design / correctness
- Where: `backend/payments/events.py:75-79` (writes `amount_paise=event.amount_paise`) and `:128` (applies `min(event.amount_paise, remaining)`); consumer `backend/console/services/revenue.py:30-35` (`RevenueReport.build` sums `PaymentEventLog.amount_paise` for applied refunds and disputes)
- Evidence: an order of ₹200, partly refunded ₹100, then a dispute event for ₹200. The dispute applies ₹100 (clamped) with outcome `applied`, and the log row says 20,000 paise. Revenue reports ₹300 refunded against ₹200 paid.
- Impact: only a reporting error, in an edge case (most providers dispute only the unrefunded rest). But any future reader of the log (support, accounting) inherits the trap. `tests/console/test_revenue.py` builds event rows by hand, so it cannot catch this.
- Recommended fix:
  1. Add `applied_paise` (default 0) to `PaymentEventLog` and set it in `_refunded`.
  2. Make `_refunded` return it with `outcome, shortfall`, for example as a small frozen `Effect(outcome, applied_paise, shortfall)`.
  3. Make `RevenueReport` sum `applied_paise`.
  - Test in `test_revenue.py`: "a dispute after a partial refund counts only what it took back", driven through `payments.send` and not hand-made rows.
- Fix size: S
- Related: B2b; DS §4.26 T31

### B1b-005 — `payment_ref` is looked up on every refund and dispute event but has no index
- Severity: Low
- Confidence: Likely
- Category: performance
- Where: `backend/payments/events.py:83-92` (`OrderEvents._find`, `filter(gateway=…, payment_ref=…)` with `FOR UPDATE`); `backend/payments/models.py:46-58` (indexes are `(gateway, provider_ref)` partial unique and `(status, created_at)` only). The console search `payment_ref__icontains` (`console/services/payments.py:28-34`) scans regardless.
- Impact: each Stripe or Razorpay refund or dispute webhook does a sequential scan of `payments_paymentorder` while taking a row lock. That is fine now and slow later. There is also no guard against two orders sharing a `payment_ref` (`.first()` picks one silently).
- Recommended fix: add a partial index `Index(fields=["gateway", "payment_ref"], condition=~Q(payment_ref=""), name="payment_order_payment_ref_idx")`. Or make it unique with the same partial condition if that matches the providers' guarantees. For the live table, use `AddIndexConcurrently` in a non-atomic migration. Add a model test that the index exists (pattern as in `tests/credits/test_models.py`).
- Fix size: S
- Related: —

### B1b-006 — `OrderEvents.apply` turns *any* `IntegrityError` into a silent `duplicate`
- Severity: Low
- Confidence: Likely
- Category: code-quality (error handling)
- Where: `backend/payments/events.py:49-55`
- Evidence:
  ```python
  try:
      with transaction.atomic():
          return self._apply(gateway_key, event)
  except IntegrityError:  # two copies of one event raced to write its row; the other one won
      return Applied(Outcome.DUPLICATE)
  ```
- Impact:
  - The catch exists for one race: the same unknown-order event written twice, since there is no order row to lock. It also covers fulfilment, clawback and every ledger write in the same block.
  - Today nothing else raises there, because the ledger checks its keys first and the refund is clamped under the database check. A future constraint (a new ledger uniqueness, a period constraint) that fires would be answered `200 {"received": 1}`. The provider would stop retrying, a grant or clawback would be lost, and there would be no log line.
- Recommended fix: catch only the event-row race and log everything else.
  1. Wrap just the `PaymentEventLog.objects.create(...)` in its own `transaction.atomic()` savepoint and catch the `IntegrityError` there.
  2. Check that it is the `payment_event_once` constraint (`error.__cause__.diag.constraint_name` on psycopg) before returning `DUPLICATE`. Anything else must re-raise, so the webhook answers 500 and the provider retries.
  3. Log the duplicate at INFO.
  - Test: a monkeypatched `ClawbackService.on_refund` raising `IntegrityError` makes `apply` raise, with no event row. `test_concurrency.py::test_the_same_event_for_an_unknown_order_at_once…` must stay green.
- Fix size: S
- Related: B3c

### Celery

### B1b-007 — The five-minute reconciler has no per-order isolation: one bad order stops every later order and the refund sweep, every run
- Severity: Medium
- Confidence: Likely
- Category: design (Celery robustness)
- Where: `backend/payments/reconcile.py:74-93` (`OrderReconciler.run`), `backend/payments/refund_reconcile.py:60-86` (`RefundReconciler.run`), `backend/payments/tasks.py:11-20` (`reconcile` runs them in sequence)
- Evidence:
  - `refresh` catches only `GatewayUnavailable`.
  - Any other exception escapes and aborts the whole loop. Examples: an adapter parse error such as `RazorpayGateway.fetch_status` calling `p.get` on a non-dict item (AttributeError), or `int()` on an odd `amount_total` (ValueError); a `ValueError` from `FulfilmentService.fulfil` or `PlanFulfilment.fulfil` for an unexpected state; a database error.
  - The second loop (`PAID` orders) aborts the same way.
  - Because `tasks.reconcile` calls `OrderReconciler().run()` first, `RefundReconciler` never runs either. Orders are processed `order_by("created_at")`, so the same poison order is first every five minutes, for ever.
  - `credits/tick.py:HourlyTick._part` already shows the house pattern: each part isolated, logged and reported in `failed`.
- Impact: a single malformed provider answer or stuck order silently stops payment settlement for every other learner (those without a webhook) and all refund confirmation, until a developer reads the worker log.
- Recommended fix:
  1. In `OrderReconciler.run`, wrap each order's step in `try/except Exception`. Log with `logger.exception(..., order.pk)`, count it in a new `ReconcileReport.failed: tuple[str, ...]` and continue. Do the same in the `PAID` loop and in `RefundReconciler.run` per attempt.
  2. In `tasks.reconcile`, isolate the two parts the way `HourlyTick._part` does, so a crash in one still runs the other, and return both reports.
  3. Keep `refresh` used by `OrderView` raising, so a 500 there stays visible.
  - Tests (`tests/payments/test_reconciler.py`, `test_refund_reconcile.py`):
    - "an order whose provider answer cannot be read is skipped, reported, and the next order is still settled": two aged orders, the first's `fetch_status` raises `KeyError`, and the second is fulfilled;
    - "the refund sweep runs even when the order sweep fails";
    - "a paid order whose fulfilment raises does not stop the others".
  - Fail-without proof: remove the `try`.
- Fix size: S
- Related: B2b; DS §4.26 T24; testing §4.4 (task idempotency)

### B1b-008 — The order sweep has no batch limit, no time limit and no overlap guard
- Severity: Low
- Confidence: Likely
- Category: design (Celery)
- Where: `backend/payments/reconcile.py:77-92` (all open orders older than 15 min, then all `PAID`), `backend/payments/tasks.py:11` (no `soft_time_limit`/`time_limit`; settings define none globally, `config/settings.py:141-172`)
- Impact:
  - Each order is one or two sequential provider calls with a 15 s read timeout and a 5 s connect timeout.
  - With a slow provider and a backlog (for example, a webhook outage on launch day), a run can last longer than the 5-minute beat period. Runs then overlap. Overlap is safe for correctness (row locks, unique event ids) but doubles provider traffic, and nothing bounds a run.
  - `RefundReconciler` already has `BATCH = 200`. The order side is inconsistent with it.
- Recommended fix:
  - Add `OrderReconciler.BATCH` (oldest first) and `@shared_task(name="payments.reconcile", soft_time_limit=240, time_limit=280)`.
  - Optionally add a cache lock (`cache.add("payments.reconcile:lock", 1, 280)`) so a second run exits at once.
  - Tests: a run touches at most `BATCH` orders; the task's options carry the limits (pattern of `test_it_runs_every_five_minutes_on_beat`).
- Fix size: S
- Related: B1b-007

### Architecture

### B1b-009 — A business rule ("ask the provider after 30 s") lives in the view, and the provider call is made synchronously in a GET
- Severity: Low
- Confidence: Confirmed (by reading)
- Category: design (layering)
- Where: `backend/payments/views.py:114-124` (`OrderView.get`)
- Evidence: the view checks `order.status in PaymentOrder.OPEN and order.created_at <= reconciler.clock.now() - OrderReconciler.RETURN_WAIT`, then calls `refresh`, which checks `OPEN` again.
- Impact:
  - CLAUDE.md says "views parse and format, services decide". The when-to-ask rule is split between view and service.
  - The GET holds a request thread for up to about 20 s per poll when the provider is slow (bounded by the `payment_status` throttle). This is documented behaviour (DS §4.26 T24), so it is not a bug. The rule's place is the issue.
- Recommended fix: `OrderReconciler.refresh_if_due(order) -> PaymentOrder` owns the age rule, and the view calls only that. Move the view's two age tests (`test_orders_api.py::TestTheOrderPage`) unchanged. Add a unit test on `refresh_if_due` with a `FakeClock` at 29 s and 31 s.
- Fix size: S
- Related: —

### B1b-010 — `payments` reaches into `console` and `lessons` for cross-cutting services
- Severity: Low
- Confidence: Confirmed
- Category: design (app boundaries)
- Where:
  - `backend/payments/refunds.py:19` (`from console.audit import AuditTrail`);
  - `backend/payments/views.py:15` (`from lessons.idempotency import IdempotentRequest`);
  - for comparison, `credits/admin.py:18` and `credits/erasure.py:40-41` also import `console`;
  - `console` imports `payments` (`console/services/payments.py`, `revenue.py`, `erasure.py`, `views/payments.py`).
- Impact:
  - `payments` and `console` depend on each other at app level (no import cycle at module load today, because both imports are module-level and one-directional per module).
  - A domain app depends on the staff-API app, and payments depends on the lessons app for a generic HTTP helper.
  - design.md §2's dependency rule ("arrows point down") is bent. The class diagram does show `RefundDesk --> AuditTrail`, so this is known, but nothing says where `AuditTrail` *belongs*.
- Recommended fix: move `AuditTrail` (and `AuditEntry`, with `db_table` kept) to `core/audit_trail.py`, and `IdempotentRequest`/`IdempotencyStore` to `core/idempotency.py`. Re-export from the old paths for one release so tests change only imports. Record both in design.md §4.2 and the refactor backlog. This is behaviour-neutral, and the existing tests stay green.
- Fix size: M
- Related: B1f (console), B1a/B1g (lessons idempotency)

### SOLID

### B1b-011 — Variants dispatched by string-built `getattr` and `if kind` chains instead of a table
- Severity: Low
- Confidence: Confirmed
- Category: design (Open/Closed)
- Where:
  - `backend/payments/events.py:74` (`getattr(self, f"_{event.kind}")(order, event)`), `:95-102` (`_amount_matters`: `if event.kind == …`), `:136` (`_disputed = _refunded`);
  - `backend/payments/refunds.py:49-50` (`RefundWords.of`: `getattr(cls, f"_{outcome.kind}")`);
  - `backend/payments/reconcile.py:96-102` (`_event_of` `if/elif` on status);
  - `backend/payments/gateway.py:50-53` (`CheckoutSession.as_json` `if self.kind ==`).
- Impact:
  - Adding an event kind means editing `PaymentEvent.KINDS`, `_amount_matters`, a new `_<kind>` method, `RevenueReport.TAKEN_BACK` and possibly `_event_of`. The name-mangled `getattr` also resolves *any* string: a kind such as `"apply"` or `"find"` would call `_apply` or `_find` with the wrong arguments rather than fail clearly.
  - The adapters already do this the right way: `StripeEventReader`/`RazorpayEventReader` keep an explicit `_readers` table, "the table is the whole list".
- Recommended fix:
  1. In `OrderEvents.__init__`, use an explicit `self._effects = {SUCCEEDED: self._succeeded, FAILED: self._failed, ATTEMPT_FAILED: self._attempt_failed, REFUNDED: self._refunded, DISPUTED: self._refunded}` and a `_money_rule` table (`exact` / `none` / `at_most`).
  2. An unknown kind logs and records `ignored`.
  3. Do the same for `RefundWords` (`{RefundOutcome.ASKED: …}`).
  - Test: "an event kind no effect is registered for is recorded as ignored and changes nothing", plus a guard that every `PaymentEvent.KINDS` entry and `ATTEMPT_FAILED` has an effect and every `RefundOutcome` kind has words.
- Fix size: S
- Related: CLAUDE.md "never a new `if kind ==` branch"

### B1b-012 — Inconsistent clock and dependency wiring across the payment services
- Severity: Low
- Confidence: Confirmed
- Category: design (dependency inversion, time handling)
- Where:
  - `backend/payments/events.py:37-47`: takes `clock` but builds `FulfilmentService()`, `ClawbackService()`, `OrderLifecycle()` without it, so they get `SystemClock` through their own `Ledger()`.
  - `reconcile.py:50-54`: passes its clock to `OrderEvents` and `OrderLifecycle` but not to `FulfilmentService`.
  - `checkout.py:41-44`: the clock comes from `ledger.clock`.
  - `console/services/wallets.py:83`: `timezone.now()` beside `self.ledger.clock`.
  - `console/services/payments.py:40` and `views/payments.py:45-55, 117, 148`: `PaymentsBoard()` built three times per request, and `PaymentGateways()` built per row, both un-injected.
  - `console/services/erasure.py:53`: an inline `Ledger()`.
- Impact: a test or tool that injects a `FakeClock` into `OrderReconciler` gets `paid_at` from the fake clock and `fulfilled_at` / ledger rows from the real one. A future time-sensitive rule (late payment windows, refund windows) will be tested with mixed clocks. The list view's `get_serializer` override (`views/payments.py:47-50`) is also a fragile type sniff (`hasattr(args[0], "__iter__") and not isinstance(args[0], dict)`).
- Recommended fix:
  - One composition root per facade: `OrderEvents(clock=…)` passes the clock to `FulfilmentService(clock=…)`, `ClawbackService(ledger=Ledger(clock=…))` and `OrderLifecycle(clock)`. `OrderReconciler` passes its `fulfilment` into `OrderEvents`.
  - `PaymentsBoard(gateways: PaymentGateways | None = None)` keeps one registry, and the view keeps one board (`self.board`).
  - Replace the `get_serializer` override with a `to_representation` on a `PaymentRowSerializer` subclass that takes the board as context, or with `paginate_queryset` followed by mapping.
  - Test: an `OrderReconciler(clock=FakeClock(T))` settling an order stamps `paid_at`, `fulfilled_at` and the grant row at T.
- Fix size: S
- Related: CLAUDE.md "Inject collaborators through constructors with production defaults"

### Errors

### B1b-013 — Error-to-field mapping by sniffing message text, and the "reason" rule in three places
- Severity: Low
- Confidence: Confirmed
- Category: code-quality
- Where:
  - `backend/console/services/wallets.py:73-75`: `field = "reason" if "why" in str(refused).lower() else "amount"`;
  - `backend/console/views/credits.py:130-131`: the view re-checks a blank reason;
  - `credits/ledger.py:205-206`: `ReasonRequired`;
  - `console/serializers_credits.py:100-102`: `trim_whitespace`.
- Impact: rewording the ledger's message ("Say why…") silently moves the error from `reason` to `amount` on the console form. The rule is spread over serializer, view and ledger.
- Recommended fix: map by exception class: `except ReasonRequired` maps to `reason`, `except (InvalidAmount, InsufficientCredits…)` maps to `amount`. Give `LedgerError` subclasses a `field` class attribute if needed. Drop the view check (the serializer's `CharField` already refuses blank after trimming, and the ledger is the authority). The existing tests in `test_wallet_panel.py` cover both fields and must stay green.
- Fix size: S
- Related: —

### B1b-014 — Typing `sNaN` in a refund amount is a 500 in the console and the admin
- Severity: Low
- Confidence: Likely (Decimal behaviour checked locally; the 500 path is by reading)
- Category: correctness (error handling)
- Where: `backend/payments/refunds.py:102-115` (`RupeeAmount.to_paise`), callers `console/views/payments.py:107-110` and `payments/admin.py:59-63` (both catch only `ValueError`)
- Evidence: `Decimal("sNaN") * 100` raises `decimal.InvalidOperation` (an `ArithmeticError`, not a `ValueError`) *before* the `is_finite()` guard runs. Checked: `python3 -I -c` gives `sNaN InvalidOperation`, while `NaN` and `Infinity` are refused correctly.
- Impact: staff-only, cosmetic: a 500 instead of "Enter the amount in rupees". No money moves.
- Recommended fix: check `rupees.is_finite()` before multiplying, and catch `ArithmeticError` around the arithmetic and raise `ValueError(text)`. Add `"sNaN"` and `"1e999999"` to the parametrised bad amounts in `tests/console/test_payments_board.py::test_an_amount_that_is_not_rupees_is_a_400` and `tests/payments/test_admin_refund_token.py::TestTheAmountField`.
- Fix size: S
- Related: —

### B1b-015 — A refund confirmed by webhook never settles its `RefundAttempt`, and the sweep ignores what applying the event did
- Severity: Low
- Confidence: Likely
- Category: design (two sources of truth)
- Where: `backend/payments/events.py:123-134` (`_refunded` does not touch `RefundAttempt`); `backend/payments/refund_reconcile.py:88-98` (`_confirm` marks `confirmed` whatever `events.apply` returned); `console/services/payments.py:60,69` (`can_mark_failed`, `refunds_waiting`)
- Impact:
  - The money arithmetic is right: `RefundDesk._unconfirmed` subtracts `refunded_paise`.
  - But for a refund the provider confirmed by webhook, the attempt stays `pending` until the sweep asks again 10+ minutes later.
  - For a gateway without `refund_status`, it stays `pending` for ever. The console then counts it in "refunds waiting" and offers staff "Mark failed" on a refund that actually went through, and the change log would record it as failed.
  - The sweep also marks an attempt `confirmed` even when the event came back `unknown_order` or `ignored`.
- Recommended fix: in `OrderEvents._refunded`, after applying, settle the matching attempt in the same transaction (`RefundAttempt.objects.filter(order=order, refund_ref=<ref from event id>, state=PENDING).update(state=CONFIRMED, resolved_at=now)`). Carry the refund ref on `PaymentEvent` as a new optional `refund_ref` field rather than parsing `event_id`. In `_confirm`, settle `confirmed` only when `Applied.outcome in (APPLIED, DUPLICATE, IGNORED)`; otherwise log and leave the attempt pending.
  - Tests: `test_refund_reconcile.py`, "a webhook for an asked refund confirms its attempt at once", and "an answer whose event names no order leaves the attempt waiting and logs".
- Fix size: S
- Related: B2b; DS §4.26 "Settling refunds that were asked for"

### Tests

### B1b-016 — Two console tests assert something that cannot fail
- Severity: Low
- Confidence: Confirmed
- Category: test-gap
- Where:
  - `tests/console/test_credits_access.py:132-137` (`test_the_new_paths_are_eleven_and_all_of_them_are_exercised_above`): the second operand, `{re.sub(...) for p in exercised}`, is a non-empty set and always truthy. The normalised paths are never compared with `NEW_PATHS`. The header promises "the new paths are exactly the ones listed here (so adding one without a test fails)", but nothing here reads the URLconf.
  - `tests/console/test_credit_config.py:312-325` (`test_what_was_already_bought_is_not_changed`): asserts `purchase.amount_paise != 999` after a *plan* edit. `amount_paise` is the purchase's own column, so this holds whatever the code does. It also misses the real risk (B1b-001).
- Impact: false confidence on an access guard and on the "a plan edit never changes a purchase" rule.
- Recommended fix:
  - In the first test, compare `{normalise(p) for p in exercised}` with `NEW_PATHS` (normalise each uuid, int and key to its `{param}` name), and walk `get_resolver()` for `api/console/(credits|learners/.+/wallet|payments|refunds|revenue)` routes so a new one fails. Or cite the `test_audit.py` guard if it already does this.
  - In the second, refund an earlier plan purchase after an edit and assert the clawback (B1b-001's test).
- Fix size: S
- Related: B1b-001; `docs/process/test-audit.md` (not covered there)

### B1b-017 — Fixtures and helpers copied across payment test files
- Severity: Low
- Confidence: Confirmed
- Category: code-quality (tests)
- Where:
  - `staff` fixture: 5 copies (`tests/payments/test_admin.py:28`, `test_admin_refund_token.py:50`, `test_stripe_flow.py:116`, `test_razorpay_flow.py:130`, `test_refund_reconcile.py:218`);
  - `paid()` helper: 6 copies (the same files plus `tests/console/test_payments_board.py:36`, `test_revenue.py:288`);
  - `messages_of`: 2 copies;
  - the `WiredStripe`/`WiredRazorpay` subclass that overrides `from_settings`: 4 copies (`test_admin_refund_token.py:279`, `test_stripe_flow.py:59`, `test_razorpay_flow.py:68,176`).
- Impact: drift. One copy already differs (the `refund_reconcile` staff user is not a superuser and not logged in). A change to how a paid order is made, such as B1b-001's purchase terms, has to be made in six places.
- Recommended fix: move `staff`, `paid` (as `Payments.paid(credits=…)`) and a `wired_gateway(cls, wire)` factory into `tests/support/payments.py`, keeping the names the tests use. A behaviour-neutral refactor, with only the test imports changing. Per `test-audit.md`, the Stripe/Razorpay *mirrors* are deliberate and stay; this is only about the shared setup.
- Fix size: S
- Related: `docs/process/test-audit.md` §"Overlap … recommend keeping"

### Hygiene

### B1b-018 — Small inconsistencies: rupee formatting, stale docstrings, the catch in checkout
- Severity: Low
- Confidence: Confirmed
- Category: code-quality
- Where:
  - Money text in three styles: `console/services/revenue.py:57-58` (exact `Decimal`, "700.00"), `payments/refunds.py:69` (`₹{paise / 100:.2f}`, float), and `:90` (`{paise / 100:.2f} rupees`, float, no ₹). Extract a `Rupees.of(paise) -> str` value object (Decimal, one format) and use it in all three.
  - Stale or misleading docstrings:
    - `payments/__init__.py:1-3` ("Stripe and Razorpay adapters follow in 10.7 and 10.8");
    - `payments/fake.py:3` ("registered only when `PAYMENT_ALLOW_FAKE_GATEWAY` is true"; it is always registered in `apps.py:15` and only *known* when allowed, as `registry.py:39-43` says);
    - `gateway.py:61` (`kind` comment omits `attempt_failed`);
    - `payments/serializers.py:17` (plan keys hard-coded in help text).
  - `payments/checkout.py:58-69` catches only `GatewayUnavailable`. Any other adapter exception (a bug) leaves the order `created` with its purchase `pending`, holding one of the learner's three waiting places until the 15-minute sweep fails it, and the learner gets a 500. Add `except Exception: logger.exception(...); self.lifecycle.fail(order, "checkout_error"); raise`, with a test that a `KeyError` from `create_checkout` leaves the order failed and frees the place.
- Impact: small drift risks. Under the user's Checkpoint-2 rule, the doc-file cases go to the shared "outdated docs" finding. These are code comments, so they are listed here.
- Recommended fix: as above. Fix size: S
- Related: the shared "outdated docs" Low finding (Checkpoint 2)

---

### Info

### B1b-019 — Info, decision to revisit: `RefundDesk` makes the provider call inside the transaction that holds the order lock
- Severity: Info
- Confidence: Confirmed
- Category: design
- Where: `backend/payments/refunds.py:126-133, 153` (`gateway.refund_with_key` inside `transaction.atomic()` after `select_for_update`); proven intentional by `tests/payments/test_admin_refund_token.py:155-187` (`SlowGateway`) and the `test-audit.md` G1 row.
- Note:
  - This is documented (DS §4.26 "works under the order's row lock … in one transaction, so a refund the provider refused leaves no mark") and tested. It is not a bug.
  - It is the opposite of `CheckoutService`'s rule ("the provider is asked for a checkout outside any transaction").
  - For up to about 20 s it holds a database connection and the order row lock. Meanwhile it blocks that order's own `refund.created` webhook, which Stripe sends at once, and the reconciler.
  - An alternative that keeps "no mark on refusal" and "never more than remains": reserve a `RefundAttempt` row in state `asking` under the lock and commit; call the provider outside; then finalise or delete the row. Revisit if refunds become frequent or a provider gets slow.
- Related: B3c

### B1b-020 — Info, decision to revisit: provider-initiated refunds and disputes depend on the webhook alone, and a switched-off gateway's webhooks are refused
- Severity: Info
- Confidence: Confirmed
- Category: design
- Where: `backend/payments/events.py:147-149` (`WebhookProcessor.handle` uses `enabled()`, so a 404 for a gateway that is off), compared with `registry.py:68-70` (`lookup` exists so that "an order made before it was switched off still has to be settled"); `refund_reconcile.py` sweeps only `RefundAttempt`s (refunds staff asked for)
- Note:
  - The orders and the refunds staff asked for of a switched-off gateway are still settled by the sweeps.
  - A refund made in the provider's dashboard, or a dispute or chargeback, has no sweep. If its webhook is lost, or the gateway has been taken out of `PAYMENT_GATEWAYS_ENABLED`, the credits are never taken back.
  - This matches the documented 404 rule (DS §4.26) and the open roadmap item "first real webhook on a public address", so it is not reported as a bug.
  - Consider accepting webhooks for any *known* gateway (`lookup`) while refusing checkouts for disabled ones.
- Related: B2b, B3c; roadmap "Open work"

### B1b-021 — Info: the `ProviderApi` duplication in the refactor backlog has grown past the transport
- Severity: Info
- Confidence: Confirmed
- Category: design (duplication)
- Where: `backend/payments/stripe_gateway.py:39-103` and `razorpay_gateway.py:37-97` (the transport, already in the design.md refactor backlog); also duplicated now:
  - `_refund` (`stripe_gateway.py:201-208` / `razorpay_gateway.py:202-209`);
  - `fetch_refund` with its `REFUND_STATES` tables;
  - the case-insensitive header lookup, in three adapters (`fake.py:47`, `stripe_gateway.py:167`, `razorpay_gateway.py:166`). Django's `request.headers` is already case-insensitive, but `verify_webhook` takes a plain `Mapping`.
- Note: when the backlog item is done, include a `ProviderHeaders.get(headers, name)` helper (or have `WebhookProcessor` hand over a `CaseInsensitiveMapping`) and a shared `_refund`/`fetch_refund` template on the base. Not a new finding: the backlog row is open (☐) and was left alone on purpose in 10.8.
- Related: design.md Refactor backlog, last row

### B1b-022 — Info: lint, complexity and typing summary
- Severity: Info
- Confidence: Confirmed
- Category: code-quality
- Where: the whole slice (source and tests)
- Note:
  - `ruff check --config pyproject.toml` over the slice's 46 source and test paths: **All checks passed** (0). `ruff format --check`: 98 files already formatted.
  - McCabe (ruff `C901`, threshold 5) is the substitute for radon, which is not cached offline and was not fetched (no network). Six functions are above 5 and none is above 7, which is radon grade B, so no C or worse:
    - `payments/refunds.py:_refund` (7, plus `PLR0911` 7 returns);
    - `refund_reconcile.py:run` (7);
    - `reconcile.py:run` (6);
    - `views.py:WebhookView.post` (6);
    - `console/services/prices.py:warnings` (6).
  - No file is over 400 lines (largest: `stripe_gateway.py`, 226). No N+1 in the console money lists: `PaymentsBoard.orders` uses `select_related("user", "purchase__plan")` + `Prefetch(refund_attempts)` + an annotation; shortfalls use `select_related("order__user")`.
  - `mypy` is not configured for the project. Public methods often leave `user`, `actor`, `order_id` and `headers` untyped (for example `RefundDesk.refund`, `mark_failed`, `CheckoutService.start(user, …)`, `WebhookProcessor.handle(…, headers, …)`, `RefundWords._*` methods).
  - Migrations 0001–0003 are additive. 0003's `AddIndex` on `RefundAttempt` is not concurrent, which is fine for a small table; future indexes on `PaymentOrder` should use `AddIndexConcurrently` (see B1b-005).
- Raw output: `docs/audit/2026-11-21/B1b/complexity.txt`

---

## What's good (keep these)

- **The port is real.** `PaymentGateway` is an ABC with three abstract methods, optional capabilities (`refund`, `refund_status`) that default to `NotSupported`, and frozen value objects. `ScriptedGateway` in `tests/support/payments.py` subclasses the real ABC, which proves the port can be implemented by something other than the shipped fake (Liskov). Razorpay was added without touching any order, webhook or fulfilment code.
- **One path to a grant.** Webhooks, the return-page refresh, the five-minute sweep and the refund sweep all go through `OrderEvents.apply`, with synthetic event ids (`status:<order>:<kind>`, `refund:<ref>`). The order row lock plus the unique `(gateway, event_id)` row are the whole defence, and `test_concurrency.py` exercises them with real threads.
- **Signature before database.** `verify_webhook` is pure. The tests assert zero queries for a bad signature, a body over 256 KB (declared, Django's limit, real size, chunked) and a parser that blows up. Any parser exception becomes `InvalidWebhook` (400), never a 500.
- **Error translation in one place per provider.** `GatewayRejected` subclasses `GatewayUnavailable`, so callers handle both, and logs can still tell "try later" from "our request is wrong". Keys are never in messages: an auth failure is described by a fixed code, provider text has keys struck out, and `GatewayConfig.__repr__` shows names only. Adapters take an injected `httpx.Client`, tested over `MockTransport` with documented payloads.
- **Money is integer paise** end to end. The database check keeps `refunded_paise ≤ amount_paise`. The clawback share uses the running total, so partial refunds add up exactly (tested with 667/667/666).
- **Start-up safety.** `payments.E001`–`E005` name settings, never values, and are tested through `checks.run_checks`.
- **Refund idempotency at three levels**: the form token, the order lock, and the provider's idempotency key. The tests cover two staff members with different tokens at the same moment.
- **Console writes follow the template**: check, then `atomic()` with an `AuditTrail.record` of before and after, and a no-op writes nothing. `LearnerErasure`'s change-log entry carries counts and an id, never a name or email, and the "one transaction" property is tested by making the trail fail.
- Test headers list use cases that map to tests, and test names state behaviour.

## Coverage ledger

| Unit | Status |
|---|---|
| `backend/payments/__init__.py`, `apps.py`, `urls.py`, `tasks.py`, `config.py`, `presenters.py`, `errors.py`, `registry.py`, `models.py`, `gateway.py` | reviewed |
| `backend/payments/fake.py`, `checks.py`, `checkout.py`, `fulfilment.py`, `lifecycle.py`, `clawback.py`, `serializers.py` | reviewed |
| `backend/payments/events.py`, `views.py`, `reconcile.py`, `refund_reconcile.py`, `refunds.py`, `admin.py` | reviewed |
| `backend/payments/stripe_gateway.py`, `stripe_events.py`, `razorpay_gateway.py`, `razorpay_events.py` | reviewed |
| `backend/payments/migrations/0001_initial.py`, `0002_refundattempt.py`, `0003_refundattempt_state.py`, `migrations/__init__.py` | reviewed |
| `backend/console/services/payments.py`, `revenue.py`, `wallets.py`, `credit_config.py`, `prices.py`, `erasure.py` | reviewed |
| `backend/console/views/payments.py`, `credits.py`, `erasure.py`; `backend/console/serializers_credits.py` | reviewed |
| Endpoints: `GET /payments/gateways`, `GET/POST /payments/orders`, `GET /payments/orders/{id}`, `POST /payments/webhooks/{gateway}` | reviewed (code; not exercised live) |
| Endpoints: console `credits`, `credits/prices/{key}`, `credits/plans/{key}`, `credits/settings`, `learners/{id}/wallet` (GET/PATCH), `wallet/adjust`, `learners/{id}/erasure` (GET/DELETE), `payments`, `payments/shortfalls`, `payments/{id}/refund`, `refunds/{id}/mark-failed`, `revenue` | reviewed (code; not exercised live) |
| Celery task `payments.reconcile` (`OrderReconciler` + `RefundReconciler`) | reviewed |
| Business rules PL-06…PL-14, RF-01…RF-05 (product brief §3.4, §3.5) | reviewed for design and code quality; behaviour is B2b's |
| `tests/payments/*` (21 files: `test_admin`, `test_admin_refund_token`, `test_checkout`, `test_concurrency`, `test_gateway_port`, `test_order_events`, `test_order_events_by_payment`, `test_orders_api`, `test_razorpay_events`, `test_razorpay_flow`, `test_razorpay_gateway`, `test_razorpay_live`, `test_reconciler`, `test_refund_reconcile`, `test_refund_status`, `test_safety_checks`, `test_stripe_events`, `test_stripe_flow`, `test_stripe_gateway`, `test_stripe_live`, `test_webhook_view`) | reviewed (`tests/payments/.pytest_cache/` is gitignored, not code) |
| `tests/console/test_payments_board.py`, `test_revenue.py`, `test_wallet_panel.py`, `test_credit_config.py`, `test_credits_access.py`, `test_learner_erasure.py` | reviewed |
| `tests/support/payments.py`, `tests/support/razorpay.py` | reviewed |
| `tests/support/stripe.py` (used by the slice's tests; not listed in the scope map) | reviewed as context |
| Context read outside the slice (not audited): `credits/plans/fulfilment.py`, `credits/plans/activator.py`, `credits/ledger.py` (`adjust`, `exclusive`, `claw_back`, `activate_periods`), `credits/models.py` (`PlanPurchase`, `PlanPeriod`, `CreditSettings.clean`), `credits/tick.py` (`HourlyTick`), `lessons/idempotency.py` (outline), `console/audit.py`, `config/settings.py` (Celery block) | partial — only what the findings needed |
| `docs/architecture/design.md` §2, §4.26 Payments/Stripe/Razorpay/console 10.9, §5, refactor backlog; `docs/process/test-audit.md` (payments rows) | reviewed |
| Proofs (fail-without worktrees) | not run — read-only stage; each Medium+ finding names its proof |

## Commands run

- `git rev-parse HEAD audit-baseline-2026-11-21 'audit-baseline-2026-11-21^{commit}'`, `git status --short`, `git diff --stat audit-baseline-2026-11-21`
- `wc -l` over the slice's source and test files; `cat -n` / Read of every file listed in the ledger
- `cd backend && uv run --offline ruff check --config pyproject.toml <slice source and test paths>` gives "All checks passed!"
- `cd backend && uv run --offline ruff format --check --config pyproject.toml payments console ../tests/payments` gives "98 files already formatted"
- `cd backend && uv run --offline ruff check --config pyproject.toml --select C901,PLR0911 --config 'lint.mccabe.max-complexity=5' --output-format concise <slice source>` produces `docs/audit/2026-11-21/B1b/complexity.txt`
- `uvx --offline radon --version`: not available offline (not fetched; no network)
- `python3 -I -c` Decimal edge cases (`sNaN`, `NaN`, `Infinity`, `1e2`, `-0`, `0.001`), for B1b-014
- `grep` for cross-app imports, money arithmetic, `CreditSettings.clean`, Celery settings, and the test-audit and roadmap rows on payments
