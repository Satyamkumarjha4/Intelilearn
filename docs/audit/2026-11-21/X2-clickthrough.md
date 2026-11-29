# X2: full click-through (mock mode only)

- **Stage:** X2 (click-through), agent `audit-clickthrough`, Sonnet 5.5, effort high
- **Baseline:** tag `audit-baseline-2026-11-21` = `c56dc680c3c238d948894a63bb2b21cc09182bcb`. `git status` shows no change under `backend/` or `frontend/` (only the audit folder and `prompt`, as at the start).
- **Date:** 2026-11-29 (runs on the stack's clock 2026-11-28 evening) · **Mode:** mock only. **Pass 4 (live) was deferred by the orchestrator (billing): no live call was made.**
- **Live tokens / spend:** 0 / $0.00. Nothing left this machine: every request that is not to localhost was aborted by the browser context, and `X2/logs/blocked.txt` stayed empty. The containers had blank model keys (the mock compose file; checked in the report of X1 and not changed) and `.env` has no tracing variable (checked by name: 0 matches).
- **Stack:** own compose project `socra-x2` (`docker-compose.yml` + `docker-compose.audit.yml` + `docker-compose.audit-mock.yml` + a scratch override `X2/scripts/x2-override.yml` that reuses the built audit image and writes no bytecode), services db, redis, backend, worker, beat, fake-llm; host ports 7410 (API) and 7420 (fake LLM) on 127.0.0.1; own `socra-x2_postgres-data` and `socra-x2_redis-data` volumes. `manage.py seed_registry --file tests/e2e/fake_registry.json` and `audit_seed` ran (ten personas). The `socra-audit_*` volumes, the `lessoncrafter-*` containers and `demo-pg` were never touched.
- **Frontend:** the production webpack build of the baseline from a throwaway worktree (`../socra-x2-build`: `git worktree add`, `node_modules` copied, `next build --webpack` with `DJANGO_API_ORIGIN=http://localhost:7410`, `next start -p 7400 -H 127.0.0.1` under real Node 22), exactly as F1 did. The build downloaded the Google fonts (three "Retrying" lines, then it passed), the same network use as F1. Starting the frontend was **not** refused by the session's permission check.
- **Browser:** Playwright 1.x Chromium from the project's `e2e/` install, one browser at a time except where a long sweep ran next to a short script. Scripts: `X2/scripts/` (not added to `e2e/`). Traces: `X2/traces/*.zip` (39 files, no video was needed: nothing crashed). Screens: `X2/screens/` (143 PNGs, all under 1 MB). Raw logs: `X2/logs/`.
- **Ledger oracle:** `X2/scripts/ledger.py` reads `CreditTransaction`, `CreditHold` and `CreditBucket` from the database after every money step (134 snapshots in `X2/logs/ledger.jsonl`): balance (sum of buckets), sum of ledger rows (must be equal), open holds, the last rows, and counts of lessons, runs, attempts and holds per action. **No snapshot was inconsistent.** A fresh learner's day-one balance is 30 - 3 + 1 = 28 after the Quick check is served, because the daily +1 (GR-03: "a metered action that succeeded") lands then.

## 1. Summary

The money paths held up everywhere I pushed on them: every price in the digest was charged exactly (3, 7, 10, 2, 2+1, 5, 9, 4, 3), every hold was committed once or released in full on failure and on Stop, a webhook replay, a second `succeeded` event, an under-paid event and a bad signature granted nothing, double and rapid clicks never made a second lesson, quiz, attempt, sheet, follow-up or order, and the same Quick check or Test attempt sent from two tabs was settled once (`409`). Direct URLs of another learner's lesson, quiz, attempt, material and order all answered `404`; the console API answered `404` for a learner; protected pages redirect a visitor to sign-in. 90 internal links crawled, none broken. No unhandled promise rejection and no page error in any run.

What is wrong is at the edges and in the learner's view of a few failures:

1. On a slow connection the topic a learner types before the page's scripts have run is shown but treated as empty (counter "0 / 200", Start disabled) until another key is pressed (X2-001, Medium).
2. Four earlier findings are now seen in a real browser with their user-visible effect: the code answer card of a programming quiz has no editor and cannot be passed (F1-024), a never-taken quiz reads "Being marked" (F2c-006), a hidden question kind is still sent and the server refuses it (F2c-007), leaving the Test tab while questions are written shows a false error (F2c-003); and F2b-001, F2b-005, F2a-004, F2f-007/B2b-002 (see section 6).
3. Five Low and three Info findings are new (section 5). No Critical or High finding came out of this stage.

Findings by severity: **Critical 0 · High 0 · Medium 1 · Low 5 · Info 3** (9 new findings). 16 earlier findings were confirmed, refined or not reproduced in a browser (section 6).

| Severity | Count | IDs |
|---|---|---|
| Critical | 0 | |
| High | 0 | |
| Medium | 1 | X2-001 |
| Low | 5 | X2-002, X2-003, X2-004, X2-005, X2-006 |
| Info | 3 | X2-007, X2-008, X2-009 |

## 2. Pass 1: the journeys (mock)

`Journey | Persona | Steps | Result | Findings`. "Ledger" means the database oracle above. Run files are in `X2/scripts/` (`j1-signup.mjs` ... `j19-refresh.mjs`).

| Journey | Persona | Steps | Result | Findings |
|---|---|---|---|---|
| J1 landing, pricing, legal | visitor | `/` renders; FAQ, pricing, sample Quick check; `/privacy`, `/terms`, `/contact`; skip link; a 404 page; CTAs lead to `/auth` | Pass | |
| J2 sign-up with the emailed code (UI) | new learner | register form (name with spaces), wrong code ("That code didn't work"), right code from the outbox, session cookies, `/onboarding`; ledger one `grant +30` | Pass | |
| J3 Google sign-in (stand-in provider) | new person; Google persona; staff | new person lands on `/auth/finish`, accepts terms, 30 credits once; signing in again grants nothing more; the staff address is refused (`/auth?error=sign_in_failed`); a Google-only account cannot sign in by password (`401`) | Pass | |
| J2 forgot and reset password (UI) | new learner | forgot, code from the outbox, new password, signed in; the old password is refused, the new one works; known and unknown addresses get the same answer | Pass | X2-006 (throttle) |
| J4 setup and profile | new learner | five onboarding steps, profile saved at step 4, refresh on step 5 stays, topic pick starts the Quick check at once; time zone: first change free, a second inside 30 days `409 timezone_locked` | Pass | X2-003 |
| J5 Quick check, 3 to 9 right | new learner | create (3 held then committed at serve), answers, `lesson.continue` 7 held, build ready, 7 committed; balance 28 then 21 | Pass | |
| J5 Quick check, 0 right | new learner | "I don't know" on all ten, `awaiting_prerequisite`, 7 held, Basics check answered, lesson built with five prerequisites, 7 committed | Pass | |
| J5 perfect check to Expert lesson | new learner | 10/10, choice screen, "Start my Expert lesson": total 10 (3 + 7) | Pass | |
| J5 perfect check to both sheets | new learner | 10/10, "Cheat sheet + revision sheet only": total 5 (3 + 2) | Pass | |
| J5 self-rating lesson | new learner | 10 held at the start (balance 20), committed at ready (+1 daily) | Pass | |
| J6 build failure injected | new learner | fake LLM `invalid_json` on the plan: lesson fails, `release +10`, plain message shown (not the raw error), Retry holds 10 again and finishes (10 spent once) | Pass | B3d-006 (known: raw `error` in the API) |
| J6 Stop during the build | new learner | confirm dialog, `POST /runs/{id}/cancel` `202`, `release +10`, Retry re-holds 10 and finishes | Pass with note | X2-005 |
| J7 the Test, attempt 1 | new learner | free (no ledger row), hand in, 0/20 Fail, Foundation offer dialog "Costs 5 credits" | Pass | |
| J8 retest | new learner | `test.retake` 2 held then committed when the questions are ready; sheets tab locked while a retake is open ("Finish your test first") | Pass | F1-004 (known) |
| J10 sheets on a ready lesson | new learner | cheat sheet 3 (2 + 1 grounded), then revision sheet 3 | Pass with note | X2-002 |
| J11 Foundation follow-up | new learner | `lesson.followup` 5 held and committed; a blank attempt gets no offer | Pass | F2b-001 (shown in browser) |
| J9 quick quiz with warm-up | new learner | 10 questions + warm-up = 2 + 1 = 3 held, committed at ready; warm-up five cards; list label wrong; code card unusable | Fail | F2c-006, F1-024, F2c-007, F2c-002 (not tight) |
| J9 quiz with written answers | new learner | 10 questions mixed kinds, rated level 2; taken in the UI, graded (59%), grading costs nothing; retake `quiz.retake` 2 | Pass | |
| J9 lesson from a quiz result | new learner | `create-lesson` 9; lessons-sourced quiz (5 questions) 2 (tier 1 + 1), with the warm-up still 2 (does not stack) | Pass | |
| J10 sheets-only | new learner | by Quick check, both sheets: 3 now; self-rated both sheets: 4 at once | Pass | |
| J12 credits and wallet | weekly, monthly, pro-plus, zero-credits | plan buckets (100, 500, 750 + 30 welcome) shown with the expiry, wallet pages match the ledger; zero credits: Start answers `402`, toast "Not enough credits ... Buy credits", no lesson, no hold | Pass | |
| J13 buy credits (fake gateway) | new learner | `/buy`, "Buy for 200", return page waits, signed webhook, "100 credits were added", `grant +100` once; replay of the same event id and a second `succeeded` event grant nothing; under-paid event grants nothing; bad signature `400`; provider `refunded` takes the credits back (`refund -50`); console refund is "asked" and waits for the provider's event | Pass | |
| J13 abandoned checkouts | new learner | three unpaid orders, the fourth refused `409 too_many_pending` with "payments still being confirmed", nothing the learner can do | Fail | F2f-007 / B2b-002 confirmed |
| J14 streak and repair | streak | "Repair yesterday for 1 credit" double-clicked: one `repair -1`, streak 0 -> 6 | Pass | |
| J15 account erasure | staff | not run in the UI (destructive, covered by B-stage tests); preview endpoint answers | not run | |
| J16 staff console | staff | 13 console pages render with data and no error text; price edit 3 -> 4 gives a new versioned row and the next Quick check is held at 4 (hold line `lesson.check` 4), restoring it holds 3 again and the history shows 3, 4, 3; wallet adjust +5 once (same token replays do nothing); console refund "asked" | Pass | X2-009 |
| J17 health | any | `GET /api/health` `200`, always about 1.0 s (the worker ping) | Pass | X2-009 |
| Hindi learner | hindi | profile `hi`, Hindi topic accepted, question and card shown (the mock model answers in English whatever the language), UI chrome in English | Pass | |
| Mobile main journey | new learner at 360x800, touch | register by tap, code, new lesson, Quick check, lesson, Test, hand in, result, ten more routes: no sideways scroll on any screen (2-digit balance), ledger consistent | Pass | F1-002 shows only with a 3-digit balance |

## 3. Pass 2: the exhaustive sweep (mock)

`X2/scripts/sweep.mjs` lists every interactive element (links, buttons, inputs, selects, summaries, tabs, switches, radios, checkboxes, menu items) of every route and persona, activates each one (a spend, a purchase, a delete, a sign-out, a download and a third-party link are listed and not clicked: the journeys cover them) and records navigation, requests with status, a UI change, or NOTHING. It also checks scroll width at 360 px. Raw data: `X2/logs/sweep-<persona>.jsonl`, console and network events in `sweep-<persona>-events.jsonl`.

| Persona | Mode | Routes | Interactive elements | Activated | Listed only | Flagged NOTHING or error | Console errors + warnings | 4xx/5xx seen |
|---|---|---|---|---|---|---|---|---|
| visitor | click | 10 | 176 | 147 | 29 | 5 | 18 (13 errors) | 429 x8, 404 x5 |
| history | click | 16 | 236 | 200 | 36 | 26 | 21 (0 errors) | none |
| staff | click | 16 | 607 | 436 | 171 | 40 | 34 (8 errors) | 429 x8 |
| new-learner | list | 11 (all redirect to `/onboarding`, no profile) | 77 | 0 | 77 | 0 | 0 | none |
| zero-credits, weekly, monthly, pro-plus, streak, google | list | 11 each | 139 to 141 each | 0 | all | 0 | 0 | none |
| hindi | list | 15 | 191 | 0 | 191 | 0 | 0 | none |

- **Dead elements: 0 confirmed.** All 71 flagged cases were re-checked by hand (`verify-dead.mjs`, `verify2.mjs`, `dbg2.mjs`) and are the detector's: skip links (off screen until focused), the filter or tab that is already active, read-only chart regions, visually hidden radio inputs behind a styled label, "Print this sheet" (opens the print dialog), and elements whose position moved after an earlier click in the same run. The ones that looked suspicious all work when clicked alone: landing "Adjacent" and "Opposite", profile radios (selection changes), "All runs" and "Review" on the console overview, "Show as table", the "Binary search" topic chip, the lesson card's "More options" menu (Delete).
- **Broken links: 0.** 157 distinct hrefs, 90 internal ones requested with the cookies of the persona that saw them (`crawl.mjs`): none answered 400 or more. `/does-not-exist` answers `404` with the app's own page.
- **Layout at 360 px:** no overflow for the visitor, staff, new, zero-credit, streak, Google and Hindi personas. The learners with a three-digit balance (history 284, weekly 130, monthly 530, pro-plus 780) scroll 5 px sideways on every page (7 px on the Quick check answers tab): F1-002, confirmed. A topic of 200 unbroken characters makes `/lessons` 2878 px and `/lessons/{id}` 4267 px wide: X2-004.
- **Console and network noise, whole run:** 185 times Chromium's "CSS preloaded but not used" warning (harmless, on every page); 429s only where my own scripts exceeded the address limits (60 per minute on the public pages, 120 per minute on the console, 20 sign-up codes per hour, see X2-006); 401s only in the session tests; `ERR_INTERNET_DISCONNECTED` only in the offline tests; one `500` on `GET /api/credits/balance` while Redis was stopped on purpose (B2g test); 5 x `404` on `/does-not-exist`. **No page error and no unhandled promise rejection in any run.**

## 4. Pass 3: misbehaviour (mock)

| Test | What I did | Result | Finding / evidence |
|---|---|---|---|
| Double and rapid clicks | `dblclick` on: create lesson, Quick check hand-in, Start the test, Test hand-in, retake, Add cheat sheet, Make a Foundation lesson, Make my quiz, Buy, streak repair (`j8`, `j8b`, `j8c`, `j6b`, `j17`) | Every action made one lesson / run / hold / attempt / order; the hand-in answered `200` once; `Buy` posted one order | none (good) |
| Same request with and without an Idempotency-Key | `j18-prices.mjs`: two identical creates with the same key; two with none | same key: one lesson, 3 taken once; no key: two lessons, 6 taken (what the frontend sends) | X1-003 effect confirmed |
| Back / Forward | Back out of the Test deck and Forward again; Back from the payment return | same card, no second attempt, no charge; Back from the return page lands on `/buy` | none |
| Refresh | during a build (twice), mid Quick check, mid Test, on the payment return before and after the webhook | build carries on (one run, 10 spent once); Quick check and Test resume at the same card; return page grants once and then shows the result | none |
| Two tabs | the last 3 credits spent from two tabs; the same Quick check from two tabs; the same Test attempt answered and submitted from two tabs; buying while a lesson builds | one `202` and one `402`; one `202` and one `409 already_attempted`; second answer `409` locked, second submit `409 attempt_sealed`; grant +100 lands mid-build and the 10 held is committed once | none |
| Session: access cookie gone | removed `lc_access` mid Quick check | the deck carries on (silent refresh) | none |
| Session: access and refresh gone mid-flow | removed all session cookies after card 4, finished the deck | nothing happens for six cards (answers are held in the page), then the hand-in `401` shows the raw sentence "Authentication credentials were not provided. They're saved on this page, so nothing is lost.", the header chip and menu vanish, no redirect until a reload; after signing in again the answers are still there and "Send my answers" works | F2a-004 confirmed, X1-005; `X2/screens/j11-expired-finish.png` |
| Logout in another tab | signed out in tab 2 | tab 1 API answers `401`; opening a protected URL redirects to `/auth?next=`; Back lands on `/` | none |
| Offline | `setOffline` at the Quick check hand-in; 25 s offline during a build | hand-in: "We couldn't send your answers. They're saved on this page, so nothing is lost" with "Send my answers"; the build page caught up by itself when the network came back | none (good) |
| Slow 3G | 400 kbps, 400 ms; also Fast 3G 1.6 Mbps | the topic box is visible after 3 s and usable, the page's scripts run after 8 s; text typed in between is shown but ignored | X2-001 |
| Redis stopped (queue down) while answering | `docker stop socra-x2-redis-1` before the last Quick check card, for 10 s and for 52 s | the request does not fail: the page says "Sending your answers..." for the whole outage, no timeout, and the answer goes through when Redis returns (lesson reaches the choice screen, ledger consistent) | X2-008; B2g-001 cannot be reached this way |
| Bad input, topic | empty, five spaces, padded, 10 000 characters, emoji, Hindi, RTL with an override mark, `<img onerror>`, `<script>`, SQL-ish, zero-width, newline, tab | blank topics are not sendable; the box holds 200 characters; every other value makes a lesson with the title shown as text; no script ran in any page; no `5xx` | X2-004 (layout) |
| Bad input, search | `Photo`, `<b>x</b>`, `' OR 1=1 --`, Hindi, `%`, 500 characters | `200` every time, correct counts | none |
| Bad input, amount on `/buy` | blank, 9, 10, padded, `1,000`, `½`, `1e3`, -50, 5001, 99999999999999999999, Arabic-Indic and full-width digits, 12.5, `abc` | the custom button goes away with "Enter a whole number of credits." or "The smallest amount is 10 credits."; ` 200 ` is trimmed to Rs 400; 10 gives Rs 20 | none |
| Bad input, number answer | `1,5`, `½`, `-3`, a Unicode minus, `1e3`, `٣`, `12abc`, `1/2` in a Quick quiz number card | the box accepts every string, Continue stays enabled, `{"answer":"1,5"}` is sent and locked | F2c-004 / X1-001 confirmed |
| Failure injection | fake LLM `invalid_json` on the plan for a self-rated lesson | the lesson fails, the learner sees "We couldn't finish building this ... Our writing helper is busy", `release +10`, Retry works | none |
| Direct URLs | the history persona's lesson, document, test, attempts, materials, review, quiz, quiz attempt, delete calls and a weekly learner's order opened as the monthly persona | `404 not_found` on all 17; the pages say "We couldn't find this lesson / quiz / payment"; `/console` and `/api/console/*` `404` for a learner; a visitor is redirected to `/auth?next=` on every protected route | X2-007 |
| Mobile 360x800 with touch | the main journey and ten routes | completes; no sideways scroll | none |
| Stop within a second of create (B3b incidental) | 16 creates followed by Stop at 20 to 260 ms, plus 0, 300 and 1500 ms (API calls from the signed-in browser) | no lesson was left in `preparing_diagnostic` with Retry refused: Stop at 0 to 200 ms gave `failed` + `release +3` and Retry `202`; from 230 ms the Quick check was already served and Stop answered `409` (stage `awaiting_diagnostic`) | not reproduced; needs a cold worker (manual check 7) |

## 5. Findings

### X2-001 — On a slow connection, text typed in the topic box before the scripts load is shown but ignored
- Severity: Medium
- Confidence: Confirmed (reproduced, `X2/logs/j12f-slow.out`, `X2/screens/j12f-Slow3G.png`)
- Category: ux
- Where: page `/lessons/new` (the topic input of the new-lesson form), probably every controlled form that server-renders (`/quizzes/new` topic box, profile notes)
- Evidence: a context with Chromium's Slow 3G profile (400 kbps, 400 ms). The topic box is visible after 3 s, the learner types "Fractions and decimals" (done at 6 s), the page's scripts run at 8 s:
  ```
  Slow3G: box visible at 3s; typed "Fractions and decimals" by 6s; scripts running (first API call) at 8s; box now "Fractions and decimals"; counter 0 / 200
     submit enabled after hydration: false
     after one more keystroke: counter 23 / 200 submit enabled true
  ```
  On Fast 3G (1.6 Mbps) the same happens if the learner types within about 2 s (`X2/logs/j12e-fast.out`, filled before the scripts ran: "Topic 0 / 200", Start disabled for 60 s).
- Impact: the learners this product is for are often on slow phone connections. The box looks filled in, the counter says 0 and the Start button is dead with no explanation; one more key press fixes it, but the learner does not know that. Hits the first click of the main journey.
- Recommended fix: on mount, copy `inputRef.current.value` into the form state (or make the form read the field from `FormData` on submit and enable Start from the field's own `input` event bound before hydration). Same for any other server-rendered controlled input. Test: a React Testing Library case that sets the DOM value before the component mounts and expects the counter and the button to match; a Playwright case with `Network.emulateNetworkConditions`.
- Fix size: S
- Related: F1-025 (mobile performance)

### X2-002 — The "+1 when grounded in the lesson's pages" is charged for every request, so one by one costs more than together
- Severity: Low
- Confidence: Confirmed (ledger rows `hold -3`, `hold -3`; `X2/scripts/j2c-sheet-followup.mjs`)
- Category: spec-mismatch
- Where: `credits/pricing/rules.py:SheetGeneratePrice.keys` (`sheet.each`, `sheet.grounded_extra`); credits-system.md section 2.3, PR-09
- Evidence: on a ready lesson, "Add cheat sheet": `hold -3`. Then "Add revision sheet": `hold -3`. Both sheets in one request cost 2 + 2 + 1 = 5.
  ```
  cheat sheet asked    bal 21 -> 16   (hold -3 sheet.generate)
  revision sheet asked bal 16 -> 13   (hold -3 sheet.generate)
  ```
- Impact: the document says "+1 once when it is grounded in the lesson's pages" and "both = 2+2+1". A learner who adds the sheets one at a time pays 6 where the "both" button costs 5, and the page shows no warning that the second one has a surcharge. It is one credit.
- Recommended fix: either charge the +1 once per lesson (look for an earlier `sheet.generate` hold on the lesson) or say in the doc and on the buttons that each request carries its own +1. Add a case to `tests/credits/test_price_rules.py` for a second single sheet.
- Fix size: S
- Related: credits-system.md section 2.3 (A14)

### X2-003 — "Start my quick check" at the end of the setup takes 3 credits at one tap and shows no price
- Severity: Low
- Confidence: Confirmed (`X2/scripts/dbg3.mjs`: balance 30 -> 28 after one press, 3 held and committed, +1 daily)
- Category: ux
- Where: `/onboarding` step 5 (`app/onboarding/onboarding-view.tsx:226`, button "Start my quick check")
- Evidence: pick a suggested topic, press the button: a lesson is created and the learner lands on it; `hold -3 lesson.create`. The new-lesson page shows "Costs 3 credits" beside the same action; the setup screen shows nothing (`X2/screens/j7-onboarding-topics.png`).
- Impact: a first-time learner spends credits without being told the price, on the one screen that is also about a free sign-up gift. It is 3 of 30 and the name says "Start", so it is mild. The brief (J4) still says the pick goes to `/lessons/new`, so the document is out of date as well.
- Recommended fix: show the "Costs 3 credits" chip (the quote the new-lesson page uses) beside the button, or send the learner to `/lessons/new` with the topic filled as the brief says. Update the brief and `docs/reference/frontend.md`.
- Fix size: S
- Related: CLAUDE.md "Copy"

### X2-004 — A long topic without spaces breaks the page width on the lessons list and the lesson page
- Severity: Low
- Confidence: Confirmed (`X2/scripts/dbg7.mjs`, `X2/screens/dbg7_lessons.png`, `X2/screens/j13-lessons-odd-titles-360.png`)
- Category: ux
- Where: `/lessons` (card title in `<li>`), `/lessons/{id}` (the `<h1>`), the same title in the breadcrumb
- Evidence: a lesson whose topic is 200 "A" characters (the box's maximum) at 360 px:
  ```
  /lessons        scrollWidth 2878 / 360   li, div.group/card right=2878
  /lessons/{id}   scrollWidth 4267 / 360   h1.font-heading text-3xl right=4267
  ```
  Spaces wrap, so ordinary topics are fine; a pasted web address or a long compound word is not.
- Impact: the whole page scrolls sideways on a phone, and the lesson page cannot be read without scrolling. Needs an unusual topic, so Low.
- Recommended fix: `break-words` (or `overflow-wrap: anywhere`) and `min-w-0` on the card title, the page heading and the breadcrumb; a `bun test` is not useful, add a Playwright overflow check with a 200-character title at 360 px to the e2e.
- Fix size: S
- Related: F1-002

### X2-005 — After the learner presses Stop, the page says "We couldn't finish building this" and repeats the Retry sentence
- Severity: Low
- Confidence: Confirmed (`X2/scripts/stop1.mjs`, `X2/screens/stop1-after.png`)
- Category: ux
- Where: the failed-build card on `/lessons/{id}` after `POST /runs/{id}/cancel`
- Evidence: page text after Stop and confirm: "We couldn't finish building this. Building was stopped before it finished. Retry picks it up where it left off. Nothing is lost. Retry carries on from the last saved step. Costs 10 credits. Retry". The state is a stop the learner asked for, shown with the failure heading; the sentence "Retry picks it up where it left off" and "Retry carries on from the last saved step" say the same thing.
- Impact: a deliberate Stop reads as something going wrong; the duplicated sentence looks careless. The ledger side is right (`release +10`, Retry holds 10 again).
- Recommended fix: a "Stopped" heading for the cancelled case and one Retry sentence; add a case to the component test for the stopped state.
- Fix size: S
- Related: F2b (copy), B3b incidental (Stop)

### X2-006 — Opening the sign-in page 60 times a minute from one address silently removes the Google button (and would block sign-up when the human check is on)
- Severity: Low
- Confidence: Confirmed (`curl` loop: `GET /api/auth/providers` and `GET /api/auth/captcha` answer `200` x60 then `429`; `X2/screens/dbg9-auth-throttled.png`)
- Category: design
- Where: `GET /api/auth/providers`, `GET /api/auth/captcha` (`public_pages`, 60/min per client address, B3a table); frontend `app/auth/auth-form.tsx`
- Evidence: after the limit the sign-in page loads with the email form only: no "Continue with Google", no message. With the Turnstile switch on, `CaptchaRules.canSend` would stay false and the register button would never enable. Also `auth_code_send_ip` (20 codes per hour per address) refused my 21st test account with `429 Expected available in 2190 seconds`.
- Impact: every visitor behind one address (a school or college network, a mobile carrier's shared address) shares these limits; a class of 30 opening the page together hits the first one. It only shows if the proxy count (`TRUSTED_PROXY_COUNT`) makes them look like one client, which D1 and B3a already ask about, so this is the learner-visible side of that question.
- Recommended fix: do not throttle the two config reads per address (cache them for a minute at the edge, or throttle per session), and show "Google sign-in is busy, use your email" when `/providers` fails instead of dropping the button. Decide the per-address numbers with real campus traffic in mind.
- Fix size: S
- Related: B3a (throttle table), D1

### X2-007 — Pages that do not exist for the learner answer HTTP 200 with a "not found" card
- Severity: Info
- Confidence: Confirmed (`X2/scripts/j14-denied.mjs`: `/console` as a learner, another learner's lesson, `/lessons/not-a-uuid`, `/buy/return?order=<other learner's>` all `200`)
- Category: design
- Where: Next pages that render their own error card
- Evidence: the API answers `404` correctly; the page the browser gets for the same URL is `200` with "We couldn't find this lesson. It may have been deleted." and `/console` gives a learner "We couldn't find that page ... Back to my lessons".
- Impact: none for a person; a link checker or monitor sees 200. The text for `/console` mentions "the lesson may have been deleted", which fits a lesson and not the console.
- Recommended fix: none needed now. If wanted, call `notFound()` in the page so the status is 404, and use a plain "page not found" text for `/console`.
- Fix size: S
- Related: X1-010

### X2-008 — While Redis is down, answering shows "Sending your answers..." for as long as the outage lasts, then succeeds
- Severity: Info
- Confidence: Confirmed (`X2/logs/b2g001-long.out`: 52 s, then the choice screen after Redis returned)
- Category: design
- Where: `POST /api/lessons/{id}/quizzes/diagnostic/attempt` behind Redis-backed throttles; the learner screen "Quick check done! Sending your answers..."
- Evidence: Redis stopped for 10 s and for 52 s: no error toast, no timeout; when Redis returned the same request completed and the lesson moved on. The ledger stayed consistent (7 held once). This is the user-visible side of X1-004 (no timeout on either side of the seam).
- Impact: a one-minute broker or cache outage looks like a frozen page, not an error; the data is safe. The B2g-001 case (answer stored, then `503 queue_unavailable`, then Retry feeds `True`) was **not reachable** this way: a dispatch-only failure needs a broker error with the cache still up (manual check 6).
- Recommended fix: the timeout in X1-004, plus "Still trying" text after about 15 s.
- Fix size: S
- Related: X1-004, B2g-001

### X2-009 — The console overview showed "Workers 0 running" once, and `/api/health` always takes about a second
- Severity: Info
- Confidence: Suspected (one sighting, `X2/screens/j9-_console.png`; the same API read a moment later said 1 worker)
- Category: design
- Where: `core/health.py` worker check (a 1 s `celery inspect ping`), console overview chip
- Evidence: at that moment three scripts and a lesson build were running; seconds later `GET /console/overview` returned `"workers":1`. Six consecutive `GET /api/health` calls took 1.02 to 1.06 s each (`"latency_ms":1004` for Celery).
- Impact: a busy worker can miss the one-second ping and the overview shows an amber "0 running" and, for an uptime monitor, `/api/health` could answer `503`. Not reproduced on demand.
- Recommended fix: B4 already proposes `/api/health/live`; also use a 3 to 5 s ping (as the worker's own healthcheck in B4) and report the count as unknown, not zero, on a timeout.
- Fix size: S
- Related: B4 (health), B3e

## 6. Earlier findings re-checked in a browser

| ID | What I did | Result |
|---|---|---|
| F1-024 (editor never mounts) | quiz with short and long answers on "Python for loops"; the mock never names a language, so (as F1 did) the GET responses were rewritten in the browser to mark them Python (`f1024.mjs`, `X2/screens/f1024-code-card.png`) | **Effect confirmed.** The card reads "Code answer ... Write your code in the editor" with no editor, no text box, Continue disabled, the D key does nothing: the quiz cannot be finished, and the 2 to 3 credits are spent. A lesson's Test is objective, so a Test only reaches it through a legacy code question. |
| F2c-001 | not testable: the editor never appears | untestable |
| F2c-002 (refetch loop) | calibrated quiz with the question writer held 14 s | not a tight loop: 13 `GET /quick-quizzes/{id}` in 10 s (about 1.3 per second). Medium is too high for the mock; it would be 40 to 80 reads for a 30 to 60 s real wait. |
| F2c-003 (false error after leaving the Test tab) | retest requested, then switched to the Lesson tab | **Confirmed.** Toast "We couldn't get your questions ready. Nothing was lost: try again." while the 2 credits stay held; 25 s later the attempt is `in_progress` and the credits committed (`f003`, `X2/screens/f003-after-leaving.png`). |
| F2c-006 ("Being marked" on a never-taken quiz) | quiz ready, not opened | **Confirmed**, `X2/screens/j4-list-before-taking.png`. |
| F2c-007 (hidden kind still sent) | "Quadratic equations" + Numbers, then topic changed to "Poetry of the Romantics" | **Confirmed.** Request body `types:["mcq","numerical"]`; the learner sees "This topic does not have numerical questions." and cannot find the cause (`X2/screens/f007-after-make.png`). Nothing is charged. |
| F2b-001 (follow-up lesson treated as having a quick check) | opened the Foundation follow-up | **Confirmed.** Stepper "Diagnose (done) Your level (done)" and a "Quick check answers" tab on a lesson that never had a Quick check (`j16-followup-lesson.png`). |
| F2b-003 (arrow keys turn the page from a tab) | focused and clicked the Lesson tab, pressed ArrowRight twice | **Not reproduced** in Chromium: focus moves to the next tab, the page stays 1 of 3. |
| F2b-005 (benign iframe error starts a repair) | dispatched a `ResizeObserver loop completed...` error event inside the lesson frame | **Confirmed.** `POST /lessons/{id}/repair` `202` with no real fault (`j16-lessonui.mjs`). The lesson stayed ready and nothing was charged. |
| F2b-006 (repair overlay has no way out) | repair with the fake LLM held for 55 s | not shown: the mock repair finished before the overlay appeared. Manual check 8. |
| F2a-002 (reset resend with Turnstile) | not testable: the audit stack has no Turnstile keys and the console switch refuses without them | manual check 5 |
| F2a-004 (session ends, nothing handles it) | cookies removed mid Quick check | **Confirmed**, with the raw sentence "Authentication credentials were not provided." and the header chip gone (section 4). |
| F2f-007 / B2b-002 (abandoned checkout) | three unpaid orders through the UI | **Confirmed.** Fourth press gives `409`, "You have payments that are still being confirmed"; DB shows three `pending` orders, nothing to cancel (`X2/screens/j6c-too-many-pending.png`). |
| B2g-001 (answer while the queue is down, then Retry) | stopped Redis for 10 s and 52 s | **Not reachable this way** (X2-008). |
| Stop within a second (B3b incidental) | 19 timed creates and Stops | **Not reproduced** (section 4). |
| F1-002 (3-digit balance overflows the header at 360 px) | sweep of 11 personas | **Confirmed** for the four personas with 3-digit balances. |
| X1-003 / F2c-004 / X1-001 | no-key double create; number box | **Confirmed** (section 4). |

## 7. Pass 4: live pass

**Not run.** Deferred by the orchestrator (billing); no live call, no live key, no `make audit-up MODE=live` was used. Nothing to report on real latencies, real-model quality or Razorpay test mode. Mock-mode latencies are not a guide to real ones (the fake model answers at once; a lesson built in well under a minute).

## 8. Manual checks for the user (not automatable here)

1. **Real Google sign-in.** In `.env` set the Google client id and secret (do not paste them anywhere). `make up`, open `/auth`, press "Continue with Google", choose an account. Expect: a new address lands on `/auth/finish`, 30 credits once; the same address signing in again changes nothing; an account that registered by password with the same address is linked (J3).
2. **A real Razorpay test payment.** With Razorpay test keys in `.env` and `PAYMENT_GATEWAYS_ENABLED=razorpay`, `/buy` -> "Buy for 200", pay in the window with Razorpay's test card (4111 1111 1111 1111, any future date, any CVV) and the test OTP the window offers. Expect: "100 credits were added" and one `grant +100` row; close the window instead and expect the order to stay pending (the abandoned-checkout case, F2f-007).
3. **A real Stripe test payment.** Stripe test keys, card 4242 4242 4242 4242; press Back from Checkout and check the buy page's message after three abandoned tries.
4. **A real bank OTP** is only asked in live mode; nothing to do on a test stack.
5. **Turnstile (F2a-002).** Set Cloudflare's test site and secret keys, turn the switch on in `/console/abuse`, open `/auth/forgot`, get to `/auth/reset` and press "Send a new code": expect the failure the finding describes.
6. **B2g-001 with a dispatch-only failure.** Start the backend with `CELERY_BROKER_URL` pointing at a closed port while the cache still works, answer a Quick check, restore the URL and press Retry on the failed lesson.
7. **Stop within a second (B3b incidental).** On a freshly started worker (cold), create a Quick check and press the Stop button as fast as the card appears; if the lesson stays on "preparing", note whether Retry answers `wrong_stage`.
8. **F2b-006 and a real repair.** With a real model, open a lesson that crashes in its page, and watch the "Fixing a glitch" cover: does it ever go away, can the keyboard still reach the buttons behind it?
9. **Slow phone (X2-001).** On a real phone with throttled data, open `/lessons/new` and type the topic as fast as possible after the box appears.
10. **PDF and print.** Press "PDF" and "Print this sheet" on a cheat sheet and a revision sheet; open the file and check it. The sweep did not click these.
11. **Email.** Brevo delivery of the sign-up code and the notices is not exercised on the outbox stack.

## 9. What's good (a fix must not break these)

- Every price in the digest charged exactly, with a hold at the ask and one commit or one release, and a ledger whose sum always equalled the buckets (134 snapshots).
- Idempotency and locking under repeated and parallel actions: one `202` and one `402`/`409` for two tabs, `attempt_sealed` on a second submit, locked answers, same-key creates returning the same lesson.
- A price change is a new versioned row; the next hold uses it and the old ones keep theirs.
- Payment safety: bad signature `400`, under-paid and replayed events grant nothing, refund by the provider's event only, the return page grants nothing itself.
- The offline hand-in ("saved on this page, nothing is lost" and a Send button), the saved answers surviving a lost session, and refresh and Back/Forward leaving the deck, the build and the payment return consistent.
- Cross-learner access is `404` everywhere and the console is invisible to learners.
- Topic text of every kind is shown as text; nothing executed.

## 10. Coverage ledger

| Unit | Status |
|---|---|
| J1 landing, pricing, legal | reviewed (UI, sweep, crawl) |
| J2 sign-up, login, forgot, reset | reviewed (UI) |
| J3 Google (stand-in) | reviewed; the real provider is manual check 1 |
| J4 setup and profile | reviewed |
| J5 Quick check, all four routes | reviewed |
| J6 build, failure, Stop, Retry | reviewed |
| J7 Test, J8 retest | reviewed |
| J9 quick quizzes (topic with warm-up, lessons-sourced, written answers, retake, from result) | reviewed; code cards only through a browser-side rewrite |
| J10 sheets (on a lesson, sheets-only), practice sheet | partial: practice sheet (legacy) not exercised; PDF not clicked |
| J11 follow-ups (Foundation), recommended lesson via quiz result | reviewed; "Advanced" follow-up and the recommended lesson from a lesson's result not exercised |
| J12 credits, wallet, 402, history pages | reviewed |
| J13 buying (fake gateway), webhook, replay, refund | reviewed; Stripe and Razorpay not exercised (manual checks 2, 3) |
| J14 streak and repair | reviewed |
| J15 account erasure | not reviewed: destructive, no UI run |
| J16 console (13 pages, price, wallet adjust, refund) | partial: testimonials, signups actions, abuse switch, routing and model probe writes not exercised |
| J17 health | reviewed |
| Routes: every public and learner page route for 11 personas (10 to 16 routes each, dynamic ones with the persona's own lesson and quiz); 13 console routes for staff | reviewed (list for 8 personas, click for 3) |
| Pass 3 items: repeated clicks, navigation, two tabs, session, network, bad inputs, failure injection, direct URLs, mobile | reviewed |
| Pass 4 live | not run (deferred) |

## 11. Commands run (no secret output)

- `docker compose -p socra-x2 -f docker-compose.yml -f docker-compose.audit.yml -f docker-compose.audit-mock.yml -f X2/scripts/x2-override.yml --profile e2e up -d --no-build db redis backend worker beat fake-llm` through `X2/scripts/x2c.sh`; `... exec -T backend python manage.py seed_registry --file /tests/e2e/fake_registry.json` and `audit_seed`.
- `git worktree add ../socra-x2-build audit-baseline-2026-11-21`; `next build --webpack` and `next start -p 7400 -H 127.0.0.1` (log in `X2/logs/build.log`, `next-start.log`).
- `node X2/scripts/<script>.mjs` for the runs named in sections 2 to 6; `python3 X2/scripts/ledger.py <email>` (read-only Django shell); `X2/scripts/resetthrottle.sh` (clears the cache keys of the X2 stack's own Redis, used between runs that created many accounts so the 20 codes per hour limit did not stop the run); `docker stop` and `docker start socra-x2-redis-1` (Redis outage); `curl` loops against `localhost:7400/api/auth/*` (throttle).
- Failure injection: `POST localhost:7420/_control/fail {"mode":"invalid_json"|"timeout","schema":...,"times":...}` and `/_control/reset`.
- The signed fake-gateway webhook was sent by `X2/scripts/pay.mjs` with the secret read from the container's environment at run time (never printed).
- Clean-up: the host `next start` (pid of `next-server`, port 7400) was killed; `docker compose -p socra-x2 ... down -v --remove-orphans` removed the project's containers, the network `socra-x2_default` and the volumes `socra-x2_postgres-data` and `socra-x2_redis-data`; `git worktree remove --force ../socra-x2-build` and `git worktree prune` (no root-owned files). Checked afterwards: `socra-audit_postgres-data` and `socra-audit_redis-data` still exist, the `lessoncrafter-*` containers are still up and `demo-pg` was not touched; `git status` shows only the audit folder, `prompt` and the earlier change to `AUDIT-RULES.md`.
