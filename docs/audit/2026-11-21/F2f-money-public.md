# F2f — Money and public pages (frontend code)

- **Stage:** F2f, frontend code review (credits, payments, landing, legal, contact, profile, onboarding, UI primitives, PDF) · **Agent:** audit F2f (Sonnet 5.5) · **Baseline:** `audit-baseline-2026-11-21` = `c56dc680c3c238d948894a63bb2b21cc09182bcb` (working tree for `frontend/` matches the tag) · **Date:** 2026-11-25 (started 2026-11-23, resumed after a rate limit) · **Mode:** none (no stack, no browser, no live calls) · **Live tokens / spend:** 0 / $0.00
- Tooling ran only in a temp copy of `frontend/` under the session scratchpad (`node_modules` symlinked). Nothing was written into the repo except this report and `docs/audit/2026-11-21/F2f/`.

## 1. Summary

The money code is in good shape. The browser never sends or computes a charged amount: `BuyRequest` is `{plan, quantity|credits, gateway}`, every rupee figure comes from `GET /credits/plans` or `/public/pricing`, `useBuy` reuses an `Idempotency-Key` per purchase while the page lives, the buttons go off while an order is being made, the return page only trusts the server's `fulfilled`, and every cost label is the server's quote. The landing page invents nothing: every number is read from the pricing endpoint, a missing number is left out, testimonials are shown only when published, and the contact address is `satyamjha4@gmail.com` everywhere.

The serious problems are on the legal and public side, not in the checkout. The Privacy Policy says nothing about Brevo (which mails every sign-in code), Google sign-in or Cloudflare, and says "we share personal data with no one else"; it promises 90-day deletion of AI request logs that no code performs, and a verifiable parental-consent step the product does not have. The PDF export cannot print Hindi (a supported lesson language) or common maths symbols, and its LaTeX handling (F2a-005) prints `v = \frac{d}{t}` as `v = dt`. Error text in all 33 destructive alerts is 3.3 to 3.8:1 in the light theme. The onboarding screen spends 3 credits with no price shown.

| Severity | Count |
|---|---|
| Critical | 0 |
| High | 1 (F2f-001) |
| Medium | 6 (F2f-002 to F2f-007) |
| Low | 13 (F2f-008 to F2f-020) |
| Info | 2 (F2f-021, F2f-022) |

### Tool results (slice)
- `bunx next typegen` then `bunx tsc --noEmit`: exit 0, **0 errors**, `"strict": true` (`F2f/tsc.out`).
- ESLint over every folder of the slice: **0 problems** (`F2f/eslint.out`).
- `bun test` over the slice's 32 test files (`lib/credits`, `lib/payments`, `lib/landing`, `lib/pdf`, `legal-document`, `contrast`, `primary-button-contrast`, `onboarding-flow`, `topic-suggestions`): **343 pass, 0 fail**, 653 expects (`F2f/bun.out`).
- Dead exports (checked by `grep` for non-test uses, see F2f-017): 7. I did not run `knip`, to keep the machine light; each hit was confirmed by hand.

## 2. Findings

### F2f-001 — The Privacy Policy omits the services that touch learners' data, and says "we share personal data with no one else"
- Severity: High
- Confidence: Confirmed (read; `grep -ci "brevo\|google sign\|turnstile\|cloudflare" privacy.md` = 0)
- Category: privacy
- Where: `frontend/content/legal/privacy.md:62-90` section 4 ("AI providers and other services") and lines 90 ("We share personal data with no one else, except where the law requires it."), 32-45 (technical data, cookies)
- Evidence: the page lists Google (Gemini), Groq, OpenAI/Anthropic, Wikimedia/Openverse/Giphy, Supabase, LangSmith/Langfuse, Stripe/Razorpay. It does not list: **Brevo** (every sign-up and login code, password-reset code and account notice is emailed through it, so it receives the learner's address and name; product brief §7), **Google sign-in** (the OAuth account link and the stored provider subject), **Cloudflare Turnstile** (F3-010), the **30-day sign-up records**, the **14-day refused-output retention** (`RT-01`), and the model providers' retention. All five are on the owner's launch checklist ("update the Privacy Policy (Brevo, Google, Turnstile, 30-day sign-up records, 14-day refused outputs, model providers' retention) and bump its version"). The last-updated date is 7 November 2026.
- Impact: a data-protection notice that is false on its central claim ("no one else") while real learners, many under 18, send their email address to a sender they are not told about. Launch is already blocked on the domain, so this is a known item, but it is a legal blocker and the page still reads as final.
- Recommended fix: add Brevo, Google sign-in and Cloudflare Turnstile to section 4 with what each receives; replace "no one else" with the list; list `lc_signup`, `lc_oauth`, `lc_finish`, `lc_setting_up` and the other browser-storage keys (F2a-011, F3-010); bump "Last updated". Also change section 8's sandbox sentence ("a sandbox that cannot reach the internet or your account") to what is true until F3-004 is fixed. Add a unit test in `legal-document.test.ts` (or a content test) that fails when the text names a service not in a short list kept in `content/legal/`, so a new vendor cannot ship unannounced. Lawyer review is an open roadmap item.
- Fix size: S (text) + owner/lawyer time
- Related: F3-010, F3-004, F2a-011; product brief §7 launch checklist (planned, launch blocker)

