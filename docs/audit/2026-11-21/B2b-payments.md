# B2b — Backend functionality, slice b: Money II (payments and the console's money screens)

- **Stage:** B2 (backend functionality), slice b · **Agent:** `audit-backend-functionality` (general-purpose agent following the B2 brief; resumed once after a usage-limit stop, no draft or scratch existed at the stop), Claude Opus 5.5, effort low-to-normal
- **Baseline:** tag `audit-baseline-2026-11-21` → commit `c56dc680c3c238d948894a63bb2b21cc09182bcb` (HEAD equals it; `git diff --stat audit-baseline-2026-11-21` empty; untracked only `docs/audit/2026-11-21/`, `prompt`)
- **Date:** 2026-11-22 · **Mode:** none (no stack, no browser). Docker was used only for the throwaway test database `db-test`, `redis` and one-off `backend` test containers; all stopped at the end (`lessoncrafter-db-1` was already running before this stage and was left alone).
- **Live tokens / spend:** 0 / $0.00
- **Scratch:** [`B2b/`](B2b/): `test_b2b_proofs.py` (the proof tests, run from a throwaway worktree, since removed), `coverage-slice.txt` (slice tests with branch coverage), `coverage.data`, `vulture.txt` (60%), `vulture80.txt` (80%).

## Summary

The payments path does what the spec promises on almost every edge I could construct: one path to a grant (`OrderEvents.apply`) for webhooks, the return page and both sweeps; amount and currency checked exactly for a success; late payments honoured; refunds clamped to what remains and proportional over a running total; refund and dispute ids that make Stripe's and Razorpay's webhook and our sweep the same event; the refund token, the order lock and the provider key each stop a double refund. The slice's 592 tests pass and cover it at 95–100% per file (branch coverage).

The defects are at the edges where payments relies on state it does not own, or where nothing ever closes an order:

- **B1b-001 confirmed, and wider (B2b-001, High).** A staff plan edit after a purchase changes what a refund takes back (an edit down lets a fully refunded learner keep 200 of 400 credits; an edit up records a 200-credit phantom shortfall) and what the order API says it gave. An edit between checkout and payment changes what the payment grants while the price stays: paid ₹294 for 200 credits, granted 100.
- **Abandoned checkouts are never released (B2b-002, Medium).** Nothing ends a pending order when the learner backs out of Stripe or dismisses Razorpay, so three abandoned checkouts give `409 too_many_pending` for about a day.
- A refund or dispute that arrives before the payment is known is spent as `unknown_order`, and the later grant is never taken back (B2b-003, Low).
- Erasure leaves open orders open, and a later payment grants credits to the erased account (B2b-004, Low).

There is no Critical. Several Medium/Low items from B1b (B1b-002, 003, 007, 015, 018) are behaviour too; they are referenced in the table and not repeated.

**Counts:** Critical 0 · High 1 (B2b-001) · Medium 1 (B2b-002) · Low 6 (B2b-003 to 008) · Info 2 (B2b-009, 010).

## Spec-compliance table

Rules from the digest (00-product-brief.md §3.4, §3.5, and the console parts of §3.1, §3.3 and RT-04). A finding from another stage is cited, not repeated.

