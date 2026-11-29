# F2e: Console II, models, routing, settings, people, credits, payments, sign-in, testimonials, audit (frontend code)

## 1. Header

- **Stage:** F2e (frontend code, slice 5 of 6), paths per `00-scope-map.md` §4.3.
- **Agent:** frontend-code audit agent, Sonnet 5.5, effort low-to-medium.
- **Baseline:** tag `audit-baseline-2026-11-21`, SHA `c56dc680c3c238d948894a63bb2b21cc09182bcb`. `git diff --stat audit-baseline-2026-11-21 -- frontend` is empty (the working tree matches the tag for `frontend/`).
- **Date:** 2026-11-23. **Mode:** none (read-only: no Docker, no browser, no live calls, no network). **Live tokens / spend:** 0 / $0.00.
- **Tooling rule followed:** `next typegen`, `tsc`, ESLint, `bun test` and knip ran only in a temp copy of `frontend/` under the session scratchpad (`node_modules` symlinked). Nothing was written into the repo except this report and `docs/audit/2026-11-21/F2e/`.
- **Not done here:** `next build` (route sizes and first-load JS belong to F1, which builds once for the whole frontend). No browser, so every UX finding is from the code (Likely) unless a model-level proof is attached (Confirmed at model level).

## 2. Summary

Slice read in full: 8 component folders (35 files, about 3,500 lines), 13 `lib/` classes and the three `lib/console-*` folders (about 2,300 lines of source), and all 18 test files beside them. For cross-checks I also read the console `ConsoleApi`, `ConsoleQueries`, `ConsoleFailure`, `SaveBar`, `UnsavedChangesGuard`, `ConfirmDialog` and `FieldRow` (F2a/F2d scope, not audited), and the backend serializers and services each screen talks to.

The code is in good shape for a staff tool. Logic sits in pure, tested classes; there is one API client; every form has a busy guard; polling and queue loops stop on unmount; the wallet adjustment and the refund both carry a per-form token that makes a double submit safe; erasure needs the typed email; the sign-in "vouching" actions need a typed reason that matches the server's 10-character rule; routing and settings are edited as local drafts with a save bar and an unsaved-changes guard, and a profile "apply" only loads the draft and saves nothing. Tools are clean: `tsc --noEmit` 0 errors (`strict: true`), ESLint 0 problems, `bun test` 379 pass / 0 fail over the slice's 18 files.

What matters:

1. **The money screens move money in one step.** A refund goes to the payment provider on a single click, with a blank box meaning "everything that remains" (F2e-001). Give/take credits and the "work costs nothing" switch have no confirmation, no cap and no reason for the switch (F2e-002).
2. **The Plans section tells staff something the backend does not do.** It says "a purchase already made keeps what it cost and what it gives"; B2b-001 proves it does not (F2e-003). Prices, plan fields and credit rules save immediately with no review step, and 0 is accepted everywhere (F2e-004).
3. **Two "credit rules" boxes do nothing** (`repair_cost`, `repair_window_hours`, both settled for removal at CP2) and the rest of that list has no help text (F2e-005).
4. **The model form's price boxes edit a legacy price the server ignores** once a dated price row exists (F2e-006).
5. **The change log cannot describe 20 of the 29 actions it receives**, including every money, people and sign-in action (F2e-007).

No Critical or High finding. The F2e-001/002/004 trio is the one to fix before staff use the console on live money.

| Severity | Count |
|---|---|
| Critical | 0 |
| High | 0 |
| Medium | 7 |
| Low | 6 |
| Info | 1 |

Settings forms against the CP2 decisions (STATUS.md): BD-01 is honoured (Fail line must be below the Excellent line, ranges 0..100, wording "under" / "over", so exactly 90% stays Normal; client rule equals `FlowSettings.clean`); PR-19 and SK-01 are not (F2e-005); MK-06 does not touch this slice.

## 3. Findings

Each finding's heading (Structure, Server/client, Data and cache, Jobs, Forms, Errors, State, Types, Rich content, Hygiene) is in its Category line. Server/client, Jobs and Rich content had no findings (section 5). Proof tests are in `docs/audit/2026-11-21/F2e/f2e-proofs.test.ts` (copy into a temp copy of `frontend/lib` and run `bun test lib/f2e-proofs.test.ts`).

### F2e-001 — A refund is asked from the provider in one click, with no confirmation of the amount, and a blank box means "all that remains"
- Severity: Medium
- Confidence: Likely (clear from code; no browser run)
- Category: ux / correctness (Forms)
- Where: `components/console/payments/payments-view.tsx:260-305` (`RefundBox`), `:307-335` (`RefundLine`, "Mark as failed"), `lib/console-credits/forms.ts:30-45` (`RefundForm`)
- Evidence:
  ```tsx
  <form onSubmit={(e) => { e.preventDefault(); void send(); }} ...>
    <TextBox ... placeholder="all that remains" .../>
    <Button type="submit" disabled={busy || !typed.ok}>{busy ? "Asking…" : "Refund"}</Button>
  ```
  `send()` calls `consoleApi.refund(order.id, RefundForm.body(token, typed.rupees))` immediately. There is no dialog that says "Refund ₹499 to <email> through Stripe?", and `RefundForm.amount("")` is `{ok: true, rupees: ""}`, which the API reads as the whole remaining amount. Enter in the amount box also submits. The only checks are the format (up to 7 digits and 2 decimals, above 0); the amount is not compared with `left`, which the label shows (`RefundForm.amount("99999.99")` is accepted: proof `F2e-010` test). "Mark as failed" (`RefundLine`) is also one click.
