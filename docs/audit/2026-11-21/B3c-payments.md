# B3c — Backend security, slice c: Money II (payments, webhooks, refunds, console money)

- **Stage:** B3 (backend security), slice c · **Agent:** `audit-backend-security` (general-purpose agent following the B3 brief), Claude Opus 5.5
- **Baseline:** tag `audit-baseline-2026-11-21` → commit `c56dc680c3c238d948894a63bb2b21cc09182bcb`. HEAD equals it. The only tracked difference is the orchestrator's one-line addition to `docs/audit/AUDIT-RULES.md` §1 (the tracing rule), which is not code.
- **Date:** 2026-11-26 · **Mode:** mock. Isolated compose project `socra-audit` (`docker-compose.yml` + `docker-compose.audit.yml` + `docker-compose.audit-mock.yml`, profile `e2e`). Only `db`, `redis`, `sandbox-build`, `backend` and `fake-llm` were started, because the machine had 1.8 GB free and swap was full. No worker, beat or frontend. Payments used FakeGateway only; no Stripe or Razorpay key and no network. The stack was removed with `down -v` at the end, and the user's `lessoncrafter-*` containers were not touched.
- **Live tokens / spend:** 0 / $0.00. No model was called.
- **Scratch:** [`B3c/`](B3c/) holds `lib.py` and the probes `p1`–`p6` (`.py` plus `.out`).

## Summary

The payment path is hard to attack from outside:
- Webhook signatures are checked over the raw bytes, in constant time, before any database work.
- A success must match the order's amount and currency exactly.
- Each event id takes effect once, under the order row lock.
- A refund is clamped to what remains, and the database enforces `refunded ≤ amount`.
- Orders are scoped to their owner, and the client cannot set a price.
- The console money routes return 404 to learners.

Every forgery, tampering, replay and race I ran against the stack failed (P1–P4). Examples: 20 parallel copies of a success webhook, 20 distinct success events, 10 parallel full-refund events, 10 parallel console refunds with different tokens, and 8 parallel checkouts against the 3-pending limit.

The defects sit where refunds meet the credit ledger, and at the trust edges:
- **B3c-001 (Medium, Confirmed).** A refund that arrives while part of the purchase is reserved takes only the spendable part, then revokes the bucket. The reserve is then forfeited when it is released. A learner refunded half of 10 credits ends with 0 instead of 5, and the recorded shortfall reports credits as "spent" that were never spent.
- **B3c-002 (Low, Confirmed; deepens B2b-010).** A captured Razorpay dispute body for half the payment, sent again under a new unsigned event-id header, takes back the other half too.
- **B3c-003 (Low, Confirmed).** The fake gateway's signing secret has public defaults in the repo. On the audit stack, a webhook signed with the compose default granted credits. In production the only barrier is `DEBUG` (chains with B3a-016).
- **B3c-004 (Low, Confirmed).** A staff member can give their own account 1,000,000 credits, or mark it exempt, with no second person and no cap (deepens F2e-002, with B3a-017).
- B3c-005 to B3c-007 are Low: a partial refund smaller than one queued week, return-page polling that turns into provider calls, and a webhook throttle that counts unsigned requests. B3c-008 is Info.

**Counts:** Critical 0 · High 0 · Medium 1 · Low 6 · Info 1. Existing findings re-checked on the stack are listed in "Existing findings confirmed" and are not repeated.

## Endpoint matrix

Auth `cookie` means JWT in `lc_access` (`CookieJWTAuthentication`) plus a CSRF header on unsafe methods. Console routes use `ConsolePermission` (staff, otherwise 404) and `ConsoleRateThrottle` (120/min per user), and send `Cache-Control: no-store`. `P#` points to the probe that tested the row.