### F2f-002 — The Privacy Policy promises AI request logs are deleted after 90 days; no code deletes them
- Severity: Medium
- Confidence: Likely (grep of the backend; B1c/B1e to confirm)
- Category: privacy / spec-mismatch
- Where: `frontend/content/legal/privacy.md:100-101` ("Server logs and AI request logs: kept for up to 90 days. AI request logs store technical details (model, timing, tokens, errors)…")
- Evidence: the only retention task is `accounts.purge` (`backend/accounts/purge.py`), which clears the mail log (30 d), codes, sign-up records, auth events and refused outputs (14 d). `grep -rn "ModelCall.objects.*delete\|forget_before"` finds `ModelCall` deleted only with a lesson or quiz (`lessons/erasure.py:48`, `quizzes/erasure.py:23`) or an account erasure. There is no 90-day sweep of `ModelCall`.
- Impact: model-call rows stay for the life of the lesson (often the account), against a stated 90-day limit. The rows hold model, timing, tokens and errors (and `rejected` text for 14 days), not names, so the harm is small, but it is a public promise the system does not keep.
- Recommended fix: either add a daily `ModelCall` purge (older than 90 days, keep the cost totals the console needs by rolling them up first) or change the policy to say "kept while you keep the lesson". Test: a Celery-level test in `tests/accounts/test_purge.py` that an old row is removed.
- Fix size: S (text) or M (purge)
- Related: F2f-001; RT-01 in the product brief

### F2f-003 — The policy and Terms rely on parental consent for under-18s; the product has no way to give or check it
- Severity: Medium
- Confidence: Likely (read; no date-of-birth or guardian field in `Profile` or the sign-up form)
- Category: privacy / spec-mismatch
- Where: `frontend/content/legal/privacy.md:103-112` (section 6: "may be processed only with the verifiable consent of a parent or lawful guardian … A parent or guardian should create the account or confirm consent when we ask"); `terms.md:11-13` (section 2); `components/profile/profile-editor.tsx` and `app/onboarding/onboarding-view.tsx` (class 6 to 12 is a first-class answer, "School · Class 9")
- Evidence: sign-up takes `accept_terms` only. Onboarding records "School, Class 6 to 12" but nothing asks the learner's age, and nothing ever asks a parent. "When we ask" has no counterpart in code.
- Impact: the policy describes a control that does not exist for a product aimed at Class 6 to 12. DPDP's verifiable-consent rule for children is the exact risk the text names.
- Recommended fix: decide with the lawyer (an open roadmap item) between (a) a real step (a "parent's email" confirmation for school-level sign-ups) and (b) rewording the policy to what is done today (an 18+ or guardian-supervised service and a clause that school students use it with a guardian). Until then do not describe verifiable consent.
- Fix size: S (text) / L (flow)
- Related: F2f-001; roadmap "lawyer review of Terms and Privacy"

### F2f-004 — PDF export prints Hindi as garbage, drops common maths symbols and flattens fractions
- Severity: Medium
- Confidence: Confirmed (rendered a cheat sheet and read it back with `pdftotext`; `F2f/pdf-proof.test.tsx`, `F2f/pdf-proof.out.txt`)
- Category: correctness / a11y (language)
- Where: `frontend/lib/pdf/lesson-pdf.tsx:8-16` and `lib/pdf/study-pdf.tsx:9-15` (only `Helvetica`, `Helvetica-Bold`, `Courier`; no `Font.register`); `lib/plain-text.ts` (F2a-005)
- Evidence (`pdffonts`): `Helvetica … Type 1 WinAnsi, not embedded`. For the title "जल चक्र (Water cycle) cheat sheet" and "पानी का चक्र: वाष्पीकरण → संघनन → वर्षा" the text layer reads `2M0 (Water *>(@ >` and `5>7M*@0#`. `≤`, `≥`, `α`, `√`, `∞`, `→`, `≠` come out as `e`, `’`, `±` or nothing (`x \geq \sqrt{2}` prints as `x e 2`). `PlainText.of("v = \\frac{d}{t}")` is `v = dt`, `"$\\frac{1}{2}mv^2$"` is `12mv^2`, `"\\sin\\theta"` is `sintheta`, `"\\int_0^1 x\\,dx"` is unchanged, `\(…\)` is not handled.
- Impact: Hindi is one of five lesson languages (the L1 matrix has a Hindi topic). A Hindi learner who presses "Download PDF" gets unreadable pages. Any maths or science sheet prints formulas that read wrongly. The study sheet is exactly the "night before" artefact the landing page sells. F2a-005 covers the fraction case; this finding adds the font and symbol part and the proof on the real PDF.
- Recommended fix: `Font.register` an embedded Unicode font that covers Devanagari and the maths symbols (for example Noto Sans and Noto Sans Devanagari, served from `public/`), choose the family by the lesson's language, and pick a fallback list for symbols; replace `PlainText` for formulas with a LaTeX-to-Unicode pass (`\frac{a}{b}` to `a/b`, `\sqrt`, Greek, relations, `^`/`_`) or render formulas as KaTeX-to-SVG. Add tests to `study-pdf.test.ts` that a Hindi string and `\frac` survive a round trip through `pdf().toBuffer()` text extraction (the tests today only check that a blob is made and which strings are present, not that glyphs exist).
- Fix size: M
- Related: F2a-005, F2b (lesson viewer export button), L1 Hindi topic

