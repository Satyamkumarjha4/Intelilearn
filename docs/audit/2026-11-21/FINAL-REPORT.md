# Socra audit run 2026-11-21: FINAL REPORT (X3 release gate)

- **Stage:** X3, release gate. Agent: `audit-release-gate` (run as a general-purpose agent following `.claude/agents/audit-release-gate.md`). Model: Claude Opus 5.5, effort high.
- **Baseline:** tag `audit-baseline-2026-11-21` = `c56dc680c3c238d948894a63bb2b21cc09182bcb`. The working tree differs from the tag only in `docs/audit/` and `prompt`.
- **Date:** 2026-11-29. **Mode:** none. No stack, Docker, browser or live call was used. No tracing or off-machine setting was touched. Live tokens and spend for this stage: 0 / $0.00. The run's total is in L1a: 289 Groq calls, $0.13 notional, $0 real.
- **Inputs merged:** S-1, 00-product-brief, 00-scope-map, B1a-j, B2a-g (B2 slices h-j were folded into the B1 combined reviews), B3a-g, B4, F1, F2a-f, F3, L1a, X1, X2, D1, and the skeptic verdicts V1 to V4. The ID inventory, the merge script and the generated tables are in `docs/audit/2026-11-21/X3/`.
- **Status: PROVISIONAL.** L1b (paid Gemini: full lessons, sheets, retests, quick quizzes and cost per lesson) and X2 Pass 4 (live happy paths) were not run (deferred: billing). Under CP2, that means lesson quality and cost per lesson are coverage gaps that block a GO, whatever else is fixed.

---

## 1. Verdict

| Target | Verdict for the first deployment |
|---|---|
| **A. One VPS (Docker Compose and nginx)** | **NO-GO today.** It becomes GO once FIX-PLAN phases P0.1 to P0.12 are done and re-checked, and L1b plus X2 Pass 4 (P0.13) show acceptable lesson quality and cost per lesson. If, at that point, only the edge-dependent items remain, with the mitigations named in §1.2 accepted by the owner, it is GO WITH CONDITIONS. |
| **B. Vercel (Next.js) plus Render (Django, worker, beat, Postgres, Key Value)** | **NO-GO.** Everything that blocks Target A also blocks Target B, and so do D1-009 (High: Render's public backend URL lets anyone skip the proxy and choose the address every limit counts), D1-008 (media cannot be shared between Render services) and D1-010 (Vercel cuts build streams at the function's time limit). The free tiers cannot host Socra at all, because beat and the worker have no free instance. Revisit Target B only after D1-008, D1-009 and D1-010 are fixed, at two to four times the monthly cost (D1 §7.8: about US$106 to 190 a month, against US$29 to 58 for the VPS). |

**Why.** After the merge and the skeptic verdicts there is **1 open Critical and 16 open High** findings (Target A counts 15 High, because D1-009 applies to Target B only). The Critical, B3b-001, was reproduced end to end three times (B3b probe, B3f probe, V1 through the real views with real threads). A learner who sends a few parallel Retries and Stops all but one gets a whole lesson for 0 credits. That means credits no longer bound model spend, and it breaks the business model.

Three more High money findings (B3b-002, B2b-001, B3d-001) let credits outlive their expiry, let a plan edit change what earlier purchases give and take back, and let a learner keep work that was refunded. Learners would see wrong marks (B1i-001, L1a-016) and a quiz they cannot finish (F1-024 with F2c-001). One account can freeze the site (B3d-002, B3d-004), and generated code escapes the render check while holding the worker's secrets (B3g-001). There is also no production shape at all: no image, no edge and no backups (B4-001, D1-001, B4-005).

None of this is a sign of a careless codebase. The ledger, the payment path, ownership checks and the test discipline are strong (§6), and X2's 134 database snapshots never once found an inconsistent ledger. The gaps are a handful of races and parsers at the edges of strong designs, plus the whole production layer, which the roadmap itself lists as "Later: deployment".

The free Groq tier also cannot serve launch traffic. The limits are 200,000 tokens a day and 8,000 a minute per **organisation**, and a second key adds no quota (L1a-019). One Quick check takes about 6,000 of the 8,000 tokens a minute.

### 1.1 What changes the verdict

From NO-GO to GO (Target A), in dependency order:

1. **Money (P0.1):** B3b-001, B3b-002, B2b-001 and B3d-001 fixed together with B3d-003 and B3c-001, each with a fail-without proof. The three B3b proofs, the V1 proofs and the B2b proofs must fail on the fixed code.
2. **Marking (P0.2, P0.10):** B1i-001 (with X1-001, F2c-004 and the decimal comma), B3d-002 (the regex and the overflow), F1-024 and F2c-001.
3. **Availability (P0.3, P0.5):** B3d-004 (a per-user stream cap and lifetime), throttles on Retry and Cancel, several web workers and timeouts, and a cheap public liveness route.
4. **Production shape (P0.4, P0.6, P0.7):** B4-001 (production images), B3g-001 (the render check with no network and no secrets, in its own container, with D1-003), D1-001 (the edge), the D1-002 staff gate, B4-005 (off-box backups and one restore drill that ends with `credits_audit` clean) and the D1 §9 operational items.
5. **Abuse (P0.8):** B3a-001. Key per-address limits on the IPv6 /64, add a per-domain sign-up cap, and decide on Turnstile.
6. **Quick check quality (P0.9):** L1a-016 fixed, then re-measured on the production profile at no more than 1 wrong key in 19 hand-checked Quick checks. The bar is the strategy's "no factual error".
7. **Legal (P0.11):** F2f-001. Make the Privacy Policy true: the sub-processors, the 90-day promise backed by a purge job (B3g-008, which absorbs F2f-002) and log rotation (D1-004). Lawyer review is owner work.
8. **The gate itself (P0.13):** L1b and X2 Pass 4 run on a paid Gemini key with synthetic topics, with cost per lesson measured at both the promo and the post-2026-12-31 prices against ₹9.12 per lesson at Pro Plus.
9. **Capacity (owner):** move Groq off the free on-demand tier (Dev tier or paid), or make the production chain Gemini-led on a paid key, before real learners arrive.

What would make it worse: any new Critical or High from L1b or X2 Pass 4, for example a cost per lesson above ₹9.12 at post-promo prices, or a Gemini-led Quick check that still serves wrong keys.

### 1.2 GO WITH CONDITIONS: what could be accepted, and what cannot

The severity guide allows GO WITH CONDITIONS only when no Critical is open and every open High has a named mitigation and owner. Today that is not possible, because B3b-001 is open. After P0, these are the only items a solo founder could reasonably carry as conditions:

| Item | Mitigation if not fully fixed | Owner |
|---|---|---|
| B3a-001 (farming), if only fixes 1 and 2 land | Turn Turnstile on at launch (a console switch); daily look at the abuse board | owner |
| D1-002 staff surface | Basic auth plus `proxy_set_header Authorization ""`, `/admin/` only through an SSH tunnel, one staff account until two-factor exists | owner |
| B4-005 backups, if PITR is not set up | 6-hourly encrypted `pg_dump` off the box, plus one restore drill before launch | owner |

Everything else in P0 is code that must land.

---

## 2. Scorecard

Grades go from 1 (unfit for launch) to 5 (launch-grade). They grade the baseline as it stands, not as it would be after the fix plan.

