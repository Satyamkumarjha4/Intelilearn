# F1 — Frontend design, UX, accessibility and performance

- **Stage:** F1 · **Agent:** `audit-frontend-design` (run as a general-purpose agent following `.claude/agents/audit-frontend-design.md`), Opus, effort high
- **Baseline:** tag `audit-baseline-2026-11-21`, commit `c56dc680c3c238d948894a63bb2b21cc09182bcb` (HEAD; `git diff --stat audit-baseline-2026-11-21 -- . ':!docs/audit'` is empty; the only working-tree changes are under `docs/audit/` and the untracked `prompt`)
- **Date:** 2026-11-28 · **Mode:** mock (`make audit-up MODE=mock`; GEMINI/GROQ/OPENAI/ANTHROPIC keys, `LLM_TRACING`, `LANGSMITH_*`, `LANGFUSE_*`, Stripe and Razorpay secrets checked blank inside backend and worker, by length only) · **Live tokens / spend:** 0 / $0.00
- **Evidence:** 446 full-page screenshots in `docs/audit/2026-11-21/F1/screens/` named `<route>__<state>__<persona>__<width>.png` (`/lessons/[id]` is written `lessons_id`; personas are the `audit_seed` ones plus `visitor`, `fresh-learner` = new synthetic accounts `f1-*@example.test` made by the scripts, and `staff`); per-state layout checks and axe results in `F1/checks-*.jsonl` (158 states, axe at 360 px on 156); keyboard walk `F1/a11y-keyboard.json`; Lighthouse JSON `F1/lighthouse/`; run logs `F1/run-*.log`; scripts `F1/scripts/` (`lib.mjs`, `public.mjs`, `learner.mjs`, `journey.mjs`, `console.mjs`, `misc.mjs`, `menus.mjs`, `a11y.mjs`, `f2c001.mjs`, `lh-cookie.mjs`, review helpers `tile.mjs`, `grid.mjs`, `summ.py`, `axesum.py`). No PNG is over 1 MB. Every browser context aborted any request not to localhost; none was attempted (`F1/blocked-requests.txt` was never created).
- Every screenshot I cite I opened and looked at (as tiles of 1,000-1,400 px slices for the tall ones).

## How the screens were made (read before comparing numbers)