| Rule ID | Verdict | Evidence | Finding |
|---|---|---|---|
| PL-01 | PARTIAL | `PurchaseDesk.open` + `PlanPricing` (B2a: OK); 365-day bucket in `PlanFulfilment._one_time`. The console accepts min > max (cross-field `clean()` skipped), which closes one-time buying | B1b-003 (not repeated) |
| PL-02 | PARTIAL | Seed values right. A plan edit changes what an already-priced purchase grants (proof `test_an_edit_between_checkout_and_payment_changes_the_grant_not_the_price`); a 0-credit edit breaks the wallet (B2a-001) | B2b-001, B2a-001 |
| PL-03 | OK | `PlanFulfilment._plan` queues periods, `activate_periods` starts the first; `test_a_plan_grants_its_first_week_at_once_and_queues_the_rest` | — |
| PL-04 | OK | `PurchaseDesk._check_room` under the wallet lock; fulfilment ignores the limit on purpose (money taken is honoured) | — |
| PL-05 | OK | No renewal code in `payments/` | — |
| PL-06 | OK | `OrderEvents._apply`: success needs exact (amount, currency); `test_nothing_is_granted_and_it_is_logged`. Note: a reconciler answer with amount 0 falls back to the order's amount (`reconcile.py:105`); neither adapter returns 0 for a paid order | — |
| PL-07 | OK | `WebhookView.post` (declared, Django limit and real size checks), `WebhookProcessor.handle` (404 before signature, signature before DB), `payment_event_once`; `test_webhook_view.py` | — |
| PL-08 | OK | `StripeSignature.verify` (±5 min, any `v1`), refund from `refund.*` under `refund:<id>`; `test_stripe_events.py` | — |
| PL-09 | OK | `RazorpayEventReader`: `payment.failed` → `attempt_failed`, missing event id refused for header-keyed events, `fetch_status` never failed/expired; our 24 h deadline | B2b-010 (Info) |
| PL-10 | PARTIAL | Price from the plan table, ≤ 3 pending under the wallet lock, checkout outside the transaction, `GatewayUnavailable` → failed + 502: OK. But nothing releases an abandoned checkout (proof); a non-gateway exception leaves the order `created` (B1b-018) | B2b-002 |
| PL-11 | OK | `_succeeded` on failed/expired → paid; `FulfilmentService` revives a void purchase; `TestALatePayment` | — |
| PL-12 | PARTIAL | `OrderView.get` (30 s), `OrderReconciler.run` (15 min, deadline, `PAID` retry): OK. One raising order stops the whole sweep (B1b-007). An order whose gateway cannot be asked is expired unasked | B2b-006, B1b-007 |
| PL-13 | OK | `PaymentGateways.for_key/default/enabled`; `GatewaysView`; `test_gateway_port.py`, `test_orders_api.py` | — |
| PL-14 | OK | `PaymentSafety` (E004, E005), `payment_gateways_are_configured` (E001–E003); `test_safety_checks.py` | — |
| RF-01 | PARTIAL | `RefundDesk` asks the provider, credits move only in `OrderEvents._refunded`: OK. A refund event that arrives before the order knows its payment is consumed as `unknown_order`; the later grant stays (proof) | B2b-003 |
| RF-02 | WRONG | Running-total share, queued periods first, never below 0, shortfall on event and ledger row: OK. But the total is the **live** plan's (`ClawbackService.credits_of`), so after a plan edit a full refund takes back the wrong amount (proofs) | B2b-001; race B1b-002 |
| RF-03 | OK | `_disputed = _refunded`; `test_a_dispute_takes_the_money_back_like_a_refund`. A won dispute or a refund that fails after success is not reversed | B2b-009 (Info) |
| RF-04 | OK | Token + order unique, provider key `refund-<token>-<order>`, `_unconfirmed`, `RefundReconciler.WAIT` 10 min; `test_admin_refund_token.py`, `test_refund_reconcile.py`. Webhook-confirmed attempts stay `pending` until the sweep (B1b-015) | B1b-015 (not repeated) |
| RF-05 | OK (accepted) | `PaymentsBoard.shortfalls` lists only (roadmap open item) | — |
| GR-07 (console) | OK | `WalletPanel.adjust`: reason required, key `console:<token>:<user>`, audited once on `moved.created`; `test_wallet_panel.py`. Edge: an amount over 2^31−1 is a 500 | B2b-007 |
| PR-13 (console) | OK | `CreditConfig.revise_price` → `PriceCatalog.revise` (new row; 404 for an unknown key; no-op writes nothing); `test_credit_config.py` | — |
| PR-18 (console) | OK | `WalletPanel.set_exempt` (audited; staff not exempt); `test_wallet_panel.py` | — |
| RT-04 (console side) | PARTIAL | `LearnerErasure` (self/staff/already-erased refusals, typed email, one audit entry): OK. Open orders stay open and can grant after the erasure; the preview does not list them | B2b-004; B2a-002 |
| "a plan edit never changes a purchase" (DS §4.26 console 10.9, `credit_config.py` docstring) | WRONG | Proofs below | B2b-001 |

---

## Findings