- Impact: money leaves for the learner at the provider and cannot be taken back from the console. A mistyped amount ("5000" for "50.00", within the order's remaining total) or an accidental Enter in an empty box refunds in full. The token protects against a double submit only, not against a wrong first one. A refund then also claws credits back from the learner's wallet when the provider's refund event arrives (RF-02). The server refuses more than remains and makes the button two clicks ("Refund…" then "Refund"), so this is Medium, not High.
- Recommended fix: use the existing `ConfirmDialog` (`confirmVariant="destructive"`) opened by the form's submit, with a sentence built by a new `RefundForm.summary(order, rupees)` ("Refund ₹250.00 of ₹499 to asha@example.test through Stripe. This cannot be undone."); make a blank amount an explicit "Refund all that remains (₹499)" choice rather than the default of an empty box; add a client check `amount <= refundable`. Same dialog (default variant) for "Mark as failed", with the sentence the server already uses ("only when the provider cannot be asked"). Tests: `forms.test.ts` for the summary and the over-limit message (fail without the fix); e2e: add the refund form to `console-credits.spec.ts` (see F2e-012).
- Fix size: S
- Related: B2b / B3c (refund desk, RF-01..RF-04); `docs/architecture/credits-system.md` §5.5

### F2e-002 — Give/take credits, and the "work costs nothing" switch, need no confirmation, have no cap, and the switch needs no reason
- Severity: Medium
- Confidence: Likely
- Category: ux / security (Forms)
- Where: `components/console/people/wallet-view.tsx:83-110` (`adjust`, `exempt`), `:134-155`; `lib/console-credits/forms.ts:1-28` (`AdjustForm`)
- Evidence:
  ```ts
  if (!/^[+-]?\d{1,7}$/.test(trimmed)) return null;    // up to +/-9,999,999, any non-zero
  if (!reason.trim()) found.reason = "Say why ...";      // one character is a reason
  ```
  `adjust()` posts straight away; the button text changes ("Give 500 credits") but nothing asks "are you sure". The server has no upper bound on `amount` (`AdjustInputSerializer.amount` is a plain `IntegerField`) and only requires a non-empty reason. The exempt `Switch` calls `consoleApi.setExempt` on one click with no reason (the audit entry `credits.exempt` has no reason field), and an exempt learner's lesson cost is the provider's bill for as long as the switch stays on.
- Impact: a typo ("5000" for "50") creates ₹10,000 of never-expiring credits (at ₹2 each) that the learner may spend before staff notice; the ledger records it and a negative adjustment can undo it, but only if unspent. A mis-click on the exempt switch makes a learner's usage free with no explanation in the change log. Staff are few and the actions are audited, so Medium.
- Also: the token (made at page load, kept after a failure) is correct for a retry, but a retry with a *changed* amount after a lost response is answered with the first movement (`Ledger.adjust` returns the earlier row when the key is seen) and the toast still says "Done". Rare; the fix is to make a new token whenever the amount or reason changes after a failed attempt.
- Recommended fix: `ConfirmDialog` (default variant for small amounts, destructive above a threshold such as 1,000 credits or any take) that repeats "Give 500 credits to asha@... because: <reason>"; require a reason (min 10 characters, like the sign-in actions) for the exempt switch and send it; server-side cap `max_value` on `amount` (B2f/B3f). Tests: `AdjustForm` summary and threshold; fail-without by removing the confirm step in a throwaway worktree.
- Fix size: S-M
- Related: GR-07, PR-18; `docs/architecture/credits-system.md` §9

### F2e-003 — The Plans section says a purchase keeps what it cost and gives, but a plan edit changes in-flight and past purchases (B2b-001)
- Severity: Medium (High at the backend; here the screen invites the mistake)
- Confidence: Confirmed by reference (B2b-001 has three passing proofs)
- Category: spec-mismatch / ux (Forms)
- Where: `components/console/credits/credits-view.tsx:182` (Section description), `:22-28` (`PLAN_FIELDS`), `:196` ("Offered" help)
- Evidence: `description="What can be bought. An edit changes what is bought next; a purchase already made keeps what it cost and what it gives."` B2b-001: `ClawbackService.credits_of`, `OrderPresenter.of` and `PlanFulfilment._plan` read the live `Plan` row, so editing `credits` or `period_days` between checkout and payment, or before a later refund, changes what the purchase grants and what a refund takes back (a full refund after an edit down leaves the learner 200 of 400 credits in the proof).
- Impact: staff run a routine promotion change, trust the screen's promise, and create credits or phantom shortfalls. The promise is also in the console's API docstring and in design §4.26, so the root fix is B2b-001; until then the screen should not make the promise.
- Recommended fix: after B2b-001 is fixed, nothing to do here. Until then, change the Section description to say plan edits also affect purchases not yet paid or refunded, and put the plan fields behind a `ConfirmDialog` that names the plan and the old and new values. Tests: none needed in this slice beyond the dialog's text builder.
- Fix size: S (UI) / see B2b-001
- Related: B2b-001, B1b-001; DS §4.26 (console 10.9)

### F2e-004 — Prices, plans and credit rules save immediately with no review step, and the boxes accept 0 and up to 999,999,999
- Severity: Medium
- Confidence: Likely (proof of the accepted values in `f2e-proofs.test.ts`)
- Category: ux / correctness (Forms)
- Where: `components/console/credits/credits-view.tsx:131-167` (`save`), `lib/console-credits/field-draft.ts:44-49` (`FieldDraft.whole`), `lib/console-credits/price-draft.ts:29` (`PriceForm.errors`)
- Evidence:
  ```ts
  return /^\d{1,9}$/.test(text) ? Number(text) : null;          // field-draft.ts:48
  FieldDraft.errors({ price_paise: 14700 }, { price_paise: "0" })  // => {}  (proof)
  if (!/^\d{1,6}$/.test(boxes.credits.trim())) ...                 // price: 0..999,999
  ```
  The save bar's note is "Each change is written to the change log"; there is no before/after list of what will be sent, and no confirmation. A price edit is "the next reserve uses it" for every learner at once (PR-13/PR-14), and a plan's price is typed in paise ("14700" for ₹147), so a missing digit is a 10x error. The page promises "Whole numbers; the server checks the limits" for credit rules, but the server applies only the model's validators (`MinValueValidator`/`MaxValueValidator` on a few fields; `ModelSerializer.save()` does not call `CreditSettings.clean()`, so `min_one_time_credits > max_one_time_credits` is accepted by the console, Suspected: not run).
- Impact: a staff slip makes lessons free (price 0, "0 is allowed" is the screen's own text), makes a plan cost ₹1.47, or sells it for ₹14,700, on the live buy page within seconds; the change log holds it but nothing stops it. Medium because a revert is one more edit.
- Recommended fix: on Save, show a list built from `PriceForm.changes`/`FieldDraft.patch` ("lesson.check: 3 to 0 credits; weekly_pro price: ₹147 to ₹1.47") in a `ConfirmDialog`, and flag any price of 0, any plan price under ₹1 or over ₹10,000 and any change of more than 3x with a warning line. Show a plan price in rupees beside the paise box. Add `min_one_time_credits <= max_one_time_credits` to the serializer (B2f). Tests: a `ChangeSummary` class beside `price-draft.ts` with its unit tests.
- Fix size: M
- Related: PR-13, PR-14, PL-02; B2b-001; F2e-003

### F2e-005 — "Credit rules" lists every setting generically: two boxes do nothing (CP2) and none has help text
- Severity: Medium
- Confidence: Confirmed (backend fields and the code that renders them)
- Category: spec-mismatch / ux (Forms)
- Where: `components/console/credits/credits-view.tsx:205-212` (`Object.keys(settingsSaved).map(... humanize(field))`), `:30-33` (`humanize`); backend `credits/models.py` `CreditSettings.repair_cost` (line 404) and `repair_window_hours` (405)
- Evidence: the Credit rules section is generated from the API's keys, so it shows "Repair cost" and "Repair window hours" as live, editable boxes. The CP2 decisions (STATUS.md, PR-19 and SK-01) settled that the versioned `ActionPrice` `streak.repair` is the source of truth and that the window is the previous day only; nothing reads either setting. The model's `help_text` ("A missed day can be repaired within this") is not sent to the UI, and the labels come from `key.replaceAll("_", " ")` ("Orphan minutes", "Purchased notice show days", "Max queued periods"), which staff cannot map to behaviour.
- Impact: staff change "Repair cost" to 3 and nothing changes (the price list still says 1); the page tells them "The next reserve and the next purchase use the new values". Same for the window. Other rules (`orphan_minutes`, notice days) are changed blind.
- Recommended fix: remove the two settings (B2a, already decided) and, in the same change, have the console serializer send each field's `help_text` and verbose name so the page shows them (`CreditsConfig.settings` becomes `[{key, label, help, value}]`), or keep a typed label/help table in `lib/console-credits/`. Tests: a label/help test that every key the API returns has an entry (fails when a setting is added without words).
- Fix size: S-M
- Related: PR-19, SK-01 (CP2 SETTLED), B2a; X1 (types)

### F2e-006 — The model form's two price boxes edit the legacy price, which the server ignores once the model has a dated price row
- Severity: Medium
- Confidence: Confirmed at model level (proof `ModelForm.changes` sends only the legacy field) plus backend read
- Category: correctness / ux (Forms)
- Where: `components/console/models/model-dialog.tsx:80-84,172-173` (`price`), `lib/model-form.ts:171-183` (`settings`), `lib/model-catalog.ts:88-94` (`priceIn`/`priceOut`)
- Evidence: the dialog labels the boxes "$ per million tokens in / out" with help "Dollars, blank if unknown." The table shows `model.price ? model.price.input : model.input_cost_per_mtok`, i.e. the in-force `ModelPrice` row first. Backend: `llm_registry/costing.py` `RateCard.legacy` "used only when it has no price rows"; `docs/architecture/model-registry.md:60` says the typed price is **legacy** and "Prefer `ModelPrice`". Proof: for a model with a dated price of 0.15/0.60, typing 9 in the box yields the patch `{"input_cost_per_mtok":"9"}`, no change to what a call costs, and the table still shows 0.15.
- Impact: staff correct a wrong price in the only place the console offers, save, see "saved", and the usage page, budget and per-lesson cost stay wrong. This is the number the owner uses to judge cost per lesson (L1b, X3).
- Recommended fix: when `model.price && !model.price.legacy`, make the two boxes read-only with the text "This price comes from <source> read on <date>. Add a new dated price in the Django admin"; show the box only for models with no dated row, labelled "Price (legacy)". Or add a dated-price form to the console (backend: B2f/B3f). Tests: `ModelForm.priceEditable(model)` unit tests.
- Fix size: S
- Related: MR (`model-registry.md`); `ModelCatalog.priceSource`

### F2e-007 — The change log cannot describe 20 of the 29 actions it receives, including every money, people and sign-in action
- Severity: Medium
- Confidence: Confirmed at model level (proof prints each sentence)
- Category: correctness / ux (Hygiene)
- Where: `lib/console-audit.ts:7` (`AREA_OF`), `:57-86` (`AuditText.sentence`), `:25-52` (`AuditAreas`); backend actions grepped from `console/services`, `console/views`, `payments`, `credits`
- Evidence: the screen knows 9 actions (`model.*` x4, `provider.update`, `node.update`, `flow_settings.update`, `run.retry`, `run.cancel`). The backend also writes `credits.adjust`, `credits.exempt`, `credits.give_plan`, `credits.price`, `credits.plan`, `credits.settings`, `payments.refund`, `payments.refund_failed`, `learner.erase`, `learner.verification_marked|resent|unlocked`, `signup.approved|resend|unlock`, `auth_settings.update`, `testimonial.create|update|delete|reorder` (20). Proof output:
  ```
  credits.adjust  => "Ran credits.adjust on 0b6f3c1e-aaaa"  area: null
  payments.refund => "Ran payments.refund on 0b6f3c1e-aaaa"  area: null     (same for the others)
  ```
  They fall to the `default:` branch, and `AuditAreas.OPTIONS` has only Routing, Models, Settings, Runs, so no filter reaches them. The target is a bare learner UUID or order UUID, with no name, no amount and no reason in the sentence (the before/after table has them, behind "Show changes").
- Impact: the page is titled "Every change made in the console", and it is the only screen where staff review who gave credits, who refunded whom, who vouched for an account, who published a testimonial. For the money actions it reads as noise, and an owner scanning for a wrong refund or a large grant cannot filter to it.
- Recommended fix: add sentence builders and two more areas ("Credits & payments", "People") in `AuditText`/`AuditAreas` (new classes registered per action, the Open/Closed way the repo uses elsewhere): "Gave 50 credits to <learner> (reason: ...)", "Asked a refund of ₹250 on order ab12 (Stripe)", "Approved sign-up of <email>"; have the API include a `target_label` (email for learner targets) so the sentence is not a UUID. Add a guard test that lists every action string the backend writes (`console/audit` constants) and fails when the frontend has no sentence for it. Note the backend must keep names and emails out of the snapshot of an erased learner.
- Fix size: M
- Related: F2d (change-log reads not audited); B3f; DS §4.26 (console)

### F2e-008 — Model tests: real provider calls with no warning, duplicate probes of queued models, and every failure reads "could not be sent"
- Severity: Low
- Confidence: Confirmed at model level (proof `probe calls: 1,3,2,3`)
- Category: correctness / ux (Jobs / Errors)
- Where: `components/console/models/use-model-tests.ts:42-86`, `components/console/models/models-view.tsx:38-40`, `lib/probe-queue.ts:42-48`
- Evidence: "Test all models" starts a probe of every enabled model that has a key (the page says "Test sends one tiny request and checks structured output"; the spec calls it a real call, 20 s each). `testing` holds only ids whose probe has started, so while `testAll` has 2 running and 3 waiting, the Test button of a waiting model is enabled; clicking it starts `queue.run([3])`, and `testAll` later probes model 3 again (proof: calls `1,3,2,3`). `ProbeQueue.attempt` turns every thrown error (404 for a deleted model, 429 from the console throttle, 502, an expired session) into "The test could not be sent. Check the connection and try again."
- Impact: a few wasted provider calls on free-tier models whose rate limit the registry protects; a misleading reason when the real one is a 429 or 404. Probes use the saved model only (the dialog cannot test unsaved values), which is the safe choice: a draft is never probed.
- Recommended fix: mark ids as `queued` in `testing` when `testAll` starts (`setTesting(new Set(ids))`) so the buttons disable; map the thrown error through `ConsoleFailure.of(error).message` in `ProbeQueue.attempt` (injectable) so a 429 says "Try again in 12 seconds"; one confirm line on "Test all" ("This makes up to N real calls to the providers"). Tests: `probe-queue.test.ts` case where `probe` throws a 429 `ApiError`.
- Fix size: S
- Related: B3f (probe makes real calls; throttle); `docs/architecture/model-registry.md` (probe)

### F2e-009 — The "where learners go" preview and its help text overstate mastery when the strict switch is off
- Severity: Low
- Confidence: Confirmed (model-level proof + backend read)
- Category: spec-mismatch (Hygiene)
- Where: `lib/flow-bands.ts:34,57-60` (`FlowBands.thresholds`/`zone`), `components/console/settings/settings-view.tsx:117` (help), `lib/flow-bands.ts:47` (legend text)
- Evidence: with `mastery_requires_all_correct = false`, the preview draws 9 of 10 as "study" (proof: `9:study 10:study`) and the help says "Off: a score of total − 1 also counts as mastered". The server (`graph/grading.py:RoutingPolicy.route_for`) requires `all_hard and correct >= total - 1`: a 9 that missed a hard question goes to the lesson. The legend text does say "(the hardest questions must all be right)", so the page contradicts itself.
- Impact: staff reading the grid or the help believe every 9 skips the lesson. No effect on learners.
- Recommended fix: draw the total−1 cell as a fourth "partly" shade ("study sheets if the hard questions are right, otherwise the lesson") and reword the help to "a score of total − 1 counts when both of the hardest questions are right". Tests: `flow-bands.test.ts` for the new cell state.
- Fix size: S
- Related: BD-02; CP2 (BD-01 KEEP is honoured)

### F2e-010 — Routing saves a whole step per request (last write wins); the "no model can be added" note shows while models load or fail; only the first 100 models are loaded
- Severity: Low
- Confidence: Likely
- Category: correctness / state (Data and cache)
- Where: `lib/routing-draft.ts:12-31` (`RoutingDraft.input`), `lib/routing-save.ts:30-45`, `components/console/routing/node-editor.tsx:124-126`, `lib/console-queries.ts:70-73` (`models`: `pageSize: 100`, `results` only)
- Evidence: `PUT /console/nodes/{key}` sends the whole step (settings and every binding, including fields the page cannot edit such as `fall_through_on`, `max_output_tokens`, per-binding overrides); focus refetch is switched off on this page on purpose, so a second staff session's saved change is neither seen nor merged, and Save overwrites it. In `NodeEditor`, `models={models.data ?? []}`: while the models query is loading or has failed, `fallbacks` is empty and the editor says "No other model can be added: each one that is switched on and has its provider's key set is already here", which is false. `consoleQueries.models()` reads one page of 100 and never follows `next`.
- Impact: with one or two staff and about 10 models none of this bites today; a second tab or a 101st model silently loses data or hides choices.
- Recommended fix: send `updated_at` (or a version) with the PUT and have the API answer 409 on a stale step (backend ask: B2f); render "Loading models…" / the error instead of the empty-list sentence; follow `next` in `models()` or use a `PageWalker`. Tests: `RoutingSaver` 409 case; a model-count test in `console-queries`.
- Fix size: M
- Related: F2d (shared query helpers); B3f

### F2e-011 — Form tokens are made with `crypto.randomUUID()` during render, which does not exist on a plain-HTTP origin
- Severity: Low
- Confidence: Likely
- Category: correctness (State)
- Where: `components/console/people/wallet-view.tsx:56,93`, `components/console/payments/payments-view.tsx:34`
- Evidence: `useState(() => crypto.randomUUID())`. `crypto.randomUUID` is defined only in secure contexts (HTTPS or `localhost`). Opening the console at `http://<LAN address>:3000` (a phone or a second machine on the same network, a common dev habit) makes the wallet page throw at render and shows the console's error page; the payments list throws when "Refund…" is opened. `components/payments/use-buy.ts:23` has the same call but lazily.
- Impact: dev and staging only (production is HTTPS), but the failure looks like a broken page.
- Recommended fix: a small `FormToken.make()` in `lib/` that uses `crypto.randomUUID` when present and `crypto.getRandomValues` otherwise; use it in the three places. Test: with `crypto.randomUUID` undefined it still returns a v4 UUID.
- Fix size: S
- Related: F2a (idempotency keys)

### F2e-012 — No browser or component test covers the Models, Routing, Settings, Audit, refund and plan-edit screens
- Severity: Low
- Confidence: Confirmed (grep of `e2e/tests` and `e2e/spec-map.json`)
- Category: test-gap
- Where: `e2e/tests/console.spec.ts` (2 tests: staff see the console; signed-out redirect), `console-credits.spec.ts` (price edit, wallet reason, payments opens, erasure), `console-signin.spec.ts` (approve, verification, abuse, learners filter), `landing.spec.ts` (testimonials)
- Evidence: no spec opens `/console/models`, `/console/routing`, `/console/settings` or `/console/audit`; the refund form and the plan fields are not driven (payments is only "opens"); the unit tests for these `lib/` classes are good (379 tests) but the components have none (consistent with the repo's "logic in `lib/`" rule), so the draft/save wiring (`useRoutingEdits`, `SettingsView.save`, `CreditsView.save` partial-failure path) is untested. `e2e/spec-map.json` maps `frontend/components/console/**` to `@console` correctly, so a change would run the specs above and none that touches these pages.
- Impact: the screens that change which model answers learners, how a quiz is routed and what a refund does can break in wiring with every check green.
- Recommended fix: three short specs: (1) routing: reorder two models, save, reload, the saved order shows; (2) settings: set Fail above Excellent, see the field error, fix and save; (3) payments: open Refund, type an amount, confirm in the dialog from F2e-001, see "Waiting for the provider"; plus a `CreditsView.save` partial-failure test with a fake `ConsoleApi`. Add each spec to `e2e/spec-map.json` in the same change.
- Fix size: M
- Related: `docs/process/testing.md`; X2

### F2e-013 — Hygiene: failures of non-publish actions are shown under "Publishing", knip hits, and the same load/error/skeleton ladder repeated in 11 views
- Severity: Low
- Confidence: Confirmed (knip, grep) / Likely (the rest)
- Category: code-quality / dead-code
- Where: `components/console/testimonials/testimonials-view.tsx:85-89` (`refusals`), `:109-123` (`run`); `lib/console-credits/queries.ts:9`, `lib/console-testimonials/queries.ts:8`, `lib/flow-bands.ts:10-11`, `lib/model-catalog.ts:8,17`, `lib/console-credits/types.ts:3,73,101`, `lib/console-signin/types.ts:4,5,7`; the early-return ladder in `models-view`, `routing-view`, `settings-view`, `credits-view`, `wallet-view`, `verification-view`, `abuse-view`, `learners-view`, `signups-view`, `audit-view`, `testimonials-view`
- Evidence: `refusals()` returns `{ is_published: message }` for any non-field failure, including a failed reorder, a delete, or a refetch that failed after a successful save (`run` awaits `reload()` inside the same `try`, so a network blip after a successful change reports "failed" and the form then shows the message beside the Publishing box). knip (confirmed by hand, all used only inside their own file or as types): 2 exported classes (`CreditQueries`, `TestimonialQueries`: the instances are what is imported) and 9 exported types in this slice (the other knip hits are outside the slice or `public/sandbox/*` false positives). Eleven views repeat the same `error && !data` / `isPending` / skeleton block with the same header variable.
- Impact: a misleading message in a rare case; clutter.
- Recommended fix: return `{ _form: message }` for non-field errors and show it above the form; move `reload()` out of the `try` that decides "failed"; un-export the unused names; a `ConsoleScreen` wrapper for the ladder is optional.
- Fix size: S
- Related: knip output `docs/audit/2026-11-21/F2e/knip.out`

### F2e-014 — Info: consent is a bare checkbox; a deleted testimonial's name stays in the change log; staff see more personal data than the pages say
- Severity: Info
- Confidence: Likely
- Category: privacy
- Where: `lib/console-testimonials/testimonial-form.ts:51-55`, `components/console/testimonials/testimonials-view.tsx:174`, `components/console/signin/verification-view.tsx:365-369`, `components/console/people/learners-table.tsx`
- Evidence: publishing needs `consent_confirmed`, a boolean ticked by staff; no date, source or note is kept about how the learner agreed (the DB constraint enforces the checkbox, not the consent). The delete dialog says "The change log keeps what it said": `testimonial.update/delete` snapshots keep name, context and quote after deletion, which matters if the person later asks for erasure (the learner erasure only scrubs the learner's own log text). The verification page shows a learner's signup IP address (kept 30 days), mail errors and email domain; the Learners list shows name, email, level, goal and last activity. These reads are not audited (already noted in F2d).
- Impact: none today; relevant to a privacy review before the testimonials go on the public landing page, and to DPDP-style requests.
- Recommended fix (decision to revisit): add a consent note and date to the testimonial (a text box "where did they agree" with a minimum length, like the reason boxes), and scrub testimonial snapshots when the testimonial is deleted.
- Fix size: S-M
- Related: B3f, F3; the testimonial consent rule in the marketing spec (published needs consent and not-sample)

## 4. What's good (a fix must not break these)

- **One token per form**: the wallet adjustment and the refund both send a UUID made when the form is drawn, so a double submit moves credits and money once; after a failure the token is kept, which makes a retry safe (`wallet-view.tsx:56`, `payments-view.tsx:34`).
- **Implicit submit is blocked when busy**: every form uses a real `<form onSubmit>` whose submit button is `disabled={busy}`, so Enter cannot double-send.
- **Erasure**: needs the typed account email (`EraseForm.matches`: any case, spaces ignored, nothing else), the panel lists what is deleted, kept and written off before the click, and blocked cases (own account, staff, already erased) are worded from the API's code.
- **Vouching actions** (`ReasonAction`): a typed reason of at least 10 characters (the server's rule), text kept on failure, cleared on success, and the warning about confirming out of band is on the form.
- **Draft vs saved on Routing, Settings and Credits**: local drafts, one save bar, an unsaved-changes guard, focus refetch switched off on exactly these queries so an edit in progress is never replaced, and a profile "apply" only loads the draft (the dialog says so, marks steps whose unsaved edit it would replace, and skips blocked steps).
- **Routing safety**: a step always keeps at least one model (`canRemove`), required steps cannot be switched off, only models that are on and have a key can be added, partial saves keep what worked and list what did not per step (`RoutingSaver`).
- **Probes** test the saved model only (never a draft), two at a time, stop starting new ones when the page is left (`signal.stopped`), and keep the result on the row from the server's own `last_probe`.
- **Settings validation** mirrors the model validators (ranges), the Fail/Excellent ordering (BD-01) and the quick-check size (`prereq_trigger_max_correct <= 5 x per-band`); a box holding nonsense is never sent (`FlowSettingsForm.patch`), and a field the API refuses is shown next to its box.
- **Never shows**: keys (only the variable name), codes or hashes (the verification page shows state and tries only), a provider key in any toast.
- **Unit tests** are thorough for the pure classes (379 tests, 18 files, headers present) and every money rule in `console-credits` has a fail-without in a test.

## 5. Checklist results by heading

- **Structure:** components are thin and small (largest `credits-view.tsx` 228 lines); logic in `lib/` classes; one design system (tokens, `Button`, `StatusPill`, `FieldRow`). See F2e-013 for the repeated ladder.
- **Server/client:** every view is a client component under a server `page.tsx`; none imports server-only code; `NEXT_PUBLIC_DJANGO_ADMIN_URL` is read once in `learners-table.tsx` (a link base, not a secret; `AdminLinks.userChange` accepts only http/https). If D1 follows F3's advice to block `/admin` at the edge, that link stops working for staff. No finding.
- **Data and cache:** one `ConsoleApi`; query keys all start with `["console", ...]`; focus refetch is deliberately off for routing, settings, credits and testimonials. One user's data cannot be cached for another (all calls are cookie-authenticated `/api` proxy requests; the console client is per session). Findings F2e-010 (stale step overwrite, 100-model cap).
- **Jobs:** the only long-running work is the probe queue; it stops on unmount and has no double-poll (F2e-008 is about duplicates between two callers). The abuse board polls every 60 s via TanStack and stops with the page.
- **Forms:** F2e-001, 002, 004, 006, 011.
- **Errors:** 404 (reload message), 429 (retry-after), 409 (`model_in_use`, sign-in refusals), 400 field errors (all handled by `ConsoleFailure`); 401/403/402 are not reachable on console routes (404 contract). Silent `catch {}`: `ProbeQueue.attempt` (F2e-008) and `ModelForm.params` (returns `null`, by design). `error.tsx` for the area exists (`app/console/(shell)/error.tsx`, F2d).
- **State:** no derived state stored twice; effects clean up (`useModelTests`, `UnsavedChangesGuard`). F2e-010, F2e-011.
- **Types:** see section 6. `as number` in `RoutingDraft.input` (`model: b.model as number`) sends `null` for a missing model: the API answers 400 for that whole step, and the editor then shows the reason; acceptable, documented in the "Remove" button flow.
- **Rich content:** none rendered as HTML or Markdown in this slice; every server string is text. Nothing for F3.
- **Hygiene:** F2e-013; hydration: none of these views render dates or random values on the server (all data arrives by client query); `lang` is set on the learner language column.
- **Accessibility:** icon buttons carry `aria-label` (`Test x`, `Move x up`, `Delete x`), tables have captions and `scope`, switches use `aria-labelledby`, drag-and-drop has a keyboard sensor and announcements plus move-up buttons. No finding.
- **i18n:** the console is English only by design; no Hindi font needs.
- **Tests:** F2e-012.

## 6. Hand-written API types and their endpoints (for X1)

All of these are hand-written (the backend has `@extend_schema`, but no generated client exists). X1 should compare each with the serializer named.

| Type (file) | Endpoint(s) | Backend serializer to compare |
|---|---|---|
| `ConsoleProvider`, `ProviderChanges` (`lib/types.ts:736,748`) | `GET /console/providers`, `PATCH /console/providers/{key}` | `console/serializers.py` provider serializers |
| `ConsoleModel`, `ConsoleModelFields`, `ModelCapabilities`, `ModelPrice`, `NextPrice`, `NewModel`, `ModelChanges`, `ProbeResult`, `ProbeCheck` (`lib/types.ts:751-815`) | `GET/POST /console/models`, `PATCH/DELETE /console/models/{id}`, `POST /console/models/{id}/probe` (`ModelInUseExtra`: the 409 `extra.nodes`) | `ConsoleModelSerializer` (`serializers.py:441`), `ModelPrices` |
| `ConsoleRouting`, `NodeRouting`, `RoutingBinding`, `BindingLayer`, `BindingInput`, `NodeRoutingInput` (`lib/types.ts:819-875`) | `GET /console/nodes`, `PUT /console/nodes/{key}` | routing serializers |
| `RoutingProfile`, `ProfilePreview`, `RoutingThresholds` (`lib/types.ts:877-890`) | `GET /console/profiles`, `POST /console/profiles/{name}/preview` | routing/profile serializers |
| `FlowSettingsValues`, `ConsoleFlowSettings` (`lib/types.ts:893-919`) | `GET/PATCH /console/flow-settings` | `FlowSettings` model serializer (range copies in `lib/flow-settings-form.ts` `RANGES` duplicate the model validators by hand: check each of the 16 numeric ranges; I compared them with `lessons/models.py` and found them equal) |
| `ConsoleLearner`, `LearnerSummary`, `LearnerPage`, `SigninFilter` (`lib/types.ts:921-953`) | `GET /console/learners` | learner list serializer |
| `AuditEntry` (`lib/types.ts:955`) | `GET /console/audit` | `AuditEntrySerializer` (`serializers.py:742`) |
| `ConsolePrice`, `PriceHistoryRow`, `ConsolePlan`, `ConsoleCreditSettings` (`Record<string, number>`), `CreditsConfig` (`lib/console-credits/types.ts:3-26`) | `GET /console/credits`, `PATCH /console/credits/prices/{key}`, `PATCH .../plans/{key}`, `PATCH .../settings` | `serializers_credits.py`: `PriceSerializer`, `ConsolePlanSerializer`, `CreditSettingsSerializer` (the settings type is an open record, so a new non-number setting would pass the type check and break `FieldDraft`) |
| `WalletPanel`, `WalletBucket`, `LedgerRow` (`:28-45`) | `GET/PATCH /console/learners/{id}/wallet`, `POST .../wallet/adjust` | `WalletPanelSerializer` |
| `PaymentRow`, `RefundRow`, `PaymentStatus`, `PaymentsSummary`, `PaymentPage`, `Shortfall`, `RefundResult`, `PaymentFilters` (`:47-86`) | `GET /console/payments`, `GET /console/payments/shortfalls`, `POST /console/payments/{id}/refund`, `POST /console/refunds/{id}/mark-failed` | `console/views/payments.py`, `PaymentsBoard` (dict, no serializer for `RefundResult`: check `kind`, `message`) |
| `Revenue` (`:88-99`) | `GET /console/revenue` | revenue serializer |
| `ErasurePreview`, `ErasureBlock`, `ErasureResult` (`:101-127`) | `GET/DELETE /console/learners/{id}/erasure` | erasure serializers (`ErasureBlock` is a string enum written twice: here and in `EraseForm.blocked`) |
| `VerificationPanel`, `VerificationState`, `VerificationCodeRow`, `VerificationMailRow`, `VerificationSource`, `CodeState` (`lib/console-signin/types.ts`) | `GET /console/learners/{id}/verification` and `POST .../resend|unlock|mark-verified` | `console/serializers_auth.py` |
| `PendingSignupRow`, `PendingSignupPage`, `SignupActionResult`, `SignupApproved` | `GET /console/signups`, `POST .../{id}/resend|unlock|approve` | `serializers_auth.py` |
| `AbuseReport`, `AbuseDay`, `AbuseTop`, `ChallengeState` | `GET /console/abuse`, `GET/PUT /console/auth-settings` | `serializers_auth.py` |
| `ConsoleTestimonial`, `TestimonialList`, `TestimonialInput` (`lib/console-testimonials/types.ts`) | `GET/POST /console/testimonials`, `POST .../reorder`, `PATCH/DELETE .../{id}` | `serializers_testimonials.py` |

Strings kept in two places (enums): audit action names (F2e-007), erasure block codes, verification source labels (`SigninWords.SOURCES`), payment statuses (`ConsolePaymentWords.STATUS`), sign-in refusal codes (`SigninWords.REFUSALS`), model structured-output methods and reasoning controls (`model-dialog.tsx` `METHODS`/`CONTROLS`), media sources and licence ids (`settings-view.tsx` `SOURCES`/`LICENCES`, which must equal the backend's choices: not compared here; X1).

## 7. Coverage ledger

| Unit | Status |
|---|---|
| `components/console/models/{models-view, models-table, model-dialog, provider-card, provider-dialog}.tsx`, `use-model-tests.ts` | reviewed |
| `components/console/routing/{routing-view, node-list, node-editor, binding-list, chain-chips, profile-dialog}.tsx`, `use-routing-edits.ts` | reviewed |
| `components/console/settings/{settings-view, where-learners-go}.tsx` | reviewed |
| `components/console/people/{learners-view, learners-table, wallet-view, erase-panel, audit-view, audit-row}.tsx` | reviewed |
| `components/console/credits/credits-view.tsx` | reviewed |
| `components/console/payments/payments-view.tsx` | reviewed |
| `components/console/signin/{signups-view, verification-view, abuse-view, reason-action}.tsx` | reviewed |
| `components/console/testimonials/{testimonials-view, testimonial-fields}.tsx` | reviewed |
| `lib/model-catalog.ts` + test, `lib/model-form.ts` + test, `lib/probe-queue.ts` + test | reviewed (tests run) |
| `lib/routing-draft.ts`, `routing-profile.ts`, `routing-save.ts`, `routing-view.ts` + tests | reviewed (tests run) |
| `lib/flow-settings-form.ts`, `lib/flow-bands.ts` + tests | reviewed (tests run) |
| `lib/console-people.ts`, `console-people-queries.ts`, `console-audit.ts` + tests | reviewed (tests run) |
| `lib/console-credits/{field-draft, forms, payment-words, price-draft, queries, types}.ts` + tests | reviewed (tests run; `queries.ts`, `types.ts` have no test file by design) |
| `lib/console-signin/{failure, forms, queries, types}.ts`, `signin.test.ts` | reviewed (tests run) |
| `lib/console-testimonials/{queries, testimonial-form, types}.ts` + test | reviewed (tests run) |
| Cross-read for context, not audited (F2a/F2d scope): `lib/console-api.ts`, `console-queries.ts`, `console-failure.ts`, `components/console/{save-bar, unsaved-guard, use-console-query, field-row}.tsx`, `components/confirm-dialog.tsx`, `app/console/(shell)/*/page.tsx` for these pages | partial (read for the paths this slice uses) |
| Backend cross-checks: `console/serializers_credits.py`, `console/services/{wallets, credit_config, payments, prices}.py`, `payments/refunds.py` (`mark_failed`), `credits/ledger.py:adjust`, `credits/models.py:CreditSettings`, `lessons/models.py:FlowSettings`, `graph/grading.py:RoutingPolicy`, `llm_registry/costing.py` | partial (only the paths these screens call) |
| e2e: `console.spec.ts`, `console-credits.spec.ts`, `console-signin.spec.ts`, `landing.spec.ts` (testimonials) and `spec-map.json` | reviewed (F2e-012) |
| Next build route sizes and first-load JS | not reviewed: belongs to F1 (one production build for the whole frontend) |
| Browser behaviour (focus, drag-and-drop, 400px layout) | not reviewed: no browser in this stage; X2/F1 |

## 8. Commands run (all in a temp copy under the session scratchpad; outputs in `docs/audit/2026-11-21/F2e/`)

- `bunx next typegen` then `bunx tsc --noEmit`: exit 0 (`tsc.out`); `tsconfig.json` has `"strict": true`.
- `bunx eslint components/console lib`: exit 0, no output (`eslint.out`).
- `bun test` over the slice's 18 test files (`lib/model-catalog`, `model-form`, `probe-queue`, `routing-*`, `flow-*`, `console-people*`, `console-audit`, `console-credits/*`, `console-signin/*`, `console-testimonials/*`): 379 pass, 0 fail, 635 expects (`bun.out`).
- `bunx --bun knip --no-progress`: output in `knip.out`; in-slice hits listed in F2e-013 (confirmed by hand); the rest are outside the slice.
- Proof tests: `F2e/f2e-proofs.test.ts` (11 pass, run in the temp copy; prints the audit sentences, the bands row, the duplicate probe calls and the model-form patch).
- `git diff --stat audit-baseline-2026-11-21 -- frontend` (empty), `grep`/`rg` over `frontend/`, `backend/` and `e2e/` for cross-checks; no secrets read, no network, no Docker, no browser, no live calls.
