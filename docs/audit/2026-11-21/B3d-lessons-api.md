# B3d — Backend security: the lessons API (IDOR, answer leaks, forward-only, SSE, signed media, repair, sheets)

## 1. Header

- **Stage:** B3 (backend security), slice d · **Agent:** `audit-backend-security` (general-purpose agent following the B3 checklist), Sonnet 5.5, effort high
- **Baseline:** tag `audit-baseline-2026-11-21`, commit `c56dc680c3c238d948894a63bb2b21cc09182bcb` (`git rev-parse 'audit-baseline-2026-11-21^{commit}'`). `git diff --stat audit-baseline-2026-11-21 HEAD -- backend` is empty; the only untracked paths are `docs/audit/2026-11-21/` and `prompt`.
- **Date:** 2026-11-25 · **Mode:** code reading plus in-process Python probes (the backend venv's interpreter, `-I`, no database, no server, no network). Docker, the stack and any browser were not started (B3a owns the stack). **Live tokens / spend:** 0 / $0.00. `LLM_TRACING`, `LANGSMITH_*` and `LANGFUSE_*` were not set.
- **Scope:** `backend/lessons/**` (all 39 modules, the 4 management commands; migrations only where they touch security) with `metering.py`, `runner.py`, `events.py`, `idempotency.py` read in full, plus the graph and gateway code each finding needed (`graph/questions/types.py`, `graph/grading.py`, `graph/validators/diagnostic.py`, `graph/nodes/{base,build,author,repair,bank,sheets}.py`, `graph/media/downloader.py`, `llm_registry/gateway.py`, `credits/gate.py`).
- **Read first:** `AUDIT-RULES.md`, `00-product-brief.md`, `00-scope-map.md`, then `B1g`, `B2g`, `B1i-001`, `B1j-007`, `F2b-002/005`, `B1a-008` so nothing below repeats them.
- **Scratch and probes:** `docs/audit/2026-11-21/B3d/` (section 7).

## 2. Summary

**No IDOR and no answer-key leak through a serializer was found.** Every lesson, attempt, quiz, sheet, version, run and event route starts from `Lesson.objects.owned_by(user)` or `GraphRun.objects.owned_by(user)`, nested ids are filtered by the owned parent (`TestSubmission.get(pk, lesson=lesson)`), and a stranger's id is a 404. Questions leave the server through allow-lists (`Quiz.public_questions`, `AttemptQuestions.one`), keys appear only after the attempt is sealed, and forward-only is enforced in the database row (`select_for_update`, a locked answer, `seal()` as a conditional update). Idempotency keys are hashed with the user id, the endpoint and the body, so they cannot cross users. Signed media is an HMAC over `asset_id:exp`, only four image types are ever stored, and no path comes from the client. JSON bodies are capped at 2.5 MB (verified in-process).

What is weak is **what a signed-in learner can do to the owner's money and the web process**, because the cheap routes have no limits and the refund rules assume honest timing:

1. **A Stop timed against the last write of a build keeps the work and gets the credits back** (B3d-001, High). The cancel route is unthrottled and Retry resumes from the checkpoint, so the timing can be tried again almost for free.
2. **A numerical answer can freeze the whole API for about 8 s per request, repeatedly and for free** (B3d-002, High): the quadratic regex (B1g-028) plus a 400-digit integer (B1g-009) that makes the submit roll back and leaves the attempt open. The backend runs one uvicorn process, and the regex holds the GIL (measured: a 3.9 s gap between 10 ms heartbeats).
3. **Stop and Delete refund in full whatever work was done**, and nothing limits concurrent builds, so the owner's LLM accounts can be made to run lesson builds for nothing (B3d-003, Medium, decision to revisit).
4. Two more Mediums and four Lows: the event stream has no per-user cap (B3d-004), only 3 of 27 routes are throttled (B3d-005), provider error text and a draft Quick check's answer text are streamed to the learner (B3d-006, B3d-007), the media endpoint's small gaps (B3d-008), the recommendation discount can be unlocked by an empty attempt (B3d-009).

| Severity | Count | IDs |
|---|---|---|
| Critical | 0 | |
| High | 2 | B3d-001, B3d-002 |
| Medium | 3 | B3d-003, B3d-004, B3d-005 |
| Low | 4 | B3d-006, B3d-007, B3d-008, B3d-009 |
| Info | 3 | B3d-010, B3d-011, B3d-012 |

Proof status: B3d-002 is **Confirmed** for the grading half (measured in-process, section 7) and Likely for the request half (B2g proved the stored-and-locked poison answer, `B2g/proofs-run.txt` P6). B3d-006 and the answer-text half of B3d-007 are Confirmed in-process. B3d-001 is Likely by code; the proof tests and the timing probe are written and **not run** (section 7).

## 3. Endpoint matrix

All routes use `CookieJWTAuthentication` (cookie or Bearer) and `IsAuthenticated`, except the media route. **CSRF:** for a cookie-authenticated unsafe method `CookieJWTAuthentication.enforce_csrf` runs Django's check (`accounts/authentication.py:34-39`); a Bearer header is exempt; GET needs none. **Ownership:** `OwnedLessons.lesson_of` (`views.py:85-89`) is `Lesson.objects.owned_by(request.user).get(pk=parse_id(id))`, a non-UUID or another learner's id is `404`; `OwnedRuns.run_of` (`views.py:712-717`) is `GraphRun.objects.owned_by(user)`. **Body size:** DRF reads `request.body` for JSON, so Django's 2.5 MB `DATA_UPLOAD_MAX_MEMORY_SIZE` applies (`B3d/body_cap_probe.out`). The default throttle list is empty (`REST_FRAMEWORK` has no `DEFAULT_THROTTLE_CLASSES`), so "none" below is none.

| # | Endpoint | Ownership check (where) | Throttle | Input limits | Verdict |
|---|---|---|---|---|---|
| 1 | `GET /api/lessons` | `owned_by` (`views.py:111`) | none | `page_size` ≤ 100, `q` and `stage` unbounded; prefetches every attempt and sheet (B1g-005) | OK; unthrottled heavy read (B3d-005) |
| 2 | `POST /api/lessons` | creates `owner=request.user`; `recommended_from` and `quiz_attempt_id` checked as the caller's own (`origins.py:50,70`) | `lesson_create` 30/h/user | topic 2–200, `user_context` ≤ 1000, `sheets` ⊂ 2 kinds, `Idempotency-Key` ≤ 128 printable | OK; discount reuse (B3d-009) |
| 3 | `GET /api/lessons/{id}` | `lesson_of` | none | – | OK |
| 4 | `DELETE /api/lessons/{id}` | `lesson_of` | none | – | OK for ownership; refunds whatever was done (B3d-003); worker not stopped (B1g-002) |
| 5 | `POST /api/lessons/{id}/retry` | `lesson_of` | none | – | no lesson lock (B1g-003, section 5) |
| 6 | `POST /api/lessons/{id}/followups` | `lesson_of` on the parent | `lesson_create` (shared bucket) | `level` ∈ 2 | OK; follow-up price path (B3d-010) |
| 7 | `GET …/quizzes/{kind}` | `lesson_of`, then `Quiz.filter(lesson=lesson, kind)` | none | `kind` ∈ 2 | OK: `public_questions` = id, band, question, options |
| 8 | `POST …/quizzes/{kind}/attempt` | `lesson_of`, then `select_for_update` on the lesson | none | exactly the quiz's ids; an option index or `"dont_know"` (`QuizGrader.check_answers`) | OK |
| 9 | `GET …/quizzes/{kind}/review` | `lesson_of`; needs the attempt (`NotAttempted` 409) | none | – | OK: keys only after the attempt |
| 10 | `POST …/choice` | `lesson_of`, lock, stage check | none | `choice` ∈ 2 | OK |
| 11 | `GET …/materials` | `lesson_of` | none | – | OK (kinds and dates only) |
| 12 | `POST …/materials` | `lesson_of`, lock, stage and `AlreadyExists` checks | none (bounded by credits and once per kind) | `kind(s)` ∈ 2, no repeat | OK |
| 13 | `POST …/materials/practice_sheet/grade` | `lesson_of`, sheet of that lesson | none | answers dict, **no per-answer cap** | legacy-only; reaches the quadratic regex (B3d-002) |
| 14 | `GET …/materials/{kind}` | `lesson_of`, `StudyMaterial.filter(lesson=lesson)` | none | `reveal` ids | OK; practice solutions on request is the documented design |
| 15 | `GET …/document` | `lesson_of`; `READY` only | none | – | OK; issues signed media URLs |
| 16 | `POST …/repair` | `lesson_of`, lock | none | `message` ≤ 2000, `stack` ≤ 8000, `page` ≤ 20; 2 per lesson | uncharged LLM and headless-browser work (B3d-005) |
| 17 | `GET …/versions` | `lesson_of` | none | – | OK |
| 18 | `POST …/versions/{n}/restore` | `lesson_of`, `LessonVersion.filter(lesson=lesson)` | none | `n` int (Django 5.2 turns an out-of-range int into an empty result, so a 404) | OK; storage abuse (B1g-029) |
| 19 | `GET …/test` | `lesson_of` | none | – | OK: `AttemptQuestions.one` allow-list |
| 20 | `GET …/test/attempts` | `lesson_of`, `filter(lesson=lesson)` | none | – | OK |
| 21 | `POST …/test/attempts` | `lesson_of`, lock | `test_attempt` 30/h/user | `Idempotency-Key` | OK |
| 22 | `GET …/test/attempts/{aid}` | `TestSubmission.get(pk=aid, lesson=lesson)` (`attempts.py:156`) | none | – | OK: no `result` and no questions while open |
| 23 | `PUT …/answers/{qid}` | `lesson_of` + `_locked(lesson, aid)` | none | text ≤ 10,000 chars, list ≤ 12 ints, **ints unbounded** | forward-only holds; poison answer (B3d-002) |
| 24 | `POST …/submit` | same | none | same | quadratic regex, repeatable (B3d-002) |
| 25 | `POST …/regrade` | `lesson_of`, `get(lesson, aid)` | none | – | legacy attempts only |
| 26 | `GET …/test/submission`, `GET …/test/submissions/{sid}` | `lesson_of`, `get(lesson, sid)` | none | – | OK; dead routes (B2g-007) |
| 27 | `GET /api/media/{asset_id}?exp&sig` | **none by design**: the HMAC of `asset_id:exp` is the credential (`media_urls.py:25-35`) | none | `exp` int, `sig` str | Low: B3d-008 |
| 28 | `GET /api/runs/{id}` | `GraphRun.owned_by(user)` | none | – | OK |
| 29 | `GET /api/runs/{id}/events` (SSE) | same | none | – | owner-checked once at connect; B3d-004, B3d-006, B3d-007 |
| 30 | `POST /api/runs/{id}/cancel` | same | none | – | B3d-001, B3d-003 |

(30 rows cover the 27 URL patterns of `urls.py`: four patterns are split by method, rows 1–2, 3–4, 11–12 and 20–21, and row 26 holds two patterns.) Staff or console routes in this app: none. Mass assignment: every request serializer is an explicit `Serializer` with named fields (`owner`, `stage`, `credits`, `price`, `is_staff` are not accepted anywhere); `origin` and `recommended_from` are accepted but verified (`OriginVerifier`); `entry` cannot be `followup`.

## 4. Findings

### High

### B3d-001 — A Stop that lands after the work is saved releases the credits and keeps the lesson, sheet or retake; the cancel route is unthrottled and a failed try is cheap to repeat
- Severity: High
- Confidence: Likely (clear from code; the window's width is not measured, the proof tests and a timing probe are written and not run, section 7)
- Category: security (money)
- Where: `backend/lessons/services.py:265-274` (`LessonService.cancel`), `backend/lessons/runner.py:154-178` (`FlowRunner._execute`), `backend/lessons/metering.py:346-359` (`AuthorizationSettlement.on_stopped`), `backend/graph/nodes/build.py:288-311` (`PersistLessonNode`), `backend/graph/nodes/sheets.py:111,139-143` (`SheetsJoinNode` saves the sheets), `backend/graph/nodes/bank.py:112-132` (`PersistAttemptNode` opens the retake), `backend/lessons/effects.py:31-41` (`AttemptGenerationEffect`), `backend/lessons/views.py:768-780` (`RunCancelView`, no throttle), `backend/credits/gate.py:73-80` (`CreditGate.settle`)
- Evidence (trimmed):
  ```python
  # services.py: Stop. The update only needs the run to be RUNNING, which it still is after the last node wrote its rows.
  stopped = GraphRun.objects.filter(pk=run.pk, status__in=[QUEUED, RUNNING])
  if not stopped.update(status=CANCELLED, finished_at=now): raise RunEnded()
  self.stops.remember(run)                     # returns at once when the lesson is READY
  run.subject.fail("Cancelled. …")             # a READY lesson stays READY (StageTransitions.TABLE[READY] is empty)
  self.effects.on_stopped(run, "Cancelled before it finished.")   # -> settle_once(CANCELLED) -> gate.settle -> ledger.release
  # credits/gate.py: anything but SUCCEEDED releases
  if outcome is RunOutcome.SUCCEEDED: self.ledger.commit(hold_id) ... else: self.ledger.release(hold_id)
  # runner.py: the worker commits only when it sees no cancel at the end
  if self.recorder.is_cancelled(run): self._stopped(run, interrupt); return     # settle already done: no commit
  ```
  `persist_lesson` writes `READY` with one `UPDATE`; the commit of the hold happens later, in `FlowRunner._execute` after the stream ends, `get_state`, `is_cancelled`, `fresh_subject`, `finish` and `on_finished` (several more round trips). The run is `running` for that whole stretch.
- Attack narrative: the attacker is any signed-in learner with at least 10 credits (the 30 signup credits are enough). Steps: (1) `POST /api/lessons {entry: self_rating, self_rating: 3, topic}` (10 credits held at once, committed at `ready`); (2) open `GET /api/runs/{run_id}/events` and wait for the `node` event `persist_lesson`/`running`; (3) send `POST /api/runs/{run_id}/cancel` a few tens of milliseconds later; (4) if the click landed before the `READY` write the lesson is `failed`, the hold is released, and `POST /api/lessons/{id}/retry` re-holds the credits and resumes from the checkpoint, where only `persist_lesson` is left (no model call); repeat from step 2 with another delay. When the click lands after the `READY` write the lesson is `ready`, the run is `cancelled`, the settlement is `cancelled`, and the 10 credits are back. Gain: a complete lesson (about $0.12 of the owner's model spend, ₹20 of price) for no credits, repeatable once per lesson, as fast as the 30/hour `lesson_create` throttle allows, and every learner can do it by hand ("Stop" at the end) without meaning to. The same window exists for the other metered actions that complete at the end of their run: a sheet (`sheets_join` saves the `StudyMaterial`, then the run ends) and a retake (`PersistAttemptNode` sets the attempt `in_progress`; `AttemptGenerationEffect` deletes only `generating` attempts, so the opened attempt stays).
- Impact: credits are given back for work that was delivered; the owner pays the model cost. B1g-001 and B1a-024 describe the same interleaving as a rare correctness race and rate it Medium; what they did not weigh is that the learner chooses the moment (the stream tells them when the last node starts), the click costs nothing, and a miss is retried cheaply, so this is an exploit, not a coincidence. The sheet and retake variants are worth only 2 to 5 credits each, the lesson variant 7 to 10.
- Recommended fix: settle by what was delivered, not by what the click was. (1) In `LessonService.cancel`, when the run has started (`started_at` set), only flip the status and let the worker settle at its next boundary; settle at once only for a run that never started. (2) In `FlowRunner._stopped`, before reporting `on_stopped`, ask `completes_at.reached(subject.stage, ended=False)` and, for the run-end actions, whether the saved result exists; if it does, call `effects.on_finished(run, ended=True)` (commit) instead. (3) Make `Lesson.advance_to` and `Lesson.fail` conditional updates (B1g-001 step 1) so a Stop cannot overwrite a stage. (4) Throttle `POST /runs/{id}/cancel` and `POST /lessons/{id}/retry` (B3d-005). Tests: the two proof tests in `B3d/test_b3d_proofs.py` flip to assert `SUCCEEDED` (and the sheet or attempt kept); add the lesson case to `tests/lessons/test_runner.py` with a cancel injected in the publisher on `persist_lesson` done; fail-without proof: revert step 2 in a throwaway worktree and the tests must fail with `CANCELLED`.
- Fix size: M
- Related: B1g-001, B1a-024, ST-05, B3d-003, B3d-005; the follow-up probe `B3d/probe_cancel_race_http.py` measures the win rate per delay.

### B3d-002 — A 10,000-character numerical answer costs about 4 s of the whole process, and a 400-digit integer makes the submit roll back, so one learner can repeat an 8-second stall for free
- Severity: High
- Confidence: Confirmed for the grading half (in-process, `B3d/numeric_stall_chain_inprocess.out`, `B3d/gil_heartbeat_probe.out`); Likely for the request half (reading, plus B2g proofs P6 and P7)
- Category: security (availability)
- Where: `backend/graph/questions/types.py:108,140-147` (`NumericalType.NUMBER`, `number`), `backend/lessons/attempts.py:82-94` (`AnswerCleaner`), `attempts.py:218-233,237-271` (`save_answer`, `submit`, `_seal`), `backend/lessons/services.py:526-548` (`grade_practice`), `backend/graph/grading.py:193-194` (`grade_all`); `docker-compose.yml:115-117` (one uvicorn process)
- Evidence (this run, pure Python, no server):
  ```
  NUMBER.match("1"*n + "-")        n=1000 0.035 s | 3000 0.329 s | 6000 1.361 s | 10000 3.892 s   (quadratic)
  heartbeat thread, 10 ms ticks:   regex ran 3.9 s; the longest gap between two heartbeats was 3.9 s   (GIL held)
  AnswerGrader.grade_all([n1, n2, n3], {n1: "1"*9999+"-", n2: same, n3: 10**400})
     submit #1: 7.8 s -> OverflowError: int too large to convert to float
     submit #2: 7.8 s -> OverflowError: int too large to convert to float
  ```
  B1g-028 found the quadratic regex (3.6 s at 10,000); B1g-009 found that a 400-digit integer is accepted, stored and locked, and that `submit` then raises `OverflowError` and rolls back, leaving the attempt `in_progress` (B2g P6 proved the storage and the rollback). Put together: the stall is not a one-shot, because the failing submit never seals the attempt.
- Attack narrative: the attacker is a signed-in learner with one ready lesson on a quantitative topic (any maths or physics topic; its test has three numerical cells, `LessonTestBlueprint.QUANTITATIVE`). Steps: `POST …/test/attempts` (attempt 1, free), then `PUT …/answers/{n1}` and `{n2}` with `{"answer": "1111…1-"}` (9,999 digits and a minus sign), `PUT …/answers/{n3}` with `{"answer": 1000…0}` (400 digits; the last numerical question in served order), then `POST …/submit` in a loop. Each call grades `n1` and `n2` (about 3.9 s each, the interpreter lock held), raises at `n3`, answers 500 and leaves everything as it was. Cost to the attacker: nothing (no credits, no throttle, 30 KB of requests). The backend is one uvicorn process (`docker-compose.yml:117`, no `--workers`), so every other request, every event-stream heartbeat and the health check wait; running the loop in parallel from several threads keeps the process frozen. The same regex is behind every numerical answer of a quick quiz (up to 30 numerical questions in one submit: `quizzes/attempts.py:19,53` reuse `AnswerCleaner`, slice B3e), and behind the practice-sheet grade, which has no per-answer length cap at all (`PracticeGradeRequestSerializer`; legacy lessons only).
- Impact: a single account can keep the whole API unresponsive for all learners, at no cost, with a handful of requests. The 500 shows in the error monitor as `OverflowError`, which hides the cause. B1g rated the regex alone Medium because a normal submit seals the attempt after one stall; the overflow poison removes that limit.
- Recommended fix: (1) `graph/questions/types.py`: `NUMBER = re.compile(r"^\s*([-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?)\s*([^\d\s.+-].*)?$")` is linear (measured here: 0.0005 to 0.0008 s on the four adversarial strings that take the old pattern 1 to 4 s, and the same match results on 13 ordinary answers such as `4`, `4.0`, `-3e2`, `4 steps`, `.5`, `5.`, `3, 4`), and refuse an answer longer than 64 characters before matching; `number()` catches `OverflowError` and returns `None`. (2) `AnswerCleaner.one`: reject ints outside ±1e15 and non-finite floats with `InvalidAnswers` (400). (3) `AttemptService.submit`/`_seal`: grade per question inside a guard, so one bad answer scores 0 and the attempt always seals; never let grading raise out of the transaction. (4) A scoped throttle on `PUT …/answers` and `POST …/submit` (for example 120/min). (5) Run uvicorn with several workers and a request time limit at the edge. Tests: `tests/graph/questions/test_types.py` (a 10,000-character answer ending in `-` scores 0 in under 50 ms; a 400-digit int scores 0, no exception), `tests/lessons/test_attempts.py` (the PUT of a 400-digit int is a 400; a submit with a hostile answer seals the attempt), `tests/lessons/test_views.py` (the practice grade refuses an oversized answer). Fail-without proof: restore the old pattern in a throwaway worktree; `numeric_stall_chain_inprocess.py` must go from 7.8 s to under 0.1 s.
- Fix size: S
- Related: B1g-028, B1g-009, B2g-009, B1i-001, MK-05, MK-06; slice B3e (quiz submit multiplies the stall by the number of numerical questions)

### Medium

### B3d-003 — Stop and Delete refund in full whatever work was done, and nothing limits concurrent builds or Stops: a learner can make the owner's model accounts run builds for nothing
- Severity: Medium
- Confidence: Likely (clear from code and from the documented rule ST-05)
- Category: security (cost abuse) / design, **decision to revisit**
- Where: `backend/lessons/services.py:265-288` (`cancel`, `delete`), `backend/lessons/runner.py:90-91,201-202` (a cancel is noticed only after a node ends), `backend/lessons/metering.py:300-308` (`settle_open`), `credits-system.md` §3 (rule ST-05: "Stop before the completion point → release")
- Evidence: a self-rated lesson holds its 10 credits at the start and commits at `ready` (`CompletionPoints.WHOLE_LESSON`). Until then any Stop or Delete releases the whole hold, while the nodes already finished (plan, three pages, test batches, interactives, media, judge, compile) were paid for by the owner. `LessonService.cancel`/`delete` count nothing and cap nothing; `lesson_create` (30/hour/user) bounds starts only; there is no per-user limit on active runs (`has_active_run` is per lesson).
- Attack narrative: a learner with the 30 signup credits starts self-rated lessons (10 credits held each), waits on the event stream until the `assemble_document` or `render_check` nodes report, and sends Stop or `DELETE /api/lessons/{id}`. The credits come back at once, so the balance never runs down. At 30 starts an hour and about $0.12 a lesson (scope map §5.3) that is up to about $3.5 an hour of model spend per account for nothing; the real ceiling is the worker pool (`celery … --concurrency 4`, 10 to 15 minutes a build), roughly 16 to 24 builds an hour, about $2 to $3 an hour for the whole system, which one abuser can fill so that honest learners queue behind them. It also leaves the in-flight worker running after a Delete (B1g-002).
- Impact: bounded in money by the worker pool, unbounded in time, and visible only as a rising model bill with a falling "lessons ready" count. The spec says this refund is intended for honest Stops, so it is not a bug, but the rule has no price on the work that was done and no ceiling on how often it can be used.
- Recommended fix (a product decision first): (1) a per-learner cap on active runs (for example 2) answered with `409 too_many_runs` before any model work; (2) once a run has passed N nodes or spent more than a fraction of the price in `ModelCall.cost_usd`, a Stop or Delete commits a small non-refundable part (1 to 3 credits), or forfeits the refund after the learner's third unfinished build in a day; (3) a console attention rule for learners with many cancelled runs (the data is `GraphRun.status = cancelled`); (4) set hard budgets at the model providers, because credits do not bound spend (section 10). Tests: a third concurrent start is a 409; a Stop after the plan node leaves the fee committed in the ledger; the console rule lists a learner with ten cancelled runs.
- Fix size: M
- Related: B3d-001, B1g-002, B2g-008, ST-05; slice B3b (the hold side)

### B3d-004 — The event stream has no per-user cap, no lifetime and a new Redis connection per stream, and it outlives the sign-in that opened it
- Severity: Medium (B1g-017 rated the cap Low)
- Confidence: Likely (code reading; the probe `B3d/probe_sse_connections.py` is written and not run)
- Category: security (availability)
- Where: `backend/lessons/views.py:759-765` (`RunEventsView.get`), `backend/lessons/events.py:108-147` (`RunEventStream.events`: `redis.asyncio.Redis.from_url(...)` per call, `while True` until a terminal event), `docker-compose.yml:115-117`
- Evidence:
  ```python
  client = redis.asyncio.Redis.from_url(self.redis_url or settings.REDIS_URL)     # one pool and one pub/sub socket per stream
  pubsub = client.pubsub(ignore_subscribe_messages=True)
  ...
  while True:                               # ends only on a terminal event; a ": ping" every 15 s keeps it alive
      message = await pubsub.get_message(timeout=max(deadline - loop.time(), 0))
  ```
- Attack narrative: a learner starts any run that stays active (a self-rated build lasts 10 minutes or more; a queued run lasts as long as the worker is down) and opens thousands of `EventSource` connections to the same run id. Each holds an asyncio task, a client socket (also through the Next route handler, which streams the response) and one or two sockets to Redis, the same Redis that is the Celery broker, the cache (idempotency, throttle counters, the run lock) and the pub/sub bus. Redis's client limit (10,000 by default) or the process's file limit ends the API for everyone. A lost terminal event (pub/sub is fire-and-forget) also leaves a stream open for good, because the loop never re-reads the run. The authentication is checked once at connect: signing out, a password reset (which blacklists the refresh tokens) or the access token's expiry does not close an open stream.
- Impact: an authenticated denial of service against a shared dependency with no cost to the attacker; and a slow leak even for honest users who leave a tab on a stuck lesson.
- Recommended fix: (1) a per-user ceiling on open streams (for example 5), counted in Redis with a TTL and released in the generator's `finally`, answered with `429` before the stream starts; (2) a maximum lifetime (15 minutes) after which the server ends the stream with a `retry:` hint, so `EventSource` reconnects and gets a fresh snapshot; (3) one shared `redis.asyncio.ConnectionPool` with `max_connections`, built once per process; (4) every heartbeat, close the stream if the access token has expired, and re-read the run's status every few heartbeats so a lost terminal event ends it; (5) `uvicorn --limit-concurrency`. Tests: a sixth stream is a 429; a stream with `max_s=0.2` ends and closes its pub/sub; a stream whose terminal event is never published ends when the run is `succeeded` in the database.
- Fix size: S
- Related: B1g-017, B2g-005 (the async stream test hangs instead of failing); B3a (per-IP limits are only as good as the edge)

### B3d-005 — Only 3 of the 27 routes are throttled; the ones that cost model, browser or database work without credits are open
- Severity: Medium
- Confidence: Confirmed (`REST_FRAMEWORK` has no default throttle class; `get_throttles` exists on exactly three views)
- Category: security (abuse) / hardening
- Where: `backend/config/settings.py:263-305` (no `DEFAULT_THROTTLE_CLASSES`); `backend/lessons/views.py:103-107,201-203,491-495` (the three that have one); the routes below
- Evidence: the throttled routes are `POST /lessons`, `POST /lessons/{id}/followups` (both `lesson_create`) and `POST …/test/attempts` (`test_attempt`). Everything that starts model work is also gated by credits or by "once", except these, which cost the owner and have no limit:

  | Route | What one call costs | Limit today |
  |---|---|---|
  | `POST /lessons/{id}/repair` | one `runtime.repair` call plus the code-fix loop and a headless-browser render check on the worker, uncharged (`RunStarters.NEVER`) | 2 per lesson (`runtime_repairs`, never reset); a learner with N ready lessons gets 2N. The target is traced from the learner's own error text, so a body `{"error": {"message": "x", "page": "core"}, "code_version": n}` always starts one (`RepairTargetLocator.locate`) |
  | `POST …/versions/{n}/restore` | a full copy of the lesson code per call (B1g-029) | none |
  | `DELETE /lessons/{id}` | a fresh Postgres connection for the checkpoint erase (`CheckpointThreads.delete`), cancels and settles | none |
  | `POST /runs/{id}/cancel`, `POST …/retry` | settlement writes; Retry resumes a run (B3d-001, B1g-003) | none |
  | `GET /lessons?page_size=100` | up to 100 lessons, each with every attempt (questions, answers, result) and every sheet's content prefetched (B1g-005) | none |
  | `GET …/document` | the whole lesson code (tens to hundreds of KB) | none |
  | `PUT …/answers/{qid}`, `POST …/submit` | the grading regex (B3d-002) | none |
  | `GET /runs/{id}/events` | a stream (B3d-004) | none |
- Impact: each is small alone; together a single account can make the owner's accounts, worker pool, database and Redis do work the credit system never prices. The credit gate bounds the paid actions only.
- Recommended fix: add a default floor, then scoped buckets, all per user, in `REST_FRAMEWORK` and `.env.example`: `DEFAULT_THROTTLE_CLASSES = ["rest_framework.throttling.UserRateThrottle"]` with `user` 600/min; `run_stop` 20/hour on cancel, `lesson_retry` 20/hour, `lesson_repair` 10/hour (and a per-learner daily cap of repairs), `lesson_restore` 30/hour with at most 10 kept versions (B1g-029), `lesson_delete` 30/hour, `attempt_write` 120/min on the answer save and the submit, `lesson_list` 120/min and `page_size` ≤ 50. Tests: one per scope (the N+1th call is a 429), and a guard test that every `APIView` in `lessons.views` either names a throttle scope or is on an explicit allow-list with the reason.
- Fix size: S
- Related: B1g-005, B1g-029, B1g-030, B3d-001, B3d-002, B3d-004; the product brief's early warning 6

### Low

### B3d-006 — Raw provider error text, sandbox stderr and internal step names reach the learner through the event stream and the run and lesson error fields
- Severity: Low (extends B1a-008, which is Medium for the stored error; this adds the stream and the sandbox tail)
- Confidence: Confirmed (in-process, `B3d/learner_visible_errors_probe.out`, with a canary string in place of a real provider message)
- Category: security (information) / privacy
- Where: `backend/llm_registry/gateway.py:123-127,182,194` (the `reason` of a `fallback_model` event is `call.errors[-1]`: the provider's exception text, or `invalid output: …` with the validator's problem; a `retrying` event carries only the exception's type name), `backend/lessons/events.py:73-75` (`RunEventTranslator` forwards it), `backend/lessons/runner.py:31-48` (`FailureMessage`), `backend/graph/sandbox.py:75-76,90` (`SandboxError` carries the install path and the last 1,500 characters of stderr), `backend/lessons/services.py:239-241` (`LessonNotConfigured` names the node key), `serializers.py:405` (`RunSerializer.error`) and `:267` (`LessonDetailSerializer.error`)
- Evidence (probe output, trimmed):
  ```
  1. Every AI model for the step 'diagnostic.generate' failed. Check the model registry in the admin and the API keys, then press Retry.
     Details: Every model for diagnostic.generate failed: groq/gpt-oss-120b: RateLimitError: CANARY-provider-text: … organization org_CANARY123 …
  2. event: model / data: {"node": …, "model": "gemini/flash", "kind": "fallback", "reason": "groq/gpt-oss-120b: RateLimitError: CANARY-provider-text …"}
  3. The code sandbox could not run: render-check.mjs failed: Error: ENOENT /app/sandbox/dist/runtime.js …
  ```
  `REDACTOR` masks key-shaped strings and the values of `*_API_KEY`-style variables only; it does not touch quota figures, tier names, model labels, organisation ids or file paths. Provider 429 and quota messages normally name the model, the service tier and the limit figures ([Groq rate limits](https://console.groq.com/docs/rate-limits) describe per-organisation limits and the error wording); whether the live message includes an organisation id was not verified in this run (no live call was allowed).
- Impact: any learner can read, in the browser's EventStream tab or in `GET /lessons/{id}`, which model and provider the owner uses and on which tier, the quota figures, internal step names and server paths. No secret key is exposed. It also tells a learner what a flood of requests would do to the quota.
- Recommended fix: the stream and the stored text carry codes, not exceptions. `RunEventTranslator` emits `reason` as one of `rate_limited`, `invalid_output`, `provider_error`, `timeout`; `FailureMessage` returns fixed learner text and the detail goes to a console-only column (`GraphRun.error_detail`); `SandboxError` and `LessonNotConfigured` keep paths and node keys for the log and the console. Tests: `tests/lessons/test_events.py` (a canary in `reason` never appears in the translated event), `tests/lessons/test_runner.py::TestFailureMessage` (the canary is absent from `Lesson.error` and the `error` event; present in the detail column).
- Fix size: S
- Related: B1a-008, B1g-026, B3d-007

### B3d-007 — A rejected draft Quick check streams the text of its correct answer to the learner who is about to take it
- Severity: Low
- Confidence: Confirmed for the message (in-process, probe item 4); Suspected that the served quiz keeps the question (needs a run with a retry)
- Category: security (answer leak)
- Where: `backend/graph/validators/diagnostic.py:56-58` (`_independence`), `backend/graph/nodes/base.py:155` (`ctx.events({"type": "attempt", …, "reason": problems[0]})`), `backend/lessons/events.py:62-69`; the same stream carries the alignment judge's first fix, `backend/graph/nodes/author.py:346-349`, written by a model about the lesson and its test
- Evidence: `Question q2 reveals the answer to q1 ("photosynthesis"); questions must be independent.` is the first problem of the draft, sent as `{"node": …, "status": "retrying", "reason": "<that text>"}` while the learner's page is still on the build screen. The judge's `problem` text can name a test question and its key (B1j-007 quotes "a test question with a wrong answer" as the judge's own example).
- Impact: a learner reading the event stream can learn the correct option of one draft Quick-check question (and, when the judge flags the test, a hint about a test answer) before answering. The draft is regenerated, but a rewrite that only fixes the mentioning question keeps the answer. The harm is to their own placement (a perfect Quick check unlocks the 5-credit sheets option instead of the 10-credit lesson), and it is a clear breach of "keys appear only after the attempt". Marks are never decided by a model, so no score can be forged.
- Recommended fix: as B3d-006, never stream `problems[0]`, only a code; and have `_independence` name the question ids and not the answer text (the model gets the text in its feedback, the learner does not). Test: a canary answer in a draft never appears in any published event.
- Fix size: S
- Related: B3d-006, MK-11, B1j-007

### B3d-008 — The media route: a 500 for a non-ASCII signature, no throttle, an HMAC keyed straight with `SECRET_KEY`, and a bearer URL that cannot be revoked
- Severity: Low
- Confidence: Confirmed for the 500 (Python semantics, run in this audit: `hmac.compare_digest("abc", "é")` raises `TypeError`; the HTTP call was not made); Likely for the rest
- Category: security (hardening)
- Where: `backend/lessons/media_urls.py:25-35` (`verify`, `_signature`), `backend/lessons/views.py:783-813` (`MediaView`)
- Evidence: `return hmac.compare_digest(self._signature(asset_id, expires), str(sig))` takes the query string as `str`; the five other `compare_digest` calls in the backend encode both sides (B1g-008). `_signature` is `hmac.new(settings.SECRET_KEY.encode(), f"{asset_id}:{expires}".encode(), sha256)` with no salt, so the same key signs Django's own values, the JWT signing key is the same string (`settings.py:378`), and a default `DJANGO_SECRET_KEY` (`dev-insecure-secret-key-change-me`) would let anyone sign any asset id. The signature covers the asset and the expiry only: it names no learner and no lesson, so a URL that leaks (a shared screenshot, a proxy log) works for anyone for up to 6 hours (`MEDIA_URL_TTL_S`), and deleting the lesson is the only revocation.
- Impact: an unauthenticated request makes a logged `TypeError` and a 500 on the one route documented as "every way of failing is the same 404"; the data behind it is public-licence images, so the bearer-URL points are hardening. The path cannot be steered: the id is parsed as a UUID, the file name comes from the database, only PNG, JPEG, GIF and WebP are stored (sniffed from the bytes, `graph/media/downloader.py`), and the response is `nosniff` and `private`.
- Recommended fix: `hmac.compare_digest(expected.encode(), str(sig).encode())`; derive the key with `django.utils.crypto.salted_hmac("lessons.media-url", …)` (or `TimestampSigner(salt=…)`) so it is not the raw secret; add a scoped throttle (600/min per address) for the route; shorten `MEDIA_URL_TTL_S` to 1 hour and let the viewer re-fetch the document when a load fails. Tests: `test_media_urls.py` with a `"é" * 64` signature, a view test expecting 404, and a test that a signature made with the raw `SECRET_KEY` is refused.
- Fix size: S
- Related: B1g-008, B1g-033, B2g-005; the deploy checks for a non-default `DJANGO_SECRET_KEY` (B3a)

### B3d-009 — The recommended-lesson discount can be unlocked by an empty attempt and reused for ever
- Severity: Low
- Confidence: Confirmed by reading (extends B2g-002, which proved the reuse)
- Category: security (money, small) / spec-mismatch
- Where: `backend/lessons/origins.py:50-61` (`_recommendation`), `backend/lessons/services.py:149-189`
- Evidence: the attempt must be the caller's, `GRADED`, and list the topic; nothing checks `all_blank`, and nothing marks the attempt as used. A learner who opens attempt 1 (free) and submits it with every answer blank gets a graded card (0 marks) whose `topics_to_revisit` lists the concepts that lost marks, which is every concept. The follow-up offer deliberately excludes such an attempt ("it gets no offer, so an empty submit cannot collect lessons", `docs/reference/api.md:164`); the discount does not.
- Impact: 1 credit off every later lesson on any topic (`lesson.create` 2 + 7 instead of 3 + 7, or 9 instead of 10), unlocked at no cost. About ₹2 a lesson; also tags unrelated lessons `origin: recommendation`.
- Recommended fix: B2g-002's fix (the request's topic must equal the recommended topic, one lesson per attempt and topic), plus `.exclude(all_blank=True)` in `_recommendation`'s query. Test: an all-blank attempt is refused with the same `NOT_YOURS` message.
- Fix size: S
- Related: B2g-002, PR-04, BD-03

### Info

### B3d-010 — Decision to revisit: follow-up lessons cost 5 or 7 credits from any ready lesson, with no result needed, and can be chained
- Severity: Info
- Confidence: Confirmed (code and `docs/reference/api.md:105`, which says "made from a ready lesson of the caller's, once for each level")
- Category: design
- Where: `backend/lessons/followups.py:76-121` (`FollowupService.create` checks the stage, `sheets_only` and "exists", not the attempt's offer), `backend/lessons/offers.py` (the offer rule decides only what the screen shows)
- Note: a learner can ask for a Foundation lesson (a full Beginner lesson, 5 credits) or an Advanced lesson (a full Expert lesson, 7) from any ready lesson without ever failing or excelling at the test, and each follow-up is itself a ready lesson that can have its own, so a self-rated lesson (10) can be undercut by 30 to 50% after the first one. The "only when the result contradicts the level" rule exists only in the offer. This is documented behaviour, so it is not a bug. If the prices are meant as discounts for a result, the check is one query in `FollowupService.create` (a graded attempt of the parent whose stored `followup.kind` equals the level).
- Related: PR-11, BD-03, BD-06

### B3d-011 — Pointers for other slices: learner-controlled text that reaches prompts, and every stored field F3 must render as text
- Severity: Info
- Confidence: Confirmed (reading)
- Category: security (cross-slice)
- For B3g: learner text enters prompts without delimiters or escaping: `topic` (≤ 200) and `user_context` (≤ 1000) through `Prompt.topic_text` (`graph/prompts/base.py:58-60`), the profile's `notes` and `goal` through `Prompt.learner_text`, and the repair `message` and `stack` (≤ 2,000 and 8,000) through `RuntimeRepairPrompt`. A hostile topic can steer generated content, questions and answer keys for that learner's own lesson; marks are computed in code (MCQ, MSQ, numerical), so injection cannot raise a score. Nothing in this app shows one learner's lesson to another, so the injected content stays in the owner's own sandbox.
- For F3 and B3f (the only cross-user path is learner to staff): fields that hold learner- or model-written text and are returned by this API: `Lesson.topic`, `title`, `user_context`, `assessment.known_concepts/gaps/start_point`, `prerequisites_to_cover`, `warnings`, `error`; `pages` (Markdown), sheet `content`, test `question`/`options`/`starter_code`, score-card `feedback`/`solution`/`topics_to_revisit`, `revisit_links.heading`; `LessonVersion.reason` (the learner's own repair message, truncated to 300); SSE `warning.message`, `model.reason`, `error.message`; media `alt`, `caption`, `attribution` (from Wikimedia and Openverse). `source_url` is returned but the sandbox's `Figure` does not render it as a link (`sandbox/src/scope/figure.tsx`). The staff console shows run timelines and rejected outputs (B3f must check that a learner's topic and a model's output are escaped there).
- Fix size: –

### B3d-012 — Retention: LangGraph checkpoints of a finished lesson are kept until the lesson is deleted
- Severity: Info
- Confidence: Confirmed (`delete_thread` is called only from `LessonErasure`)
- Category: privacy
- Where: `backend/lessons/erasure.py:25-48`, `backend/lessons/checkpoints.py`
- Note: every checkpoint of a lesson's thread keeps the full graph state (topic, the learner's Quick-check answers, the model's output) for as long as the lesson exists; erasure of the lesson or the account removes them, a purge of stale checkpoints does not exist. For school-age learners a pruning step to the last checkpoint once a lesson is `ready` (a Retry never needs the older ones) would cut the stored copies and the table size. Not needed for launch if the privacy page says lessons are kept until deleted. Also noted: `ModelCall.message` (rejected outputs) has its own purge (`REJECTED_OUTPUT_RETENTION_DAYS`), outside this slice.

## 5. Existing findings: my verdict from the attacker's side

| Finding | Verdict here |
|---|---|
| B1g-001 (stage write unconditional) | Confirmed in kind, and the stage-overwrite is not even needed for the exploit: a Stop after the `READY` write is enough. Raised to High as **B3d-001**. |
| B1g-002 (Delete does not stop the worker) | Confirmed. Security view: the "deleted" lesson's quiz answers and text can be written back into the checkpoint tables after the erase, which breaks RT-04 for a learner who deletes in order to erase; and Delete is the cheaper form of the free burn in **B3d-003**. Stays Medium. |
| B1g-003 (Retry has no lock) | Confirmed from the attacker's side: K parallel Retry requests on one failed lesson make K runs on one hold (the run lock is per run); they are limited by the 4 worker slots, so duplicated model spend is up to about 4 times the remaining work for one 10-credit hold. Stays Medium; the throttle in **B3d-005** and the lock together close it. |
| B1g-004 (admin delete skips erasure) | Staff-only; Low stands. |
| B1g-008 (media 500) | Confirmed; folded into **B3d-008**. |
| B1g-009 (huge integer) | The `1e999` half is refuted by B2g (clean 400); the 400-digit half is what makes **B3d-002** repeatable, so its severity should be read with that finding. |
| B1g-017 (SSE cap) | Raised to Medium as **B3d-004** (shared Redis, no cost to the attacker). |
| B1g-028 (numeric regex) | Confirmed and measured here; the attack is repeatable, so **B3d-002** is High. |
| B1g-029 (restore unthrottled) | Confirmed; part of **B3d-005**; the storage cost is to the owner's database only. |
| B1g-030 (repair counter spent when the queue is down) | An attacker cannot use it against anyone but themselves; stays Low. |
| B1i-001 (numerical reader reads the first number) | No marks-forging gain for an attacker who does not know the key: only the first number counts, so a list `3, 4, 5` earns nothing unless the first is right, and there is no way to submit two answers. The risk is wrong marks for honest learners, not an exploit. The regex shape is the security issue (B3d-002). |
| B1j-007 (a review fix that keeps the old key) | Not reachable by a learner; an integrity bug in generation. |
| B2g-001 (an answer stored while the queue is down cannot be resumed) | Not exploitable for gain; a self-inflicted loss only. |
| B2g-002 (recommended discount reusable) | Confirmed and widened (**B3d-009**). |
| B2g-006, B2g-008 (a paused Basics check holds 7 credits) | A learner can lock only their own credits (14 of 30 with two abandoned Quick checks); Delete releases them. No cross-user effect. |
| F2b-002 (the sandbox bridge accepts unbounded numbers) | Self-inflicted only: the lesson code runs in the owner's own opaque-origin iframe and nothing here shares a lesson between learners. |
| F2b-005 (any iframe error starts a repair) | Confirmed from the server side: `POST /repair` always accepts a body that traces to a real page, uncharged; each lesson allows two, so the repair cap is the only brake (see **B3d-005**). |

## 6. What's good

Things a fix must not break:

- **Ownership by construction.** `Lesson.objects.owned_by` and `GraphRun.objects.owned_by` start every query; nested ids add `lesson=lesson`; non-UUID ids are 404 (`parse_id`); the origin checks return one identical refusal for a missing, another learner's and an ungraded attempt, so ids cannot be probed (`origins.py:27-28`).
- **Answers only after the attempt.** `Quiz.public_questions` (id, band, question, options), `AttemptQuestions.one` (an allow-list on top of `public_question`), no `result` and no questions in `TestSubmissionSerializer` while an attempt is open, `QuizReview` needs the attempt; the SSE `awaiting_input` event carries only `{kind, quiz_id}`; no test question or key is fed to the sheet writers (their context is the topic, the profile, the plan and the pages: `graph/nodes/diagnose.py` `LoadContext`, `graph/sheets.py`, `graph/prompts/study.py`); the lesson document ships an empty `final_test`.
- **Forward-only is a database rule**: `select_for_update` on the attempt, a saved answer (even a blank) locks its question, `submit` keeps saved answers over new ones, `seal()` is a conditional update, one open attempt per lesson is a partial unique index, one Quick-check attempt per quiz is a `OneToOneField`. B2g proved two saves, two submits and two starts at once each make one winner.
- **Marks are code, not a model.** MCQ, MSQ (any wrong option is 0), numerical and the Quick check are graded deterministically in the request (bool is never a valid index, the Quick check needs exactly the quiz's ids), so prompt injection cannot move a score.
- **Idempotency is scoped** by user id, endpoint (with the lesson id where there is one) and body, with an atomic claim and a replay marker.
- **Media**: HMAC over the asset and the expiry with `compare_digest`, `exp` checked, a UUID id, a DB-held file name, magic-byte typing, `nosniff`, `Cache-Control: private`.
- **JSON bodies are capped** at 2.5 MB because DRF 3.18's `_parse` reads `request.body` (`B3d/body_cap_probe.out`: 1 MB parses, 5 MB raises `RequestDataTooBig`).
- **No raw SQL, `extra()`, pickle, `eval`, `subprocess` or `mark_safe`** in `backend/lessons` (`grep` in section 9); `format_html` in the admin escapes the error text.
- **Money paths take the lesson lock first** (`choose`, `request_extra`, `submit`, `start`, `followups`, `repair`, `restore`), and every refusal happens before a row exists.

## 7. Probes to run when the stack is free

All files are in `docs/audit/2026-11-21/B3d/`. None of them touches anything but this machine. Proof code runs in a throwaway worktree (rules §1); the HTTP probes read credentials from the environment and never print them.

| # | Finding | What | Exact commands | Needs |
|---|---|---|---|---|
| P1 | B3d-001, B3d-002 | `test_b3d_proofs.py`: a Stop after the sheet is saved keeps the sheet and tells the gate `cancelled`; the same for a retake; a quantitative attempt with two slow answers and a 400-digit integer fails every submit after about 8 s and stays open | `git worktree add ../socra-proof-B3d audit-baseline-2026-11-21`; append the part of `B3d/test_b3d_proofs.py` below the marker to `../socra-proof-B3d/tests/lessons/test_runner.py` (the header of the file gives the one-line command); `cd ../socra-proof-B3d && PYTEST_WORKERS=4 pytest tests/lessons/test_runner.py -k B3D -s`; remove the worktree afterwards | the isolated `db-test` and `redis` project B2g used (`socra-b2g`), no worker, no frontend |
| P2 | B3d-001 | `probe_cancel_race_http.py`: win rate of a Stop timed 0 to 200 ms after `persist_lesson` starts, with Retry loops | `PERSONA_EMAIL=… PERSONA_PASSWORD=… backend/.venv/bin/python docs/audit/2026-11-21/B3d/probe_cancel_race_http.py --base http://localhost:<frontend port> --rounds 12` (mock mode; persona with ≥ 10 credits) | `make audit-up MODE=mock` |
| P3 | B3d-004 | `probe_sse_connections.py`: 200 streams on one run that never ends; read Redis `connected_clients` and `GET /api/health` meanwhile | `docker compose stop worker`; `PERSONA_EMAIL=… PERSONA_PASSWORD=… backend/.venv/bin/python docs/audit/2026-11-21/B3d/probe_sse_connections.py --base http://localhost:<port> --connections 200 --hold 20`; `docker compose exec redis redis-cli info clients`; `docker compose start worker` | the mock stack |
| P4 | B3d-008 | the media 500 | `curl -s -o /dev/null -w "%{http_code}\n" "http://localhost:<backend port>/api/media/00000000-0000-0000-0000-000000000000?exp=9999999999&sig=%C3%A9"` (500 now, 404 after the fix) | the mock stack |
| P5 | B3d-006, B3d-007 | the stream on a failing layer | with the fake LLM's `/_control/fail` set to 429 on the first layer, `curl -N -H 'Accept: text/event-stream' --cookie … http://localhost:<port>/api/runs/<run>/events`; the `model` event's `reason` carries the provider text (canary-checked in-process already) | the mock stack, failure injection |
| P6 | B3d-002 | the request half over HTTP | as P1's third test, or: a persona, a quantitative lesson, `PUT` the two slow answers and the big integer, then `time curl -X POST …/submit` three times and `curl /api/health` from a second shell while it runs | the mock stack |

Already run in this audit (no stack needed): `numeric_stall_chain_inprocess.py` (7.8 s per grading, twice), `gil_heartbeat_probe.py` (3.9 s heartbeat gap), `body_cap_probe.py` (2.5 MB cap holds), `learner_visible_errors_probe.py` (the four channels in B3d-006 and B3d-007), each with its `.out` file.

## 8. Coverage ledger

**Reviewed** (read completely, in this run):

| Unit | Status |
|---|---|
| `backend/lessons/views.py`, `urls.py` (27 URL patterns, every view) | reviewed |
| `services.py` (`LessonService`, `QuizService`, `MaterialService`, `CodeService`, `RunDispatcher`) | reviewed |
| `attempts.py`, `gradable.py`, `bank.py`, `offers.py`, `outcome.py` | reviewed |
| `serializers.py` (every request and response serializer) | reviewed |
| `models.py`, `stages.py`, `subjects.py` | reviewed |
| `idempotency.py`, `media_urls.py`, `events.py`, `document.py` | reviewed |
| `followups.py`, `origins.py`, `sheet_requests.py`, `errors.py` | reviewed |
| `metering.py`, `runner.py`, `tasks.py`, `effects.py`, `stop_point.py`, `activity.py` (read for context, as the scope said) | reviewed |
| `erasure.py`, `checkpoints.py`, `signals.py`, `concept_links.py`, `admin.py`, `apps.py` | reviewed |
| `stranded.py`, `reports.py`, `concept_backfill.py`, `submissions_cleanup.py`, `first_sets.py` | reviewed (operator or migration code; nothing reachable from the API) |
| `renames.py` | partial: first 40 lines (a data-migration helper, no API path) |
| `management/commands/{stranded_threads,backfill_concept_index,setup_checkpointer}.py` | reviewed |
| `management/commands/flow.py` | partial: header and user lookup read, the rest skimmed (operator CLI; B1g-032) |
| `migrations/0001`–`0022` | not reviewed: no security rule lives in them; B1g-024 covers the squash |
| Outside the folder, read because a finding needed it | `graph/questions/{types,base}.py`, `graph/grading.py`, `graph/validators/diagnostic.py` and `base.py`, `graph/nodes/{base,build,author,repair,bank,sheets,authoring_media}.py`, `graph/repair.py`, `graph/media/downloader.py`, `graph/sandbox.py`, `graph/prompts/base.py`, `llm_registry/{gateway,redaction}.py`, `credits/gate.py`, `accounts/authentication.py`, `core/exceptions.py`, `config/settings.py`, `frontend/app/api/[...path]/route.ts`, `sandbox/src/scope/figure.tsx` (each only for the lines the finding cites) |

**Business rules and checks, each with its verdict:** ownership on all 27 routes and every nested id (no gap); key and answer leakage in every serializer and the four SSE event kinds (none through a serializer; the stream leak is B3d-007); forward-only enforcement (holds); idempotency scoping across users (holds); signed media expiry, scope and path (no traversal; B3d-008); repair and restore throttling and cost (B3d-005); sheets (no leak; `reveal` by design); follow-ups (B3d-010); rate limits on creation (30/h; bypassable by recycling credits, B3d-001, B3d-003); mass assignment (none); errors that leak internals (B3d-006); CSRF on unsafe cookie requests (enforced by the auth class). **Not reviewed:** a live HTTP check of any route (no stack); the Next.js proxy and `proxy.ts` (B3a); the frontend renderers (F3); the generated-code sandbox (B3g); the quizzes app, which reuses `AnswerCleaner`, `IdempotentRequest` and the run machinery (B3e).

## 9. Commands run (no secret output)

- `git rev-parse HEAD`, `git rev-parse 'audit-baseline-2026-11-21^{commit}'`, `git diff --stat audit-baseline-2026-11-21 HEAD -- backend`, `git status --short`
- `grep` and `sed -n` over `backend/lessons/**`, `backend/graph/**`, `backend/llm_registry/**`, `backend/credits/gate.py`, `backend/config/settings.py`, `docker-compose.yml`; `grep -n "raw(\|\.extra(\|cursor()\|execute(\|pickle\|subprocess\|eval(\|exec(\|os.system\|yaml.load\|mark_safe\|format_html" backend/lessons/*.py backend/lessons/management/commands/*.py` (only the escaped `format_html` in the admin)
- `backend/.venv/bin/python -I` (from `/tmp`) over `B3d/body_cap_probe.py`, `B3d/numeric_stall_chain_inprocess.py`, `B3d/gil_heartbeat_probe.py`, `B3d/learner_visible_errors_probe.py`, each importing the backend's own classes with `DJANGO_SETTINGS_MODULE=config.settings` (no query was sent: nothing reads the database), and `python3 -I` for the regex timings and `hmac.compare_digest`
- one web search for the wording of provider rate-limit errors (query without any project data); a page fetch for a literal example was refused by the permission system and not retried, so the organisation-id detail in B3d-006 is marked unverified
- No Docker, browser, live LLM call or secret read; `.env` and `personas.local` were not opened.

## 10. For B4/D1 (deployment items)

1. **One uvicorn process, no `--workers`** (`docker-compose.yml:115-117`; the `Dockerfile` CMD adds `--reload`): a stall of one request is a stall of the API (B3d-002). Run several workers, a request time limit and `--limit-concurrency` in production.
2. **Edge limits**: a request body cap at the edge (`client_max_body_size 2m`; the Next route handler buffers the whole body with `request.arrayBuffer()` before forwarding, `frontend/app/api/[...path]/route.ts:55`, and only Django's 2.5 MB cap applies after that); for `/api/runs/*/events`: `proxy_buffering off`, a read timeout above the stream lifetime, `limit_conn` per address, and a lifetime cap; a rate zone for `/api/media/*`. Per-address throttles in Django are only as good as the edge's `X-Forwarded-For` handling (the comment in the proxy file).
3. **Redis must be private and authenticated** (`REDIS_PASSWORD` is optional and empty by default). The lessons app keeps the idempotency answers, the run lock, throttle counters and the pub/sub bus there, Django's cache backend unpickles what it reads, and Celery's broker is the same server: write access to Redis is code execution in the web process, and a publisher on `run:{id}:events` can put text in a learner's browser.
4. **Provider budgets**: credits do not bound spend (B3d-003: Stop, Delete and the final-write window return them). Set hard monthly caps and alerts at Gemini and Groq, and at the Celery level `CELERY_TASK_TIME_LIMIT` (B1g-013) so a stuck node cannot pin one of the 4 slots.
5. **Secrets**: `DJANGO_SECRET_KEY` must not be the default (`dev-insecure-secret-key-change-me`): it signs the media URLs and the JWTs (B3d-008).
6. **Media storage**: the web process serves files the worker writes (B1g-033); the signed URL assumes a shared volume or an object-store redirect.
7. **Error monitoring**: the unauthenticated media 500 and the `OverflowError` 500 (B3d-002) would flood an alert channel; fix them rather than silencing them.

## Probe results (run by the B3f agent, 2026-11-26, mock stack; outputs in `docs/audit/2026-11-21/B3d/`)

P1 ran in a throwaway worktree from the tag (the proofs appended to `tests/lessons/test_runner.py`) on an isolated in-memory Postgres and Redis on their own Docker network; P2 to P5 ran over HTTP against the audit backend on `127.0.0.1:7210` (the frontend was not started, so `--base` is the backend; personas `monthly`, `pro-plus`, `hindi`). Where a probe stops or restarts the worker, it was started again afterwards.

| # | Finding | Result | Evidence (trimmed) |
|---|---|---|---|
| P1 | B3d-001, B3d-002 | **Confirmed** (`p1_proofs_run.out`, `3 passed`) | `B3D 001 run: cancelled \| sheets kept: ['revision_sheet'] \| gate told: [(SHEET_GENERATE, CANCELLED)]`; `B3D 001b attempt kept: True \| gate told: [(TEST_RETAKE, CANCELLED)]`; `B3D 002 submit #1: 7.2 s, then a 500`, `#2: 7.2 s`, `#3: 7.5 s` |
| P2 | B3d-001 over HTTP | **Confirmed at offset 0 ms** (`p2_cancel_race.out`) | a Stop sent the moment `persist_lesson` reports running: `cancelled stage=ready free_lesson=True`, win rate **2/2 at 0 ms**, 0/2 at 20, 40, 80, 120 and 200 ms (the mock's last step is fast, the lesson is already `done`). A real build has a longer final write, so the window is wider; the race is real and the learner-side repeat (Retry from the checkpoint) is cheap |
| P3 | B3d-004 | **Confirmed, and worse than the report says** (`p3_sse.out`, `p3_sse_clean.out`, `p3_sse_effect.out`) | one learner, worker stopped so the run never ends: `100 of 120 streams were open after 12 s`; then **every DB-backed call by another learner is `500`**: `login by another learner -> 500 in 0.04s` at t+8 s (streams held), t+18 s (client already gone) and t+48 s; `psql ... FATAL: sorry, too many clients already` (Postgres `max_connections` 100). Backend restart cleared it (`5` connections after). An earlier run of 200 streams opened 99 and left the database in the same state; Redis `connected_clients` rose only 5 -> 6 here, so the Postgres connection per stream (not Redis) is what runs out. The streams keep their database connection after the client leaves, until the run ends |
| P4 | B3d-008 | **Confirmed** (`p4_media_500.out`) | `GET /api/media/00000000-...?exp=9999999999&sig=%C3%A9` -> `500` |
| P5 | B3d-006 | **Confirmed for the lesson's error field** (`p5_stream_failing_layer.out`) | fake LLM `rate_limit` on every call: the lesson ends `failed` and its `error` reads `Every AI model for the step 'lesson.plan' failed. Check the model registry in the admin and the API keys, then press Retry. Details: Every model for lesson.plan failed: fake/fake-model: OpenAIRateLimitError: Error code: 429 - {'error': {'message': 'Rate limit reached for request...` (a step key, the words "model registry", "admin", "API keys" and the provider's text, shown to the learner). The `model` event's `reason` on the stream was not captured: the first events of the stream were node events and the probe stopped at the cap |
| P6 | B3d-002 over HTTP | **Not run** | needs a quantitative lesson with numerical questions from the fake LLM; P1's third proof covers the same code path in process (7.2 to 7.5 s then 500, three times) |

Severity decisions:
- **B3d-004: raise from Medium to High.** One ordinary signed-in learner and about 100 HTTP requests make the whole API answer 500 to everyone (login included) while the streams last, and the streams outlive the client. In production the streams last as long as the learner's open run (a lesson build takes minutes, and 30 lessons an hour are allowed), so the outage can be kept up. Mitigations to size the fix: a per-user cap of 2 to 3 streams, a stream lifetime, closing the database connection before streaming (or serving the stream from Redis only), and `max_connections` headroom. Not changed: the finding's recommended fix, only its severity.
- **B3d-001: stays High** (reproduced over HTTP at the 0 ms offset; the in-process proof shows the cause).
- **B3d-002: stays as rated**; the per-submit cost is 7.2 to 7.5 s of process time and a 500, three times in a row.
- **B3d-006: stays as rated**; the lesson error field now shows the provider text and an operator hint verbatim (fix: map to a learner message and keep the detail in `GraphRun.error` for staff).
- **Incidental, for B2g (see also the B3b addendum):** a Stop sent within about a second of `POST /lessons` leaves the lesson in `preparing_diagnostic` with a `cancelled` run and no active run (2 of 2 tries, persona `monthly`): Retry answers `409 wrong_stage`, so the learner sees an endless preparing card and can only delete it.