### B2b-001 — A plan edit changes what earlier and in-flight purchases give and take back: refunds, grants and the order API all read the live `Plan` row
- Severity: High
- Confidence: Confirmed (three proof tests pass at the baseline)
- Category: correctness / spec-mismatch
- Where:
  - `backend/payments/clawback.py:33,55-57` (`ClawbackService.on_refund`, `credits_of`): the total is `purchase.plan.credits * purchase.quantity`
  - `backend/payments/presenters.py:17` (`OrderPresenter.of`, `credits` in `GET/POST /payments/orders[/{id}]`)
  - `backend/credits/plans/fulfilment.py:62-68` (`PlanFulfilment._plan`, slice a): periods are made from `purchase.plan.credits` / `period_days` at fulfilment time, while the price was fixed at `PurchaseDesk.open`
  - the trigger: `PATCH /api/console/credits/plans/{key}` (`console/services/credit_config.py:83-87`) and the Django admin
- Evidence (proof `docs/audit/2026-11-21/B2b/test_b2b_proofs.py`, `TestB2b001PlanEditAfterPurchase`, 3 passed):
  ```python
  # 4 weeks of Weekly Pro bought and granted (100 now, 300 queued); staff then set credits=50; full refund
  assert order.refunded_paise == order.amount_paise
  assert statuses == ["active", "queued", "ended", "ended"]   # only 200 "owed": two weeks survive
  assert Ledger().balance(user) == 100; ... later.balance(user) == 100   # 200 credits kept after a full refund
  # same with credits=150: applied.shortfall == 200 (nothing was spent) and OrderPresenter says credits == 600
  # bought 2 weeks (29,400 paise for 2 x 100), staff set credits=50 before the webhook
  assert list(PlanPeriod...credits) == [50, 50] and Ledger().balance(user) == 50   # paid for 200, granted 100
  ```
- Impact:
  - Spec: DS §4.26 (console 10.9) "A plan edit changes what is bought next, never a purchase already made"; the console's own docstring says the same; RF-02 "take back only the unspent credits of *that purchase*".
  - An edit down followed by a full refund or a chargeback leaves the learner with credits they no longer paid for (here 200 of 400). That is credits created; it only needs a routine promotion change and a refund weeks later.
  - An edit up makes every later full refund record a phantom shortfall, which sends support after credits that never existed.
  - An edit in the minutes between checkout and payment changes the grant but not the price, so a buyer pays the old price for the new credits. That is a wrong charge the learner sees. Edits are rare, but the refund window is months long, so every purchase made before the edit is exposed.
  - It borders on Critical (credits created), but it is rated High because it needs a staff edit and a refund.
- Recommended fix: as B1b-001 proposes, with the fulfilment half included.
  1. Store the terms on the purchase: `PlanPurchase.credits_per_period` and `period_days`, set in `PurchaseDesk.open` from `PlanTerms`. Use a migration whose data step fills existing rows from their plan.
  2. Add a `PlanPurchase.total_credits` property.
  3. `PlanFulfilment._plan` builds the chain from the purchase, not from `purchase.plan`.
  4. `ClawbackService` and `OrderPresenter` use `total_credits`, or better, the sum of `PlanPeriod.credits`, which is what was actually given.
  - Tests in `tests/payments/test_order_events.py::TestRefundingAPlan`: the three proofs above, inverted (full refund → balance 0, shortfall 0; the order says 400; fulfilment after an edit grants 2 × 100). Replace the weak `test_credit_config.py::test_what_was_already_bought_is_not_changed` (B1b-016).
  - Fail-without proof: revert `credits_of` and `_plan` to read `purchase.plan`.
- Fix size: M
- Related: B1b-001 (same root cause, now confirmed), B1b-016, B2a-001, B3c; CS §5.3/§5.5, DS §4.26

### B2b-002 — An abandoned checkout is never released: three of them lock a learner out of buying for about a day
- Severity: Medium (the user may rate it High: buying is a core money journey, and the refusal text blames "payments being confirmed")
- Confidence: Confirmed (proof test)
- Category: correctness / ux
- Where:
  - `backend/payments/checkout.py:79-87` (`CheckoutService._open`: counts `CREATED`/`PENDING` orders against `max_pending_orders` = 3)
  - nothing ends a pending order except a provider failure event, the gateway being unreachable at checkout, or the sweep at the order's deadline: `OrderReconciler.run` (`reconcile.py:85-89`), with deadlines of 23 h for Stripe (`StripeGateway.CHECKOUT_TTL`) and 24 h for Razorpay (`CheckoutService.ORDER_TTL`, Razorpay orders never expire by themselves)
  - the cancel URL `/buy/return?order=…&cancelled=1` and Razorpay's `ondismiss` (`frontend/lib/payments/razorpay-checkout.ts:45-47`) change nothing on the server
  - `frontend/components/payments/use-buy.ts:19-34` keeps the idempotency key in a `useRef`, so coming back to `/buy` makes a new order