1. `make audit-up MODE=mock` built and started the stack, but its frontend (`next dev`, Turbopack, running under Bun inside the image) answered 500 on every page: `Module not found: Can't resolve '@vercel/turbopack-next/internal/font/google/font'` ("next/font/google queries have exactly one entry"). The make target stopped before seeding; I ran `seed_registry --file /tests/e2e/fake_registry.json` and `audit_seed` by hand (10 personas). See F1-022.
2. I restarted the audit frontend with `next dev --webpack` (compose override in my scratch folder, not in the repo). It served the signed-out pages and the first learner pages (those screens show Next's dev "N" badge bottom-left). Webpack dev was then OOM-killed at the stack's `mem_limit: 1536m` compiling `/lessons/[id]`; restarted with 3 GB it hung on "Compiling /auth" (the Google font download never finished under Bun).
3. From then on the screens come from a **production build of the baseline**: `git worktree add ../socra-f1-build audit-baseline-2026-11-21`, `node_modules` reflinked from `frontend/`, the gitignored `public/sandbox` copied in, `next build --webpack`, `next start -p 7200` on the host with real Node and `DJANGO_API_ORIGIN=http://localhost:7210` (the audit backend). Same code, same API. Turbopack `next build` failed in the worktree (`Cannot find module '@vercel/turbopack/postcss'`); the webpack build passed after three "Retrying 1/3" font downloads. Turbopack `next dev` from the same worktree under real Node did work later, and was used once to confirm F1-024. No application code was changed.
4. All Lighthouse numbers come from that production server (none from a dev server).
5. Loading states were made by holding every `/api` call for 6 s in the browser; error states by answering the page's GET calls with 500 in the browser; "generation in progress" by telling the fake LLM to stall (`/_control/fail {"mode":"timeout","delay_s":25}`); the failed build by `invalid_json` ×30 on `DiagnosticBundle`; 402 states with the `zero-credits` persona and one fresh learner left with 4 credits (Django shell, synthetic account).

## Summary

The product looks finished and friendly: one token palette used consistently (no raw colours outside the chart primitive), the chunky button language, lucide icons, the Socra logo everywhere, designed empty and loading states, cost labels before almost every spend, a warm tone, working dark mode, and clean pages at 400 px. The visitor landing matches the approved mockup. Keyboard focus is visible on every stop and form errors are announced properly.

The problems are in the journeys, not the paint. **The code editor never mounts** (two copies of `@codemirror/state` in its chunk), so any Test or quick quiz with a code answer cannot be finished (F1-024, High; this also means F2c-001 could not be reproduced). The money screens say things that cost trust: the credit history shows "Reserved" rows and "Used 10 credits … 0" (F1-001), `/buy` describes plans as "500 credits every 28 days" while the landing says nothing renews (F1-003), and a failed Test opens with a paid pop-up and ten paid buttons over a free one (F1-005). The Study sheets tab claims to be writing sheets whenever any run is active (F1-004). API failures show "Request failed (500)" with no way out (F1-023). The design system's 32 px inputs and buttons put most tap targets under 44 px (F1-006), and the header overflows at 360 px with a 3-digit balance (F1-002). Mobile Lighthouse: landing LCP 4.2 s, lesson page 68 with CLS 0.21 (F1-025).

**Counts:** Critical 0 · High 1 · Medium 8 · Low 17 · Info 4 (30 findings).

**Already reported elsewhere, checked here:** F2c-006, F2f-005, F2f-006 and F2f-013 confirmed in the browser; F2c-001 not verifiable until F1-024 is fixed (F1-030).

## Findings index

| ID | Severity | Title |
|---|---|---|
| F1-024 | High | The code editor never opens: every "Code answer" card is blank and cannot be answered |
| F1-001 | Medium | Credit history shows every spend twice, as "Reserved N credits" and then "Used N credits … 0" |
| F1-002 | Medium | Every signed-in page scrolls sideways at 360 px once the balance has three digits |
| F1-003 | Medium | The Buy page reads like a subscription and does not say what a plan's credits do at the end of the period |
| F1-004 | Medium | A spend that is still running shows up on the Study sheets tab as "Writing more study sheets" |
| F1-005 | Medium | After a failed Test the result page leads with paid offers: a pop-up over the score, then ten "Make a lesson on this" buttons |
| F1-006 | Medium | Inputs and the default button are 32 px tall: most tap targets in the app are under 44 px |
| F1-023 | Medium | When the API fails, eight learner pages show only "Request failed (500)": no words for a student, no Try again |
| F1-025 | Medium | Mobile performance: the landing's hero takes 4.2 s to paint and the dashboard and lesson pages shift as they load |
| F1-007 | Low | The new-lesson form, the Quick check and the build steps use three names for one thing and lower-case "quick check" |
| F1-008 | Low | Scores of 0% are shown in success green |
| F1-009 | Low | The Quick check marks "I don't know" with (D) while the Test and quizzes letter their options A-D |
| F1-010 | Low | Sign-up and sign-in screens switch chrome and call-to-action names between steps |
| F1-011 | Low | Reset password: a missing code is shown as a grey hint, not as an error |
| F1-012 | Low | "What happens next" steps on the new-lesson form show bare numbers on a phone |
| F1-013 | Low | The streak page says "No streak yet" to a learner whose 5-day streak can still be repaired |
| F1-014 | Low | The wallet shows the same expiry notices twice |
| F1-015 | Low | Lessons render in the system font, repeat their title, and the sandbox's default button is 3:1 |
| F1-016 | Low | Muted text on the page background is 4.1:1, under AA for small text |
| F1-017 | Low | Toasts use the toast library's own colours, not the design tokens |
| F1-018 | Low | The account menu button hides the learner's visible name from assistive tech; no skip link |
| F1-019 | Low | Legal and contact pages at 360 px: the cookie table is clipped and the email address breaks mid-word |
| F1-020 | Low | The Quick check's "not enough credits" card celebrates and makes the action that cannot work the primary one |
| F1-021 | Low | New-lesson errors appear at the top of a long form, out of view of the button that caused them |
| F1-022 | Low | Builds depend on Google Fonts at build time; a flaky connection broke the dev stack and the Turbopack build |
| F1-026 | Low | Staff console: unlabelled price fields, and two screens overflow on smaller screens |
| F1-027 | Info | A Hindi learner gets an all-English app; only the lessons are in Hindi |
| F1-028 | Info | The landing page follows the approved mockup; the differences are the documented ones |
| F1-029 | Info | The only support and grievance address is a personal Gmail account |
| F1-030 | Info | Earlier findings checked in a real browser |

## Findings (grouped by journey, then cross-cutting; by severity within each group)

### J1 Landing, pricing and public pages (visitor)

#### F1-019 — Legal and contact pages at 360 px: the cookie table is clipped and the email address breaks mid-word
- Severity: Low
- Confidence: Confirmed (screenshots)
- Category: design (responsive)
- Where: `components/legal/legal-page.tsx` (Markdown tables in an `overflow-auto` box), `components/contact/contact-page.tsx` (email in a large heading)
- Evidence: `screens/privacy__static__visitor__360.png` (tile 1: the "Purpose" column is cut at the right edge, "Keeps you signed in (secur…", no scroll cue); `screens/contact__static__visitor__360.png` ("satyamjha4@gmail.co / m").
- Impact: parents reading the cookie list on a phone cannot read it; the address looks broken.
- Recommended fix: render legal tables as stacked definition lists under `sm`; `break-all` only on the email's domain part or a smaller size for the address.
- Fix size: S

#### F1-028 — The landing page follows the approved mockup; the differences are the documented ones
- Severity: Info
- Confidence: Confirmed (screenshots)
- Category: spec-mismatch (intended)
- Where: `docs/design/pending-screens.md` §10
- Evidence: `screens/mockup-landing__reference__none__1440.png` (mockup, opened offline) beside `screens/landing__populated__visitor__1440.png`: same sections and order, hero copy, sample Quick check, three steps, maker's note, "adapts to your level", progress band, revise, pricing, FAQ, final band and footer. Differences: cooler palette, "Quick check" in the browser frame instead of a URL, numbers read from the API, the final band keeps its topic box, plans in a 2 × 2 grid. All are listed as intended in pending-screens §10. Dark mode and the reduced-motion variant also hold (`landing__dark-motion__visitor__360.png`).
- Impact: none.
- Recommended fix: none.
- Fix size: S

#### F1-029 — The only support and grievance address is a personal Gmail account
- Severity: Info
- Confidence: Confirmed (screenshots)
- Category: ux (trust)
- Where: landing footer, `/contact`, Privacy and Terms (`CONTACT_EMAIL`)
- Evidence: `screens/landing__populated__visitor__1440.png` (footer "Support: satyamjha4@gmail.com"), `screens/contact__static__visitor__360.png` (also the DPDP grievance officer).
- Impact: parents and schools judge a paid learning product partly by its contact details; a personal mailbox reads as less established. The address is the one the owner asked for (AUDIT-RULES §2), so this is a decision to revisit, not a defect.
- Recommended fix: a domain address (for example support@ on the product's domain) forwarding to the same inbox, set through `CONTACT_EMAIL`.
- Fix size: S

### J2/J3 Sign-up, sign-in, Google

#### F1-010 — Sign-up and sign-in screens switch chrome and call-to-action names between steps
- Severity: Low
- Confidence: Confirmed (screenshots)
- Category: design (consistency)
- Where: `components/site-header.tsx:43` (hides the app header on `/auth` only, not on `/auth/verify`, `/auth/forgot`, `/auth/reset`, `/auth/finish`)
- Evidence: `/auth` has no site header (`screens/auth__signin__visitor__360.png`); `/auth/verify`, `/auth/forgot`, `/auth/reset` and `/auth/finish` show the site header with a second logo, "Sign in" and **Get started** above the brand panel (`screens/auth_verify__signup-code__visitor__360.png`, `screens/auth_reset__form__visitor__360.png`, `screens/auth_finish__form__visitor-google__360.png`). The sign-up button is "Start free" on the landing, "Create account" on `/auth` and "Get started" here.
- Impact: in the middle of creating an account the learner is offered "Sign in" and "Get started" again, with two logos stacked; it looks like a different site between steps.
- Recommended fix: hide `SiteHeader` for every path under `/auth` (`pathname.startsWith("/auth")`), and use one name for the sign-up action.
- Fix size: S

#### F1-011 — Reset password: a missing code is shown as a grey hint, not as an error
- Severity: Low
- Confidence: Confirmed (screenshot)
- Category: a11y / ux
- Where: `app/auth/reset/reset-form.tsx` (code boxes error text), `components/code-boxes.tsx`
- Evidence: `screens/auth_reset__empty-submit__visitor__360.png`: the password field turns red with "Choose a new password." in red; the empty code boxes stay grey and "Enter the 6-digit code from your email." is muted grey in the hint position.
- Impact: the learner does not see which field stopped the form; screen readers get no invalid state on the code.
- Recommended fix: give `CodeBoxes` an `invalid` prop (red border, `aria-invalid`, `aria-describedby` to an error line in `destructive-text`).
- Fix size: S

### J5/J6 New lesson, Quick check and the build

#### F1-009 — The Quick check marks "I don't know" with (D) while the Test and quizzes letter their options A-D
- Severity: Low
- Confidence: Confirmed (screenshots)
- Category: ux (consistency)
- Where: `components/lessons/quick-check.tsx:190` (options numbered 1-4, "I don't know this yet (D)"), `components/lessons/attempt-runner.tsx` / `question-input.tsx` (options lettered A-D)
- Evidence: `screens/lessons_id__quick-check-card1__fresh-learner__360.png` vs `screens/lessons_id__test-card-msq__fresh-learner__360.png` and `screens/quizzes_id__result-x__history__360.png`.
- Impact: within the same lesson, "D" is "I don't know" on one deck and the fourth answer on the next; a learner using the keyboard shortcuts can press D expecting option D and say "I don't know" instead.
- Recommended fix: one option widget for every deck (F2c-019 already notes the duplicate widgets): letters A-D for options everywhere and a non-letter shortcut (for example "?" or "0") for "I don't know".
- Fix size: S
- Related: F2c-012, F2c-019

#### F1-012 — "What happens next" steps on the new-lesson form show bare numbers on a phone
- Severity: Low
- Confidence: Confirmed (screenshot)
- Category: ux
- Where: `app/lessons/new/page.tsx:128-140` (`<span className="sm:hidden">{index === 0 ? step : ""}</span>`)
- Evidence: `screens/lessons_new__populated__history__360.png`: "1 Quick check → 2 → 3".
- Impact: the strip exists to say what will happen; on a phone it says nothing after the first step.
- Recommended fix: show the names stacked (or as a short sentence "Quick check → your lesson → the Test") under `sm`.
- Fix size: S

#### F1-020 — The Quick check's "not enough credits" card celebrates and makes the action that cannot work the primary one
- Severity: Low
- Confidence: Confirmed (screenshot)
- Category: ux
- Where: `components/lessons/quick-check-done.tsx` (402 state)
- Evidence: `screens/lessons_id__quick-check-402-card__fresh-learner__360.png`: green tick and "Quick check done!", then "You need 7 credits for this and have 2…", then a marigold **Get more credits** and a teal primary **Send my answers** (which will be refused again until credits are bought).
- Impact: the primary button leads to another refusal; the green tick says all is well when the learner is blocked.
- Recommended fix: neutral icon, headline "Your answers are saved", make **Get more credits** the primary action, and show **Send my answers** only (or as primary) once the balance covers the price.
- Fix size: S
- Related: pending-screens.md §7 "Not enough credits"

#### F1-021 — New-lesson errors appear at the top of a long form, out of view of the button that caused them
- Severity: Low
- Confidence: Confirmed (screenshot)
- Category: ux
- Where: `app/lessons/new/page.tsx:52-56` (`Alert` above the topic field), `NewLesson.errorMessage`
- Evidence: `screens/lessons_new__error-503__fresh-learner__360.png` (a 503 `llm_not_configured` reply, injected in the browser): "We couldn't start that lesson. Please try again." appears at y≈290; the **Start my lesson** button the learner pressed is ~1,100 px further down at 360 px, and the page does not scroll or move focus. The same alert is used for `409 action_in_progress` and other refusals.
- Impact: on a phone the button just appears to do nothing; "Please try again" invites repeated taps that cannot succeed.
- Recommended fix: render the alert next to the submit button (or scroll it into view and focus it), and give `llm_not_configured` its own sentence ("Lessons are paused for a moment. Nothing was charged.").
- Fix size: S

### J7/J8 The Test, its result and the retake

#### F1-005 — After a failed Test the result page leads with paid offers: a pop-up over the score, then ten "Make a lesson on this" buttons
- Severity: Medium
- Confidence: Confirmed (screenshots)
- Category: ux (trust)
- Where: `components/lessons/followup-dialog.tsx`, `components/lessons/test-results.tsx` (`Revisit`), `components/credits/cost-label.tsx`
- Evidence: hand in a Test → the follow-up dialog opens at once over a blurred score ("Want to build up the basics? … Costs 5 credits · **Make a Foundation lesson** / Not now", `screens/lessons_id__test-followup-dialog__fresh-learner__360.png`). Below the score, "Worth another look" lists every missed topic, each with a marigold cost pill "Costs 2 credits now, 7 after the Quick check · 9 credits in all" and a marigold **Make a lesson on this** button beside a quieter white **Study this** (free): ten times on `screens/lessons_id__tab-test-results__history__360.png` (tiles 1-2), so the paid action is the strongest thing on the page and the free one looks secondary.
- Impact: at the moment a Class 7 student has just scored 0%, the screen asks for money before it shows what went wrong; it reads as a sales funnel and undercuts the "learn what you're missing" promise. Not a dark pattern in the legal sense (prices are shown, "Not now" is equal weight), but it costs trust.
- Recommended fix: show the score first and open the follow-up as the card under the score (`FollowupOfferCard`), not as a dialog; in `Revisit` make **Study this** the primary button and put one "Make a lesson on any of these" offer with one cost pill under the list. pending-screens.md §3-4 already asks for a designer's look at these screens.
- Fix size: M
- Related: pending-screens.md §3 "Worth another look", §4 "Follow-up dialog"

#### F1-008 — Scores of 0% are shown in success green
- Severity: Low
- Confidence: Confirmed (screenshots)
- Category: design (colour roles)
- Where: `lib/lesson-status.ts` ("Test done · best N%" pill), `lib/lesson-tabs.ts` `testBadge` ("0% · attempt 2"), the result chips ("0 correct")
- Evidence: `screens/lessons__populated__history__360.png` (green "Test done · best 0%"), `screens/lessons_id__tab-test-results__history__360.png` (green tab badge "0% · attempt 2", green "0 correct" beside red "10 missed").
- Impact: CLAUDE.md gives `success` the meaning "right". A green 0% tells the learner the opposite of what happened and makes the colour mean nothing on the screens where it matters most.
- Recommended fix: colour the score pill by band (Fail → `destructive-soft`/`marigold-soft`, Normal → `primary-soft`, Excellent → `success-soft`), and render "0 correct" neutral. Unit test on the badge tone for 0%, 50% and 95%.
- Fix size: S

### J9 Quick quizzes (and every code answer)

#### F1-024 — The code editor never opens: every "Code answer" card is blank and cannot be answered
- Severity: High
- Confidence: Confirmed in the browser (production build and Turbopack dev); the question's `language` was set in the browser because the fake model never names one (see Evidence)
- Category: correctness
- Where: `components/lessons/code-editor.tsx:50-80` (`new EditorView({ state: EditorState.create({ extensions: [...] }) })`), loaded by `components/lessons/code-editor-loader.tsx`; chosen by `lib/question-inputs.ts` `QuestionInputs.forQuestion` for any short or long answer whose question names a language (Tests and quick quizzes on programming topics)
- Evidence: `F1/scripts/f2c001.mjs` makes a synthetic learner, creates a quick quiz "Python for loops" with short and long answers through the API, and (browser only) adds `language` to its written questions, as a real model does for a programming topic. The card renders "Code answer · Write your code in the editor · Press Esc then Tab to leave the editor" with an **empty box** and a disabled **Continue** (`screens/quizzes_id__code-quiz-opened__fresh-learner__1440.png`). The page throws:
  ```
  pageerror: Error: Unrecognized extension value in extension set ([object Object]). This sometimes happens
  because multiple instances of @codemirror/state are loaded, breaking instanceof checks.
  ```
  Same on the production build (`next build --webpack`, `F1/run-f2c001.log`), on Turbopack `next dev` (`F1/run-f2c001-turbo.log`) and with no language pack at all (`language: "pseudocode"` → plain editor, `F1/run-f2c001-plain.log`), so it is the base editor, not a language pack. `node_modules` holds one `@codemirror/state` (6.7.6), but the built editor chunk contains the module twice: the string "Unrecognized extension value" occurs 4 times in `.next/static/chunks/8408.*.js` and twice in the package's own `dist/index.js` (dual ESM/CJS copies bundled side by side). No `.cm-editor` element is ever created.
- Impact: a learner on a programming topic (Python, JavaScript, Java, C++: the brief's code-allowed quizzes and Tests) reaches a card they cannot answer and, because every card must be answered before Continue (F2c-013), cannot finish the quiz or Test; an open Test also blocks the Lesson and Study sheets tabs ("Finish your test first"). The credits for the quiz or retake are already spent. e2e never mounts the editor (F2c-018), which is why this is not caught.
- Recommended fix: make the editor chunk resolve one copy of `@codemirror/state` (import every CodeMirror package through ESM only, for example a `resolve.alias`/`turbopack.resolveAlias` for `@codemirror/state` to its `dist/index.js`, or `transpilePackages` for the `@codemirror/*` set, and check the built chunk contains the module once); catch an editor that fails to mount and fall back to a plain `Textarea` so the card stays answerable (F2c-010). Add a Playwright spec that opens a question with `language: "python"`, types two lines with Enter and hands in, and add it to `e2e/spec-map.json`.
- Fix size: M
- Related: F2c-001 (could not be verified: the editor never mounts, so Enter never reaches it), F2c-010, F2c-013, F2c-018

### J10 Study sheets

#### F1-004 — A spend that is still running shows up on the Study sheets tab as "Writing more study sheets"
- Severity: Medium
- Confidence: Confirmed (screenshot + code)
- Category: correctness (ux)
- Where: `components/lessons/study-material-view.tsx:40,134` (`const writing = lesson.active_run_id !== null;` … `{writing && pending.length === 0 && <PipelineProgress … title="Writing more study sheets" />}`)
- Evidence: after a failed Test the learner pressed **Try again** (a retake: 2 credits, the run writes new Test questions). Opening **Study sheets** then shows "WRITING MORE STUDY SHEETS · Writing your study sheets · Usually takes under a minute" with a progress bar, and the three "Add … sheet" buttons are greyed out, although no sheet was asked for: `screens/lessons_id__sheets-none__fresh-learner__360.png` (Test badge "0% · trying again", balance 19 = 21 − 2 for the retake).
- Impact: the learner is told sheets they did not order are being written (and may think they were charged for them), cannot add the sheets they want until the retake's questions are ready, and when the run ends no sheet appears.
- Recommended fix: the lesson detail should say what the active run is for (`active_run_kind`: `study_material` | `question_bank` | …); `StudyMaterialView` shows its progress only for `study_material`, and leaves the add buttons enabled otherwise. Component test for a lesson with a `question_bank` run.
- Fix size: S
- Related: F2b-008 (the page's "working" flag), F2c-003

### J12-J14 Credits, buying, streak

#### F1-001 — Credit history shows every spend twice, as "Reserved N credits" and then "Used N credits … 0"
- Severity: Medium
- Confidence: Confirmed (screenshot)
- Category: ux (copy)
- Where: `/wallet/history`; text from `backend/credits/words.py:92-97` (`TransactionWords._say`, `Type.HOLD` → "Reserved {n}", `Type.COMMIT` → "Used {n}" with amount 0)
- Evidence: `screens/wallet_history__populated__history__1440.png`: "Reserved 10 credits for "Binary search" −10" followed by "Used 10 credits for "Binary search" 0", and the same pair for each of the four spends.
- Impact: "Reserved" is the internal word CLAUDE.md forbids ("never show … reserve"), and a row that says "Used 10 credits" next to a change of **0** reads as a mistake in the learner's money. Every lesson, retake and sheet adds two rows, so the history doubles in length.
- Recommended fix: in `TransactionWords`, describe a hold as "Set aside N credits for …, being used for the lesson being made" (or fold the hold and its commit into one row "Used N credits for …, −N" when the commit exists), and never show a 0 change on a "Used" row. Backend test in `tests/credits/test_words.py` for the hold and commit sentences; e2e check on `/wallet/history` that no row says "Reserved".
- Fix size: S
- Related: F2f-018 (copy slips; it checked the frontend strings, this one comes from the API)

#### F1-003 — The Buy page reads like a subscription and does not say what a plan's credits do at the end of the period
- Severity: Medium
- Confidence: Confirmed (screenshots, copy in code)
- Category: ux (trust / pricing)
- Where: `/buy` (`components/payments/plan-card.tsx`, wording from `lib/credits/plan-words.ts:30-33` `PlanWords.gives` → "500 credits every 28 days"); landing pricing (`components/landing/pricing.tsx`)
- Evidence: `screens/buy__populated__history__1440.png`, `screens/buy__populated__history__360.png`: "Monthly Pro ₹597 for 28 days · 500 credits every 28 days", "Weekly Pro … 100 credits every week", three identical cards with identical primary buttons, nothing about renewal, expiry, refunds or tax. The landing says the opposite of "every": "Prepaid. Nothing renews automatically" (`screens/landing__populated__visitor__1440.png`, tile 5) and "500 credits for 28 days". Neither page says that unused plan credits run out when the period ends (the wallet does: "Plan credits · Runs out on Sat 5 Dec", `screens/wallet__populated__weekly__360.png`). The landing's "About 50 full lessons", "Best value" and per-credit comparison are not on /buy, where the decision is made.
- Impact: "every 28 days" next to a price is how auto-renewing subscriptions are written; a parent or a student will hesitate, or buy and then complain when nothing renews or when credits vanish on day 29. This is the page that takes money.
- Recommended fix: `PlanWords.gives` → "500 credits to use within 28 days"; add one line under the plans: "Paid once. Nothing renews. Plan credits you don't use run out at the end of the plan; credits you buy last a year." Reuse the landing's "About N lessons" and "Best value" on `/buy`. Unit test in `lib/credits/plan-words.test.ts`.
- Fix size: S
- Related: F2f-010 ("Prices include tax"), F2f-018 ("plan periods")

#### F1-013 — The streak page says "No streak yet" to a learner whose 5-day streak can still be repaired
- Severity: Low
- Confidence: Confirmed (screenshots)
- Category: ux (copy)
- Where: `app/streak/page.tsx`, `lib/credits/streak-view.ts` (headline when `count == 0` and a repair is available)
- Evidence: `screens/streak__repairable__streak__360.png`: "No streak yet · Do a little today to start a streak · Best: 5 days · 7 more days to your next bonus", with days 22-26 filled and **Repair yesterday for 1 credit** below; after the repair the same card says "6-day streak" (`screens/streak__repaired__streak__360.png`).
- Impact: the moment the product wants the learner to act (repair), it tells them their streak is gone and the bonus is 7 days away, which is false if they repair.
- Recommended fix: when a repair is available, headline "Your 5-day streak is waiting" and "Repair yesterday to keep it: 1 more day to your bonus"; keep "No streak yet" for learners with no recent streak.
- Fix size: S

#### F1-014 — The wallet shows the same expiry notices twice
- Severity: Low
- Confidence: Confirmed (screenshot)
- Category: design
- Where: `components/credits/notices-banner.tsx` (site banner) and `app/wallet/page.tsx` (in-page notices)
- Evidence: `screens/wallet__notices__streak__360.png`: "4 credits will run out tomorrow. See your credits" and "40 credits will run out on Tuesday 1 December. See your credits" in the banner, then the same two sentences again in the page; "See your credits" links to the page being read.
- Impact: noise on the page that explains credits; four marigold boxes push the balance and the list below the fold on a phone.
- Recommended fix: hide the banner on `/wallet` (the page already shows the notices).
- Fix size: S

### J16 Staff console

#### F1-026 — Staff console: unlabelled price fields, and two screens overflow on smaller screens
- Severity: Low
- Confidence: Confirmed (axe, layout check)
- Category: a11y / design (staff only)
- Where: `/console/credits` (price rows: the key in mono and an input with no `<label for>`), `/console/learners/[id]`, `/console/models`, `/console/routing`
- Evidence: axe `label` (critical) 18 inputs on `screens/console_credits__populated__staff__360.png` (`input#price-followup.advanced…`); `/console/learners/[id]` overflows 133 px at 360 (`section.rounded-2xl…` of the recent movements table, `screens/console_learners_id__populated__staff__360.png`); `/console/models` table overflows 58 px at 768 (`screens/console_models__populated__staff__768.png`); `/console/routing` model chips at `opacity-50` are 3.14:1 and two pages skip a heading level. The rest of the console is clean and consistent (`screens/console__populated__staff__1440.png`, `console_payments__…`).
- Impact: staff only; a screen-reader user cannot tell which price a field edits.
- Recommended fix: `<label htmlFor>` (or `aria-label="Credits for {label}"`) on each price input; wrap the two tables in `overflow-x-auto`; replace `opacity-50` with `text-muted-foreground`.
- Fix size: S
- Related: F2d, F2e (console code)

### Hindi learner

#### F1-027 — A Hindi learner gets an all-English app; only the lessons are in Hindi
- Severity: Info
- Confidence: Confirmed (screenshots)
- Category: ux
- Where: all learner pages (`preferred_language` only reaches the lesson prompts)
- Evidence: `screens/lessons__populated__hindi__360.png`, `lessons_new__populated__hindi__360.png`, `profile__populated__hindi__360.png` (English chrome; "हिन्दी" renders in the language picker). A Devanagari topic typed into the new-lesson box renders correctly and the counter counts characters (`screens/lessons_new__hindi-topic__fresh-learner__360.png`). Hindi lesson content could not be checked: the mock model writes English.
- Impact: none for the audit; a product decision (the brief lists `hi` as a lesson language, not a UI language). F2a-015 already covers the Latin-only fonts and `lang="en"`.
- Recommended fix: none now; if a Hindi UI is planned, plan it with self-hosted Devanagari fonts (F1-022).
- Fix size: L
- Related: F2a-015, F2f-004 (Hindi in PDFs)

### Cross-cutting design system, accessibility and performance

#### F1-002 — Every signed-in page scrolls sideways at 360 px once the balance has three digits
- Severity: Medium
- Confidence: Confirmed (layout check + screenshots)
- Category: design (responsive)
- Where: `components/site-header.tsx:47-75` (`SiteHeader`: logo, "Quizzes" ghost button, `BalanceChip`, theme toggle and the account-menu trigger in one `flex justify-between` row with no wrapping or shrinking)
- Evidence: the layout check (`F1/checks-learner.jsonl`, `overflow` at 360) is **5 px** on every learner page for the personas with 130, 284 or 750+ credits (history, weekly, monthly, pro-plus) and **0** for the personas with 0 to 94 credits; the element past the edge is the account-menu trigger (`div.flex items-center gap-1 right=365`, `button… right=365`). Visible in `screens/buy_return__unknown-order__weekly__360.png` (the page is 365 px wide and the "WW" avatar is cut) and in `screens/lessons__account-menu-open__history__360.png` (opening the menu scrolls the whole page 5 px left). `F1/scripts/misc.mjs` replaces the balance with 12,345 in the browser: the overflow grows to **21 px** at 360 and is **0** at 400 px; every learner page is clean at 400 px with the real Pro Plus balance. So the CLAUDE.md 400 px rule holds, and the break is between 360 and 400 px.
- Impact: 360 × 800 is the most common Android viewport in India. A sideways wobble on every page is the classic "this site is broken on my phone" signal, and it grows with the balance (a Pro Plus learner who saves up reaches four digits).
- Recommended fix: in `SiteHeader`, hide the "Quizzes" label below `sm` (keep the icon with `aria-label`), let the balance chip shrink (`min-w-0`, `tabular-nums`, compact "1.2k" above 999), and give the right-hand group `min-w-0`. Add a Playwright check at 360 px with a 5-digit balance that `scrollWidth === clientWidth` on `/lessons`.
- Fix size: S
- Related: CLAUDE.md "must work at 400px wide with no horizontal scroll"; F2f-013 (landing header)

#### F1-006 — Inputs and the default button are 32 px tall: most tap targets in the app are under 44 px
- Severity: Medium
- Confidence: Confirmed (layout check counts, code)
- Category: a11y / design-system
- Where: `components/ui/input.tsx:11` (`h-8`), `components/ui/button.tsx:26-32` (sizes `default` `h-8`, `sm` `h-7`, `lg` `h-9`, `icon` `size-8`; only `xl` is `h-12`), the theme toggle, the notice close buttons, the FAQ summaries
- Evidence: every captured state has targets under 44 px at 360 (column `s` in `F1/checks-*.jsonl`): 4-7 on the auth screens (Email, Password and Name inputs 278 × 32, "Show password" 67 × 28, the terms checkbox 20 × 20), 11-22 on lesson pages, 98 on `/console/credits`. Under 24 px (WCAG 2.2 AA 2.5.8 minimum, column `t`): the terms checkbox, "New here? Create an account" (213 × 20), the footer email link (178 × 20), 4 on `/lessons/new`. Screens: `screens/auth__register-weak-password__visitor__360.png`, `screens/auth__signin__visitor__360.png`.
- Impact: the chunky 48 px "Start free" buttons sit next to 32 px fields and 28 px buttons; on a phone the small ones are mis-tapped, and the form fields feel cramped. The visual language promises big friendly controls and then does not deliver them where the learner types.
- Recommended fix: in the design system, `Input` `h-11` (and `text-base`), `Button` `default` `h-10` with `min-h-11` hit area on touch (`@media (pointer: coarse)`), `icon` `size-10`, checkbox hit area 44 px through padding on its label. One Playwright check over the main learner routes that no visible control is under 24 × 24 and no form field is under 40 px tall.
- Fix size: M
- Related: F2f-015 (input border contrast), F2b-016 (sheet tab row 36 px)

#### F1-023 — When the API fails, eight learner pages show only "Request failed (500)": no words for a student, no Try again
- Severity: Medium
- Confidence: Confirmed (screenshots; the API answers replaced with 500 in the browser)
- Category: ux (error states)
- Where: `lib/api.ts:139` (``detail ?? `Request failed (${response.status})` ``) shown as-is by the list and credit pages (`app/lessons/page.tsx`, `app/quizzes/page.tsx`, `app/wallet/page.tsx`, `app/wallet/history/page.tsx`, `app/streak/page.tsx`, `app/buy/page.tsx`, `app/profile/page.tsx`)
- Evidence: `screens/lessons__api-error__history__360.png`, `quizzes__api-error…`, `wallet__api-error…`, `wallet_history__api-error…`, `streak__api-error…`, `buy__api-error…`, `profile__api-error…` (all `__history__360.png` and `__1440.png`): a thin red box "Request failed (500)" where the content should be, no explanation, no retry button, and the balance chip silently disappears from the header. `/lessons/new` shows no error at all and loses its cost label (`lessons_new__api-error__history__360.png`). The loading states are well designed by contrast (skeletons of the right shape, `screens/*__loading__history__360.png`).
- Impact: a short backend outage (or a Render/Supabase cold start) leaves a Class 7 student looking at an HTTP status code with nothing to press; on `/buy` it reads as "payments are broken".
- Recommended fix: one `LoadError` component (friendly sentence, **Try again** that re-runs the query, "Your lessons and credits are safe") used by every page; `ApiClient` keeps the status for logs but never puts "Request failed (N)" into learner text. Component test plus one e2e that routes `/api/lessons` to 500 and expects the button.
- Fix size: M
- Related: F2b-014 (lesson viewer, sheets and versions have no retry), F2a-013

#### F1-025 — Mobile performance: the landing's hero takes 4.2 s to paint and the dashboard and lesson pages shift as they load
- Severity: Medium
- Confidence: Confirmed (Lighthouse 12, mobile, simulated throttling, production build)
- Category: performance
- Where: landing `app/page.tsx` + `components/landing/hero.tsx`; `/lessons` skeleton grid (`app/lessons/page.tsx`, "Loading your lessons"); lesson book frame (`components/lessons/lesson-book.tsx`, `div.relative max-[899px]:pt-9 min-[900px]:pr-12`)
- Evidence (`F1/lighthouse/*.json`; production `next build --webpack` + `next start`, signed in as the history persona for the last three):

  | Page | Perf | A11y | BP | SEO | FCP | LCP | TBT | CLS | Transfer |
  |---|---|---|---|---|---|---|---|---|---|
  | `/` landing | 82 | 99 | 100 | 100 | 1.7 s | 4.2 s | 200 ms | 0 | 426 KiB |
  | `/#pricing` | 84 | 99 | 100 | 100 | 1.7 s | 4.1 s | 160 ms | 0 | 426 KiB |
  | `/buy` (pricing for a learner) | 91 | 100 | 100 | 100 | 0.9 s | 3.5 s | 110 ms | 0.005 | 439 KiB |
  | `/lessons` dashboard | 84 | 100 | 100 | 100 | 0.9 s | 3.4 s | 90 ms | **0.153** | 422 KiB |
  | `/lessons/[id]` lesson | 68 | 96 | 100 | 100 | 1.1 s | 5.1 s | 170 ms | **0.214** | 1,066 KiB |

  INP cannot be measured in a lab run; TBT is the proxy (all under 200 ms). LCP is the page heading on every page and its time is almost all "render delay" (landing 3.8 s of 4.2 s; TTFB 18 ms), i.e. waiting for CSS, fonts and JavaScript, not for the network. Layout shift: on `/lessons` the three-card skeleton (`aria-label="Loading your lessons"`) is replaced by content of another height (0.15); on the lesson page the book frame grows after the iframe reports its height (0.178) and the footer moves (0.022). Opportunities: unused JavaScript 64-108 KiB per page (shared chunks `4bd1b696…`, `3794…`, `4765…`; the lesson page adds `628fdacb…` with 34 KiB unused), legacy polyfills, `/api/lessons/{id}/document` served uncompressed (11 KiB savings), images none (the app ships no raster images; fonts are self-hosted by `next/font` at build time).
- Impact: Core Web Vitals "poor" LCP (> 4 s) on the acquisition page for a first-time visitor on a mid-range Android over 4G; the dashboard and lesson CLS are in the "needs improvement" band and make learners tap the wrong card or lose their reading place.
- Recommended fix: preload only the Fredoka weight the hero uses and set `adjustFontFallback`; keep the hero free of client JS (the sample Quick check can hydrate after paint, `next/dynamic` with `ssr: true` and a static first card); give the lesson skeleton the real card height and number of cards, and reserve the lesson frame's height (`min-h` from the last known height in `sessionStorage`); enable gzip for the document route in the proxy. Re-run `F1/scripts` Lighthouse commands; add a Lighthouse CI budget (LCP < 2.5 s, CLS < 0.1) on `/` and `/lessons`.
- Fix size: M
- Related: F2b-022 (client-only lesson page)

#### F1-007 — The new-lesson form, the Quick check and the build steps use three names for one thing and lower-case "quick check"
- Severity: Low
- Confidence: Confirmed (screenshots)
- Category: ux (copy)
- Where: `lib/new-lesson.ts` (choice "Take a quick check", button "Start my quick check"), `components/lessons/journey-stepper.tsx` (step "Diagnose"), `lib/pipeline.ts:126` and the other step names ("Getting your quick check ready", "Test-driving it in a safe browser", "Found images & built interactives"), `app/auth/brand-panel.tsx` ("A 10-question quick check on any topic"), `/lessons` empty state ("Your first lesson is a quick check away"), level names (`lib/starting-point.ts` "Getting comfortable" vs the "Proficient level" pill), result rows ("0 of 1 marks")
- Evidence: `screens/lessons_new__populated__history__360.png`, `screens/lessons__empty-zero__zero-credits__360.png`, `screens/auth__signin__visitor__1440.png`, `screens/lessons_id__preparing-diagnostic__fresh-learner__360.png` (stepper "Diagnose", "GETTING YOUR QUICK CHECK READY"), `screens/lessons_id__after-quick-check__fresh-learner__360.png` ("Test-driving it in a safe browser"; "Proficient level" next to "Getting comfortable"), `screens/lessons_id__tab-test-results__history__360.png` ("0 of 1 marks"). Also: the lesson page menu offers "View code" and "Version history" to learners (`screens/lessons_id__more-menu-open__history__360.png`); the sheets-only intro reads "We'll write the study sheets you pick that starts in the right place" and its cost breakdown "Study sheet 2 + Study sheet 2" (`screens/lessons_new__hindi-topic__fresh-learner__360.png`); the 402 toast on the new-lesson form says "What you've done so far is kept" before anything was done (`screens/lessons_new__402-toast__zero-credits__360.png`); the quiz cost breakdown reads "Quick quiz, 10 or 15 questions 2 + Quiz from your lessons, or with a warm-up 1" (`screens/quizzes_new__step-level-warmup__fresh-learner__360.png`).
- Impact: CLAUDE.md names the diagnostic "Quick check" (capitalised, as the cost label and landing write it). "Diagnose" and "test-driving it in a safe browser" are engineering words a Class 7 student will not follow; two level names for one result make the learner wonder which is true.
- Recommended fix: one `ProductWords` constant for "Quick check" used everywhere; stepper step "Quick check"; build step "Checking it works"; one level name (pill and card); "0 of 1 mark". A unit test that scans learner-facing strings in `lib/` for `/quick check/` in lower case after a sentence start.
- Fix size: S
- Related: F2f-018 (legal text), CLAUDE.md "Copy"

#### F1-015 — Lessons render in the system font, repeat their title, and the sandbox's default button is 3:1
- Severity: Low
- Confidence: Confirmed (screenshots, axe, code)
- Category: design / a11y
- Where: `sandbox/src/harness.html:7,14-15` (CSP `font-src data:`; `--font-sans: ui-rounded, "Nunito", system-ui` with no Nunito or Fredoka inside the frame), `sandbox/src/scope/blocks.tsx:107` (`Button` default `bg-primary text-primary-foreground`), `components/lessons/lesson-viewer.tsx` (page title above the frame)
- Evidence: `screens/lessons_id__tab-lesson-intro__history__1440.png`: the app's Fredoka title "Binary search: introduction" above the frame and the same title again inside the frame in the device's sans-serif (Noto Sans on this Linux; Roboto on Android). axe on `tab-lesson-core`: `bg-primary text-primary-foreground` 3.04:1 (`#f5fefd` on `#00a39c`); globals.css itself says `--primary` is "too light to carry --primary-foreground text (3.1:1)".
- Impact: the lesson, the product's core, looks like a different site from the shell around it, and generated widgets that use the default `Button` fail WCAG 1.4.3.
- Recommended fix: inline subsetted Nunito and Fredoka woff2 as `data:` URLs in `harness.html` (the CSP allows `data:` fonts); switch the sandbox `Button` to the `--primary-action` token as the app's button does; drop one of the two titles.
- Fix size: S

#### F1-016 — Muted text on the page background is 4.1:1, under AA for small text
- Severity: Low
- Confidence: Confirmed (axe)
- Category: a11y
- Where: `app/globals.css:106` (`--muted-foreground: oklch(0.52 0.025 190)`) on `--background` `oklch(0.985 0.008 190)`; seen on `components/lessons/lesson-tab-bar.tsx` inactive tabs, the "See answers" button
- Evidence: axe `color-contrast` 45 nodes in 20 lesson-page states: 4.12:1 (`#6e7d7c` on `#f4fcfb`, 14 px), e.g. `screens/lessons_id__tab-lesson-intro__history__360.png` (tabs "Test", "Study sheets"); 4.19:1 for "See answers" on white (`checks-learner.jsonl`, `tab-test-results`). On white cards the same token passes, so the failures sit where muted text is placed straight on the tinted page background.
- Impact: low-vision learners lose the tab labels and secondary actions.
- Recommended fix: darken `--muted-foreground` to about `oklch(0.48 0.025 190)` (≥ 4.6:1 on the background); re-run `lib/theme-tokens.test.ts` and the sandbox copy.
- Fix size: S
- Related: F2f-005 (destructive text 3.3-3.8:1, confirmed again here: 9 nodes 3.84:1 `#e54c4a`, 5 nodes 3.39:1 `#e85e5c`, e.g. `screens/auth__signin-empty-submit__visitor__360.png`), F2f-015 (borders)

#### F1-017 — Toasts use the toast library's own colours, not the design tokens
- Severity: Low
- Confidence: Confirmed (code, axe)
- Category: design-system
- Where: `app/layout.tsx:45` (`<Toaster richColors …>`), `components/ui/sonner.tsx`
- Evidence: success toast "Yesterday counts again (1 credit)." is sonner's green `#008a2e` on `#ecfdf3`, 4.25:1 (axe, `screens/streak__repair-confirm__streak__360.png`); the "Not enough credits" toast is sonner's red (`screens/lessons_new__402-toast__zero-credits__360.png`).
- Impact: the most visible feedback in the app ignores the token system ("Use tokens, never raw colours") and fails AA in light mode.
- Recommended fix: drop `richColors` and style `success`/`error` toasts with `--success-soft`/`--success-text` and `--destructive-soft`/`--destructive-text` through `toastOptions.classNames`.
- Fix size: S

#### F1-018 — The account menu button hides the learner's visible name from assistive tech; no skip link
- Severity: Low
- Confidence: Confirmed (axe, keyboard walk)
- Category: a11y
- Where: `components/site-header.tsx:63-72` (`aria-label="Account menu"` on a trigger that shows "HH Hana History"); every app page (no skip link)
- Evidence: axe `label-content-name-mismatch` (WCAG 2.5.3) on 94 of 147 scanned states, 107 nodes (12 more on the console learners table "Open …" links). Keyboard walk (`F1/a11y-keyboard.json`): on `/lessons`, `/buy` and `/lessons/new` the first five Tab stops are the logo, "Quizzes", the balance, the theme toggle and the account menu before any page content. Focus rings were visible on every stop.
- Impact: a voice-control user saying "click Hana History" gets nothing; keyboard users tab through the header on every page.
- Recommended fix: `aria-label={`Account menu, ${user.name}`}` (label starts with the visible text) or drop the label and add visually hidden text; add a "Skip to content" link as the first child of `<body>` targeting `<main id="main">`.
- Fix size: S
- Related: F2a-014

#### F1-022 — Builds depend on Google Fonts at build time; a flaky connection broke the dev stack and the Turbopack build
- Severity: Low
- Confidence: Likely (observed three times; the chain from the network to Turbopack's error is inferred)
- Category: deploy
- Where: `app/layout.tsx:2-29` (`next/font/google` for Fredoka, Nunito, JetBrains Mono)
- Evidence: the audit frontend (Turbopack dev, under Bun) answered 500 on every page with `Can't resolve '@vercel/turbopack-next/internal/font/google/font'` / "next/font/google queries have exactly one entry"; webpack dev under Bun then hung on "Compiling /auth" with established connections to Google and no CPU; the production `next build --webpack` passed only after three "Retrying 1/3…" font downloads; Turbopack `next build` failed with 527 resolution errors. The host could reach fonts.googleapis.com throughout, and later the same baseline ran under Turbopack `next dev` on the host with real Node without error, so the failures follow the network and the Bun runtime rather than the code.
- Impact: a deploy, a CI run or a developer's `make up` can fail or hang because a third-party font host is slow; Google Fonts is also contacted from build machines in every deployment.
- Recommended fix: self-host the three fonts with `next/font/local` (woff2 files in `app/fonts/`, Latin plus Devanagari for F2a-015), which also lets the lesson sandbox reuse them (F1-015).
- Fix size: S
- Related: F2a-015, F1-015, B4-001

### Earlier findings checked in the browser

#### F1-030 — Earlier findings checked in a real browser
- Severity: Info
- Confidence: Confirmed (screenshots, axe)
- Category: ux
- Where: as listed
- Evidence:
  - **F2c-001** (Enter in the code editor locks the answer): **not verifiable**: the editor never mounts (F1-024), so no key reaches it. Re-test after F1-024 is fixed.
  - **F2c-006** ("Being marked" on untaken quizzes): confirmed, `screens/quizzes__populated__history__360.png` shows "Being marked" for a quiz whose page opens on question 1 of 5 (`quizzes_id__result-x__history__360.png`).
  - **F2f-005** (destructive text contrast): confirmed by axe, 3.84:1 (`#e54c4a` on white, 9 nodes) and 3.39:1 (`#e85e5c`, 5 nodes), e.g. `auth__signin-empty-submit__visitor__360.png`, `auth__signin-wrong-password__visitor__360.png`.
  - **F2f-006** (onboarding Quick check shows no price): confirmed, `onboarding__step5-topics__new-learner__360.png` ("Start my quick check", no cost label; the same screen's action row stacks Back / "I'll do this later" / the button awkwardly at 360).
  - **F2f-013** (landing header under 900/560 px): confirmed, `landing__populated__visitor__360.png`.
  - **F2b-004** (raw LaTeX in Quick check review): not reproduced: the mock model writes no LaTeX in Quick check options (`lessons_id__quick-check-answers-review__fresh-learner__360.png`).
  - **F2f-004 / F2a-005** (PDF export): not exercised in the browser (download only); nothing to add.
  - **F3-003** (remote images in model Markdown): no remote request left the browser in any run (`F1/blocked-requests.txt` was never created).
  - **F2a-002, F2a-004, F2b-003, F2b-005, F2c-008, F2f-007, F2d/F2e console screens**: not re-tested beyond the screens listed in the ledger.
- Impact: none beyond the original findings.
- Recommended fix: as in the original findings.
- Fix size: S

## Design-system fixes that remove the most findings

1. **Make CodeMirror load once and fall back to a textarea** (F1-024; unblocks F2c-001 re-test, softens F2c-010).
2. **One `LoadError` and one "not enough credits" card shape** for every page (F1-023, F1-020, F1-021, and F2b-014, F2c-011).
3. **Raise the control sizes in `components/ui`**: `Input` `h-11`, `Button` default `h-10` with a 44 px touch hit area, icon buttons `size-10`, checkbox hit area 44 px (F1-006; most of the tap-target counts; also F2b-016).
4. **Token fixes in `globals.css`**: darker `--muted-foreground` (F1-016), `destructive-text` for error text (F2f-005), a control border token (F2f-015), toasts on tokens instead of `richColors` (F1-017), sandbox button on `--primary-action` (F1-015), score pills coloured by band (F1-008).
5. **Self-host the three fonts** with `next/font/local` and inline them in the sandbox harness (F1-022, F1-015, F2a-015, and part of F1-025).
6. **One `ProductWords` vocabulary** ("Quick check", "Test", one level name, no "Reserved", no "every 28 days", no "View code"/"Test-driving") checked by a unit test over learner-facing strings (F1-001, F1-003, F1-007, F1-013, F2f-018).
7. **A responsive header**: icon-only "Quizzes" and a compact balance below `sm`, the same header rules for every `/auth/*` page (F1-002, F1-010, F2f-013).
8. **Result screen order**: score first, offers as cards under it, free action primary (F1-005).

## What's good (a fix must not break these)

- Tokens only: no raw Tailwind palette classes and no hex colours in components (only the stock `components/ui/chart.tsx`); dark mode follows the system and works on every page captured (`*__dark__*`).
- Brand: the Socra logo component on every surface, no "Lesson Crafter" anywhere a person can see; lucide icons throughout (inline SVG only in charts and the star rating).
- Empty states (`lessons__empty…`, `quizzes__empty…`, wallet "You don't have any credits right now") and loading skeletons (`*__loading__history__360.png`) are designed, not raw.
- Cost labels before spends on the new-lesson form (with the Quick check split), retake, follow-up, sheets, quiz wizard, Retry and repair; the zero-credit form turns the label red with a Buy link.
- Build progress is shown step by step with a percentage, "You can leave this page", and Stop (`lessons_id__preparing-diagnostic…`, `…after-quick-check…`); the failed-build card is calm and says nothing is lost (`lessons_id__failed-failed…`).
- Copy is warm and plain for students ("This one was tough, and that's useful to know", "'I don't know' is a great answer"); no hold, ledger, bucket, gateway, webhook or settle in learner UI apart from F1-001's "Reserved".
- Keyboard: a visible focus ring on every Tab stop walked; sign-in errors set `aria-invalid`, `aria-describedby` and move focus to the first invalid field; the hand-in and delete dialogs are clear and destructive actions are confirmed (`lessons__delete-dialog__history__360.png`).
- 400 px: no horizontal scroll on any learner page (`misc.mjs`); landing, auth, legal and lesson pages have no overflow at 360/768/1440 apart from F1-002.
- Reduced motion: no running animations on the landing in either mode; the sample Quick check works without motion.
- Lighthouse accessibility 96-100, best practices 100, SEO 100 on every page measured.

## Coverage ledger

| Unit | Status |
|---|---|
| `/` landing (visitor; sample Quick check answered and result; FAQ open; pricing section; dark + motion; pricing API blocked) | reviewed (pricing-API-down state not reachable: server-rendered) |
| `/auth` sign in, create account, empty submit, wrong password, weak password, Google refused | reviewed |
| `/auth/verify` signup code, wrong code, no ticket | reviewed (locked and expired-ticket states not reached) |
| `/auth/forgot` form and sent; `/auth/reset` form and empty submit | reviewed (invalid-code reply not reached) |
| `/auth/finish` (Google, new person) | reviewed (`finish_expired` not reached) |
| `/onboarding` steps 1-5, topic suggestions | reviewed (suggestion loading state shot at 1440 only; AI/fallback variants not reached) |
| `/profile` (history, hindi, google) | reviewed (time-zone lock 409 not reached) |
| `/lessons` populated, empty, zero credits, notices, with failed lesson, loading, API error, dark, card menu, delete dialog, account menu | reviewed |
| `/lessons/new` blank, filled, self-rating, sheets intent, Hindi topic, zero credits, 402 toast, 4 credits, 503 error, loading, API error | reviewed |
| `/lessons/[id]` preparing Quick check, Quick check deck (card, "I don't know", keyboard focus), Basics check | partial: the Basics check was not reached (my "I don't know" picks were not registered, the lesson went to Proficient) |
| `/lessons/[id]` mastery choice, Quick check 402 card, generating lesson, ready (intro/core/advanced, dark), Test to-do, MCQ/MSQ/number cards, hand-in dialog, follow-up dialog, result (fail), retake getting ready, Study sheets (none, cheat sheet), Quick check answers, failed build, not found, More menu | reviewed (Test result "Excellent" and follow-up Advanced, sheets-only lesson, runtime repair overlay and version history not reached) |
| `/quizzes` populated, empty, one quiz, loading, API error | reviewed |
| `/quizzes/new` all four steps (topic, count, kinds, level warm-up), zero credits, loading, API error | reviewed ("My lessons" source and `400` field errors not reached) |
| `/quizzes/[id]` preparing, warm-up, building, MCQ card, code card, hand-in, grading, result (topic), not found | reviewed (written-answer AI grading result and lessons-sourced "Study this" result not reached) |
| `/wallet`, `/wallet/history` (history, zero, weekly, monthly, pro-plus, streak; notices; dark; loading; error) | reviewed |
| `/streak` (history, zero, streak repairable, repair, repaired) | reviewed (repair limit refusal not reached) |
| `/buy` (history, zero, weekly, monthly, pro-plus; chip, amount below min, huge amount; dark; loading; error) | reviewed (gateway picker needs two gateways: only `fake` on the audit stack; Razorpay window not reachable) |
| `/buy/return` unknown order, no order | partial: confirming/fulfilled/failed states need a real order flow, not captured |
| `/privacy`, `/terms`, `/contact`, not found, signed-out redirect | reviewed |
| `/console` and all 12 sub-pages, `/console/learners/[id]`, `…/verification`, runs drawer, learner opening `/console` | reviewed (design and axe only; console behaviour is F2d/F2e) |
| Modals, menus, toasts: account menu, card menu, delete, hand-in, follow-up, More, 402 toast, success toast, notices banner | reviewed |
| axe on every captured state | reviewed (156 states) |
| Keyboard walk (landing, sign-in, new lesson, lessons, buy), error announcements, reduced motion, alt text | reviewed (no `<img>` without `alt` found in any state) |
| Lighthouse mobile: landing, landing #pricing, /buy, /lessons, a lesson | reviewed (production build) |
| Comparison with `docs/design/mockups/landing-page-mockup.html` | reviewed |
| Comparison with `socra-mockup.html` screen by screen | partial: used as the token and component reference; not screenshotted per screen |
| `docs/design/pending-screens.md` items | reviewed against the screens above |

## Commands run (no secret output)

- `AUDIT_RUN=2026-11-21 make audit-up MODE=mock` (frontend 500, seed skipped by the target); `docker compose -p socra-audit -f docker-compose.yml -f docker-compose.audit.yml -f docker-compose.audit-mock.yml --profile e2e exec -T backend python manage.py seed_registry --file /tests/e2e/fake_registry.json`; `… exec -T backend python manage.py audit_seed`.
- Key check inside containers: `sh -c 'for n in GEMINI_API_KEY …; do eval v=\${$n:-}; echo "$n len=${#v}"; done'` (all 0); `.env` checked by `grep -c '^NAME=.'` for tracing names only (all 0).
- Frontend override (scratch file, `--webpack`, `mem_limit: 3g`) with `docker compose … up -d --no-build frontend`; cache clear `rm -rf /app/.next/dev` in the container.
- `git worktree add ../socra-f1-build audit-baseline-2026-11-21`; `cp -a --reflink=always frontend/node_modules …`; `node node_modules/next/dist/bin/next build` (Turbopack: failed), `… build --webpack` (passed); `… start -p 7200 -H 127.0.0.1`; `… dev -p 7200 --turbopack` (for F1-024 only).
- Capture: `node F1/scripts/public.mjs`, `learner.mjs personas,ready,states,zero,streak,buy`, `journey.mjs onboarding,newlesson,quickcheck,choice` and `credits402,failed,quiz`, `console.mjs`, `misc.mjs`, `menus.mjs`, `a11y.mjs`, `f2c001.mjs` (Playwright 1.64.1 from `e2e/node_modules`, `@axe-core/playwright` 4.14.1 under `/tmp/f1-axe`).
- Fake LLM control: `POST http://localhost:7220/_control/fail` (`timeout`, `invalid_json`) and `/_control/reset`.
- Lighthouse 12 under `/tmp/f1-lh`: `lighthouse <url> --form-factor=mobile --throttling-method=simulate --only-categories=performance,accessibility,best-practices,seo --output=json` with Playwright's Chromium; signed-in pages with `--extra-headers` from a scratch file holding the synthetic persona's cookies (deleted afterwards, never printed).
- Analysis: `python3 F1/scripts/summ.py`, `axesum.py`; `grep -o "Unrecognized extension value"` over the built chunks and `node_modules/@codemirror/state/dist`.
- Clean-up: `make audit-down` (stack and its volume), the worktree removed through a throwaway container for root-owned files, `git worktree prune`; scratch files deleted.