| Area | Grade | Justification (evidence) |
|---|---|---|
| Backend code quality | **4** | The object model is real: ports, Template Method, registries and frozen value objects everywhere, with almost no `mock.patch`. The money and graph tests use random-walk invariants, real threads and independent oracles. The 48 Medium B1 findings are mostly duplicated rules and test gaps (B1g-006: the gate pipeline is copied 9 to 13 times; B1c-005: binding resolution in 5 places), plus one quadratic regex (B1g-028, now part of B3d-002). |
| Backend functionality and spec compliance | **3** | A CI-like run (no `.env`) passes 7,567 tests with 0 failures, twice (B2e). Prices, holds and refunds hold across 134 X2 snapshots. But three spec rules break in ways users notice: MK-06 (B1i-001: "3, 4" scores full marks and "1,000" reads as 1), DS §4.26 (B2b-001: a plan edit changes past purchases) and EX-01 (B3b-002: credits outlive their expiry). B2g-001 strands a lesson for good if the queue is down. |
| Backend security and privacy | **2** | There is no IDOR, no mass assignment and no key leak, and every payment forgery, replay and race failed (B3c). But there is one Critical (B3b-001, free lessons) and five High: Stop-at-the-end (B3d-001), farming (B3a-001), the render-check escape (B3g-001), a whole-process freeze (B3d-002) and Postgres exhaustion from event streams (B3d-004). Privacy: the 90-day log promise is false (B3g-008), and erasure leaves words in three places (B3f-002). |
| Backend deployment readiness | **1** | There is no production image or process: `--reload`, root, dev dependencies, and the sandbox arrives only through a bind mount, so no lesson can build without it (B4-001). There are no backups (B4-005). `check --deploy` passes the template key, `DEBUG=true` and insecure cookies (B4-002, B3a-002). There is one Celery queue with no time limits (B4-006) and no spend cap (B4-008). |
| Frontend design and UX | **4** | It follows the mockup and the tokens. The copy is warm, with no internal terms (apart from F1-001's "Reserved"). Empty, loading and failed states are designed. Cost labels appear before every spend. The Medium items are bounded: a paid pop-up over a failed Test (F1-005), "Request failed (500)" with no Try again (F1-023), sideways scroll at 360 px with a 3-digit balance (F1-002), and a Buy page that does not say plan credits expire (F1-003). |
| Accessibility and performance | **3** | Lighthouse accessibility is 96 to 100 and best practices 100, with visible focus and reduced motion respected. But tap targets are 32 px (F1-006), destructive text is 3.3 to 3.8:1 (F2f-005), new cards are not announced to screen readers (F2c-008), the mobile landing LCP is 4.2 s, and the lesson page scores 68 with CLS 0.21 (F1-025). |
| Frontend code | **3** | `tsc` strict and ESLint are clean, there is no `any`, the `lib/` domain classes are pure, and bun tests pass (251, 707, 391, 379 and 343 across slices). But the code editor never mounts because two copies of `@codemirror/state` are bundled (F1-024), Enter inside it locks the answer (F2c-001), and 968 lines of API types are written by hand and unchecked (F2a-007). There are no component or hook tests (F2b-017, F2c-018). |
| Frontend security | **3** | Markdown is safe: there is no `rehype-raw`, 34 XSS payloads were inert, and KaTeX runs with `trust:false`. The sandbox iframe is opaque-origin and the client sends no amounts. But there is no CSP or security headers (F3-002), an open redirect (F2a-001, Medium after V3), model Markdown can load remote images (F3-003), the proxy buffers unlimited bodies (F3-006), and Next 16.3.6 is behind advisories (F3-005). |
| Integration | **3** | 103 live responses against `lib/types.ts` had 0 mismatches, 16 enums match, and every frontend call has a route. But a decimal comma reaches the number reader ("1,5" earns full marks, X1-001 under B1i-001), no create call sends an `Idempotency-Key`, so duplicate lessons were confirmed live (X1-003), Stop is reported as a failure (X1-002), and neither side has a timeout (X1-004). SSE through the Next proxy was never run (X1-012). |
| Click-through experience | **4** | In mock mode, every money path held. No double click made a second lesson, quiz, attempt, sheet or order. Other learners' URLs are 404, 90 links were checked with none broken, and about 1,800 elements across 11 personas showed none dead (X2). The only blocking journey is a programming quick quiz (F1-024). Graded on mock only: Pass 4 (live) was not run. |
| LLM output quality and marking fairness | **2** | 11 of 19 hand-checked Quick checks on free Groq had a wrong or doubly-correct key, 58% (L1a-016, V3-confirmed). The right answer is option A in 47% and D in 2% of 380 questions (L1a-002). Written-answer marking is fair: 30 of 33 non-hostile cases were in the teacher's range on every run, and answer-borne injections earned 0. Not tested: the paid Gemini layers, which write every page, test and interactive (L1b). |
| Cost per lesson against revenue | **not graded (provisional 3)** | The measured Groq share is under the strategy's estimates: about ₹0.20 per served Quick check including the review, and about ₹0.03 per graded open answer (L1a §6.5). Full-lesson cost was not measured: the strategy estimates ₹2.80 Groq-led and ₹5.67 Gemini-only against ₹9.12 net per lesson at Pro Plus, at neither the promo nor the post-2026-12-31 prices (L1b deferred). While B3b-001 is open, credits do not bound spend, and nothing caps or alerts on spend (B4-008). |
| Deployment and infrastructure | **1** | There is no edge (TLS, HSTS, `X-Forwarded-For` overwrite, body caps, SSE settings, blocked `/admin` and docs) (D1-001), no release pipeline (D1-005), Docker ports bypass ufw (D1-003) and logs are never rotated (D1-004). D1's runbook (R1 to R31), its sizing and its nginx and compose drafts are thorough, but they are drafts that were never run (`nginx -t` and `docker compose config` were not run). |

---

## 3. Top 10 risks, in plain words

1. **People can get lessons for free.** Pressing Retry several times at once and then Stop on all but one gives a whole lesson for 0 credits (B3b-001). Pressing Stop at the very end also gives the credits back while keeping the lesson (B3d-001). Every free lesson is paid for by you, in model costs.
2. **Paid credits can be made to never expire, and plan edits rewrite old purchases.** Parking credits in a paused quiz across the expiry date returns them as fresh 30-day credits (B3b-002). Editing a plan's credits changes what every earlier buyer gets back on a refund (B2b-001).
3. **Students are taught wrong answers.** More than half of the Quick checks checked by hand had at least one wrong answer key, such as "eight Fundamental Rights" or "5.63 − 2.8 = 2.93" (L1a-016). The review page then teaches the wrong answer as right, and the score decides what the lesson covers.
4. **Number answers are marked wrong in both directions.** "3, 4" scores full marks when the answer is 3, "1,000" is read as 1, and "2,5" is read as 2 (B1i-001, X1-001). That affects every quantitative Test and quiz, and costs learners who use commas or Indian number grouping marks they earned.
5. **One learner can freeze the site for everyone.** A long number answer locks the server for seconds, repeatably and for free (B3d-002). About 100 open progress streams use up every database connection, so nobody else can sign in (B3d-004).
6. **Code written by the AI runs on your server with your secrets.** The render check runs lesson code in a browser with no sandbox, as root, holding every key in `.env`, and it can reach the internet (B3g-001). A learner can steer what code gets written.
7. **There is nowhere safe to run it yet.** There is no production image, no HTTPS front door and no backups of the database that holds the credit ledger (B4-001, D1-001, B4-005). One disk failure or `docker compose down -v` would lose every purchase record.
8. **Free credits can be farmed.** A catch-all email domain and rotating IPv6 addresses gave 25 verified accounts with 30 credits each from one machine (B3a-001). Even behind a perfect edge, one IPv4 address can make 20 accounts an hour.
9. **The AI provider plan cannot carry launch traffic, and spending has no ceiling.** Free Groq allows 200,000 tokens a day and 8,000 a minute for the whole organisation, so the second key added nothing (L1a-019), and the free Gemini tier trains on what learners type. Nothing caps or alerts on model spend (B4-008). Paid tiers and provider budget caps are an owner decision before launch.
10. **The Privacy Policy is not true yet.** It says data is shared with no one else, but Brevo, Google sign-in and Turnstile all receive it (F2f-001). It promises AI logs are deleted after 90 days, and no code deletes them (B3g-008). It relies on parental consent that the product cannot collect (F2f-003). Programming quizzes also cannot be finished, because the code box never opens (F1-024).

---

## 4. Critical and High findings (after merge and skeptic verdicts)

Severities are the skeptics' final ones (V1 to V4). "Merged" lists the duplicates closed into each canonical ID.

### Critical

#### B3b-001 — Two parallel Retries share one reserve; stopping one gives the credits back while the other builds the lesson
- **Final severity:** Critical (V1 Confirmed: 8 parallel `POST /retry` through the real views gave `202 x8` on one reserve; stopping 7 returned the credits; the survivor reached `ready`; balance unchanged; this does not depend on the fake LLM).
- **Merged:** B1g-003 (Medium), B3f-010 (Low: a staff Retry is a third way in), B3d §5 note.
- **Where:** `backend/lessons/services.py:244-263` (`LessonService.retry`, no lesson lock); `lessons/metering.py:262-298` (`authorize`/`ask_again`, key `…:resume{count}`), `:235-246` (`settle_once` per run); `credits/gate.py:94-109` (`_reserve` returns the same held reserve), `:73-84` (`HoldNotHeld` swallowed at INFO); `lessons/runner.py:100-117` (`RunLock` per run id); `LessonRetryView`/`RunCancelView` unthrottled.
- **Impact:** any learner with a 10-line script gets every self-rated lesson free, and `LedgerAudit` still balances, so nothing alerts. Credits stop bounding model spend.
- **Fix:** take a `select_for_update` lesson lock across the stage check, `has_active_run`, `ask_again` and the run create. Settle per reserve, not per run (refuse a second run for a held reserve). Log `HoldNotHeld` on a SUCCEEDED run at WARNING and show it on the attention board. Key `RunLock` on the thread id. Throttle retry and cancel. Fix it together with B3d-001, B3d-003, B3c-001, B2b-001 and B3b-002 (FIX-PLAN P0.1).
- **Size:** S (lock) + M (per-reserve settlement and tests).

### High

| ID | Title | Where | Impact | Recommended fix | Size |
|---|---|---|---|---|---|
| **B3b-002** | Credits can be kept past their expiry for ever: park them in a reserve across the expiry, then release, and they return in a new 30-day refund bucket | `credits/ledger.py:324-346` (`_give_back`), `credits/gate.py:73-80`, `lessons/metering.py:92-94,300-308`, `credits/reconcile.py:25` | Defeats the expiry of every credit kind (EX-01) and the price gap between plans and one-time credits. V1: moderate effort (about 4 to 6 h of scripted calls per 30-day cycle), real money. | Pool a lapsed allocation into a refund bucket only for a `failed` outcome, and expire it for `cancelled`. A refund parcel keeps its earliest original expiry. Optionally release paused-run reserves after N days (B2g-008, B1h-019). Update design.md:2941 and :3071. | M |
| **B2b-001** (merged B1b-001, B3b-003) | A plan edit changes what earlier and in-flight purchases give and take back | `payments/clawback.py:33,55-57`, `payments/presenters.py:17`, `credits/plans/fulfilment.py:62-68`; trigger `console/services/credit_config.py:83-87` | Edit down, then a full refund, leaves 200 of 400 credits (credits created). Edit up records a phantom shortfall. An edit between checkout and payment changes the grant but not the price. Breaks DS §4.26 and RF-02. | Store `credits_per_period` and `period_days` on `PlanPurchase` at `PurchaseDesk.open`, with a data migration. Fulfilment and clawback read the purchase, or the sum of `PlanPeriod.credits`. Invert the B2b proofs. | M |
| **B3d-001** (merged B1g-001, B1a-024) | A Stop that lands after the work is saved releases the credits and keeps the lesson, sheet or retake | `lessons/services.py:265-274` (`cancel`), `lessons/runner.py:154-178`, `lessons/metering.py:346-359`, `graph/nodes/build.py:288-311`, `graph/nodes/sheets.py`, `graph/nodes/bank.py:112-132`, `RunCancelView` (no throttle) | Credits come back for delivered work. The learner can time the Stop from the SSE event, and a miss is free (Retry resumes with no model call). | Settle by what was delivered: for a started run, cancel only flips the status, and the worker settles at its next boundary; `FlowRunner._stopped` commits if the result exists; make `advance_to`/`fail` conditional updates; throttle cancel and retry. | M |
| **B3a-001** | One person on one machine can make unlimited verified accounts (30 credits each) | `accounts/throttling.py:57-58` (`_PerAddress` keys the exact string), `accounts/emailrules/canonical.py`, `frontend/lib/client-address.ts` | 25 verified accounts from one machine, confirmed. Even behind a correct edge, one IPv4 allows 20 accounts (600 credits) an hour, and each IPv6 /128 is a fresh bucket (V1). | Key per-address limits on the IPv6 /64 in one `ClientAddress` class. Add a per-domain daily sign-up cap for non-major domains. Decide R1 again: Turnstile on at launch, or the sign-up grant after the first completed lesson. | M |
| **B1i-001** (merged X1-001, L1a-014) | A numerical answer is read as "the first number, then anything" | `backend/graph/questions/types.py:151-181` (`NumericalType.NUMBER`/`number`/`score`), used by `graph/grading.py:189-194`; client `frontend/components/lessons/question-input.tsx:90-105` | "3, 4", "3 or 4", "3;4" and "3/4" score full marks against key 3. "1,000" and "1,00,000" read as 1, "2,5" as 2, and "1,5" earned full marks against key 1 through the real API. MK-06 (CP2) says this is High. | Use a full-match grammar with valid thousands grouping (3 and Indian 3-2-2), accept only the question's own unit as a trailing token, and return `None` for anything else. Normalise the client input (F2c-004: decimal comma by locale, U+2212 minus; F2c-005: the iOS keypad). Update ML §6.4. Do it with B3d-002, in the same file. | S-M |
| **B3d-002** (merged B3e-002, B1g-028, B1g-009, B1i-004) | A 10,000-character numeric answer freezes the whole process for about 4 s, and a 400-digit integer makes submit roll back, so the stall repeats for free | `graph/questions/types.py:108,140-147`, `lessons/attempts.py:82-94,218-271` (`AnswerCleaner`, `submit`, `_seal`), `quizzes/attempts.py` (quiz submit: 35.7 s freeze per submit measured), `graph/grading.py:193-194` | One account keeps the API unresponsive for everyone at no cost. The GIL is held, so more workers only raise the number of requests needed (V2). | Use a linear regex and refuse numeric answers over 64 characters. `number()` catches `OverflowError`. `AnswerCleaner` refuses ints outside ±1e15. Grade each question inside a guard so the attempt always seals. Throttle answers and submit. | S |
| **B3d-004** (merged B1g-017) | The event stream has no per-user cap and no lifetime, and it outlives the sign-in | `lessons/views.py:759-765`, `lessons/events.py:108-147` | About 100 streams from one learner exhausted Postgres, and every other login returned 500 for 40 s after the client left (V2 Confirmed). `CONN_MAX_AGE=60` under ASGI is the likely amplifier: 50 short requests left 45 idle connections (L1a, B2a-007). | A per-user cap (for example 5, kept in Redis with a TTL), a 15-minute lifetime with `retry:`, one shared async Redis pool, closing on token expiry or when the run is terminal in the database, `uvicorn --limit-concurrency`, `DB_CONN_MAX_AGE=0` under ASGI, and an edge `limit_conn`. | S |
| **B3g-001** (merged B1j-002 upgraded by V3, B4-007) | Learner-steerable generated code runs in a root, `--no-sandbox` Chromium in the worker, with the worker's environment and egress | `sandbox/scripts/render-check.mjs:44,56-68,146`, `backend/graph/sandbox.py:79-86` (no `env=`), `backend/Dockerfile` (no `USER`), `docker-compose.yml:12-20` (`env_file` on the worker), `graph/nodes/repair.py:75-86` | A popup and WebRTC escaped the real render check while it reported `ok:true` (probe P1). The scan accepts 14 escape forms (V3). The worker holds the database, Redis, signing, provider and payment keys. Today this is a launch blocker, not a live exposure. | Run the render check in its own container: `network_mode: none`, a scrubbed `env=`, read-only `sandbox/dist`, non-root, with memory, pid and time limits. Use `context.route` and close or flag popups. Disable non-proxied WebRTC UDP. Close B3g-002 and B3g-003. Do it with B4-001 and D1-003. | M + S |
| **B4-001** (merged F3-007) | There is no production image or process definition | `backend/Dockerfile:1-34`, `docker-compose.yml:15-36,115-131`, `frontend/Dockerfile` (`next dev`), `backend/.dockerignore` | Without the dev bind mount, `SandboxRunner.available()` is false, so no lesson builds. The image runs `--reload` as root with pytest and ruff and has no healthchecks. The frontend serves `next dev`. | Multi-stage `prod` targets (backend with `sandbox/` including `dist/`, non-root, `--no-dev`, pinned digests; frontend `next build`/`next start`), a production compose, and `.dockerignore` adding `.env*`. A CI job runs `render_available()` inside the image. | M |
| **B4-005** | No backup, no restore procedure and no durable-storage plan for the ledger database | whole repo; `docker-compose.yml` named volumes only | One disk failure or `down -v` loses the ledger, orders, lessons and the audit trail. | Decide where Postgres lives. Take an encrypted `pg_dump -Fc` every 6 h off the box (D1 §6.9), keep 30 days at most (the Privacy promise), back up the media volume, and run a restore drill that ends with `credits_audit` exit 0 before launch. | M |
| **D1-001** | There is no production edge (TLS, HSTS, headers, body caps, XFF overwrite, SSE settings, path blocking) | repo-wide (no edge file); `frontend/app/api/[...path]/route.ts:13-16,36-45`; `config/settings.py:308,383-386`; `config/urls.py:13-24` | Every per-address limit is only as good as the edge's `X-Forwarded-For`. Cookies cannot be `Secure`. `/admin/` (unthrottled) and the API map are public. nginx defaults would buffer or cut SSE. | D1 §6.5 nginx in `deploy/nginx/` with a CI `nginx -t`, the §6.4 production compose, a `tests/deploy/` header and path check, and `probe_forwarded_header` from inside the production backend (after B1e-001 is fixed). | M |
| **D1-009** (Target B only) | On Vercel plus Render the backend is a public URL, so callers skip the proxy and choose the counted address | `frontend/app/api/[...path]/route.ts`, `config/settings.py:308`, `config/urls.py` | Either the sign-up, code and login limits are bypassable at will, or every learner shares a Vercel egress bucket. The admin and docs are public on `onrender.com`. | A `ProxyGate` middleware checking a shared secret header (exempting webhooks and `/api/health/live`), `TRUSTED_PROXY_COUNT=2`, `EDGE_PROXY_HOPS=1`. Or choose Target A. | M |
| **F1-024** | The code editor never opens: every Code-answer card is blank and cannot be answered | `frontend/components/lessons/code-editor.tsx:50-80`, `code-editor-loader.tsx`, `lib/question-inputs.ts` | A quick quiz with short or long answers on a programming topic cannot be finished, and the credits are already spent (V3: limited to quick quizzes; Tests, Quick checks and sheets never reach the editor). | Make the editor chunk resolve one `@codemirror/state` (alias or `transpilePackages`, then check the built chunk). Fall back to a `Textarea` when mounting fails (F2c-010). Add a Playwright spec that types two lines with Enter, and register it in `e2e/spec-map.json`. | M |
| **F2c-001** | Enter inside the code editor advances, locks the answer and on the last card opens hand-in | `frontend/components/lessons/flashcard-deck.tsx:60-78`, `attempt-runner.tsx:83-101,147-152` | Latent until F1-024 is fixed, then live: multi-line code cannot be typed, and the first line is locked and marked. | A pure `DeckKeys.isTyping(target)` (contenteditable, `.cm-editor`, `[role=textbox]`) used by the Enter and letter-key branches, with `lib/deck-keys.test.ts`. Must land in the same change as F1-024. | S |
| **F2f-001** | The Privacy Policy omits the services that touch learner data and says "we share personal data with no one else" | `frontend/content/legal/privacy.md:62-90`, `:32-45` | A legal blocker: the central claim is false, and learners, many under 18, send their address to an unnamed sender (Brevo). | Name Brevo, Google sign-in, Turnstile, the host and region, the backup store, each model provider's retention and the cookie list. Correct the sandbox sentence (F3-004). Add a content test against a vendor list. Get a lawyer's review. Do it with B3g-008 (90-day purge) and D1-004 (log rotation). | S + owner |
| **L1a-016** | The Quick check serves wrong answer keys: 11 of 19 hand-checked served Quick checks on free Groq | `diagnostic.generate` on `groq/openai/gpt-oss-120b` low effort (`llm_registry/seed.py:78`), `graph/validators/diagnostic.py` (no truth check), `diagnostic.review` on 20b low (`seed.py:80`, optional) | Wrong keys feed the learner's score, the Basics-check routing, the level and the review page that teaches the wrong answer. Fundamental Rights was wrong in 5 of 5 runs and Fractions in 4 of 4. Whether paid Gemini as first layer is better is Unverifiable (L1b). | Raise effort or move to the T2 layer. Make the reviewer mandatory, give it the explanations and the class, and run it on 120b at medium. Add a code check for numeric options (`ExpressionEvaluator`, refusing equal-valued options). Add golden cases in `tests/live/`. Fix it with L1a-002 (shuffle in code), L1a-005, L1a-017 and B1c-014. | M |

---

## 5. Medium findings, and Low and Info counts

### 5.1 Totals after dedupe and the skeptic verdicts

The raw inventory has 666 finding IDs across the 37 stage and slice reports (excluding V). 54 were merged into a canonical finding (merge table in §5.4), leaving 612 canonical findings. Where two reports disagreed and no V verdict existed, the canonical keeps the higher, more conservative severity. Every such case is listed in §5.4 under "X3 (same root cause and fix)". No severity was re-rated by X3 otherwise.

| Area (stage) | Critical | High | Medium | Low | Info | Total |
|---|---|---|---|---|---|---|
| B1 backend code quality | 0 | 1 | 48 | 153 | 32 | 234 |
| B2 backend functionality | 0 | 1 | 20 | 47 | 17 | 85 |
| B3 backend security | 1 | 6 | 23 | 22 | 17 | 69 |
| B4 backend deploy readiness | 0 | 2 | 15 | 1 | 1 | 19 |
| F1 frontend design/UX/a11y/perf | 0 | 1 | 8 | 17 | 4 | 30 |
| F2 frontend code | 0 | 2 | 34 | 62 | 9 | 107 |
| F3 frontend security | 0 | 0 | 5 | 6 | 5 | 16 |
| L1a LLM quality (free Groq) | 0 | 1 | 6 | 5 | 5 | 17 |
| X1 integration | 0 | 0 | 7 | 3 | 3 | 13 |
| X2 click-through | 0 | 0 | 1 | 4 | 3 | 8 |
| D1 deployment and infra | 0 | 2 | 7 | 3 | 2 | 14 |
| **All (after dedupe and V)** | **1** | **16** | **174** | **323** | **98** | **612** |

Notes on the per-area rows:
- B3 Critical: B3b-001. B3 High: B3a-001, B3b-002, B3d-001, B3d-002, B3d-004, B3g-001.
- B1 High: B1i-001. B2 High: B2b-001. B4 High: B4-001, B4-005. D1 High: D1-001, D1-009 (the latter Target B only). F1 High: F1-024. F2 High: F2c-001, F2f-001. L1a High: L1a-016.
- Moved down by V: B3a-002, B3f-001, B1e-001, B4-002, B4-004, B4-006, B4-008, B4-011, D1-002, F2a-001, L1a-002, L1a-005 (High to Medium); B3e-005 (its probe upgrade to High was not sustained); L1a-003 and L1a-009 (Medium to Low).
- Moved up by V: B1j-002 (Medium to High, merged into B3g-001); B3d-004 (Medium to High, confirmed).
- Held at Medium by V against an upgrade request: B1c-014/LLM-01, B3g-004, B2c-005, L1a-017.
- Unverifiable items, kept as such: whether a paid Gemini first layer fixes L1a-016 and L1a-002, and how Gemini grades under a hostile topic (V3, V4). Also V2's `DB_CONN_MAX_AGE` hypothesis, which L1a later measured: 45 idle connections stayed open for over 90 s.

### 5.2 Medium findings (174)

"Note" marks a severity set by a skeptic. Titles are cut at 120 characters; the full text is in the stage report named by the ID's prefix.

| ID | Merged in | Title | Where | Size | Note |
|---|---|---|---|---|---|
| B1a-001 |  | Plan periods write ledger rows through the ledger's private `_Books`, in a two-way coupling between `Ledger` and `Perio… | backend/credits/ledger.py:35,95,283-299, Ledger.__init__ | M |  |
| B1a-002 |  | The price of a Retry is decided twice (quote and charge), and three places re-query "the last flow run" | backend/credits/retry.py:23-29, RetryQuote.of | S |  |
| B1a-003 |  | "Staff gives or takes credits" is implemented twice (Django admin action and the console), and the audited "before" bal… | backend/credits/admin.py:77-115, adjust_credits | M |  |
| B1a-004 |  | The wallet view re-derives the balance and spend order, and the credits views build their response dicts by hand | backend/credits/views.py:58-77, WalletView.get | M |  |
| B1a-005 |  | The hourly reserve reconciler finds each reserve's run with an unindexed JSON lookup, and the hourly audit scans the wh… | backend/credits/reconcile.py:47,56, HoldReconciler.run | M |  |
| B1a-006 |  | `credits.tick` has no time limit and no single-flight guard, and under `acks_late` it is redelivered after 10 minutes | backend/credits/tasks.py:6-9, backend/config/settings.py:143,152-153,… | S |  |
| B1a-007 |  | Account erasure lives in `credits` and makes an app-level import cycle with `console` | backend/credits/erasure.py:1-299, UserDataMap | M |  |
| B1a-008 | B3d-006, B1c-008, B3e-010 | The runner's failure message sends model-registry internals and raw exception text to the learner | backend/lessons/runner.py:31-48, FailureMessage.of | S |  |
| B1b-002 |  | The clawback ends queued plan periods without the wallet lock that `PeriodActivator` uses to start them | backend/payments/clawback.py:37-44, ClawbackService.on_refund | S |  |
| B1b-003 |  | The console's credit-settings and plan PATCH skip `Model.clean()`, which contradicts "accepted exactly when the model's… | backend/console/services/credit_config.py:96-105, CreditConfig._update | S |  |
| B1b-007 |  | The five-minute reconciler has no per-order isolation: one bad order stops every later order and the refund sweep, ever… | backend/payments/reconcile.py:74-93, OrderReconciler.run | S |  |
| B1c-004 |  | `OllamaProfile.reasoning_kwargs` narrows the base signature (Liskov), so any Ollama binding crashes the resolver for ev… | backend/llm_registry/profiles.py:283-287, :131 | S |  |
| B1c-005 |  | Binding resolution and "is this binding usable" are re-implemented in five places, and the copies have already drifted | resolver.py:148-182, RegistryResolver._resolve_binding | M |  |
| B1c-007 |  | Error classification is duck-typed on attribute names; the Gemini client drops the status, so a spent daily quota is re… | backend/llm_registry/retry.py:34-73, is_retryable | M |  |
| B1c-014 |  | LLM-01: the in-place repair runs only when the client *returns* its parse failure; on the paths that raise (OpenAI-comp… | backend/llm_registry/gateway.py:176-201, _try_model | M |  |
| B1c-015 | B2c-003 | A reply cut off at the output cap is accepted as valid on Groq and Gemini (partial-JSON parsing, `finish_reason` never… | backend/llm_registry/outputs.py:68-73, StructuredOutputAdapter.interp… | S |  |
| B1c-018 |  | The gateway's failure tests use fakes that cannot express the real clients' failure contracts, and the one real-client… | tests/llm_registry/conftest.py:107-133, FakeChat | M |  |
| B1d-001 | B2d-013 | Handing a mail to Celery is not isolated: a broker outage turns a committed sign-up, reset or take-over into a 500 and… | backend/accounts/mail/tasks.py:37-57, CeleryDispatch.__call__ | S |  |
| B1d-002 |  | Issuing a session is written out in three places and `update_last_login` is called by hand in five | backend/accounts/views.py:74-81, _PublicAuthView.signed_in_response | S |  |
| B1d-003 |  | The Google "last step" re-implements the register form's validation by hand, and its serializer is only decorative | backend/accounts/views.py:477-492, OAuthFinishView.post | S |  |
| B1d-004 |  | `EmailLock` rows (canonical email addresses, with or without an account) are never purged | backend/accounts/purge.py:34-55, AccountsPurge.run | S |  |
| B1e-001 | B2e-010 | The forwarded-header probe takes "nothing found" as a pass, so the launch check cannot fail when run as documented | backend/core/proxy_probe.py:65-85, ForwardedHeaderProbe.run | M | V: High -> Medium |
| B1e-002 |  | The API error formatter writes nested-serializer errors as Python reprs and gives Django's 404/403 the code "error" | backend/core/exceptions.py:18-35, ApiErrorFormatter._validation_error | S |  |
| B1e-003 |  | Catalogue suggestion pages are cached for 30 days, so editing `catalogue.json` (the documented extension path) has no e… | backend/onboarding/service.py:35-42, TopicSuggester.suggest | S |  |
| B1e-004 |  | The Supabase sync matches rows by primary key only, which is unsafe for the 26 integer-pk models, and re-reads every ta… | backend/core/sync.py:70-91, DatabaseSyncer._copy | M |  |
| B1e-005 |  | No task time limits, beat entries that never expire, and nothing watching that beat is alive | backend/config/settings.py:143-156, CELERY_TASK_ACKS_LATE | M |  |
| B1f-001 |  | The usage CSV export is not streamed under ASGI; Django loads every row into memory first | backend/console/services/usage.py:168-183, UsageCsv.rows | M |  |
| B1f-002 |  | The run timeline's phase table is keyed on module names; 14 non-failure nodes show as "other", and a name collision dec… | backend/console/services/runs.py:72-107, NodePhases.MODULES | M |  |
| B1f-003 |  | A routing binding's eleven fields are mapped by hand in five places | backend/console/services/routing.py:52-78, ProposedNode.of | M |  |
| B1f-004 |  | "Validate, then write" is enforced by a view, not by the routing writer | backend/console/views/routing.py:66-104, NodeDetailView.put | S |  |
| B1f-005 |  | The two sign-in support services copy their unlock, reason check and refusal exception; "a live code" is defined inline… | backend/console/services/learner_verification.py:22-33, 99-118, 122-1… | M |  |
| B1f-006 | B2f-008 | A staff Retry's audit entry records the lesson's stage after the retry, not before it | backend/console/services/runs.py:221-232, RunActions.retry | S |  |
| B1g-002 |  | Deleting a lesson while a run is in flight does not stop the worker, and the erase can be undone by it | backend/lessons/services.py:276-288, LessonService.delete | M |  |
| B1g-004 |  | Deleting a lesson (or its owner) in the Django admin skips `LessonErasure` and the run clean-up | backend/lessons/admin.py:29-42, LessonAdmin | S |  |
| B1g-005 |  | The lesson detail loads every attempt six times; the list loads every sheet's content to count it | backend/lessons/serializers.py:191-241, LessonSummarySerializer._atte… | M |  |
| B1g-006 |  | The "ask the gate, create lesson and run, dispatch" pipeline is copied nine times in this slice (thirteen in the repo),… | GraphRun.objects.create(, services.py:179,256,342,458,496,590 | L |  |
| B1g-007 |  | Only the follow-up service has a real-thread concurrency test; the other lesson-lock critical sections are tested one c… | tests/lessons/test_followups.py:264-295, AttemptService.start | M |  |
| B1h-001 |  | The lenient quiz join (QZ-07) is untested, while a test header claims it | backend/graph/nodes/questions.py:107-142, QuestionRound.__init__(stri… | S |  |
| B1h-002 |  | List, detail and recommendation reads load large JSON columns they do not need, and read attempts up to three times | backend/quizzes/views.py:94, get_queryset | S-M |  |
| B1h-003 |  | `topic.traits` runs inside learner requests with a per-layer budget, no overall cap, and no negative cache | backend/quizzes/traits.py:58-84, GatewayTopicTraits.judge | M |  |
| B1i-002 |  | The stored numerical answer is rounded, the tolerance is chosen by the model and tied to nothing: the exact value can b… | backend/graph/questions/finisher.py:47, done["answer"] = round(value,… | S |  |
| B1i-003 |  | `FlowState` (75 keys, seven graphs), `SHARED_KEYS` and `Branch` are three hand-kept copies that already disagree, and L… | backend/graph/state.py:43-151, FlowState | S |  |
| B1j-003 | B3g-009 | The media SSRF guard resolves, then lets `httpx` resolve again, and it is a blacklist with gaps | backend/graph/media/downloader.py:37-54, UrlGuard.check | M |  |
| B1j-004 |  | A search result whose host does not resolve crashes the whole lesson build | backend/graph/media/downloader.py:43-55, UrlGuard.check | S |  |
| B1j-006 |  | The media agent and the code-fix loop are checkpointed into Postgres, although the docs and a test say they are not | backend/graph/builder_base.py:16-20, build(self, checkpointer=None) | S |  |
| B1j-007 |  | A review fix that rewrites a test question with the same wording keeps the old question and answer key in the database | backend/graph/nodes/author.py:396-403, FixItemNode.replaced | S |  |
| B1j-008 |  | A Markdown image or link in the lesson text breaks the build or the viewer, and a CSP violation can never be repaired o… | sandbox/src/scope/markdown.tsx:138-145, a | M |  |
| B1j-009 |  | Media attribution is incomplete and `source_url` is never shown, against the data-model spec | sandbox/src/scope/figure.tsx:16-24, backend/graph/media/licenses.py:1… | M |  |
| B2a-001 |  | A plan edited to 0 credits or 0 days is accepted; a 0-credit period then breaks every movement of the buyer's wallet | backend/credits/plans/activator.py:62-73, PeriodActivator._start | S |  |
| B2a-003 | B1a-011 | PR-19: the `streak.repair` price can be edited and changes nothing; repair cost comes from `CreditSettings.repair_cost` | backend/credits/earning/repair.py:69-76, StreakRepairService.outlook | S |  |
| B2a-004 |  | SK-01: `CreditSettings.repair_window_hours` is editable and read by no code | backend/credits/models.py:405, CreditSettingsAdmin | S |  |
| B2a-006 |  | `credits.spec.ts` flake: the null body came from a non-JSON `GET /lessons/{id}`, not from a credits refusal; the harnes… | e2e/tests/credits.spec.ts:138-147, e2e/support/api.ts:20-27 | S |  |
| B2a-007 |  | Persistent DB connections (`CONN_MAX_AGE=60`) under the ASGI server: Django runs each request in its own thread, so con… | backend/config/databases.py:18,35-36, DB_CONN_MAX_AGE | S |  |
| B2a-008 |  | Test gaps in money branches: lost settlements, a failing gate, a key reused across movement types, and the learner's re… | credits/reconcile.py:71, self.gate.settle(...) | M |  |
| B2b-002 |  | An abandoned checkout is never released: three of them lock a learner out of buying for about a day | backend/payments/checkout.py:79-87, CheckoutService._open | M |  |
| B2c-001 |  | A provider key added after the registry was first resolved is never picked up | backend/llm_registry/resolver.py:110-115, _resolved_dicts | S |  |
| B2c-005 | L1a-006 | A binding's own output cap is never checked against the node's minimum or the model's maximum | backend/llm_registry/models.py:357-379, NodeModelBinding.problems | S |  |
| B2c-009 |  | The resolver cache is cleared before the transaction commits, so another worker can re-cache the old registry for good | backend/llm_registry/signals.py:13-19, post_save | S |  |
| B2d-003 |  | No test pins the defaults of the code, lock, sign-up, rate-limit, JWT and retention numbers | backend/config/settings.py:269-303,332-339,360-377, AUTH_* | S |  |
| B2e-001 |  | A catalogue page in another language that shares topics with an earlier page cannot be translated, so it falls back to… | backend/onboarding/translation.py:17-25, TopicTranslator.translate | S |  |
| B2e-002 | B2c-016 | 87 tests in six apps depend on the environment, 62 of them through one regex | tests/support/mail.py:26, B2e/run2-attribution.txt | M |  |
| B2e-003 |  | The limits, lifetimes and windows owned by `settings.py` are mostly not pinned: mutating them breaks no test | backend/config/settings.py, PUBLIC_PAGES_THROTTLE_RATE | S |  |
| B2f-001 |  | The reason typed to approve a sign-up is not scrubbed when that learner is erased | backend/console/services/signups.py:128-137, PendingSignups.approve | S |  |
| B2f-002 |  | Lesson settings accept values the graph cannot use; an integer in `media_sources` crashes the media tool builder | backend/console/services/flow_settings.py:25-38, FlowSettingsService.… | S |  |
| B2f-003 | B1c-003, F2e-008 | The model test (probe) makes up to four or five provider calls a click outside the gateway: unmetered, unbudgeted, igno… | backend/console/services/probing.py:25-50, ModelProbeService.probe | M |  |
| B2f-004 |  | Switching off the only provider or model of a required step is accepted, and the overview does not mention it | backend/console/services/registry.py:59-72, ProviderService.update | S |  |
| B2f-005 | F2d-008 | Staff reads of learner data are not logged (backend side of F2d-008, confirmed) | backend/console/views/runs.py, rejected_output | S |  |
| B2g-001 |  | An answer stored while the queue is down can never be resumed: Retry feeds the thread `True`, and the lesson stays fail… | backend/lessons/services.py:79-87, RunDispatcher.dispatch | S |  |
| B3a-002 | B2e-004 | The template `DJANGO_SECRET_KEY` mints a staff session with no password (B2e-004 deepened: the auth view raises it to H… | .env.example:21, DJANGO_SECRET_KEY=change-me-to-a-long-random-string | S | V: High -> Medium |
| B3a-003 |  | A 6-digit code can be guessed at about 15 tries per hour per account for ever, and for an unverified account a login co… | backend/accounts/verification/login.py:42-61, LoginVerification.resend | M |  |
| B3a-004 |  | `POST /auth/password/forgot` is measurably slower for an address that has an account (timing enumeration) | backend/accounts/views.py:252-261, ForgotPasswordView.post | S |  |
| B3a-005 |  | The backend's `RedirectPolicy` lets `/%2e%2e//evil.com` through, and after a real Google sign-in the browser lands on e… | backend/accounts/redirect.py:20-33, RedirectPolicy.safe_next | S |  |
| B3a-006 |  | A stranger can stop one person from signing up, verifying or resetting, for an hour at a time, indefinitely | backend/accounts/views.py:187-192, VerifyView | M |  |
| B3a-007 | B2d-016 | The Django admin login has no rate limit at all (B2d-016 confirmed; staff password is the only factor) | backend/config/urls.py:10, path("admin/", admin.site.urls) | S |  |
| B3c-001 |  | A refund that arrives while part of the purchase is reserved forfeits the reserve as well: the learner loses credits th… | backend/credits/ledger.py:251-279, Ledger.claw_back | M |  |
| B3d-003 |  | Stop and Delete refund in full whatever work was done, and nothing limits concurrent builds or Stops: a learner can mak… | backend/lessons/services.py:265-288, cancel | M |  |
| B3d-005 |  | Only 3 of the 27 routes are throttled; the ones that cost model, browser or database work without credits are open | backend/config/settings.py:263-305, DEFAULT_THROTTLE_CLASSES | S |  |
| B3e-001 |  | The two request-time model calls are bounded per user only: unique input defeats the cache, they share the provider's r… | backend/quizzes/traits.py:72-84, GatewayTopicTraits.judge | M |  |
| B3e-004 |  | A learner's free text in an onboarding "reason" line forces a model call on every request and overwrites the translatio… | backend/onboarding/translation.py:15-27, TopicTranslator.translate | M |  |
| B3e-005 | B1e-006 | The public `/api/health` leaks versions and driver error text, is unthrottled, and costs a database connection, a Redis… | backend/core/views.py:15-36, HealthView | S |  |
| B3e-006 |  | Testimonials are published under a real name with no link to the account, no consent record, and no mention in the Priv… | backend/marketing/models.py:8-58, Testimonial | S-M |  |
| B3e-007 |  | The Supabase sync copies a developer's whole database, including staff accounts, password hashes and refresh tokens, in… | backend/core/sync.py:56-91, DatabaseSyncer | M |  |
| B3f-001 |  | One staff session reads every learner's data and can erase learners irreversibly, with no brake, no step-up, no undo an… | backend/console/views/erasure.py, services/erasure.py:69-88 | M | V: High -> Medium |
| B3f-002 |  | Erasure leaves a person's words in three places: the append-only ledger, the change log, and the published landing-page… | backend/console/services/wallets.py:66, self.ledger.adjust(user, amou… | M |  |
| B3f-003 | B2f-011, B3g-010 | A provider's `base_url` sends the provider's key to any URL and fetches any IP address, and the model test shows the re… | console/serializers.py:ProviderUpdateSerializer.base_url, URLField | S |  |
| B3g-002 | B1j-001 | The scan accepts 13 more ways to the global object, to a string `eval`, to navigation and to the DOM (on top of B1j-001… | sandbox/scripts/check.mjs:128-149, StringLiteral | M |  |
| B3g-003 |  | The repair endpoint hands the learner's own text to the code-writing model, uncharged, and the result runs on the server | backend/lessons/serializers.py:491-493, message | M |  |
| B3g-004 |  | Learner text is interpolated into 16 prompt classes with no delimiter and no "this is data" rule; the assessed level is… | backend/graph/prompts/base.py:44-60, learner_text | M |  |
| B3g-005 | B1j-005 | The GIPHY key is written to the process log on every search, and the redactor does not reach the places that matter | backend/graph/media/sources.py:133, self.get({"api_key": self.api_key… | S |  |
| B3g-006 |  | There is no content-safety layer for a product used by school students, and the one image gate fails open | backend/graph/prompts/*, grep -rniE "safe\|child\|minor\|inappropriat… | M |  |
| B3g-008 | F2f-002 | The "AI request logs are deleted after 90 days" promise is false, and "technical details only" is also not true | frontend/content/legal/privacy.md:100-101, backend/accounts/purge.py:… | S |  |
| B4-002 |  | `check --deploy` passes the template key, a 5-character key, `DJANGO_DEBUG=true` and insecure cookies; most "required"… | backend/core/checks.py:20-34, DeploySecurityChecks.secret_key | S | V: High -> Medium |
| B4-003 |  | The deploy checks run only when someone runs `check --deploy`; no container runs them at start, and the worker and beat… | core/checks.py:60-67, accounts/mail/checks.py:101 | S |  |
| B4-004 |  | One uvicorn process runs every sync view one at a time; no worker count, no request time limit, no Redis socket timeout | docker-compose.yml:115-117, uvicorn … --reload --lifespan off | M | V: High -> Medium |
| B4-006 |  | One Celery queue and four slots for everything: a lesson build waits as long as minutes, the sign-in mail, payment reco… | docker-compose.yml:121-124, --concurrency 4 | M | V: High -> Medium |
| B4-008 |  | Nothing bounds or alerts on model spend; credits do not cap it and the console budget only displays | config/settings.py, CONSOLE_MONTHLY_BUDGET_USD | S | V: High -> Medium |
| B4-009 |  | Redis is one server for the queue, locks, throttles, pub/sub and a pickle cache, with no password, memory limit or TLS… | docker-compose.yml:96-110, config/settings.py:136-166 | M |  |
| B4-010 | B3b-005 | The app's database role owns the append-only ledger, so its trigger can be dropped; one role also does everything | credits/migrations/0002_ledger_append_only.py, credits_transaction_ap… | M |  |
| B4-011 |  | Supabase as the database: the sync defaults to on and needs a `local` host that production does not have, and RLS is no… | config/settings.py:103-107, core/management/commands/bootstrap.py:12-… | M | V: High -> Medium |
| B4-012 |  | Migrations run from `bootstrap` in every backend container start: two containers race, the worker has no ordering, and… | docker-compose.yml:115-118, core/management/commands/bootstrap.py | M |  |
| B4-013 |  | Beat: interval schedules on an ephemeral file mean the daily purge may never run, exactly one beat is not enforced, and… | config/settings.py:148-158, CELERY_BEAT_SCHEDULE | S |  |
| B4-014 |  | Health, logging and error reporting are not production grade: one health route, 6 s with Redis down, no container probe… | core/health.py, core/views.py | M |  |
| B4-015 | B2d-002 | Tables that are never purged grow without limit: model calls, checkpoints, refresh tokens, sessions, runs; the privacy… | accounts/purge.py:41-62, config/settings.py:148-158 | M |  |
| B4-016 | B1g-033 | Lesson media files are written to local disk by the worker and read by the web process: they need a shared volume or ob… | lessons/models.py:225, MediaAsset.file | M |  |
| B4-017 | B3a-008 | Dependencies: Django is behind a fixed security release, versions are floors, base images float, no advisory scan runs… | backend/uv.lock, django 5.2.17 | S |  |
| B4-019 |  | The first-deploy steps are not written down for a production host, and the registry seed is not part of `bootstrap` | docs/getting-started/local-setup.md, core/management/commands/bootstr… | S |  |
| D1-002 |  | [BLOCKER] Staff surfaces need an edge gate before launch, and HTTP Basic auth in front of the console silently signs st… | backend/accounts/authentication.py:20-32, CookieJWTAuthentication.aut… | S | V: High -> Medium |
| D1-003 |  | Containers can reach everything: Docker's published ports bypass ufw, and every container has egress to the internet, t… | docker-compose.yml, ports: | M |  |
| D1-004 |  | Logs are never rotated or expired, and they hold OAuth codes, signed media URLs and the GIPHY key; the Privacy page pro… | docker-compose.yml, logging: | S |  |
| D1-005 |  | No release pipeline: CI builds only the development image for tests, so no versioned production image exists to deploy,… | .github/workflows/ci.yml, lint | M |  |
| D1-008 |  | On Render the worker and the web service cannot share a disk, so every lesson image would be a 404 there without object… | backend/lessons/models.py:225, MediaAsset.file | M |  |
| D1-010 |  | On Vercel the `/api` proxy is a function: the build's event stream and long requests are cut at the function's maximum… | frontend/app/api/[...path]/route.ts, export const dynamic = "force-dy… | S |  |
| D1-011 |  | The lesson harness cannot get a real CSP header from the edge: it is a `srcdoc` document whose policy lists the app's o… | frontend/components/lessons/lesson-sandbox.tsx:36,51,99-100, HarnessB… | M |  |
| F1-001 |  | Credit history shows every spend twice, as "Reserved N credits" and then "Used N credits … 0" | /wallet/history, backend/credits/words.py:92-97 | S |  |
| F1-002 |  | Every signed-in page scrolls sideways at 360 px once the balance has three digits | components/site-header.tsx:47-75, SiteHeader | S |  |
| F1-003 |  | The Buy page reads like a subscription and does not say what a plan's credits do at the end of the period | /buy, components/payments/plan-card.tsx | S |  |
| F1-004 |  | A spend that is still running shows up on the Study sheets tab as "Writing more study sheets" | components/lessons/study-material-view.tsx:40,134, const writing = le… | S |  |
| F1-005 |  | After a failed Test the result page leads with paid offers: a pop-up over the score, then ten "Make a lesson on this" b… | components/lessons/followup-dialog.tsx, components/lessons/test-resul… | M |  |
| F1-006 |  | Inputs and the default button are 32 px tall: most tap targets in the app are under 44 px | components/ui/input.tsx:11, h-8 | M |  |
| F1-023 |  | When the API fails, eight learner pages show only "Request failed (500)": no words for a student, no Try again | lib/api.ts:139, detail ??  | M |  |
| F1-025 |  | Mobile performance: the landing's hero takes 4.2 s to paint and the dashboard and lesson pages shift as they load | app/page.tsx, components/landing/hero.tsx | M |  |
| F2a-001 | B2d-001, F3-001 | Open redirect: `RedirectPolicy.safeNext("/.//evil.example")` returns `//evil.example`, and the route guard redirects to… | frontend/lib/safe-redirect.ts:368-377, RedirectPolicy.safeNext | S | V: High -> Medium |
| F2a-002 |  | "Send a new code" on the reset-password screen never works when the sign-up check (Turnstile) is on | frontend/app/auth/reset/reset-form.tsx:80-93, resend | S |  |
| F2a-004 |  | A session that ends while the app is open is never handled: the UI keeps showing the learner as signed in and each scre… | frontend/lib/api.ts:68-80, components/auth-provider.tsx | S |  |
| F2a-005 |  | `PlainText.of` damages LaTeX: `\frac{1}{2}` becomes "12", `$5 and $10` loses its dollars | frontend/lib/plain-text.ts:314-336, lib/pdf/lesson-pdf.tsx:19 | S |  |
| F2a-007 |  | Typed API responses are hand-written and unchecked | frontend/lib/types.ts, lib/api.ts:77 | L |  |
| F2b-001 |  | Follow-up and quiz-result lessons are treated as lessons that had a quick check | lib/pipeline.ts:175-178, PipelinePaths.of | S-M |  |
| F2b-002 |  | The sandbox bridge does not bound numbers that generated code sends (`pages.count`, `height`) | lib/sandbox-bridge.ts:27, count | S |  |
| F2b-003 |  | Arrow keys turn the lesson page even while a tab, radio, option or tree item has focus | lib/lesson-book.ts:157-166, BookKeys.direction | S |  |
| F2b-004 |  | Quick check review shows raw `$...$` LaTeX and backticks as plain text | components/lessons/quiz-review.tsx:165,170,175,178, components/lesson… | S-M |  |
| F2b-005 |  | Any error event from the iframe starts an automatic LLM repair, without the learner doing anything | sandbox/src/runtime.tsx:21-22, error | S |  |
| F2b-006 |  | "Fixing a glitch on this page" overlay has no timeout and no way out except the menu | components/lessons/lesson-viewer.tsx:112-129, follow | S-M |  |
| F2c-002 |  | After the last warm-up answer the quiz page refetches the quiz in a tight loop until the worker advances the stage | components/quizzes/calibration-runner.tsx:34-36, app/quizzes/[id]/pag… | S |  |
| F2c-003 |  | Leaving the Test tab or quiz page while the questions are being written shows a false "We couldn't get your questions r… | lib/attempt-flow.ts:72-84, AttemptPreparation.run | S |  |
| F2c-004 |  | The number box sends exactly what was typed: decimal commas, thousands separators and the Unicode minus reach the backe… | components/lessons/question-input.tsx:90-105, NumberBox | S-M |  |
| F2c-005 |  | `inputMode="numeric"` and `"decimal"` give iOS (and some Android) learners a keypad with no minus sign, so negative ans… | lib/question-inputs.ts:102-105, NumberInput.inputMode | S |  |
| F2c-006 |  | Every quick quiz that has not been taken yet reads "Being marked" in the list | lib/quiz-list.ts:21-35, QuizList.status | S |  |
| F2c-007 |  | A kind of question hidden after the topic changes stays in the request, and the server then refuses it where the learne… | components/quizzes/quiz-wizard.tsx:58-72, setJudged | S |  |
| F2c-008 |  | A new question card is never announced to a screen reader, and focus is dropped when Continue disables itself | components/lessons/flashcard-deck.tsx:83-128, components/quizzes/cali… | S-M |  |
| F2c-009 |  | Question stems go through Markdown, but options, correct answers, criteria and feedback are plain text; the test prompt… | components/lessons/attempt-runner.tsx:191, components/lessons/result-… | M |  |
| F2c-010 |  | If a code-editor language pack fails to load, the answer box never appears and the card cannot be answered | components/lessons/code-editor.tsx:46-76, void (pack ? pack() : Promi… | S |  |
| F2d-001 |  | Two console requests that meet the expired-session 404 together: the second gives the 404 back and the whole console tu… | lib/console-api.ts:333-348, send | S-M |  |
| F2d-002 |  | A failed background refresh is invisible: Overview and Usage keep drawing the last good numbers, health pills included | components/console/overview/overview-view.tsx:49, if (error && !data) | S |  |
| F2e-001 |  | A refund is asked from the provider in one click, with no confirmation of the amount, and a blank box means "all that r… | components/console/payments/payments-view.tsx:260-305, RefundBox | S |  |
| F2e-002 |  | Give/take credits, and the "work costs nothing" switch, need no confirmation, have no cap, and the switch needs no reas… | components/console/people/wallet-view.tsx:83-110, adjust | S-M |  |
| F2e-003 |  | The Plans section says a purchase keeps what it cost and gives, but a plan edit changes in-flight and past purchases (B… | components/console/credits/credits-view.tsx:182, :22-28 | S |  |
| F2e-004 |  | Prices, plans and credit rules save immediately with no review step, and the boxes accept 0 and up to 999,999,999 | components/console/credits/credits-view.tsx:131-167, save | M |  |
| F2e-005 |  | "Credit rules" lists every setting generically: two boxes do nothing (CP2) and none has help text | components/console/credits/credits-view.tsx:205-212, Object.keys(sett… | S-M |  |
| F2e-006 |  | The model form's two price boxes edit the legacy price, which the server ignores once the model has a dated price row | components/console/models/model-dialog.tsx:80-84,172-173, price | S |  |
| F2e-007 |  | The change log cannot describe 20 of the 29 actions it receives, including every money, people and sign-in action | lib/console-audit.ts:7, AREA_OF | M |  |
| F2f-003 |  | The policy and Terms rely on parental consent for under-18s; the product has no way to give or check it | frontend/content/legal/privacy.md:103-112, terms.md:11-13 | S |  |
| F2f-004 |  | PDF export prints Hindi as garbage, drops common maths symbols and flattens fractions | frontend/lib/pdf/lesson-pdf.tsx:8-16, lib/pdf/study-pdf.tsx:9-15 | M |  |
| F2f-005 |  | Error text uses `text-destructive` (3.3 to 3.8:1) instead of `destructive-text`, in every destructive alert | components/ui/alert.tsx:12, text-destructive | S |  |
| F2f-006 | X2-003 | Onboarding "Start my quick check" spends 3 credits and shows no price | app/onboarding/onboarding-view.tsx:141-152,225-227, start5 | S |  |
| F2f-007 |  | A learner who abandons a checkout has no way to clear it, and the message blames "payments being confirmed" for up to a… | components/payments/use-buy.ts:19-34, useRef | M |  |
| F3-002 | F2a-006 | No Content-Security-Policy, no clickjacking protection and no other security header on the app | frontend/next.config.ts, headers() | M |  |
| F3-003 | F2a-016 | Model-written Markdown can load remote images and link anywhere (tracking and exfiltration channel) | frontend/components/markdown.tsx:11-26, Markdown | S |  |
| F3-004 |  | The lesson sandbox is weaker than the docs and the Privacy page claim ("cannot reach the internet") | sandbox/src/harness.html, frontend/public/sandbox/harness.html:7 | M |  |
| F3-005 |  | Next.js 16.3.6 is behind a long list of advisories (none reachable by this app's features), and the CLI `shadcn` sits i… | frontend/package.json, "next": "16.3.6" | S |  |
| F3-006 |  | The `/api` proxy buffers whole request bodies in memory, with no size limit, for anyone | frontend/app/api/[...path]/route.ts:44-52, body: hasBody ? await requ… | S |  |
| L1a-001 |  | Hindi text loses every vowel sign in the shared normaliser: concept checks always pass, distinct words collide, and ret… | backend/graph/normal.py:27-29, Normal.text | S |  |
| L1a-002 |  | Nothing checks or randomises where the right answer sits; only the prompt asks for variety | backend/graph/prompts/diagnose.py:53-55, graph/validators/diagnostic.… | S | V: High -> Medium |
| L1a-004 |  | The quick-quiz and lesson-Test question writers never see the learner's class or year | backend/graph/prompts/quiz.py:42-56, WriteQuizQuestionsPrompt.user | S |  |
| L1a-005 |  | The grading prompt puts the learner's own quiz topic in front of the grader unframed, so a hostile topic can talk the g… | backend/graph/prompts/grading.py:38, return f'Topic: "{subject["topic… | S | V: High -> Medium |
| L1a-010 |  | The Quick-check prompt hands the model the learner's profile but never says what to do with it, and Class 7 learners ge… | backend/graph/prompts/diagnose.py:65-71, BAND_MEANINGS["hard"] | S |  |
| L1a-017 | B1i-014 | The "reveals another answer" rule spends Hindi Quick-check attempts on the topic's own core term | backend/graph/validators/diagnostic.py:48-62, _independence | S |  |
| X1-002 |  | Stopping a run works on the server but the browser reports failure, because the reply is an empty 202 and the client al… | backend/lessons/views.py:775-780, RunCancelView.post | S |  |
| X1-003 | F2a-003 | The seven creation endpoints that accept an `Idempotency-Key` never get one, and a repeated call makes a second lesson… | POST /lessons, POST /lessons/{id}/followups | S |  |
| X1-004 |  | There is no timeout on either side of the seam, so a stalled Redis hangs every throttled call, and the work still happe… | backend/config/settings.py:160-166, CACHES | M |  |
| X1-005 |  | Whatever the server writes in `detail` is shown to students: framework sentences, a wait in seconds, and the proxy's "T… | lib/api.ts:139, detail ?? "Request failed (N)" | M |  |
| X1-006 |  | A frontend origin outside `DJANGO_CSRF_TRUSTED_ORIGINS` turns every unsafe call, sign-in included, into a raw 403 | backend/config/settings.py:30-36, http://localhost:{FRONTEND_PORT} | S |  |
| X1-007 |  | The OpenAPI schema fails its own live data, so it cannot be a contract gate or a type source | backend/lessons/serializers.py, LessonSummary | M |  |
| X1-012 |  | The event stream through the Next proxy is read, not run: compression, serverless time limits, and a session that canno… | frontend/app/api/[...path]/route.ts:46-62, upstream.body | S |  |
| X2-001 |  | On a slow connection, text typed in the topic box before the scripts load is shown but ignored | /lessons/new, /quizzes/new | S |  |

### 5.3 Low and Info

- **Low: 323** canonical findings. **Info: 98** canonical findings. The full ID lists by area are in `X3/low-ids.md` and `X3/info-ids.md`. Which are deferred, and why, is in FIX-PLAN "Not now".

### 5.4 Merge table (duplicates closed into a canonical ID)

| Canonical | Final severity | Merged IDs (original severity) | Source of the merge |
|---|---|---|---|
| B1a-008 | Medium | B3d-006 (Low), B1c-008 (Low), B3e-010 (Low) | X3 (same root cause and fix) |
| B1c-015 | Medium | B2c-003 (Medium) | X3 (same root cause and fix) |
| B1d-001 | Medium | B2d-013 (Info) | X3 (same root cause and fix) |
| B1e-001 | Medium | B2e-010 (Info) | orchestrator list / V |
| B1f-006 | Medium | B2f-008 (Low) | X3 (same root cause and fix) |
| B1i-001 | High | X1-001 (High), L1a-014 (Info) | orchestrator list / V |
| B1j-003 | Medium | B3g-009 (Low) | X3 (same root cause and fix) |
| B2a-003 | Medium | B1a-011 (Info) | X3 (same root cause and fix) |
| B2b-001 | High | B1b-001 (High), B3b-003 (Low) | orchestrator list / V |
| B2c-005 | Medium | L1a-006 (Low) | X3 (same root cause and fix) |
| B2d-007 | Low | B3a-018 (Info) | X3 (same root cause and fix) |
| B2e-002 | Medium | B2c-016 (Low) | X3 (same root cause and fix) |
| B2e-009 | Low | B2d-012 (Low), B2a-014 (Info) | X3 (same root cause and fix) |
| B2f-003 | Medium | B1c-003 (Low), F2e-008 (Low) | X3 (same root cause and fix) |
| B2f-005 | Medium | F2d-008 (Low) | X3 (same root cause and fix) |
| B2g-002 | Low | B3d-009 (Low) | X3 (same root cause and fix) |
| B3a-002 | Medium | B2e-004 (Medium) | orchestrator list / V |
| B3a-007 | Medium | B2d-016 (Info) | X3 (same root cause and fix) |
| B3b-001 | Critical | B1g-003 (Medium), B3f-010 (Low) | orchestrator list / V |
| B3d-001 | High | B1g-001 (Medium), B1a-024 (Medium) | orchestrator list / V |
| B3d-002 | High | B3e-002 (High), B1g-028 (Medium), B1g-009 (Low), B1i-004 (Low) | orchestrator list / V |
| B3d-004 | High | B1g-017 (Low) | X3 (same root cause and fix) |
| B3e-005 | Medium | B1e-006 (Medium) | X3 (same root cause and fix) |
| B3f-003 | Medium | B2f-011 (Low), B3g-010 (Low) | X3 (same root cause and fix) |
| B3g-001 | High | B1j-002 (Medium), B4-007 (High) | orchestrator list / V |
| B3g-002 | Medium | B1j-001 (Medium) | orchestrator list / V |
| B3g-005 | Medium | B1j-005 (Medium) | X3 (same root cause and fix) |
| B3g-008 | Medium | F2f-002 (Medium) | X3 (same root cause and fix) |
| B4-001 | High | F3-007 (Medium) | X3 (same root cause and fix) |
| B4-010 | Medium | B3b-005 (Low) | X3 (same root cause and fix) |
| B4-015 | Medium | B2d-002 (Medium) | X3 (same root cause and fix) |
| B4-016 | Medium | B1g-033 (Info) | X3 (same root cause and fix) |
| B4-017 | Medium | B3a-008 (Medium) | X3 (same root cause and fix) |
| F2a-001 | Medium | B2d-001 (Medium), F3-001 (Medium) | orchestrator list / V |
| F2f-006 | Medium | X2-003 (Low) | X3 (same root cause and fix) |
| F3-002 | Medium | F2a-006 (Medium) | X3 (same root cause and fix) |
| F3-003 | Medium | F2a-016 (Low) | X3 (same root cause and fix) |
| F3-008 | Low | F2a-010 (Low) | X3 (same root cause and fix) |
| L1a-017 | Medium | B1i-014 (Info) | orchestrator list / V |
| X1-003 | Medium | F2a-003 (Medium) | X3 (same root cause and fix) |

---

## 6. What's strong: patterns to protect while fixing (the confirmed-fine list)

Every fix must keep these green. Each item was confirmed by at least one stage, and most by a probe or a mutation run.

**Money and ledger (B1a, B2a, B3b, X2, V1)**
- One `Ledger`, one lock order (wallet row, then buckets in id order), idempotency keys checked under the lock, and `KeyReused` across learners. Append-only three ways: model guards, `AppendOnlyQuerySet` and the Postgres trigger (`credits/migrations/0002`).
- `LedgerAudit` (Σ rows = Σ buckets = last `balance_after`), `test_ledger_invariant.py` (seeded random walk) and `test_ledger_concurrency.py` (real threads with a barrier). Copy these patterns for every money fix.
- Integer credits and paise everywhere. The price is frozen on the hold (`CreditHold.lines`). Prices are versioned rows with one live row per key, and a missing price is a 503, never free. `test_quote_equals_gate.py` runs one pricing matrix through the quote and the gate.
- `settle_once` under the `GraphRun` row lock in the same transaction as the movement. The reconciler never releases paused or running work by age. A 402 before any row exists.
- X2: every digest price charged exactly, 134 DB snapshots consistent, and no double lesson, quiz, attempt, sheet or order from double or parallel clicks.

**Payments (B1b, B2b, B3c, X2)**
- One path to every grant and clawback (`OrderEvents.apply`) under the order lock plus a unique `(gateway, event_id)`. Signature before database, three body-size checks, and any parser exception becomes a 400.
- Exact amount and currency match. Refund ceilings hold under 10 parallel events and 10 parallel console refunds. Three-level refund idempotency (form token, order lock, provider key). The browser never sends an amount, and success is never taken from the browser.
- `payments.E001`-`E005` start-up checks name settings, never values.

**Accounts and auth (B1d, B2d, B3a)**
- Code tries counted with `UPDATE … WHERE attempts < max` before the compare (20 parallel guesses spent exactly 5). The `lc_signup` ticket binding. Byte-identical replies for known and unknown addresses.
- ID-token validation (alg allow-list, nonce, issuer, audience), PKCE S256, signed `state`, staff never linked. Tokens never reach JavaScript, CSRF on every cookie-authenticated unsafe request, and no CORS.
- `AccountActivation` is the only sender of `account_ready`, after commit. `UserDataMap` fails a test when a relation to `User` is unlisted.

**Lessons, quizzes and marking (B1g, B1h, B1i, B2g, B3d, B3e)**
- Ownership by construction (`owned_by`), so a stranger's id is a 404 on every route (mutations M28 and M29 caught). Answer keys never leak (allow-lists `Quiz.public_questions`, `AttemptQuestions.SHOWN`).
- Forward-only enforced in the database (`seal()` conditional update, per-question locks, partial unique "one open attempt").
- Integer band arithmetic (BD-01 edges pinned). MSQ marking enumerated against an oracle. `ExpressionEvaluator` whitelist. Marks for MCQ, MSQ, numerical and the Quick check are code, never a model. The follow-up rule is a pure table matching the spec's examples.
- Gate before rows, released on failure. The stream subscribes before it reads the snapshot. Signed media with magic-byte sniffing.

**LLM gateway (B1c, B2c, B3g, L1a)**
- A Facade with injected collaborators. The `Redactor` on every error exit. Decimal costing from text at 100% coverage. Strict structured output on Groq. The in-request nodes have a 4 s timeout, 0 retries and a caught fallback (`topic.traits` was right 36 of 36 live, p95 701 ms).
- The grading prompt frames the answer as JSON data, awards are bounded per criterion, and blank answers never reach the model. 30 of 33 non-hostile cases were fair, and every answer-borne injection earned 0. Every failure path returned the credits (L1a Part D and live).
- The media agent can only download URLs its own searches returned, follows redirects by hand, sniffs types and excludes SVG.

**Console (B1f, B2f, B3f, F2d, F2e)**
- A 404 for every non-staff caller on all 44 routes, before the throttle, with `no-store`. One audit entry per change in the change's transaction, with a guard test that walks the URLconf. CSV formula defusing. `RejectUnknownFields`. Typed-email erasure with refused self, staff and erased states.

**Frontend (F1, F2a-f, F3, X1)**
- One `ApiClient` (CSRF, one shared silent refresh, `ApiError.code` as the contract). The proxy streams responses, uses `redirect: "manual"`, and trusts only the Nth-from-right XFF.
- Markdown with no `rehype-raw`, KaTeX `trust:false`, and 34 payloads inert. The sandbox iframe is `allow-scripts` without `allow-same-origin`, and `SandboxMessages.from` checks the source.
- Tokens only, the Socra brand, lucide icons and copy rules kept. Empty, loading and failed states are designed. Cost labels before every spend. No horizontal scroll at 400 px (apart from F1-002 and X2-004).
- Integration: 0 mismatches in 103 live responses, 16 enums match, one error envelope parsed exactly.

**Configuration and deploy (B1e, B2e, B4, D1)**
- `env()` with working defaults. The suite passes with no `.env` (7,567 tests). Every fake has a switch plus a `DEBUG` guard. `bootstrap` runs the checks before uvicorn. Celery is JSON only. Every outbound HTTP call has a timeout. Loopback-only publishing by default. Secrets are outside the build contexts. The one-origin cookie design. `X-Accel-Buffering: no` with a 15 s heartbeat on the stream.

---

## 7. Coverage gaps

### 7.1 Gaps that block a clean GO

| Gap | Why it matters | How to close |
|---|---|---|
| **L1b not run** (deferred: billing). Full lessons, study sheets, retests, quick quizzes and cost per lesson at the **promo and the post-2026-12-31** Gemini prices, against **₹9.12 per lesson at Pro Plus**; and whether paid Gemini fixes L1a-016 (wrong keys) and B1c-014 (strict-JSON refusals) | Every page, test, interactive and judge node is Gemini-only (`seed.py:85-98`), so nothing about the lesson the learner pays for has been measured. Margin, and whether the default chain falls over cleanly, are unknown. | FIX-PLAN P0.13: a paid Gemini key with provider budget caps, synthetic topics, the L1a golden topics, and `make audit-spend` before each batch. |
| **X2 Pass 4 not run** (live happy paths) | Real latencies, a real build stream, real repair and real grading in the browser were never seen. | P0.13, in the same window as L1b. |
| **Real-browser items not done**: SSE through the Next proxy (X1-012), F2b-006 overlay, F2a-002 Turnstile resend, PDF and print, Hindi rendering, a slow phone | The proxy's compression and stream behaviour decide whether build progress works in production. | The manual checks in §8 and the X2 live pass. |
| **The 11 manual checks in X2 §8** | Google, Razorpay, Stripe, Turnstile, a dispatch-only queue failure, a cold-worker Stop, the repair overlay, a slow phone, PDF and email were never exercised for real. | §8 below. |
| **B3d P6 not run** (optional probe) | One stack probe of the lessons API was not run. Low yield: P1-P5 confirmed everything else in that slice. | Optional. Run it with the P0.1 and P0.2 re-checks. |
| **L1a Day 3 code-answer marking: 1 of 10 cases** | How the grader handles code answers is barely measured, and the code editor (F1-024) blocks this journey today. | Re-run the 10 cases after P0.10, on a paid tier. |
| **7 of 27 served Quick checks not hand-checked** (listed in `L1a/live/final/export.json`) | The 58% wrong-key rate rests on 19 checked bundles. | Hand-check them as part of the P0.9 re-measurement. |
| **nginx and compose drafts in D1 untested** (`nginx -t` and `docker compose config` never run) | The edge, the network split and the render container exist only on paper. | P0.6 and P0.4: run them in CI, then on a staging VPS. |
| **Groq is on the free on-demand tier**: 200,000 tokens a day and 8,000 a minute **per organisation**, and a second key adds no quota (L1a-019) | One Quick check takes about 6,000 of the minute's 8,000 tokens. Two or three concurrent builds already queue on the provider window (D1 §5.2). The free tier cannot serve launch traffic. | Owner: the Groq Dev or paid tier, or a Gemini-led production chain on a paid key; raise the registry's `rpm_limit`; update decision 3 in `docs/to_be_developed/model-strategy.md`. |

### 7.2 Partial or not-reviewed entries in the coverage ledgers

All 184 lines are extracted in `X3/ledger-gaps.txt`. Grouped by risk:

- **Higher risk (code that guards money or security, read only in part):**
  - `CalibrationService.answer`: whether the resumed run carries the same authorization was not traced (B3b). It relates to B3b-002, so trace it during P0.1.
  - Plan-holder expiry (`PeriodActivator`, `ExpiryService`) was not exercised with time travel on a stack (B3c).
  - `pip-audit` never ran (network refused in B3a, B3b, B4 and B3e), so the dependency advisories rest on manual searches (B3a-008/B4-017: Django 5.2.18; F3-005: Next 16.4.5). Run `uvx pip-audit` and `bun audit` in the P0.7 release workflow.
  - The production frontend build output (source maps, secrets in bundles) was not reviewed (F3); it was inferred from config.
  - The real-browser iframe behaviour was confirmed only through B3g's P2 probe. F3's ~450 of 572 files were sink-scanned, not read line by line.
  - `llm_registry` seed, specs, usage and costing were not reviewed in full by B3g (no learner-reachable surface found by grep).
- **Medium risk (behaviour reviewed, tests read only by name):**
  - Many test files across B1g, B2a, B2b, B2c, F2a and F2c were read by header and test name only. Their assertions were judged by coverage and mutation runs (B2g: 60 mutations, 53 caught; B2d: 34 of 38; B2e: 14 of 16).
  - Migrations were read by operation type, not line by line (B1a, B1c, B1d, B1g, B4). No dangerous live-table operation was found. B1g-024 suggests squashing before the first deploy.
- **Low risk (data and tooling):**
  - The catalogue and disposable-domain data, `.github/scripts`, and the fake LLM server were not reviewed as code.
  - LV-03 (star sentences) was not cross-checked.
  - Date and hour dependence of the suite (B2e: no freezing tool).
  - The `LLM_TRACING` dependence, which the audit rules forbid testing. B2c disclosed one early breach: a test run with `LLM_TRACING=langsmith` tried to post synthetic traces and got a 401 with no key.
- **Not measured at all:** memory under a real lesson build, image sizes, real restore time, a real two-container migration race, and checkpoint-table growth (B4, D1). These are runbook steps R24 and R29.

---

## 8. Manual checks the owner must do

**From X2 §8 (not automatable here):**
1. A real Google sign-in: a new address lands on `/auth/finish` with 30 credits once; signing in again changes nothing; an existing password account with the same address is linked.
2. A real Razorpay test payment (test card 4111 1111 1111 1111): "100 credits were added" with one `grant +100` row; a closed window leaves the order pending (F2f-007).
3. A real Stripe test payment (card 4242 4242 4242 4242): press Back from Checkout and check the buy page after three abandoned tries.
4. A real bank OTP (live mode only; nothing to do on a test stack).
5. Turnstile with Cloudflare's test keys on: `/auth/forgot`, then `/auth/reset` and "Send a new code" (expect the F2a-002 failure until it is fixed).
6. B2g-001 with a dispatch-only failure: `CELERY_BROKER_URL` on a closed port while the cache works, answer a Quick check, restore the URL, press Retry.
7. Stop within a second on a cold worker: does the lesson stay on "preparing", and does Retry answer `wrong_stage`?
8. F2b-006 with a real model: does the "Fixing a glitch" cover ever go away, and can the keyboard reach the buttons behind it?
9. A slow phone (X2-001): type the topic as soon as the box appears on throttled data.
10. PDF and print on a cheat sheet and a revision sheet, in English and Hindi (F2f-004).
11. Email: Brevo delivery of the sign-up code and the notices, in Gmail, Outlook and `.ac.in` inboxes, with SPF, DKIM and DMARC passing.

**From D1 (owner-only, before and at launch):**
12. **Roll the Stripe secret key that appeared in a chat** (test or live), and any other key ever shown anywhere. Check that the old key is refused (D1 §6.6, a `401` from `/v1/balance`). Never paste it again.
13. `chmod 600 token` at the repo root (D1-012). If it is a GitHub token, narrow its scope, set an expiry and add it to the rotation list.
14. **The Groq billing decision:** Dev tier or paid (the free on-demand tier is 200,000 tokens a day and 8,000 a minute per organisation), or a Gemini-led paid chain. Set hard monthly spend caps and 50/80/100% alerts at Groq, on the Google Cloud project that owns the Gemini key (a paid-tier key, never the free tier with real learners), and at any other bound provider (B4-008, R26).
15. Buy the domain; set up DNS including `sandbox.<domain>`; the Brevo sender domain (SPF, DKIM, DMARC); the production Google OAuth client with the exact redirect URI.
16. **Lawyer review** of the Terms and the Privacy Policy, including a parental-consent mechanism for under-18 learners (F2f-003), testimonials consent (B3e-006) and the sub-processor list (F2f-001).
17. GST registration and invoicing, or keep buying closed and reword "prices include tax" (F2f-010).
18. **Razorpay and Stripe live-mode steps** (D1 §6.6 and §6.11): KYC and settlement, the Stripe India and RBI re-check, the default gateway decided (roadmap D20), live webhook endpoints with fresh secrets, `check --deploy` showing no `payments.E005`, one real ₹20 purchase and refund round trip with `credits_audit` clean, and only then `PAYMENTS_LIVE_MODE`.
19. Host hardening R5 to R12 verified; the R24 memory measurement written down; each §6.10 alert received once in a rehearsal; one rehearsal rollback; one restore drill (R29).
20. The last look (D1 §9 D): `require_reverification --keep-staff` (dry run first) if the database inherited accounts; `grant_signup_credits --dry-run`; the abuse board empty; the Turnstile switch understood; one staff account until two-factor exists.
21. Contact address: the only support and grievance address is a personal Gmail account (F1-029, Info). Decide whether to keep `satyamjha4@gmail.com` or use a domain mailbox once the domain exists. Do not invent testimonials, ratings or user counts on the landing page (F2f-011 flags a first-person quote under the owner's name taken from mockup draft words).

---

## 9. Launch-blockers checklist (from D1 §9, re-ordered by fix dependency, with the skeptics' final severities)

Each step depends only on the steps above it. Bold items are Critical or High. The FIX-PLAN phase is in brackets.

**Step 1: foundations in code (no infrastructure needed)**
- [ ] [P0.1] **B3b-001 (Critical)**, **B3b-002**, **B2b-001**, **B3d-001** with B3d-003 and B3c-001: one money change set.
- [ ] [P0.2] **B1i-001** (+X1-001, F2c-004, F2c-005, decimal comma) and **B3d-002** (+B3e-002, B1g-028): the number reader, one change set.
- [ ] [P0.3] B3a-002/B2e-004 and B4-002 (Medium, launch-checklist item): `check --deploy` refuses template, short and low-entropy keys, `DEBUG`, insecure cookies and dev fakes as a start-up error; B4-003 runs it at every container start; B1e-001 fixed so `probe_forwarded_header` can fail.

**Step 2: the production shape (needs step 1's checks in the entry point)**
- [ ] [P0.4] **B4-001** production images (and F3-007), **B3g-001** render check in its own network-less, secret-less container (with B4-007, D1-003), B4-006 two queues with time and memory limits, B4-016 media on a shared volume, B3g-002 and B3g-003.
- [ ] [P0.5] **B3d-004** stream cap and lifetime, B3d-005 throttles (retry, cancel, answers, submit), B4-004 several web workers and Redis and DB timeouts (with X1-004), B3e-005 a cheap `/api/health/live` with the detailed route private, B3e-001.

**Step 3: the edge and the staff gate (needs step 2's compose)**
- [ ] [P0.6] **D1-001** nginx (TLS, HSTS, XFF overwrite, body caps, SSE, `limit_conn`, blocked paths), D1-002 (Medium after V3) staff gate with `Authorization` stripped and `/admin/` through an SSH tunnel, B3a-007 admin throttle, B3a-014 docs off when not `DEBUG`, F3-002 app headers, F3-006 proxy body cap, X1-012 `compress: false` and `no-transform`.
- [ ] [Target B only] **D1-009** proxy-secret gate with `TRUSTED_PROXY_COUNT=2`; D1-008 object storage; D1-010 `maxDuration` and stream cuts.

**Step 4: operations (needs steps 2 and 3)**
- [ ] [P0.7] **B4-005** backups and a restore drill; D1-005 release workflow (build, scan, tag; `pip-audit`, `bun audit`, trivy); B4-012 one-shot release job; B4-013 beat schedule on a volume with a dead-man; B4-014 liveness and readiness, log format, an error tracker; B4-017 Django 5.2.18 or later; F3-005 Next 16.4.5 or later; B4-009 Redis private with password and `maxmemory`; B4-010 owner and app DB roles; B4-019 first-deploy steps and `seed_registry` in the release job; D1-006 build-time public variables; D1-007 memory limits.
- [ ] [P0.11] D1-004 log rotation and query-free access logs (grouped with the privacy work).

**Step 5: abuse and quality (code; independent of the infrastructure)**
- [ ] [P0.8] **B3a-001** /64 keying, a per-domain cap, and the Turnstile decision.
- [ ] [P0.9] **L1a-016** with L1a-002, L1a-005, L1a-017, B1c-014 and B3g-004: the Quick check quality group.
- [ ] [P0.10] **F1-024** with **F2c-001** and F2c-010: the code editor.

**Step 6: legal and owner (some can run in parallel from day one)**
- [ ] [P0.11] **F2f-001** Privacy Policy with the sub-processors, **B3g-008** (with F2f-002) a 90-day purge job that makes the promise true, F3-004 sandbox sentence, F3-010 cookie list, B3e-006 testimonials. Lawyer review (owner).
- [ ] [owner] Rotate the Stripe key from the chat; `chmod 600 token`; the Groq tier decision and provider caps; domain, DNS, Brevo and Google OAuth; GST; Razorpay and Stripe live steps.
- [ ] [P0.12] Update decision 3 in `docs/to_be_developed/model-strategy.md` (gpt-oss-120b on_demand = 8,000 TPM per organisation, 200,000 tokens a day).

**Step 7: the gate**
- [ ] [P0.13] L1b and X2 Pass 4 on a paid Gemini key; cost per lesson at the promo and post-2026-12-31 prices against ₹9.12 at Pro Plus; a re-run of X3 on the new baseline.
- [ ] [D1 §9 D] The last look: `check --deploy --fail-level ERROR` clean in every container; `credits_audit` and `stranded_threads` clean; the smoke script green; the uptime monitor green for 24 h; `PAYMENTS_LIVE_MODE` only by the §6.6 procedure.

---

## 10. Decision log

### 10.1 Settled decisions (CP1 to CP3)

| Date | Decision | Effect on this report |
|---|---|---|
| 2026-11-21 CP1 | Merge order: phase-m/observe-clean, audit/prep, tag. No branch deleted. | Baseline `c56dc68`. |
| 2026-11-21 CP2, PR-19 | The versioned `ActionPrice` `streak.repair` (1) is the source of truth; remove `CreditSettings.repair_cost`. | B2a-003 (Medium, absorbs B1a-011), F2e-005: P1.2. |
| CP2, SK-01 | Repair covers the previous day only (the code is right); `repair_window_hours` is unused: remove it. | B2a-004 (Medium), F2e-005: P1.2. |
| CP2, MK-06 | The tolerance decides; `decimal_precision` is a hint; a trailing unit is fine. Multi-number inputs scoring full marks is High. | B1i-001 High (V2 confirmed); the fix restricts the unit to the question's own; update ML §6.4. |
| CP2, LS-07 | Allowed exception: `topic.traits` and `onboarding.suggest_topics` may call a model in the request (4 s, 1 attempt, cached, safe fallback, never a 5xx). Update overview.md. | B3e-001 (Medium) covers their per-user cost limits. |
| CP2, LS-08, AU-08, DOC-01 | The code is right. | Folded into B2e-009, the one "outdated docs" Low. |
| CP2, RL-02 | `retakes_per_day` retired; `.env.example` out of date. | B2e-009. |
| CP2, LLM-01 | The docs are right (one in-place repair on the same model, then the next layer); the code is wrong on raise paths. | B1c-014 Medium (V3, V4), P0.9. |
| CP2, BD-01 | Exactly 90% is Normal, Excellent needs more than 90%, and exactly 30% passes. | Holds in the backend; the frontend headline uses 90/75/50/25 (F2c-014, Low). |
| CP2 | All outdated-doc cases go into ONE Low finding. | B2e-009 (absorbs B2d-012, B2a-014). |
| CP2 | L1 split: L1a on free Groq now; **L1b deferred: billing**; X2 Pass 4 deferred: billing; X3 provisional while L1b has not run. | This report is provisional; P0.13. |
| 2026-11-28 CP3 | L1a live budget approved: free Groq only, no Gemini calls, synthetic inputs, ≤ ~180K tokens per model per day, real spend $0. | L1a: 289 Groq calls, 0 Gemini rows, $0 real. |
| 2026-11-29 CP3 | P0b skipped (never to be run in this audit). Decision 3 settled: gpt-oss-120b on this account's on_demand tier = 8,000 TPM (Groq's own 429 body, L1a Day 1). The audit does not edit `model-strategy.md`. | P0.12 carries "update decision 3". |
| 2026-11-29 CP3 addendum | A second key `GROQ_API_KEY_2` was used through the audit stack DB only. | L1a-019: same organisation, so limits are per organisation (200,000 tokens a day, 8,000 a minute) and a second key adds no quota. Day 2 and Day 3 both fell in UTC 2026-11-29 for one organisation, so the agent's own count exceeded the user's ~180K per-model-per-day plan by ~40K on 120b (Groq's count: 196,404 of 200,000). Real spend $0. |
| V1-V4 (2026-11-29) | Skeptic severities adopted as final. | §5.1. |

### 10.2 "Decision to revisit" (Info) findings, for the owner

| ID | The question | X3 view |
|---|---|---|
| B3d-003 (Medium, revisit) | Stop and Delete refund in full whatever work was done; no cap on concurrent builds. | Fix in P0.1: settle by what was delivered, and cap active runs per learner. |
| B1h-019, B2g-008 | A reserve held by a quiz paused at calibration, or a paused Basics check, never expires. | Release after N days (part of B3b-002's fix 3). |
| B1b-019 | `RefundDesk` calls the provider inside the transaction that holds the order lock. | Keep for now; revisit if refunds time out. |
| B1b-020 | Provider-initiated refunds and disputes depend on the webhook alone; a switched-off gateway's webhooks are refused. | Accept webhooks for a disabled gateway that still has orders: P1.2. |
| B2b-009 | A dispute the merchant wins, or a refund that fails after succeeding, never gives the credits back. | Owner policy; P2. |
| B3c-008 | Buy, spend and charge back leaves only a shortfall row; the account keeps buying. | Block buying for an account with an open shortfall: P1.2. |
| B1c-017 | `fall_through_on` is editable and does nothing. | Remove or build it with B1c-014 (P0.9). |
| B1g-024 | Squash the 22 lessons migrations before the first deployment. | Do it before the first production migrate if done at all (P0.7, optional). |
| B2c-020 | A graph retry restarts at layer 1 (planned M4 "escalate"). | A launch consideration for a free-led profile; moot once paid tiers are in place. |
| B2d-015 | The disposable-domain list is not applied to Google sign-up. | Apply it, cheap: P1.3. |
| B3a-014 | The OpenAPI schema and both API browsers are public in production. | Mount only when `DEBUG`: P0.6. |
| B3a-017 | Staff two-factor is not built; staff reset by emailed code. | Planned "before a second staff account"; one staff account plus the edge gate until then. |
| B3b-007 | With farmed accounts, earning beats spending (a 5-question quiz a day earns 78 credits per 28 days for 28 spent). | Revisit with B3a-001; tie the daily credit to a completed lesson or verified activity. |
| B3d-010 | Follow-up lessons cost 5 or 7 credits from any ready lesson, with no result needed, and can be chained. | Product decision; no exploit beyond price. |
| B3e-012 | Which learner text goes to which tier. | Never the free Gemini tier with real learners (decision 5; P0.13 owner caps). |
| F2d-016 | Documented console limits worth revisiting. | P2. |
| F2f-022 | Times and days use the browser's zone while the streak uses the learner's. | P2: show the learner's zone. |
| L1a-012 (planned M3/M4) | Binding parameters differ from the strategy's Economy table; Gemini layers are uncapped and think at the node default. | Settle with L1b's cost numbers (P0.13). |
| B1i-014 → L1a-017 | The Quick-check reveal rule trips on the topic's own core terms. | Measured at Medium by V4: P0.9. |