- Evidence (proof `TestB2b002AbandonedCheckouts`, passed):
  ```python
  orders = [payments.buy() for _ in range(3)]      # three trips to the provider's page and back
  aged(order, 6 * 60); OrderReconciler().run()     # six hours later the provider still says "open"
  assert all(... status == "pending" ...)
  with pytest.raises(TooManyPending): payments.buy()
  ```
- Impact:
  - A learner who backs out of Stripe's page three times is refused for up to 23 h with "You have payments that are still being confirmed". So is one who closes Razorpay's window three times (a UPI app that did not open, a card declined, then the window closed), for up to 24 h. Changing the plan or gateway does not help.
  - The limit exists against order spam (CP §risks: "3 open pending orders per user"); it was not meant to block normal abandonment. The cost is a lost sale and a support contact.
- Recommended fix: release an abandoned order while keeping "a late payment still wins".
  - Add `POST /payments/orders/{id}/cancel` (owner only). It calls `OrderLifecycle.fail(order, "abandoned")`, after expiring the Stripe session (`POST /v1/checkout/sessions/{id}/expire`, a new optional port capability). For Razorpay it only marks the order: a late `order.paid` still grants through `FulfilmentService`.
  - The return page calls it on `cancelled=1`, and the Razorpay adapter calls it on `ondismiss`.
  - Alternatively, or as well, count only orders younger than, say, 30 minutes toward `max_pending_orders`.
  - Tests:
    - `tests/payments/test_checkout.py`: "a cancelled checkout frees its place" and "a payment after a cancel still grants";
    - a frontend test that the return page cancels on `cancelled=1`;
    - an e2e step in `payments.spec.ts`.
- Fix size: M
- Related: PL-10; DS §4.26 "Starting a payment"; B1b-018 (an order left `created` by a non-gateway error also holds a place)

### B2b-003 — A refund or dispute that arrives before the order knows its payment is spent as `unknown_order`; the grant that follows is never taken back
- Severity: Low
- Confidence: Confirmed (proof test)
- Category: correctness
- Where:
  - `backend/payments/events.py:57-80,83-92` (`_apply`, `_find`): refund and dispute events carry only `payment_ref` (Stripe `refund.payment_intent`, Razorpay `refund.payment_id`), and `PaymentOrder.payment_ref` is written only when a success is applied (`_succeeded:109`). The event row is written whatever the outcome, so the id is consumed.
  - The same happens when a success was applied without a payment reference (`RazorpayGateway.fetch_status:185-190` when no payment is `captured`/`refunded`). `RefundDesk` then says "use the dashboard" (`refunds.py:144`), and the dashboard refund's webhook is `unknown_order`.
- Evidence (proof `TestB2b003RefundBeforeThePaymentIsKnown`, passed):
  ```python
  OrderEvents().apply("scripted", refund).outcome == "unknown_order"   # success webhook lost; refund comes first
  payments.says_paid(order); aged(order, 16); OrderReconciler().run()  # the sweep grants
  again.outcome == "duplicate"                                         # the provider's retry changes nothing
  order.status == "fulfilled" and order.refunded_paise == 0 and Ledger().balance(user) == 100
  ```
- Impact: the money goes back to the buyer and the credits stay. It needs the success to be unknown (webhook late or lost, up to the 15-minute sweep) while a refund or dispute arrives, or a Razorpay order settled without a payment id. That is rare today, but webhooks have never run on a public address (roadmap), so the sweep is the main path for now.
- Recommended fix:
  - In `_apply`, do not record an `unknown_order` refund or dispute as final. Either return without writing the event row, so the provider's retry or the refund sweep applies it later, or keep it and re-apply such rows when a success later sets `payment_ref` (in `_succeeded`, look up `PaymentEventLog(kind in (refunded, disputed), outcome=unknown_order, gateway, provider_ref="")` whose stored payment ref matches; this needs a `payment_ref` column on the log).
  - For Razorpay, refuse to settle a `paid` status without a payment id (stay pending and log).
  - Tests: the proof, inverted, in `tests/payments/test_order_events_by_payment.py`, plus the Razorpay no-payment-id case in `test_razorpay_gateway.py`.
- Fix size: S–M
- Related: RF-01, B1b-020 (dashboard refunds depend on the webhook alone)