| Endpoint | Auth required | Permission class | Object-ownership check (where) | Throttle | CSRF | Input limits | Verdict |
|---|---|---|---|---|---|---|---|
| `GET /api/payments/gateways` | yes (default `IsAuthenticated`) | default | n/a (public config) | none | n/a | none | OK |
| `POST /api/payments/orders` | cookie | default `IsAuthenticated` | order made for `request.user` (`CheckoutService._open`); `Idempotency-Key` cache key includes the user's pk (`lessons/idempotency.py:57`) | `payment_order` 10/hour per user; ≤3 open orders under the wallet lock | yes | `OrderRequestSerializer`: plan, quantity ≥1, credits ≥1, gateway; unknown fields ignored; amount from `PlanPricing` (10–5,000 credits, quantity ≤ `max_quantity`) | OK (P1: `amount_paise`/`currency`/`user`/`status` ignored; bool, float, 5001, 9 and quantity 13 refused; P3: 8 parallel → 3 created, 5 × 409) |
| `GET /api/payments/orders` | cookie | default | `filter(user=request.user)` (`views.py:105`) | none | n/a | last 50 | OK (P1) |
| `GET /api/payments/orders/{id}` | cookie | default | `filter(pk=…, user=request.user)` → 404 (`views.py:125`) | `payment_status` 60/min per user | n/a | UUID path | OK for access (P1: another learner's order → 404, anonymous → 401). Each GET can call the provider: B3c-006 |
| `POST /api/payments/webhooks/{gateway}` | none (signature instead) | `AllowAny`, `authentication_classes=[]` | event → order by `provider_ref`/`payment_ref` for that gateway, under `select_for_update` (`events.py:83-92`) | `payment_webhook` 600/min per client address, counted before the signature: B3c-007 | exempt (by design) | 256 KB (declared, Django and real length: 413); signature before DB; parser errors → 400; unknown/disabled gateway → 404 | OK (P2). Razorpay event id not signed: B3c-002 |
| `GET /api/console/payments` | cookie | `ConsolePermission` | staff see all (by design) | console | n/a | cursor; `q` icontains | OK (P4 learner → 404) |
| `GET /api/console/payments/shortfalls` | cookie | `ConsolePermission` | staff | console | n/a | 100 rows | OK |
| `POST /api/console/payments/{order_id}/refund` | cookie | `ConsolePermission` | staff; order lock in `RefundDesk` | console | yes | `token` UUID required; `amount` rupees (`RupeeAmount`); clamped to what remains less unconfirmed | OK for races (P4). `sNaN` → 500 (B1b-014, seen again). One click, blank = all (F2e-001) |
| `POST /api/console/refunds/{attempt_id}/mark-failed` | cookie | `ConsolePermission` | staff; order lock | console | yes | int path; only for gateways that cannot be asked | OK |
| `GET /api/console/revenue` | cookie | `ConsolePermission` | staff | console | n/a | usage range | OK (over-counts after B3c-002 and B1b-004) |
| `GET /api/console/credits` | cookie | `ConsolePermission` | staff | console | n/a | — | OK |
| `PATCH /api/console/credits/prices/{key}` | cookie | `ConsolePermission` | staff | console | yes | `credits ≥ 0`, no upper bound (F2e-004); 404 for an unknown key; new versioned row, audited; holds keep their lines (PR-14) | OK (audit trail, applies only to new actions) |
| `PATCH /api/console/credits/plans/{key}` | cookie | `ConsolePermission` | staff | console | yes | `ConsolePlanSerializer` (key read-only); `clean()` skipped (B1b-003) | Audited, but changes existing purchases (B1b-001 / B2b-001) |
| `PATCH /api/console/credits/settings` | cookie | `ConsolePermission` | staff | console | yes | model serializer, `exclude=["id"]`; `clean()` skipped (B1b-003) | Audited |
| `GET/PATCH /api/console/learners/{id}/wallet` | cookie | `ConsolePermission` | staff; **own account allowed**: B3c-004 | console | yes | `credits_exempt` bool | Audited |
| `POST /api/console/learners/{id}/wallet/adjust` | cookie | `ConsolePermission` | staff; **own account allowed**: B3c-004 | console | yes | `amount ≠ 0`, no bound (B2b-007 500 above 2^31−1; F2e-002); reason required; token | Audited; idempotent on the token |
| `GET/DELETE /api/console/learners/{id}/erasure` | cookie | `ConsolePermission` | staff; refuses self, staff and already-erased | console | yes | `confirm_email` must match | OK (open orders: B2b-004) |
| Django admin `PaymentOrder` → "Refund" action | admin session | `is_staff` + model perms | `RefundDesk` | none (B3a-007) | Django CSRF | token hidden field; amount for one order only | OK |

Mass assignment: no learner-facing serializer in this slice accepts `user`, `status`, `amount_paise`, `price` or `credits`-as-grant (P1). The console plan and settings serializers expose every model field to staff on purpose.

---

## Findings

### B3c-001 — A refund that arrives while part of the purchase is reserved forfeits the reserve as well: the learner loses credits they still paid for, and the shortfall reports credits as spent that were not
- Severity: Medium
- Confidence: Confirmed (local proof P5 on the audit stack)
- Category: correctness (money)
- Where:
  - `backend/credits/ledger.py:251-279` (`Ledger.claw_back`): takes only from the purchase's *spendable* buckets; a bucket left at 0 is revoked "so a hold that is released later does not put the refunded credits back";
  - `ledger.py:326-335` (release: credits whose bucket was revoked are forfeited);
  - `backend/payments/clawback.py:46-52` (`ClawbackService.on_refund` passes the remainder to `claw_back` and records `shortfall`).
- Evidence (`B3c/p5_hold_refund.py`). Each case buys 10 one-time credits for ₹20 and pays with a signed fake webhook. A reserve is placed with the real `Ledger.place_hold`; the lesson path needs a worker, which this machine could not run. Staff then refund through the console, the provider's refund event is sent, and finally the reserve is released (what Stop or a failed build does):
  ```
  [A full refund] reserved 3, spendable 7 -> refunded 2000/2000; spendable 0, reserved 3
  [A full refund] after the release: spendable 0, reserved 0;  recorded shortfall: [3]
  [B half refund] reserved 8, spendable 2 -> refunded 1000/2000; spendable 0, reserved 8
  [B half refund] after the release: spendable 0, reserved 0;  recorded shortfall: [3]
  ledger (B): bought +10 → reserved −8 → taken_back −2 → returned 0
  ```
  In case B the learner paid for 10 and got half the money back, so they should keep 5 credits. They keep 0. The refund owed 5 credits; it took 2 and recorded 3 as "spent", and then the release forfeited all 8. In case A the money is right (0 left), but the shortfall says 3 credits could not be taken back, when they were in fact forfeited at release.
- Impact:
  - A partial refund or partial dispute that lands while a lesson, quiz or sheet is being made on that purchase's credits destroys up to the whole reserve. The learner sees credits they paid for and kept vanish, which is a wrong refund (RF-02: take back "only the unspent credits... proportional").
  - Every such refund, full or partial, writes a phantom shortfall. That sends support after credits that were never spent, and the shortfall screen (RF-05) has no "resolved" state.
  - Reach: a reserve lasts minutes, and a lesson's 7 credits stay reserved until the build ends. Staff refunds are rare, but a provider-side refund or dispute arrives at a time nobody chooses.
- Recommended fix:
  - In `Ledger.claw_back`, count the purchase's credits currently held, as well as the spendable ones.
  - Take from spendable credits first. Record what is still owed as a debt on the bucket (for example `CreditBucket.claw_due`), and do not revoke the bucket.
  - `release` repays the debt first and returns only the rest. `commit` turns the debt into a shortfall at that point.
  - The shortfall is then written only for credits actually committed.
  - Tests in `tests/credits/test_ledger.py`:
    - "a half refund while 8 of 10 are held leaves 5 after the release";
    - "a full refund while 3 are held leaves 0 and no shortfall after the release";
    - "a full refund while 3 are held and then committed records a shortfall of 3".
  - Add the same through `OrderEvents` in `tests/payments/test_order_events.py`. Fail-without proof: the current revoke-on-zero rule.
- Fix size: M
- Related: RF-02, ST-08 (T7), B1b-002 (another clawback/period race), B2b-005

### B3c-002 — A captured Razorpay dispute webhook can be replayed under a new event id and takes the credits back again (B2b-010 confirmed)
- Severity: Low
- Confidence: Confirmed (proof P6, in the audit backend container, no network, test-only secret)
- Category: security
- Where:
  - `backend/payments/razorpay_events.py:324-332` (`_disputed` keyed by `_keyed(event_id)`, which is the `X-Razorpay-Event-Id` header);
  - `razorpay_gateway.py:165-174` (the HMAC covers the body only);
  - `events.py:59` (dedupe by `(gateway, event_id)`).
- Evidence (`B3c/p6_razorpay_dispute_replay.out`). One signed `payment.dispute.created` body for half of a ₹200 payment, sent twice with different headers:
  ```
  bought 100: balance 780 -> 880
  evt_original        [APPLIED] refunded_paise 10000 of 20000 balance 830
  evt_replayed_new_id [APPLIED] refunded_paise 20000 of 20000 balance 780
  ```
- Attack narrative:
  - Attacker: anyone who obtains a signed dispute body once. Sources include a logging proxy, a request-body log or an APM capture, the Razorpay dashboard's webhook log, or a compromised edge.
  - Steps: POST the same body and signature with any new `X-Razorpay-Event-Id`. Razorpay signs no timestamp, so it works for ever.
  - Gain: no credits for the attacker. The victim loses the rest of that purchase, and revenue counts the dispute twice.
  - `order.paid` replays are harmless (the order is already fulfilled), and refunds are keyed by the refund id in the body. Only disputes are exposed.
- Recommended fix:
  - Key disputes by the dispute id in the body (`dispute:<entity.id>`), as refunds are keyed.
  - Optionally refuse a Razorpay event whose `created_at` is older than, say, 3 days, the provider's retry horizon.
  - Test in `tests/payments/test_razorpay_events.py`: "the same dispute under two header ids takes effect once".
- Fix size: S
- Related: B2b-010, PL-09, RF-03, B1b-004

### B3c-003 — The fake gateway's signing secret has public defaults, so on any stack where it is enabled anyone can mint paid credits; in production only `DEBUG` stands in the way
- Severity: Low (no production effect while `DJANGO_DEBUG=false` and `PAYMENT_ALLOW_FAKE_GATEWAY` is unset; it becomes Critical if a deployment ever runs with both on, which is the B3a-016 chain)
- Confidence: Confirmed (P2)
- Category: security / deploy
- Where:
  - `backend/config/settings.py:257` (`PAYMENT_FAKE_GATEWAY_SECRET` default `fake-gateway-dev-secret`);
  - `docker-compose.audit.yml:19` (`audit-fake-gateway-secret`);
  - `docker-compose.e2e.yml:62` (`e2e-fake-gateway-secret`);
  - `payments/fake.py:206` (`required_config = ("webhook_secret",)` is always met by the default, so `payments.E002` never fires);
  - `payments/checks.py:76-88` (`E004` keys on `DEBUG` only).
- Evidence: P2 signed a `succeeded` event with the compose default and sent it to `/api/payments/webhooks/fake`. The order became `fulfilled` and the balance went from 0 to 50, with no provider involved. A body signed with the `settings.py` default was refused (400) only because the audit compose overrides that default.
- Attack narrative:
  - Attacker: any learner on a stack with the fake gateway enabled. Today that is the audit and e2e stacks, bound to 127.0.0.1, or a dev `.env` copied to a server with `BIND_ADDRESS=0.0.0.0`.
  - Steps: create an order, then sign `{"type":"succeeded",…}` with the public string.
  - Gain: up to 5,000 credits per order, as often as wanted.
- Recommended fix:
  - Give `PAYMENT_FAKE_GATEWAY_SECRET` no default, and generate it per stack, as `make audit-up` already does for the persona password.
  - Have `FakeGateway.missing_config` refuse a secret shorter than 32 characters or equal to a known default.
  - Make `E004` also refuse the fake gateway when `PAYMENTS_LIVE_MODE` is true or `ALLOWED_HOSTS` holds a non-local host.
  - Tests in `tests/payments/test_safety_checks.py`.
- Fix size: S
- Related: B3a-016, PL-14, "For B4/D1"

### B3c-004 — A staff member can give their own account unlimited credits, or make it exempt, with no second person, cap or warning
- Severity: Low (needs a staff account; but staff two-factor is not built, B3a-017, and the admin login has no rate limit, B3a-007)
- Confidence: Confirmed (P4)
- Category: security (separation of duties)
- Where: `backend/console/services/wallets.py:59-93` (`WalletPanel.adjust`, `set_exempt`: no `user == actor` check). The erasure service does refuse this case (`erasure.py:353-354`, `cannot_erase_self`).
- Evidence (`B3c/p4_console_refunds.out`):
  ```
  staff gives itself 1,000,000: 200 30 -> 1000030
  staff exempts itself: 200 True
  ```
  Both actions were reversed afterwards; both are audited.
- Impact: one stolen staff password becomes unlimited free generation, and therefore an unlimited model bill on the owner's keys. The only control is the change log, after the fact.
- Recommended fix:
  - Refuse `adjust` and `set_exempt` on the actor's own account (`409 cannot_change_own_wallet`), as erasure does.
  - Cap a single give (B2b-007 and F2e-002 already suggest bounds).
  - Show self-grants and grants over N on the overview's attention list.
  - Tests in `tests/console/test_wallet_panel.py`.
- Fix size: S
- Related: F2e-002, B2b-007, B3a-017, B3a-007

### B3c-005 — A partial refund smaller than one queued period is taken from the active period instead; when that period is spent, a "shortfall" is written while the queued period of the same purchase later grants in full
- Severity: Low
- Confidence: Likely (code reading; the branch is untested, which B2b-005 notes)
- Category: correctness (money)
- Where: `backend/payments/clawback.py:38-52`. A queued period is cancelled only when `period.credits <= remaining`; otherwise it is skipped, and `claw_back` takes from the purchase's *started* buckets.
- Evidence:
  - Weekly Pro × 2 (200 credits, ₹294). Week 1 is active and spent; week 2 is queued.
  - A 25% refund owes 50 credits. Week 2 (100) is more than 50, so it is skipped. Week 1 has nothing left, so the shortfall is 50.
  - Week 2 then starts and grants 100. The learner has received 200 credits for 75% of the price, against 150 by the rule.
- Impact: up to one period's worth of credits created per partial refund or partial dispute, and a wrong shortfall. It needs a staff partial refund or a partial chargeback.
- Recommended fix:
  - When the owed amount is smaller than a queued period, reduce that period's `credits` by the owed amount (the latest period first), instead of skipping it.
  - Tests in `tests/payments/test_order_events.py`: "a 25% refund of two weeks, week one spent, leaves week two at 50 and no shortfall".
- Fix size: S
- Related: RF-02, B3c-001, B2b-005, B1b-002

### B3c-006 — The return-page poll turns learner requests into provider API calls, so farmed accounts can exhaust the provider's rate limit for everyone
- Severity: Low
- Confidence: Likely (reading; not run against a real provider)
- Category: security (availability / cost)
- Where: `backend/payments/views.py:124-134` (`OrderView.get` calls `OrderReconciler.refresh` synchronously on every GET of an open order older than 30 s); `stripe_gateway.py:176-190` (1 call per refresh); `razorpay_gateway.py:176-191` (1 to 2 calls).
- Evidence:
  - Throttle `payment_status` is 60/min per user, and each user may keep 3 open orders.
  - There is no per-order "asked recently" memo, so 60 GETs a minute make 60 provider calls a minute.
  - With 100 farmed accounts (B3a-001: unlimited verified accounts), that is about 6,000 calls a minute, which is in the range of Stripe's documented default limit. Once that limit is reached, `create_checkout` returns 429, which becomes `GatewayUnavailable` and then `502 gateway_unavailable` for real buyers.
- Recommended fix:
  - Ask the provider at most once per order per 30 s, using `cache.add(f"order-refresh:{id}", 1, 30)` or a `last_checked_at` column. Otherwise answer from the database.
  - Optionally move the refresh to a Celery task. B1b-009 already suggests both.
  - Test in `tests/payments/test_orders_api.py`: "two GETs within 30 s ask the provider once".
- Fix size: S
- Related: B1b-009, B3a-001, PL-12

### B3c-007 — The webhook throttle counts unsigned requests per client address, so a flood of junk can delay real provider callbacks
- Severity: Low
- Confidence: Suspected (reading; it depends on the edge, which is not deployed)
- Category: security (availability)
- Where: `backend/payments/views.py:144-145` (`ScopedRateThrottle`, scope `payment_webhook` = 600/min, `settings.py:294`, keyed by DRF's `get_ident` with `NUM_PROXIES=1`). DRF applies it in `initial()`, before `WebhookProcessor` checks the signature.
- Impact: provider callbacks come from a small set of provider addresses. If an attacker can make requests count against the same key, 600 bad requests a minute make real webhooks `429`. The attacker can do this when they share an address with the provider (for example an edge that collapses client addresses), or can choose the address (no edge proxy, B3a's `X-Forwarded-For` findings). Providers retry, and the 15-minute sweep settles the payment, so credits arrive late, not never.
- Recommended fix: drop the per-address throttle on the webhook, or apply it only to requests that fail the signature (count after `InvalidWebhook`). The 256 KB cap and a constant-time HMAC are already cheap. Test in `tests/payments/test_webhook_view.py`.
- Fix size: S
- Related: PL-07, B3a-001/012, F3-008

### B3c-008 — Info, decision to revisit: buy, spend and charge back leaves only a shortfall row; the account can keep buying and generating
- Severity: Info
- Confidence: Likely
- Category: design
- Where: `payments/events.py:123-136` (`_disputed = _refunded`); `console/services/payments.py:240-259` (shortfalls are listed only; RF-05 is accepted).
- Note:
  - A learner can buy 5,000 credits (₹10,000), spend them at once on generation, which is real model cost to the owner, and then file a chargeback. The system records a 5,000-credit shortfall and does nothing else. The same card or account can do it again.
  - RF-05 accepts "no resolved state", but nothing restricts buying or generation after a disputed shortfall.
  - Suggested: on a `disputed` event with a shortfall, set a flag that refuses new orders (`409 account_on_hold`) and puts the account on the abuse board. Also record the decision in CS §5.5.
- Related: RF-03, RF-05, B2b-009

---

## Existing findings confirmed or deepened (not repeated)

- **B1b-001 / B2b-001** (a plan edit changes existing purchases): I re-read `clawback.py:55-57`, `presenters.py:17` and `credits/plans/fulfilment.py:62-68`, and the code is unchanged. Not re-run on the stack; B2b's proof tests stand. B3c-005 is a separate clawback defect.
- **B2b-002 / F2f-007** (abandoned checkouts): P3 shows the limit holds under a race (8 parallel → 3 created, 5 × `409 too_many_pending`). Nothing on the server ends those 3 orders. Confirmed.
- **F2e-001** (refund in one click, blank = all): P4. A blank `amount` asked the provider for the whole 20,000 paise in one call, and the server has no confirm step. Confirmed on the backend.
- **F2e-002 / B2b-007** (give/take with no cap): P4, 1,000,000 credits in one call. Deepened by B3c-004 (self-grant).
- **B1b-014**: P4. `amount: "sNaN"` → 500, which on a `DEBUG` stack is the full Django debug page.
- **B2b-003, B2b-004, B2b-006, B1b-015, B1b-019**: re-read and still present. Not re-proved.
- **B3a-001** (signup credit farming): no payment-side interplay, except as the multiplier in B3c-006.
- **B2f-003** (probe calls outside the gateway): not in this slice's routes. Nothing to add.

## What's good (a fix must not break these)

- Signatures:
  - Fake and Razorpay: HMAC over the raw body, `hmac.compare_digest`.
  - Stripe: `t.body`, ±5 min, any `v1`, `v0` ignored.
  - An empty secret refuses instead of verifying.
  - P2: no header, a wrong header, an empty header, a re-serialised body and the wrong default secret all gave 400. Unknown or disabled gateways gave 404 before any parsing; 256 KB + 1 gave 413.
- Exact success match: 1 paisa, ×2 and USD each logged `amount_mismatch` and granted nothing (P2).
- Once-only events under the order lock plus the unique `(gateway, event_id)`. Twenty parallel copies, and twenty distinct success events, gave one grant. A `failed` after `fulfilled` is ignored. A refund while pending is ignored (P2).
- Refund ceilings: 10 parallel full-refund events stopped at `refunded = amount`, with the balance at 0 and never negative (P2). 10 parallel console refunds with distinct tokens produced 1 `asked` and 9 `all_asked`; one token sent 5 times asked once (P4). The order row lock, the `RefundAttempt` token and the provider idempotency key all hold.
- Ownership: order reads are owner-scoped (404), `Idempotency-Key` is scoped to the user, the price comes from the server only, and console money routes are 404 to learners (P1, P4).
- Secrets: `GatewayConfig.__repr__` hides values; Stripe and Razorpay error text strikes the keys out; httpx errors are reported by class name only; only the public key id goes to the browser.
- Console price edits add a versioned, audited row, and reserves keep the lines they charged (PR-14). Plan and settings edits are audited (see B2b-001 for what they wrongly change).
- `payments.E004` and `E005` run in `manage.py bootstrap` (a CLI command, so system checks run before `handle`), and `&&` keeps uvicorn from starting when they fail.

## Coverage ledger

| Unit | Status |
|---|---|
| `payments/urls.py`, `views.py`, `serializers.py`, `errors.py` | reviewed |
| `payments/events.py` (`OrderEvents`, `WebhookProcessor`) | reviewed; P2 |
| `payments/checkout.py` | reviewed; P1, P3 |
| `payments/gateway.py`, `registry.py`, `config.py`, `apps.py` | reviewed |
| `payments/fake.py` | reviewed; P2, B3c-003 |
| `payments/stripe_gateway.py`, `stripe_events.py` | reviewed (reading only; no Stripe test key used, no network) |
| `payments/razorpay_gateway.py`, `razorpay_events.py` | reviewed; P6 offline |
| `payments/refunds.py` | reviewed; P4 |
| `payments/clawback.py` | reviewed; P5, B3c-005 |
| `payments/fulfilment.py`, `lifecycle.py` | reviewed |
| `payments/reconcile.py`, `refund_reconcile.py`, `tasks.py` | reviewed (not run: no worker or beat on this stack) |
| `payments/models.py`, `presenters.py`, `admin.py`, `checks.py`, migrations 0001–0003 | reviewed (migrations: constraints only) |
| `console/views/payments.py`, `services/payments.py`, `services/revenue.py` | reviewed; P4 |
| `console/views/credits.py`, `services/wallets.py`, `services/credit_config.py`, `serializers_credits.py` | reviewed; P4 |
| `console/views/erasure.py`, `services/erasure.py` | reviewed (not run: B2b-004 covers the payment side) |
| `console/services/prices.py` | reviewed (model prices, read-only, no money path) |
| `credits/plans/desk.py`, `pricing.py`, `fulfilment.py`; `credits/ledger.py` `claw_back`/`release` | partial — read for context (slice a / B3b owns them) |
| `lessons/idempotency.py` | reviewed (used by `POST /payments/orders`) |
| Plan-holder expiry (`PeriodActivator`, `ExpiryService`) | not reviewed here — slice a / B3b; no time-travel on the stack |
| `tests/payments/**`, `tests/console/test_{payments_board,…}.py` | not reviewed — test quality belongs to B1b/B2b |
| Business rules PL-06…PL-14, RF-01…RF-05 | reviewed (security angle) |

## For B4/D1 (deployment)

- `PAYMENT_FAKE_GATEWAY_SECRET` has a public default; production must never set `PAYMENT_ALLOW_FAKE_GATEWAY`, and `DJANGO_DEBUG` must be false (B3c-003, B3a-016).
- `payments.E004` and `E005` run only from a management command. A production start that skips `manage.py bootstrap` (plain `uvicorn`/`gunicorn`), and every Celery worker, start without them. Run `manage.py check --deploy --fail-level ERROR` in the release step.
- `E005` keys on prefixes only (`sk_live_`, `rk_live_`, `pk_live_`, `rzp_live_`). A Stripe webhook secret carries no mode, and the code never compares an event's `livemode` with `PAYMENTS_LIVE_MODE`. Point the live endpoint only at production.
- Webhooks must reach Django with the raw body and the `Stripe-Signature` / `X-Razorpay-Signature` / `X-Razorpay-Event-Id` headers unchanged. The edge must not apply a per-address limit shared with provider addresses (B3c-007). Set `TRUSTED_PROXY_COUNT` to the real hop count.
- Never log request bodies of `/api/payments/webhooks/*` at the edge or in an APM, because a captured Razorpay dispute body can be replayed (B3c-002).
- Audit and e2e tooling:
  - `docker-compose.audit.yml` alone, without `docker-compose.audit-mock.yml`, passes the `.env` model keys (`GEMINI_API_KEY`, `GROQ_API_KEY`) into the audit backend. I started it that way first and noticed before any model call: the only model-path request returned `503 llm_not_configured`, and the backend was recreated with the mock file and checked for blank keys.
  - The audit compose also does not blank `STRIPE_WEBHOOK_SECRET` / `RAZORPAY_WEBHOOK_SECRET` from `.env`. They are unused there (only `fake` is enabled), but they should be blanked as the other keys are.

## Commands run

```
git rev-parse 'audit-baseline-2026-11-21^{commit}'; git diff --stat audit-baseline-2026-11-21
docker compose -p socra-audit -f docker-compose.yml -f docker-compose.audit.yml up -d db redis sandbox-build backend   # first start, no LLM call made
docker compose -p socra-audit -f docker-compose.yml -f docker-compose.audit.yml -f docker-compose.audit-mock.yml --profile e2e up -d db redis sandbox-build backend fake-llm
docker compose -p socra-audit ... exec -T backend sh -c 'printenv names → set=yes/no'   # values never printed
docker compose -p socra-audit ... exec -T backend python manage.py seed_registry --file /tests/e2e/fake_registry.json
docker compose -p socra-audit ... exec -T backend python manage.py audit_seed --skip-history
python3 docs/audit/2026-11-21/B3c/p1_orders.py ... p6_razorpay_dispute_replay.py   # outputs in B3c/*.out
docker compose -p socra-audit -f docker-compose.yml --profile e2e down -v --remove-orphans
git status --short   # only docs/audit/2026-11-21/, prompt, and the orchestrator's AUDIT-RULES.md line
```
No `pip-audit` or dependency advisories were run for this slice; B3a-008 covers Django, and the payment adapters use only `httpx` and `hmac`. No worktree was created, because every proof ran against the throwaway stack.