### F2f-005 — Error text uses `text-destructive` (3.3 to 3.8:1) instead of `destructive-text`, in every destructive alert
- Severity: Medium
- Confidence: Confirmed (WCAG arithmetic with the repo's own `Oklch` class; `F2f/contrast.out.txt`, `F2f/contrast-proof.test.ts`)
- Category: a11y
- Where: `components/ui/alert.tsx:12` (`text-destructive` and `text-destructive/90` on `bg-card`), `components/ui/badge.tsx:13` (`bg-destructive/10 text-destructive`), `components/profile/choice-tiles.tsx:56`, `components/profile/study-follow-up.tsx:43,52`, `app/onboarding/onboarding-view.tsx:201`, `app/buy/return/page.tsx:48` (icon)
- Evidence (light theme): `text-destructive` on `card` 3.83:1, on `background` 3.68:1, `text-destructive/90` on `card` 3.28:1, Badge `destructive` 3.42:1. The dark theme passes. `grep -rn 'Alert variant="destructive"'` gives 33 uses, so every error message in the app (sign-in, buy, profile, lessons, quizzes) is drawn this way. The design tokens already have `destructive-text` (`oklch(0.5 0.17 25)`, which is what the cost label and `Badge destructive-soft` use).
- Impact: small error text fails WCAG 1.4.3 (4.5:1) for low-vision learners, in the place where they most need to read it. The `primary-button-contrast.test.ts` pins button pairs only; nothing holds text pairs.
- Recommended fix: use `text-destructive-text` in `alertVariants` (and `[data-slot=alert-description]:text-destructive-text`), the Badge `destructive` variant and the six field-error lines. Add a test beside `primary-button-contrast.test.ts` that lists the text-on-surface pairs (destructive-text on card/background/destructive-soft, muted-foreground on muted, marigold-text on marigold-soft, …) and fails under 4.5:1, plus a source scan that no component writes `text-destructive` without `-text`/`-soft` (the dropdown's destructive item, which is a hover state, needs the same).
- Fix size: S
- Related: F1 (design/a11y); CLAUDE.md "use tokens"

### F2f-006 — Onboarding "Start my quick check" spends 3 credits and shows no price
- Severity: Medium
- Confidence: Confirmed (read; `grep -rn "<CostLabel"` finds 13 uses, none in `app/onboarding` or `components/onboarding`)
- Category: spec-mismatch / ux
- Where: `app/onboarding/onboarding-view.tsx:141-152,225-227` (`start5` → `lessonsApi.create(pick.topic(), "")`); `components/onboarding/topic-step.tsx`
- Evidence: `00-product-brief.md` PR-16: "Every button shows its cost before the click". The `/lessons/new` page, follow-ups, sheets, retake, quiz and mastery screens all show a `CostLabel`; the onboarding last step does not. The create call also carries no `Idempotency-Key` (F2a-003), so a reload mid-request can make two lessons.
- Impact: a new learner's first action spends 3 of their 30 credits with no warning; a learner who skipped to step 5 with fewer credits sees only a toast after the 402. The "I'll do this later" path exists, so the harm is trust, not money loss.
- Recommended fix: render `<CostLabel ask={CostSizes.newLesson("diagnostic", "lesson", 0)} />` above the buttons in `Steps` (step 5), keep the button enabled; send an `Idempotency-Key` (F2a-003). Test: a unit test on `CostSizes.newLesson` already exists; add an e2e assertion in `journey.spec.ts` that the label shows "Costs 3 credits".
- Fix size: S
- Related: F2a-003; PR-16

### F2f-007 — A learner who abandons a checkout has no way to clear it, and the message blames "payments being confirmed" for up to a day
- Severity: Medium (frontend half of B2b-002)
- Confidence: Likely (read; the backend half is proven in B2b-002)
- Category: ux / correctness
- Where: `components/payments/use-buy.ts:19-34` (the key lives in a `useRef`, so a new visit to `/buy` is a new order); `lib/payments/payment-words.ts:17-18` (`too_many_pending`: "You have payments that are still being confirmed. Wait for them to finish, then try again."); `app/buy/return/page.tsx` (`?cancelled=1` only changes a sentence, it asks nothing of the server); `lib/payments/payments-api.ts:22` (`orders()` is never called, see F2f-017)
- Evidence: Stripe's cancel URL, the Razorpay `ondismiss` (`razorpay-checkout.ts:45-47`) and the browser's Back button leave the order open on the server until its deadline (23 h Stripe, 24 h Razorpay). After three abandoned tries the API answers `409 too_many_pending`. The buy page then shows the sentence above, but the learner has not "payments still being confirmed": they have nothing waiting. There is no list of pending orders and no cancel button.
- Impact: three changes of mind lock a learner out of buying for about a day, on the screen that earns the money. They email support.
- Recommended fix: the backend should end an order when the cancel URL or `ondismiss` is reported (B2b-002's fix). On the frontend: call that endpoint from the return page when `cancelled=1`; when `too_many_pending` arrives, show the learner's open orders (use `paymentsApi.orders()`, which already exists) with "Continue paying" (re-open the same checkout) or "Cancel", and change the sentence to say which ones are open and until when. Tests: `PaymentWords.refusal` for `too_many_pending`; a `use-buy` test with an injected API that the same request reuses its key and that a refused request is retried with a fresh one.
- Fix size: M
- Related: B2b-002, B1b; PL-10

### F2f-008 — After Back from the provider the buy buttons stay on "Taking you to pay…"; the key outlives a finished order
- Severity: Low
- Confidence: Suspected (needs a browser: depends on bfcache eligibility)
- Category: ux
- Where: `components/payments/use-buy.ts:21-37`; `components/payments/plan-card.tsx:39-41`, `one-time-card.tsx:71-72`
- Evidence: for a redirect checkout `checkoutAdapters.begin` returns nothing, so `end !== "closed"` and `setBusy` is never cleared ("the buttons stay off until it leaves"). If the browser restores the page from the back-forward cache, React state is intact and every button is disabled with "Taking you to pay…". There is no `pageshow` handler (`grep pageshow` finds none). The same `useRef` also keeps the key of an order that already succeeded; a second press of the same purchase on that page replays the first order's checkout.
- Impact: a learner who presses Back from Stripe sees a dead page until they reload. A replayed order reopens the same (valid for 23 h) checkout, which is acceptable.
- Recommended fix: in `useBuy`, listen for `pageshow` with `event.persisted` and clear `busy`; drop the key from the map once the redirect has started. Test with an injected `window`-like object.
- Fix size: S
- Related: F2f-007

### F2f-009 — The hero and the closing band still say "Start with 30 free credits" to a signed-in learner
- Severity: Low
- Confidence: Confirmed (read)
- Category: ux / spec-mismatch
- Where: `components/landing/hero.tsx:18-20`, `components/landing/cta-band.tsx:14-45`, `app/page.tsx:31-46`
- Evidence: the page reads `lc_session` and gives `signedIn` to `Pricing` only. The header shows "Go to my lessons" (brief J1: "a signed-in visitor sees 'Go to my lessons'"), but `Hero` and `CtaBand` receive no `signedIn` and link to `/auth?mode=register`, which the route guard sends back to `/lessons`.
- Impact: a returning learner sees a promise of free credits they already used, and a topic box that saves a pending topic and goes nowhere new.
- Recommended fix: pass `signedIn` to `Hero` and `CtaBand`; show "Go to my lessons" and, in the band, a link to `/lessons/new`. Test: a `PricingWords.startLabel` case for a signed-in visitor, plus `landing.spec.ts`.
- Fix size: S
- Related: F2a-010

### F2f-010 — "Prices include tax" is shown while GST registration and invoicing are still open items
- Severity: Low
- Confidence: Likely (read; roadmap open work lists "GST registration and invoicing")
- Category: spec-mismatch / legal
- Where: `components/landing/pricing.tsx:15` ("Prices include tax"), `content/legal/terms.md:64` ("Prices are in rupees and **include tax**"), `lib/credits/plan-words.ts:8` (comment "tax included")
- Evidence: product brief §7: "GST registration and invoicing" is open. Terms say the provider "sends you its own receipt".
- Impact: a public statement about tax treatment that the seller may not yet be able to back; small, and the lawyer review is already on the list.
- Recommended fix: keep until registration, but add it to the lawyer-review checklist; the pricing line can read "Prices are final: the price you see is the price you pay".
- Fix size: S
- Related: F2f-001

### F2f-011 — The maker's note is a first-person quote under the owner's real name, from "draft words from the mockup"
- Severity: Low
- Confidence: Confirmed (read)
- Category: privacy / copy
- Where: `components/landing/voices.tsx:57-74` (`MakerNote`: "Draft words from the mockup, with an 'S' until a photo is sent"; "Satyam · maker of Socra, computer science student")
- Evidence: shown whenever there are no published testimonials, which is every day until the first consent.
- Impact: it is not an invented learner quote and the rule against fake testimonials is respected, but the sentence is marked as draft and attributes words to a named person. The owner should confirm the words and the name, or it should be written as "A note from the maker". The initial "S" avatar and `key={index}` are minor.
- Recommended fix: owner to approve the text; move it to `landing-content.ts` with the other copy (it is the only landing copy in a component).
- Fix size: S
- Related: none

### F2f-012 — The sample Quick check names a level from 3 questions on a scale the real check uses with 10
- Severity: Low
- Confidence: Confirmed (read)
- Category: spec-mismatch / copy
- Where: `lib/landing/sample-quiz.ts:69-71`, `lib/landing/sample-quiz-content.ts:33-38`; `components/landing/sample-quick-check.tsx:105-127`
- Evidence: score 0 of 3 → Beginner, 3 of 3 → Expert. The real check is 10 questions in five bands, 0–2 right → Basics check, 3–9 → lesson, 10/10 → Expert choice (brief J5). The caption "Sample questions. Your real Quick check is written for the topic you pick." does not say that the level is only an illustration.
- Impact: mild over-promise on the first screen; a visitor who gets 3 of 3 may expect "Expert" for a topic of their own.
- Recommended fix: change the result heading to "Here's how a lesson could start." and add "Your real result comes from all 10 questions." to the caption. The pages for each level match `graph/shapes.py` (checked, LV-02).
- Fix size: S

### F2f-013 — Under 900 px wide the landing header has no navigation at all
- Severity: Low
- Confidence: Confirmed (read: `nav … max-[900px]:hidden`, no menu button)
- Category: ux / a11y
- Where: `components/landing/landing-header.tsx:21-27,36`
- Evidence: the section links (How it works, Features, Pricing, FAQ) are hidden below 900 px and "Sign in" below 560 px; there is no replacement menu. The CLAUDE.md rule is "must work at 400px wide".
- Impact: on a phone a visitor has no way to jump to pricing or the FAQ from the header, and a signed-out visitor at 400 px sees only "Start free" (sign-in is reached through the register page's tab).
- Recommended fix: a small disclosure (`<details>`) menu with the four links and "Sign in" under 900 px. Test in `landing.spec.ts` at 400 px.
- Fix size: S
- Related: F1

### F2f-014 — UI primitives: dialog cannot scroll, some motion ignores reduced-motion, two import paths for `cn`
- Severity: Low
- Confidence: Confirmed (read)
- Category: a11y / code-quality
- Where: `components/ui/dialog.tsx:51` (`fixed top-1/2 … -translate-y-1/2`, no `max-h` or `overflow-y-auto`); `components/ui/dropdown-menu.tsx:158,252` (`data-open:animate-in … zoom-in-95` are not `motion-safe:`; `globals.css` has no global reduced-motion rule); `components/ui/tabs.tsx:498` (`transition-all`); `import { cn } from "cn"` in 15 files and `@/lib/utils` in the rest (`lib/utils.ts` is a one-line re-export); `components/ui/chart.tsx:93-112` (stock shadcn: `config` keys and colours are written into a `<style>`; the only callers pass provider keys from the staff console and constants)
- Evidence: a dialog taller than the viewport (a follow-up dialog on a 400 × 600 phone in landscape, or with a big font) is clipped and cannot be scrolled, so its buttons are out of reach. The reduced-motion rule in CLAUDE.md asks for all motion to respect `prefers-reduced-motion`.
- Impact: low; each is a small fix, but the dialog one can trap a keyboard or touch user.
- Recommended fix: add `max-h-[calc(100dvh-2rem)] overflow-y-auto` to `DialogContent`; prefix the dropdown animation classes with `motion-safe:` (or add one `@media (prefers-reduced-motion: reduce) { *, ::before, ::after { animation-duration: 0.01ms !important; transition-duration: 0.01ms !important } }` in `globals.css`); pick one import path for `cn`. A test that scans `components/ui` for `animate-`/`transition-` without `motion-safe:` would hold it.
- Fix size: S
- Related: F1

### F2f-015 — Input and tile borders are 1.3:1 against the card
- Severity: Low
- Confidence: Confirmed (arithmetic; `F2f/contrast.out.txt`)
- Category: a11y
- Where: `app/globals.css` (`--border`/`--input` `oklch(0.9 0.018 190)` against `--card` white: 1.34:1; dark 1.43:1); used by `components/ui/input.tsx`, `textarea.tsx`, `choice-tiles.tsx`, `one-time-card.tsx` (chips)
- Evidence: WCAG 1.4.11 asks 3:1 for the boundary of a control unless something else identifies it. Inputs have a placeholder or label but the edge itself is the only shape cue; selected tiles are clear (primary border).
- Impact: fields are hard to see for low-vision learners. This is the mockup's look; I report it for F1 to decide.
- Recommended fix: a darker `--input` (for example `oklch(0.7 0.02 190)`) for the control border only, leaving `--border` for dividers.
- Fix size: S
- Related: F1

### F2f-016 — Credits state is not tied to the signed-in learner (balance flash, shared quote cache, out-of-order balance)
- Severity: Low
- Confidence: Likely (read)
- Category: correctness
- Where: `components/credits/credits-provider.tsx:41-96`; `lib/credits/quote-client.ts:74` (module singleton `quoteClient`); `QuoteClient.clear()` is never called
- Evidence: (1) `balance` state is only masked (`signedIn ? balance : null`), not reset; a second learner who signs in in the same tab sees the first learner's number until the first answer arrives. (2) `quoteClient` caches `Quote` objects for 30 s keyed by action and hints, not by user, and a quote carries `exempt`; a staff-exempt learner's "Free for you" can be shown to the next signed-in user of that tab for up to 30 s. (3) The three refresh triggers (page change, focus/interval, a 402) can overlap and the last response to arrive wins, so an older balance can overwrite a newer one. (4) `clear()` exists "after a price may have changed" but no caller uses it.
- Impact: a one-second flash, or a wrong "Free for you" label, on a shared school computer (F2a-011 covers the other browser data). Charges are never affected: the gate re-prices on the server.
- Recommended fix: on sign-out call `quoteClient.clear()` and `setBalance(null)`; give each balance request a sequence number and ignore older ones; key the quote cache by user id.
- Fix size: S
- Related: F2a-011, F2a-004

### F2f-017 — Dead code in the slice
- Severity: Low
- Confidence: Confirmed (`grep` for non-test uses)
- Category: dead-code
- Where: `PaymentsApi.orders` (`lib/payments/payments-api.ts:22`; wanted by F2f-007), `PricingWords.perCredit` (`lib/landing/pricing-words.ts:45`), `PlanWords.queue` is used, `GatewayChoices.label` (`gateway-choices.ts:25`), `CostWords.short` (`cost-words.ts:28`), `QuoteClient.cached` and `QuoteClient.clear` (`quote-client.ts:29,48`), `LanguageIcon` (`components/profile/tile-icons.ts:287`), `PlanWords.check`'s `paise` is used only for display. Each is tested, so the tests keep them alive.
- Impact: tests and code to maintain for nothing.
- Recommended fix: delete or use them (F2f-007 uses `orders`; F2f-016 uses `clear`).
- Fix size: S

### F2f-018 — Copy-rule slips (CLAUDE.md "never show internal terms", Quick check / Test wording)
- Severity: Low
- Confidence: Confirmed (read)
- Category: ux / copy
- Where: `lib/credits/plan-words.ts:47` ("3 of 12 plan periods lined up", "period" is an internal word) and `:43` ("Weekly Pro: 100 credits, running until Fri 14 Nov" is fine); `lib/payments/payment-words.ts:51` ("Its credits come a period at a time"); `content/legal/terms.md:71` ("answers, score and suggestions are final for that try", the rule forbids calling the Test "final"); `terms.md` and `privacy.md` write "quick check" in lower case while the product writes "Quick check"; `privacy.md:63` "lesson requests"
- Evidence: CLAUDE.md copy rules. Checked and fine: "credits" and "Code" wording, no hold, ledger, bucket, gateway, webhook, order state or settle in any learner string (`WalletWords.reserved` reads "N credits being used for lessons being made"); `PaymentWords` never names a status or gateway; cost label uses "Quick check".
- Impact: tone only.
- Recommended fix: "3 of 12 weeks lined up", "its credits arrive a week at a time"; "your answers and score are saved for that try"; capitalise "Quick check" and "Test" in the legal text.
- Fix size: S

### F2f-019 — Legal pages are drawn per request by reading a file with `process.cwd()`
- Severity: Low
- Confidence: Likely (read)
- Category: design / deploy
- Where: `lib/legal-files.ts:6`; `components/legal/legal-page.tsx:6-12` → `LandingHeader` (`cookies()`)
- Evidence: `/privacy`, `/terms` and `/contact` call `cookies()` through the header, so they are dynamic and `readFileSync` runs on every visit; the path depends on `process.cwd()`. With a production `output: "standalone"` build the `content/` folder is not copied unless `outputFileTracingIncludes` lists it (the repo has no production build path yet, F3-007).
- Impact: wasted work now; a missing file (500 on the legal pages) at the first production build.
- Recommended fix: read the markdown at build time (`import` as a string, or `generateStaticParams`-style static pages) and make the "Sign in / Go to my lessons" part of the header a small client island that reads the marker cookie; add the content folder to the build's traced files.
- Fix size: S
- Related: F3-007

### F2f-020 — Test gaps: the money hooks and components have no tests
- Severity: Low
- Confidence: Confirmed
- Category: test-gap
- Where: no tests for `components/payments/use-buy.ts`, `use-order-watch.ts`, `components/credits/credits-provider.tsx`, `use-quote.ts`, `use-loaded.ts`, `cost-label.tsx`, the landing components, `app/buy/**`, `app/wallet/**`, `app/streak/**`; the PDF tests do not cover Hindi, `\frac` or symbols
- Evidence: the pure classes are well covered (343 tests: `OrderWatch`, `PaymentWords`, `OneTimeChoices`, `RazorpayCheckout` with a fake script loader, `PricingWords` including "never a guessed number", `FaqContent`, `NoticeDismissals`, `QuoteClient`). The behaviours that carry the money rules in the hook (key reuse, key deletion on a 4xx, busy handling, `closed` re-enabling the buttons) are untested; e2e `payments.spec.ts` covers the happy path through the fake gateway; the `/buy` page is mapped to `@money`.
- Impact: F2f-007 and F2f-008 could ship unnoticed.
- Recommended fix: move the key-map logic of `useBuy` into a small class (`CheckoutAttempt`: `keyFor(request)`, `settle(error)`) with a unit test, which also fits the project's "logic in classes" rule.
- Fix size: M

## 3. Info

### F2f-021 — Hand-written API types and their endpoints (for X1)
None is generated or checked against the backend schema (F2a-007).
- `lib/credits/types.ts`: `Quote`/`PriceLine` ← `POST /credits/quote`, `GET /credits/retry-quote`; `Wallet`/`WalletBucket` ← `GET /credits/wallet`; `Balance` ← `GET /credits/balance`; `Notice` ← `GET /credits/notices`; `Transaction`/`TransactionKind` (`earned|bought|reserved|used|returned|expired|adjusted|taken_back`) ← `GET /credits/transactions`; `Streak`/`StreakDayState`/`RepairOutlook`/`Repaired` ← `GET /credits/streak`, `POST /credits/streak/repair` (`reason: nothing_to_repair|repair_limit`); `Plan`/`PlanPeriod`/`OneTimeRules`/`Plans` ← `GET /credits/plans`.
- `lib/payments/types.ts`: `Gateways` ← `GET /payments/gateways`; `BuyRequest` → `POST /payments/orders`; `CreatedOrder`/`Checkout` (`redirect` or `client` + `adapter` + opaque `client`) ← same; `Order`/`OrderStatus` (`created|pending|paid|fulfilled|failed|expired`) ← `GET /payments/orders/{id}`, `GET /payments/orders`.
- `lib/landing/types.ts`: `PublicPricing`/`PublicPlan`/`CostRange` ← `GET /public/pricing` (the only type with a runtime check, `PublicLanding.isPricing`, which does not verify `one_time.max_credits`, `plans[].price_paise_per_credit` ranges or `sheet_credits`/`quiz_credits` beyond min/max); `PublicTestimonial` ← `GET /public/testimonials`.
- `lib/topic-suggestions.ts`: `TopicSuggestion`/`SuggestionPage`/`SuggestionAnswers` ← `POST /onboarding/topic-suggestions` (read defensively, a model answer).
- Enums kept as strings in two places: `OnboardingFlow` copy and `Choice` values against `GET /profile/options`; the `Transaction.kind` and `Order.status` lists; plan keys `one_time`, `weekly_pro`, `monthly_pro`, `pro_plus` and `FEATURED = "monthly_pro"` in `pricing-words.ts`; the source names in `WalletWords` (`signup`, `daily`, `weekly_streak`, `monthly_streak`, `purchase`, `subscription`, `admin_grant`, `refund`; unknown ones read "Credits").
- Checked against `payments/views.py`: the order endpoints, `Idempotency-Key`, and the `409`/`502` codes `PaymentWords.refusal` handles (`too_many_pending`, `queue_full`, `gateway_unavailable`, `gateway_not_enabled`, `invalid_amount`, `invalid_plan`) are the ones the view documents.

### F2f-022 — Times and days use the browser's zone while the streak uses the learner's
- Severity: Info (decision to revisit)
- Where: `lib/credits/history-words.ts:20-42` (groups "Today / Yesterday" by the browser's calendar), `wallet-words.ts:32-39` (expiry "Runs out today/tomorrow"), `notice-dismissals.ts:20-24` (the browser's local day), against `GR-04` (the learner's day is `Profile.timezone`, default Asia/Kolkata)
- Impact: for a learner whose browser zone differs from their profile zone (a trip, a VPN, a school machine set wrongly), "Today" in the history and the streak page can disagree. Cosmetic; the server's streak dates are authoritative and are drawn as given (`StreakView.cells`).
- Suggestion: leave as is; if it matters, format with `Intl.DateTimeFormat(…, { timeZone: profile.timezone })`.

## 4. What's good (a fix must not break these)
- **Checkout amounts come only from the server.** `BuyRequest` has no amount; `OneTimeChoices.amount` and `PlanQuantity.total` only display a total; `PlanWords.rupees` formats `price_paise` exactly (`₹147`, `₹0.40`); the order's price is the server's.
- **Idempotency and double-click.** `useBuy` sets `busy` before the call, reuses the key for the same request while the page is open, deletes it on a 4xx other than `too_many_pending`, keeps it on a 5xx so a dropped answer is the same order; the buttons (`plan-card`, `one-time-card`, the picker) are all disabled while `busy`.
- **Nothing is granted by the browser.** The Razorpay `handler` ignores the payment id and signature and only navigates to the return page; the return page grants nothing, polls `OrderWatch` (2 s for 30 s, 6 s after, "still confirming" after 2 minutes, stop after 20) and speaks only on the server's `fulfilled`, `failed`, `expired`; a 404 reads "We couldn't find that payment" (another learner's order is a 404).
- **Cost labels** are the server's quote (`QuoteClient` caches 30 s and dedups in flight), never block the action, and tell the truth about a shortfall with a "Buy credits" link; a 402 anywhere shows one toast with a way to buy (`CreditsProvider`).
- **Credit display and rounding.** Credits are integers all the way; `WalletWords.credits` pluralises; the history shows a real minus sign and has an `aria-label` with "plus/minus"; paise are formatted with `Intl` in `en-IN` and whole rupees lose the decimals.
- **The landing page never invents.** Prices, credits, "about N lessons", bonuses and question counts come from `/public/pricing` or are left out; "lowest price per credit" and "less than half" are claimed only when the numbers show it (`PricingWords.comparison`); stars appear only when a testimonial has a 1 to 5 rating; the contact address is `CONTACT.email` in one file.
- **Legal and contact:** `LegalDocument` never throws and gives stable ids (the footer link `/terms#credits-payments-and-tests` matches the Terms heading); the Terms' money paragraph agrees with the code (30 free credits; half price 5 of 10; expiry table; plan credits at period end; refunds only through the provider, credits taken back in proportion; prepaid, no renewal).
- **PDF builds from structured data**, no browser rendering, and the pure `PlainText` is separate.
- **Design tokens:** no raw palette colours in the slice; `Button` uses the chunky variants everywhere; `lucide-react` only; the brand name is "Socra" everywhere visible; reduced motion is respected in the landing, return page spinner, dialog and skeleton.
- **Types:** `tsc` strict clean, no `any`; the only unchecked casts are `value as never` in the onboarding tiles (F2a-018) and `CheckoutAdapters` reading `client` as `Record<string, unknown>`.

## 5. Coverage ledger

| Unit | Status |
|---|---|
| `components/credits/{balance-chip,cost-label,credits-provider,notices-banner,page-frame,streak-calendar,use-loaded,use-quote}` | reviewed |
| `components/payments/{gateway-picker,one-time-card,plan-card,use-buy,use-order-watch}` | reviewed |
| `components/landing/*` (14 files) | reviewed |
| `components/legal/legal-page.tsx`, `components/contact/{contact-page,copy-button}` | reviewed |
| `components/ui/*` (alert, badge, button, card, chart, dialog, dropdown-menu, input, label, progress, skeleton, sonner, switch, tabs, textarea) | reviewed (chart, dropdown, sonner are stock shadcn: read, not audited line by line for library behaviour) |
| `components/onboarding/topic-step.tsx`, `components/profile/*` (5 files) | reviewed |
| `lib/credits/*` (11 source files + 10 tests) | reviewed (tests run; headers and cases read for the money classes, the rest skimmed) |
| `lib/payments/*` (13 source files + 7 tests) | reviewed (as above) |
| `lib/landing/*`, `lib/landing-content.ts` | reviewed |
| `lib/pdf/{lesson-pdf,study-pdf}.tsx` (+ 2 tests) | reviewed, proof run |
| `lib/{legal-document,legal-files,contrast,onboarding-flow,topic-suggestions}.ts` (+ tests) | reviewed |
| `content/legal/{privacy.md,terms.md,contact.ts}` | reviewed against behaviour (F2f-001, 002, 003, 010, 018) |
| Pages that use the slice, read for context only (F2a owns them): `app/{buy,buy/return,wallet,wallet/history,streak,profile,onboarding,privacy,terms,contact}`, `app/page.tsx` | reviewed |
| Browser behaviour (bfcache, mobile layout, focus, `pdftotext` of a real lesson PDF) | not reviewed, no browser; F2f-008 is Suspected for that reason |
| `knip` | not run (hand-checked dead code instead) |

## 6. Commands run
- `rsync -a --exclude node_modules --exclude .next frontend/ <scratchpad>/fe/` and a symlinked `node_modules`
- `bunx next typegen`, `bunx tsc --noEmit` (exit 0); `bunx eslint components/{credits,payments,landing,legal,contact,ui,onboarding,profile} lib/{credits,payments,landing,pdf} lib/{legal-document,legal-files,landing-content,contrast,onboarding-flow,topic-suggestions}.ts content` (exit 0); `bun test lib/credits lib/payments lib/landing lib/pdf lib/legal-document.test.ts lib/contrast.test.ts lib/onboarding-flow.test.ts lib/primary-button-contrast.test.ts lib/topic-suggestions.test.ts` (343 pass)
- `bun test pdf-proof.test.tsx` then `pdffonts` and `pdftotext -layout` on the generated PDF (`F2f/pdf-proof.test.tsx`, `F2f/pdf-proof.out.txt`; the test imports the temp copy via `@/`: to rerun, copy it into a temp copy of `frontend/`)
- `bun test contrast-proof.test.ts` (uses `lib/contrast.ts` and `app/globals.css`; `F2f/contrast-proof.test.ts`, `F2f/contrast.out.txt`)
- `grep` for `<CostLabel`, `Alert variant="destructive"`, `text-destructive`, `pageshow`, `Font.register`, `ModelCall … delete`, and non-test uses of the dead exports
- No Docker, no browser, no network, no secret read; no LLM or tracing setting touched