### B2b-004 — Account erasure leaves the learner's open orders open; paying one afterwards grants credits to the erased account, and the preview does not show them
- Severity: Low
- Confidence: Confirmed (proof test)
- Category: correctness / privacy
- Where: `backend/console/services/erasure.py:48-67` (`preview`: `orders_kept` counts, nothing about open orders or queued periods) and `credits/erasure.py` (`AccountErasure.erase`, slice a: `PaymentOrder.user` is `KEPT`, and open orders are not ended)
- Evidence (proof `TestB2b004ErasureLeavesOpenOrders`, passed): after `AccountErasure(...).erase(user)` the order is still `pending`; `payments.send("succeeded", order)` then grants: `user.deleted_at is not None and Ledger().balance(user) == 100`.
- Impact:
  - The money is taken for an account that no longer exists and the credits go to an anonymised, inactive account. No one can use them, and a refund then has to be found by hand.
  - The erasure promise "unspent credits are written off" is broken a second way, besides B2a-002's queued periods.
  - Reach is small: an erasure during an open checkout.
- Recommended fix:
  - Under the order lock, `AccountErasure` (or `LearnerErasure.erase`) fails every open order (`OrderLifecycle.fail(order, "account_erased")`).
  - A success that still arrives for an erased account is applied as `ignored`, with an error log and a console attention item asking for a refund.
  - Add `orders_open` and `periods_open` to the preview and the result, so staff can decide on refunds for unstarted periods.
  - Tests in `tests/console/test_learner_erasure.py`: "an open order is ended by the erasure and a later payment grants nothing", and "the preview lists open orders and queued periods".
- Fix size: S
- Related: B2a-002, RT-04

### B2b-005 — Untested branches in money code
- Severity: Low
- Confidence: Confirmed (branch coverage, `B2b/coverage-slice.txt`)
- Category: test-gap
- Where (the slice's tests, 592 passed, `--cov-branch`):
  - `payments/clawback.py:36`, `owed <= 0` (a refund share that rounds to 0 credits). It is already on the roadmap's "Test gaps left", so it is listed and not counted as new.
  - `payments/events.py:107->111`, a success for an order that is already `paid` but not fulfilled (fulfilment crashed before). This is the path that must grant exactly once.
  - `payments/reconcile.py:59` and `:62`, `refresh` of an order that is no longer open, and of a gateway with missing config. The second leads to B2b-006.
  - The plan-edit rule (B2b-001) has only a test that cannot fail (B1b-016).
  - `console/views/payments.py:48->50` (`get_serializer` called with a non-iterable) is not money and is noted only.
  - `console/services/prices.py` is at 21% in the slice's tests. It is model prices, not money, and is exercised from the model and routing tests (slice f).
- Recommended fix:
  - `tests/payments/test_order_events.py`: "a success for a paid order that was never fulfilled grants once and fulfils it".
  - `test_reconciler.py`: "an order of a gateway whose keys are gone is neither asked about nor expired" (after the B2b-006 fix), and "refresh of a fulfilled order asks nothing".
  - `test_order_events.py`: "a refund too small to be worth a credit takes nothing now and the parts still add up", which closes the roadmap gap.
- Fix size: S
- Related: B2b-001, B2b-006; roadmap "Test speed"

### B2b-006 — The sweep expires a waiting order whose gateway cannot be asked, as if it were unpaid
- Severity: Low
- Confidence: Likely (by reading; the branch is untested, see B2b-005)
- Category: correctness
- Where: `backend/payments/reconcile.py:58-62` (`refresh` returns unchanged when `gateway is None or gateway.missing_config()`), then `:86-89` (`run` expires it when its deadline has passed)
- Evidence: the system check E002 covers only *enabled* gateways. A gateway that is switched off and has its keys removed, or a fake gateway no longer allowed, still has waiting orders. When those reach their deadline, they are expired without asking the provider. The sweep never looks at an expired order again.
- Impact: a paid order whose webhook was lost is then never granted unless the provider's webhook retry still succeeds. With the gateway off, `WebhookProcessor` answers 404 (B1b-020), so the retry does not succeed either. The money is taken and no credits are given. It needs a gateway retired, with its keys removed, while orders are waiting.
- Recommended fix: in `run`, skip expiry for an order that could not be asked (the gateway is unknown or its config is missing). Log it and count it as `unanswerable` in `ReconcileReport`. Keep the order open and show it on the console's attention list. Test as in B2b-005.
- Fix size: S
- Related: B1b-020, PL-12

### B2b-007 — A console give of more credits than the database integer holds is a 500
- Severity: Low
- Confidence: Confirmed (proof `test_b2b_007_a_huge_console_give_is_a_database_error`, passed: `DataError`)
- Category: correctness (input validation)
- Where: `backend/console/serializers_credits.py:96-110` (`AdjustInputSerializer.amount`, no bound); `credits/models.py:53-54,158-159` (`PositiveIntegerField`/`IntegerField`)
- Impact: a mistyped extra digit or two (3,000,000,000) gives staff a 500 instead of a form error. The transaction rolls back, so no credits move. This is staff-only.
- Recommended fix: `min_value`/`max_value` on `amount` (for example ±1,000,000, or below 2^31−1 less the current balance), mapped to the `amount` field. Add a test in `tests/console/test_wallet_panel.py`.
- Fix size: S
- Related: B1b-014 (the same class of 500 on refund amounts)

### B2b-008 — Dead code in the slice
- Severity: Low
- Confidence: Confirmed
- Category: dead-code
- Where and what:
  - `backend/console/views/credits.py:130-131`: the view's blank-reason check cannot run, because `AdjustInputSerializer.reason` (a `CharField` that trims and does not allow blank) already refuses `"   "`, and coverage shows the line is never hit. **Remove** it (B1b-013 also suggests this).
  - `GET /api/payments/orders` (`payments/views.py:94-96`, the learner's order list): the frontend has a client method (`frontend/lib/payments/payments-api.ts:22-24`, `PaymentsApi.orders`), but nothing calls it. **Keep the endpoint** if a "your payments" screen is planned. Otherwise remove the client method and record that the endpoint is for support only.
  - Vulture at 80%: only framework-signature false positives (`obj`, `app_configs`). At 60%: routed views, admin classes, serializer fields and system-check hooks, all reached through Django or DRF and confirmed by hand. No TODO, FIXME or XXX in the slice.
- Fix size: S

### B2b-009 — Info, decision to revisit: a dispute the merchant wins, or a refund that fails after it succeeded, never gives the credits back
- Severity: Info
- Confidence: Likely (reading; provider behaviour not checked against live docs, no network)
- Category: design
- Where: `backend/payments/stripe_events.py:62-70` (only `charge.dispute.created`; `refund.*` acts only on `succeeded`), `razorpay_events.py:45-51` (only `payment.dispute.created`, and its docstring: "a lost dispute has already taken the credits back")
- Note: RF-03 makes a dispute a refund at the moment it is raised, so the credits are taken at once, which is the safe default. When the merchant wins (Stripe `charge.dispute.closed` with `won`, Razorpay `payment.dispute.won`), the money comes back but the credits do not, and the learner has nothing. The same holds for a Stripe refund that moves from `succeeded` to `failed`. Decide whether to reverse these (a new `reinstated` event that grants a 30-day bucket of what was taken) or to accept them; an accepted case should be recorded in CS §5.5.
- Related: RF-03

### B2b-010 — Info (for B3c): Razorpay's event-id header is not covered by the signature
- Severity: Info
- Confidence: Likely
- Category: security
- Where: `backend/payments/razorpay_events.py:53-66,105-120` (`_disputed` and `_paid` are keyed by `X-Razorpay-Event-Id`, while the HMAC covers only the body)
- Note: if someone captures a signed `payment.dispute.created` body for a *partial* dispute, they can send it again under a new header id and take back that learner's credits again, up to the order's amount. A replayed `order.paid` is harmless (the order is already fulfilled), and refunds are keyed by the refund id in the body. The attack needs the body and signature from TLS traffic, and the attacker gains nothing, so this is for B3c to judge. A possible fix is to key disputes by the dispute id in the body (`dispute:<id>`), as refunds are.
- Related: PL-09, B3c

---

## What's good (a fix must not break these)

- **One path to every grant and clawback** (`OrderEvents.apply`), under the order row lock plus a unique `(gateway, event_id)` row. The return page, both sweeps and the webhooks use synthetic ids that line up with the providers' (`status:<order>:<kind>`, `refund:<ref>`), so the webhook for a refund the sweep already applied is a duplicate. This is tested both ways in `test_refund_reconcile.py`.
- **Exact success checks and honest late payments.** A wrong amount or currency grants nothing and is logged. A success after the order expired or failed revives its purchase.
- **Refund arithmetic.** A running-total share, so partial refunds add up exactly; unstarted periods are cancelled first; the wallet never goes below 0; credits from elsewhere are never touched; an emptied bucket is revoked, so a later release cannot refill it.
- **Refund safety in three layers:** the form token, the order lock, and the provider idempotency key. Never more than remains, counting refunds asked for but not yet confirmed. A refused refund leaves no mark.
- **Webhook hygiene:** a 404 before the signature, the signature before any query, three size checks, and any parser exception turned into a 400.
- **Console writes are audited in their own transaction, and a no-op writes nothing.** Erasure refuses self, staff and already-erased accounts and needs the typed email.
- **Tests:** 592 in the slice, real-thread concurrency tests, and wire-level adapter tests over `httpx.MockTransport`. Branch coverage is 95–100% on every money file.

## Dead-code inventory

| Item | Kind | Evidence | Recommendation |
|---|---|---|---|
| `console/views/credits.py:130-131` blank-reason check | unreachable branch | serializer refuses blank first; 0 hits | remove (B2b-008) |
| `PaymentsApi.orders` (frontend) → `GET /api/payments/orders` | endpoint with no caller | grep over `frontend/lib`, `components`, `app` | keep endpoint if a history screen is planned; else drop the client method |
| vulture 80% hits (`admin.py:18,21` `obj`; `checks.py:12,108` `app_configs`) | false positives (framework signatures) | `B2b/vulture80.txt` | none |
| vulture 60% hits (views, admin, serializer fields, checks, `ModelPrices`) | false positives (routed or registered; `ModelPrices` used by `console/serializers.py` and `services/routing.py`) | `B2b/vulture.txt`, URLconf, `apps.py` | none |
| Settings, tasks, commands | none dead | `payments.reconcile` on beat; every console money endpoint has a frontend caller | — |
| Migrations | `makemigrations payments console credits --check --dry-run` → "No changes detected"; 0001–0003 additive, reversible | — | — |

## Coverage summary

- Command: slice tests (`tests/payments/**` and the 6 console money test files) with `--cov-branch` on the slice modules, `-n 4`, on `db-test`: **592 passed in 23.4 s**, total **96%**. Raw output: `B2b/coverage-slice.txt`.
- Money, refund and erasure files: `events.py` 99%, `clawback.py` 95%, `refunds.py`, `refund_reconcile.py`, `fulfilment.py`, `lifecycle.py`, `checkout.py`, `views.py`, `console/services/{payments,wallets,erasure,credit_config,revenue}.py` 100%, `reconcile.py` 96%. The uncovered money branches are listed in B2b-005.
- Adapters: `stripe_gateway.py` 97% and `razorpay_gateway.py` 95%. What is not covered is the no-injected-client transport and error-text fallbacks, which only the live suites reach.
- Not money: `console/services/prices.py` is at 21% from these tests and is covered by slice f's tests.

## Coverage ledger

| Unit | Status |
|---|---|
| `backend/payments/models.py`, `gateway.py`, `events.py`, `clawback.py`, `fulfilment.py`, `lifecycle.py`, `presenters.py`, `checkout.py`, `reconcile.py`, `refund_reconcile.py`, `refunds.py`, `tasks.py` | reviewed |
| `backend/payments/stripe_events.py`, `stripe_gateway.py`, `razorpay_events.py`, `razorpay_gateway.py`, `fake.py` | reviewed |
| `backend/payments/views.py`, `serializers.py`, `registry.py`, `config.py`, `errors.py`, `admin.py`, `checks.py`, `apps.py`, `urls.py`, `__init__.py` | reviewed |
| `backend/payments/migrations/0001`–`0003`, `__init__.py` | reviewed |
| `backend/console/services/payments.py`, `revenue.py`, `wallets.py`, `credit_config.py`, `prices.py`, `erasure.py` | reviewed |
| `backend/console/views/payments.py`, `credits.py`, `erasure.py`; `backend/console/serializers_credits.py` | reviewed |
| Endpoints `GET /payments/gateways`, `GET/POST /payments/orders`, `GET /payments/orders/{id}`, `POST /payments/webhooks/{gateway}` | reviewed (code and tests; not exercised over HTTP live) |
| Console endpoints `credits`, `credits/prices/{key}`, `credits/plans/{key}`, `credits/settings`, `learners/{id}/wallet` (GET/PATCH), `wallet/adjust`, `learners/{id}/erasure` (GET/DELETE), `payments`, `payments/shortfalls`, `payments/{id}/refund`, `refunds/{id}/mark-failed`, `revenue` | reviewed (code and tests) |
| Celery task `payments.reconcile` | reviewed |
| Rules PL-01…PL-14, RF-01…RF-05, GR-07/PR-13/PR-18 (console side), RT-04 (console side) | reviewed (table above) |
| `tests/support/payments.py` | reviewed |
| `tests/support/razorpay.py`, `tests/support/stripe.py` | partial: used through the tests that ran; read for the fixtures only |
| `tests/payments/test_order_events.py`, `test_order_events_by_payment.py`, `test_reconciler.py`, `test_refund_reconcile.py`, `test_concurrency.py`, `test_checkout.py` (pending-limit part) | reviewed (headers and use-case lists; bodies of the money tests read in full: refunds, refunding a plan, pending limit) |
| `tests/payments/test_admin*.py`, `test_gateway_port.py`, `test_orders_api.py`, `test_razorpay_*`, `test_stripe_*`, `test_refund_status.py`, `test_safety_checks.py`, `test_webhook_view.py` | partial: test names and coverage only (B1b read them fully for quality); all passed |
| `tests/console/test_payments_board.py`, `test_revenue.py`, `test_wallet_panel.py`, `test_credit_config.py`, `test_credits_access.py`, `test_learner_erasure.py` | partial: fixtures and the tests the findings touch read; the rest by name and coverage; all passed |
| Context outside the slice: `credits/plans/fulfilment.py`, `plans/desk.py`, `credits/ledger.py` (`claw_back`, `adjust`, `balance`, `reserved`, `_locked`), `credits/erasure.py` (data map, `erase` start), `frontend/lib/payments/payments-api.ts`, `payment-words.ts`, `components/payments/use-buy.ts` | partial: only what the findings needed |
| Proofs | run: 7 tests in a throwaway worktree from the baseline, all passed (each proves a defect); worktree removed |

## Commands run

- `git rev-parse 'audit-baseline-2026-11-21^{commit}' HEAD`; `git diff --stat audit-baseline-2026-11-21`; `git status --short`
- `wc -l` and `cat -n` / Read over every slice source file; `grep` for callers, frontend API paths, TODO/FIXME/XXX, docs on the pending-order limit
- `git worktree add ../socra-proof-B2b audit-baseline-2026-11-21`; proof file at `tests/payments/test_b2b_proofs.py` in the worktree (copy in `B2b/`)
- `docker compose up -d --wait db-test redis`
- `docker compose run --rm -v <worktree>/tests:/tests:z -e POSTGRES_HOST=db-test backend python -m pytest -c pyproject.toml -p no:cacheprovider /tests/payments/test_b2b_proofs.py -v` → 7 passed
- `uv pip install --python-version 3.12 --python-platform x86_64-manylinux_2_28 --target <scratchpad>/cov pytest-cov` (outside the project; pytest and pluggy removed from the target so the image's own are used)
- `docker compose run --rm -v <scratchpad>/cov:/cov:ro,z -e POSTGRES_HOST=db-test backend sh -c "PYTHONPATH=/cov python -m pytest -c pyproject.toml -p pytest_cov -p no:cacheprovider -n 4 --dist worksteal --cov=payments --cov=console.services.{payments,revenue,wallets,credit_config,prices,erasure} --cov=console.views.{payments,credits,erasure} --cov=console.serializers_credits --cov-branch --cov-report=term-missing /tests/payments /tests/console/test_{payments_board,revenue,wallet_panel,credit_config,credits_access,learner_erasure}.py"` → 592 passed (`B2b/coverage-slice.txt`)
- `uvx vulture <slice paths> --min-confidence 80 --exclude "*/migrations/*"` (and at 60%)
- `docker compose run --rm --no-deps -e POSTGRES_HOST=db-test backend python manage.py makemigrations payments console credits --check --dry-run` → "No changes detected"
- `git worktree remove --force ../socra-proof-B2b`; `git worktree prune`; `docker compose stop db-test redis`; moved the stray `backend/.coverage` into `B2b/coverage.data` (working tree clean again)
