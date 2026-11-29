# B2g — Backend functionality: the lessons app (services, views, attempts, follow-ups, documents, events, erasure)

## 1. Header

- **Stage:** B2, slice g (scope map §4.1 row g) · **Agent:** B2g functionality review, Sonnet 5.5, effort high
- **Baseline:** tag `audit-baseline-2026-11-21` = `c56dc680c3c238d948894a63bb2b21cc09182bcb`. Every proof and mutation ran in a throwaway git worktree made from the tag (`../socra-proof-B2g`, no `.env`, so the suite ran on code defaults like CI); the working tree was never edited.
- **Date:** 2026-11-25 · **Mode:** mock, tests only. Isolated compose project `socra-b2g` (`db-test` + `redis` only, host ports 5442 and 6392; no worker, frontend, browser or audit stack). **Live tokens / spend:** 0 / $0.00. No `LLM_TRACING`, `LANGSMITH_*` or `LANGFUSE_*` was set; tests use fake chat models, `CountingGate` and `RecordingQueue`; no real learner data.
- **Lens:** does the lessons app do what the digest rules promise (ST-*, BD-*, MK-*, LS-*, PR-*, RT-*), including the edges; would the tests that pin those rules fail if a rule broke (60 mutation spot checks); do B1g's Medium races exist (proof tests). Design and code quality are B1g's and are not repeated; security is B3d's.
- **Read first:** `B1g-lessons.md` (not duplicated; section 5 says what was verified), `B1i-graph-flow.md` B1i-001, `F2b-lessons-ui.md` F2b-001 (section 6).
- **Scratch and raw output:** `B2g/` (`test_b2g_proofs.py`, `test_b2g_runner_proof_additions.py`, `proofs-run.txt`, `mutate.py`, `mutation-results.jsonl`, `mutation-table.md`, `lessons-coverage.txt`).

## 2. Summary

The lessons app is correct on almost every rule it owns, and the tests behind those rules are real. The whole `tests/lessons` suite passes (1,158 tests, 4 workers, no `.env`; line and branch coverage of `backend/lessons` 96%, all in migrations and a few failure branches). Of 60 mutations of the rules that matter (bands, marks, offers, stage moves, locks, gate calls, ownership), 53 were caught at once, 1 hung a test (caught), and 6 survived (2 are equivalent changes, 4 are small test gaps). The money and marks edges (exactly 30% and 90%, MSQ 2/1/1/0 and 3/2/1/0, the Foundation and Advanced offer rules, "attempt 1 free", "a perfect Quick check asks nothing until the choice", the lock on a saved answer, `seal()` once) are each pinned by a test that fails when the rule is changed.

What is wrong sits at the seams where a failure path meets a stored learner action:

1. **A Quick check, Basics check or mastery choice answered while the queue is down can never be resumed (B2g-001, Medium, proven).** The answer is stored, the dispatch fails, the lesson is marked failed, and Retry resumes the thread with a bare `True`, so it fails again with `DoesNotExist` (or `Unknown choice True`) every time; the answer cannot be sent again (`409`). The learner loses the lesson and the 3 credits of the Quick check, and the 503 told them "Nothing was lost: try again in a moment".
2. **B1g's four races and its erasure gap exist (section 5).** Proven: two Retry requests make two runs (B1g-003); a Stop racing the worker overwrites a finished lesson with `failed`, and the worker overwrites a stopped lesson with `ready` (B1g-001); deleting a lesson mid-build leaves the worker running three more nodes, then crashing, with the checkpoints written again after the erase (B1g-002); the admin delete leaves the lesson's model-call rows (B1g-004); the numeric regex is quadratic (B1g-028: 6,000 characters take 1.3 s). One B1g claim is wrong: `1e999` as an answer is a clean `400`, not a `500` (section 5).
3. The recommended-lesson discount works for any topic and any number of times from one attempt (B2g-002, Low), and the API labels follow-up lessons in a way the schema does not describe (B2g-003, Low; the backend half of F2b-001).
4. A few money-adjacent branches have no test: the release of a reserve when the lesson rows cannot be created (a mutation that removes it survives), and the three places that swallow a failing gate (B2g-004, Low).

Not wrong, and checked end to end: every lesson route is owned (another learner's lesson, run, attempt or quiz is a `404`); the Quick check and the open attempt never carry answer keys; two submits, two answer saves, two quiz submits, two choices, two sheet requests and two retake starts at once all make exactly one thing (new proofs for the locks B1g said had no thread test); signed media is HMAC-bound with only PNG, JPEG, GIF and WebP stored.

| Severity | Count |
|---|---|
| Critical | 0 |
| High | 0 |
| Medium | 1 (B2g-001) |
| Low | 5 (B2g-002 to B2g-006) |
| Info | 3 (B2g-007 to B2g-009) |

B1g findings confirmed by proof (no new IDs, see section 5): B1g-001, -002, -003, -004, -008, -009, -028. B1i-001 is confirmed end to end through the attempt service (P11).

## 3. Spec-compliance table

Rules of the digest that the lessons app owns or calls. Verdict: OK (right, and a test fails when it breaks), WRONG, PARTIAL, UNTESTED, CONFLICT. "M##" is a mutation of that rule (`B2g/mutation-table.md`); "P##" is a proof (`B2g/proofs-run.txt`).

| Rule | Verdict | Evidence | Finding |
|---|---|---|---|
| PR-02 self-rated lesson: 10 at once, held at start, committed at ready | OK | `LessonService.size_of` sends `covers: all` for every entry but the Quick check; M54 (always `diagnostic`) caught | |
| PR-03 perfect Quick check: nothing asked at serve; choice asks Expert 7 or both sheets 2 | OK | M16 (charge at submit) and M53 (sheets count) caught | |
| PR-04 recommended lesson 9 (2 + 7) | PARTIAL | the price rule is slice a's; here the origin is verified (own, graded attempt, topic among the revisit topics: M27, M48 caught) but the lesson's topic is the request's own, and one attempt can be reused without end (P4) | B2g-002 |
| PR-05 lesson from a quiz result 9 | OK | `entry=quiz_result` passes `origin` to the gate; `quizzes/test_views.py:555-561` | |
| PR-06 attempt 1 free, every retake 2 | OK | M15 (`number <= 2`) and M32 (number always 1) caught; two retake starts at once ask the gate once (P8d) | |
| PR-09/PR-10/PR-12 sheets: asked per request with count and grounding; a sheet is never made twice | OK | M26 caught; two requests at once make one run (P8c) | |
| PR-11 follow-up Foundation 5, Advanced 7 | OK | `FollowupService.size_of`; M55 (`covers` not `all`) caught | |
| ST-01 every charge has a key; a double click never charges twice | PARTIAL | gate keys are fresh per request; the browser never sends `Idempotency-Key` for lessons, so a double submit of `POST /lessons` makes two lessons and two holds (known: F2a-003, B2a-011; not repeated) | F2a-003, B2a-011 |
| ST-02 to ST-04 completion points, abandoning, pauses | OK (lessons side) | the lessons side only asks the gate at the right place (M16, M54, M55); the settle is slice a's | |
| ST-05 failure, Stop and delete release the hold | PARTIAL | the release calls are pinned (M57 delete, M58 Stop, M59 unreachable queue all caught); the release when the rows of a new lesson cannot be made is not (M60 survived); Stop and delete race the worker (B1g-001/-002 confirmed) | B2g-004; B1g-001, B1g-002 |
| ST-06 Retry is a resume, never charged twice | PARTIAL | M56 (Retry free) and M39/M40 (stage and active-run checks) caught; two Retry requests at once make two runs (P1); an answered check whose dispatch failed can never be resumed (Q1, Q2) | B2g-001; B1g-003 |
| ST-07 a repeat while held returns the same authorization; one open reserve per subject | OK | follow-up, retake start, quiz submit, choice and sheet request all lock the lesson (or attempt) row: P8, P8b, P8c, P8d (Retry is the exception above) | |
| BD-01 bands from whole marks: `< 30%` Fail, `> 90%` Excellent, both edges Normal | OK | M01 (`>=`) and M02 (`<=`) caught; M21 (lesson snapshot ignored) caught | |
| BD-02 Quick check routing | OK | M22 (`<` for `<=` 2) caught | |
| BD-03 Foundation: every Fail until passed once; not for low raters; all-blank gets nothing | OK | M06, M07, M09, M10, M34, M35 caught; the spec's pseudocode and `FollowupPolicy` read line by line agree | |
| BD-04 Advanced: any attempt > 90%, not for high raters | OK | M08 caught | |
| BD-05 rater categories (low <= 1.5, high >= 4.5, level stands in) | OK | M18 caught | |
| BD-06 one follow-up per level; a concurrent double request makes one | OK | M24, M25, M49 caught; the real-thread test in `test_followups.py` | |
| BD-07 names "Foundations of X" / "Advanced X", " (2)" on a clash, no stacking | OK | M17, M38 caught | |
| LV-01 stars in half steps; `true`, `0`, `5.5`, `2.3` refused | OK | `StarsField`, `StarRating.from_stars` (finite check); `test_views.py` | |
| MK-01 integer marks, no negative marking, percent from marks | OK | `Score`, `ScoreBand.of` (ints only); the displayed percent rounding is not pinned (M33 survived) | B2g-005 |
| MK-04 MSQ partial credit 2/1/1/0 and 3/2/1/0 | OK | M03 (`>` for `>=`) and M04 (any wrong is not zero) caught | |
| MK-05 numerical: absolute inclusive tolerance, "a trailing unit is fine" | PARTIAL | tolerance bound pinned (M05 caught); a hedged answer such as `4, 11` against key `4` earns full marks through the attempt service (P11, B1i-001 confirmed end to end); a 400-digit integer makes the attempt impossible to submit (P6); the regex is quadratic (P7) | B1i-001, B1g-009, B1g-028 |
| MK-09 forward-only: an answered question is locked; `seal()` is the only exit; one open attempt | OK | M12 (lock) and M14 (`seal` conditional) caught; M20 (unknown ids) caught; two saves of one question and two submits at once give one winner (P8, P8b) | |
| MK-10 blank answer is 0; all-blank is stored, flagged, not activity | OK | M13, M36, M51 caught | |
| MK-11 the Quick check and the open attempt carry no key or explanation | OK | M30 (`correct_index` made public) and M47 (review before attempt) caught | |
| LS-05 signed media URL (HMAC, 6 h) | PARTIAL | tamper, expiry, wrong secret, missing file all `404`; a signature with a non-ASCII character raises `TypeError` (a `500`, P10); the exact expiry second is not pinned (M19 survived); nosniff is set by Django's `SecurityMiddleware` as well (M44 equivalent) | B1g-008; B2g-005 |
| RT-04 erasure: lessons through `LessonService` | PARTIAL | `AccountErasure` deletes each lesson through the service (OK); a build in flight can re-create what was erased (B1g-002, P-delete) | B1g-002 |
| RT-05 deleting a lesson removes checkpoints and model calls | PARTIAL | M23 (erase removed) caught; the admin delete leaves the model-call rows (P12); a worker in flight writes after the erase | B1g-004, B1g-002 |
| RL-01 `lesson_create` and `test_attempt` throttles | OK | tests for lesson create, follow-up and attempt start (`429` on the third) | |
| RL-03 `Idempotency-Key`: replay, in-flight `409` | PARTIAL | server side works and is tested; the claim lasts 60 s (B2a-011); the browser sends no key | B2a-011, F2a-003 |
| SSE `GET /runs/{id}/events`: subscribe before the snapshot, finished run ends at once, owner only | OK | `test_events.py` (async, real Redis), `test_views.py` (`404` for another learner); M52 (paused run never ends the stream) hung a test, which is a detection but not a clean failure | B2g-005 |
| Stage table (a finished lesson never goes back; a failed one can resume) | OK | M11 (`ready` may move) caught | B1g-001 for the race |

## 4. Findings

### B2g-001 — An answer stored while the queue is down can never be resumed: Retry feeds the thread `True`, and the lesson stays failed for good
- Severity: Medium
- Confidence: Confirmed (proof Q1 for the Quick check, Q2 for the mastery choice; the Basics check takes the same path by reading)
- Category: correctness
- Where: `backend/lessons/services.py:79-87` (`RunDispatcher.dispatch`), `:321-352` (`QuizService.submit`), `:439-465` (`MaterialService.choose`), `:244-263` (`LessonService.retry`); `backend/lessons/stop_point.py:54-63` (`StopPoint.of`); `backend/lessons/runner.py:208-216` (`FlowRunner._input`)
- Evidence:
  ```python
  # StopPoint.of: the answer is carried only after a Stop (status CANCELLED)
  if last is None or last.status != GraphRun.Status.CANCELLED or self.KEY not in last.payload:
      return None, {}
  # FlowRunner._input: a thread waiting at its question is resumed with the run's `resume`, else True
  return Command(resume=run.payload.get("resume", True))
  ```
  Proof Q1 (`B2g/test_b2g_runner_proof_additions.py`): serve a Quick check with the scripted runner, answer it with `QuizService(queue=DownQueue())` (the queue raises `QueueUnavailable`), then `retry()` with the queue back and run it:
  ```
  B2G Q1 after the 503: stage failed | attempt stored: True
  B2G Q1 retry payload keys: []
  B2G Q1 retry run: failed | Something went wrong while building the lesson (DoesNotExist). Press Retry. | lesson: failed
  ```
  Proof Q2: a perfect Quick check, then `choose("lesson")` with the queue down, then Retry: the failed run's payload is `{'resume': {'choice': 'lesson'}}`, the retry's payload is empty, and the run fails in `await_choice` with `ValueError: Unknown choice True`.
- Impact: the answer is stored before the dispatch (`QuizAttempt` is created in the same transaction as the run), so when the queue is unreachable the learner gets `503 queue_unavailable` ("Nothing was lost: try again in a moment"), the lesson is marked failed, and nothing they can do works: answering again is `409 already_attempted` or `wrong_stage`, and Retry re-runs the thread without the answer (`resume=True` is not an attempt id, so `grade_diagnostic` looks up a `QuizAttempt` that does not exist; it is not a valid choice either). The doc comment of `StopPoint` says Retry "hands the retry run the answer the stopped run was about to give", but only for a Stop. The 3 credits of the Quick check were committed at serve and are lost with the lesson; the 7 held at the answer is released each time (no further loss). The same happens whenever the worker fails before it feeds the answer to the thread (a database blip at `FlowRunner._stream`, for example), not only for a broker outage. It needs a broker or database fault, so it is Medium and not High; if outages are expected to be common it is High, because a Quick check is the entry to every lesson.
- Recommended fix: carry the answer on any run that ended without feeding it. In `StopPoint.of`, drop the `last.status != CANCELLED` test for the part that returns `{"resume": …, "resume_for": …}` (keep the stage restore for a Stop only): `FlowRunner._input` already ignores a `resume` whose `resume_for` is not the question the thread waits at, and ignores `resume` when the thread is no longer at an interrupt, so carrying it is safe. Tests: `tests/lessons/test_services.py::TestRetry` (three cases: diagnostic, prerequisite, choice; answer stored, dispatch fails, `retry()` payload carries `resume` and `resume_for`), and an end-to-end case in `tests/lessons/test_runner.py` that repeats Q1 and asserts the retry run ends `paused` or `succeeded` and the lesson leaves `failed`. Fail-without proof: revert the change; the retry run fails with `DoesNotExist` as above. An alternative is to make `QuizService.submit` and `MaterialService.choose` undo the stored answer when `dispatch` raises, so the learner can answer again.
- Fix size: S
- Related: ST-06 (credits-system §3); B1g-003 (Retry), B1g-012 (a crash between commit and enqueue); `docs/architecture/lesson-graph.md` line 526 (Stop, then Retry)

### B2g-002 — The recommended-lesson discount works for any topic, and for as many lessons as the learner likes from one attempt
- Severity: Low
- Confidence: Confirmed (proof P4)
- Category: spec-mismatch
- Where: `backend/lessons/origins.py:43-62` (`_recommendation`), `backend/lessons/services.py:128-189` (`create`, which keeps the request's own `topic` unless `entry` is `quiz_result`)
- Evidence: `OriginVerifier` checks that the attempt is the caller's own, graded, and that `recommended_from.topic` is one of its topics to revisit. `LessonService.create` then makes the lesson about the request's `topic`, whatever it is, and nothing marks the attempt or the topic as used:
  ```
  B2G P4 lessons made from one attempt's one revisit topic:
    [('Quantum field theory','recommendation'), ('Medieval French poetry','recommendation'), ('Sorting','recommendation')]
    gate asked: [('recommendation','lesson.create') x3]
  ```
- Impact: the 1-credit discount (CS A15: 2 instead of 3 at stage one, or 9 instead of 10 self-rated) is available to anyone who has one failed attempt with one topic to revisit, for every later lesson on any topic. It is 1 credit (about ₹2) a lesson, so the harm is small, and the spec does not say whether a recommendation is one use. It also tags unrelated lessons `origin: recommendation`, which any later "from a recommendation" report would count.
- Recommended fix: a product decision first. If a recommendation should be one lesson about that topic: in `LessonService.create` (or `OriginVerifier._recommendation`) require the request's `topic` to equal `recommended_from.topic` (normalised) and refuse a second lesson with the same `recommended_from` (a partial unique constraint on `(origin, recommended_from)` for `origin = recommendation`, or a lookup under the owner's lessons). Tests: a recommendation for another topic is a `400`; a second one from the same attempt and topic is a `409`. If it is meant to be reusable, say so in CS §2.3.
- Fix size: S
- Related: PR-04, CS A15

### B2g-003 — The lesson API does not say that a lesson has no quick check: new lessons read `preparing_diagnostic`, and follow-ups carry a source the schema does not list (the backend half of F2b-001)
- Severity: Low
- Confidence: Confirmed (proof P5)
- Category: spec-mismatch (API contract)
- Where: `backend/lessons/models.py:47` (`stage` default `preparing_diagnostic`), `backend/lessons/followups.py:76-115` (`FollowupService.create` sets no stage), `backend/graph/assessment.py:97-115` (`FollowupSource.key = "followup"`, `level_source = "test_score"`), `backend/lessons/serializers.py:252-262` and `:275` (`AssessmentSerializer.source` and `level_source` use `LevelSource`, which has no `followup`)
- Evidence (P5, what `GET /lessons/{id}` returns for a Foundation follow-up the moment it is made):
  ```
  {'stage': 'preparing_diagnostic', 'route': '', 'entry': 'followup', 'origin': 'followup', 'level_source': '',
   'intent': 'lesson', 'followup_level': 'foundation', 'assessment': None, 'results': {'diagnostic': None, 'prerequisite': None}}
  assessment.source sent for a follow-up: followup | allowed by the schema enum: ['diagnostic','quiz_result','self_rating','test_score']
  ```
- Impact: this is what F2b-001 builds on. A follow-up (and a self-rated or quiz-result lesson) starts at the stage named for the Quick check, and stays there until the worker takes its first run (queue wait, which can be minutes under load); the front end then shows the Quick check's build steps (F2b-001, Medium). The API has no field that says "no quick check" (`entry` is the only hint). Once the worker has run `assess_from_source`, the same lesson says `level_source: test_score` while its `assessment.source` says `followup`, two answers to "where did the level come from", and the second is outside the published enum, so Swagger and any generated client describe the response wrongly (the hand-written `types.ts` already adds `"followup"` by hand).
- Recommended fix: (1) in `FollowupService.create` and `LessonService.create`, set the initial `stage` from the entry (`generating_lesson`, or `generating_material` for sheets, when there is no quick check): `StageTransitions.TABLE` already allows `preparing_diagnostic → generating_lesson` and the worker's first node then moves it on, so no table change is needed; (2) make `AssessmentSerializer.source` a plain `CharField` with the list of real values, or add `FOLLOWUP`/`CALIBRATION` to `LevelSource`, and make `FollowupSource.level_source` say `followup`. Tests: `tests/lessons/test_followups.py` (stage of the new lesson is not `preparing_diagnostic`), `test_views.py` (the schema lists every `source` an assessment can carry; a test that walks `AssessmentSources` and checks each `key` is in the enum).
- Fix size: S
- Related: F2b-001 (section 6), data-model.md "Stages" table (says a self-rated lesson leaves `preparing_diagnostic` "at once")

### B2g-004 — Test gap: the release of a reserve when the new lesson's rows cannot be made, and the three branches that swallow a failing gate, have no test
- Severity: Low
- Confidence: Confirmed (mutation M60 survived; coverage lines)
- Category: test-gap
- Where: `backend/lessons/services.py:165` (`with self.metering.guard(authorization), transaction.atomic():` in `LessonService.create`), `backend/lessons/metering.py:305-309` (`settle_open`), `:316-320` (`guard`'s own `except`), `:356-359` (`AuthorizationSettlement._settle`), `backend/lessons/runner.py:159-161` and `:148->151`
- Evidence: M60 removes `self.metering.guard(authorization)` from `create`, so a hold taken for a lesson whose row could not be made is no longer released at once: all 1,158 lessons tests still pass. (`AttemptService` has this test, `test_attempts.py::test_the_authorization_is_released_when_the_rows_could_not_be_created`; `create` does not.) The coverage run misses the `except Exception: logger.exception(...)` of three gate-settle calls: a gate that fails while settling is swallowed and logged, the reserve stays held, and only the hourly `HoldReconciler` gives it back; nothing checks that the swallow happens, that it logs, or that the caller carries on. `runner.py:159-161` (a run that raised after the learner stopped it) is never executed: the test that names that case (`test_an_error_after_the_stop_does_not_replace_the_cancelled_message`) passes without ever reaching it (the error raised by the scripted node does not escape `graph.stream`; I did not trace why).
- Impact: three money-adjacent behaviours rest on code nobody runs. The reconciler (orphan after 30 minutes) is the backstop for the first, so a regression would hold credits for up to half an hour per failed create, not lose them.
- Recommended fix: add to `tests/lessons/test_services.py` a `create` case that makes `Lesson.objects.create` fail (a `topic` of 201 characters through a service call, or a monkeypatched manager) and asserts the gate was told `failed`; add a `FailingSettleGate` test double to `support/gates.py` and one test each for `settle_open`, `guard` and `AuthorizationSettlement._settle` (the reserve stays open, an error is logged, the call returns); add a runner test that makes `graph.stream` itself raise after a Stop. Fail-without proofs: M60 and an inverted `except` in `_settle`.
- Fix size: S
- Related: B1a (settlement), ST-05, ST-09

### B2g-005 — Test gaps in what the learner reads: the percent shown on a trend, which of two equal best scores is named, the second a signed URL expires, and an event-stream test that hangs instead of failing
- Severity: Low
- Confidence: Confirmed (mutations M33, M46, M19 survived; M52 hung)
- Category: test-gap
- Where: `backend/graph/scoring.py:88-90` (`AttemptTrend.percent`: `round(100 * awarded / available)`), `backend/lessons/serializers.py:223-232` (`get_best_score`, `reversed(graded)`), `backend/lessons/media_urls.py:30` (`expires < self.clock()`), `tests/lessons/test_events.py` and `test_views.py` (stream tests)
- Evidence: replacing `round(...)` with floor division (`//`) passes `tests/graph/test_scoring.py`, `tests/lessons/test_attempts.py`: no test uses a mark total whose percent is not whole (88.9% reads 89 or 88). Removing `reversed(...)` makes `best_score` name the newest of two equal attempts, against its docstring ("of two equal ones the earlier") and against `Trend.best_attempt_no` ("the earliest attempt that reached the highest percent"): nothing fails. Changing `<` to `<=` on the URL expiry passes: no test checks the exact second. Changing the `paused` branch of `RunEventStream.terminal_event` so that a paused run is never terminal did not fail a test: the async stream test waits for an event for ever (no timeout), so the suite hangs (I had to kill the container).
- Impact: the first two decide a number a learner reads (a trend percent, "your best"); a wrong rounding would not move a band (bands use whole marks: M01, M02 are caught). The expiry second is immaterial (6 h). The hanging stream test would hold a CI job until its limit rather than name the broken rule.
- Recommended fix: in `test_scoring.py` add `AttemptTrend().percent(16, 18) == 89` and `(1, 3) == 33`; in `test_views.py` add two equal graded attempts and assert `best_score` is the earlier; in `test_media_urls.py` add `clock = exp` and `exp + 1`; wrap the async stream tests in a timeout (`asyncio.wait_for` with 5 s) so a stream that never ends fails.
- Fix size: S
- Related: B1i-005 (displayed percent at an edge)

### B2g-006 — `stranded_threads --mark-failed` leaves a stranded Basics check holding 7 credits
- Severity: Low
- Confidence: Likely (code reading: `credits/reconcile.py:HoldReconciler._reconcile` returns `left_alone` for a run still `paused`; not run against the real gate)
- Category: correctness
- Where: `backend/lessons/stranded.py:90-100` (`StrandedThreads.mark_failed`), `backend/credits/reconcile.py:66-70`
- Evidence: `mark_failed` calls `lesson.fail(MESSAGE)` and nothing else. A lesson waiting at the Basics check has its answer to the Quick check stored and the 7-credit `lesson.continue` held on the paused resume run (`QuizService.submit`, `metering.carry`). The reconciler never releases a reserve whose run is `paused` ("a paused run still owes its work"), and `mark_failed` leaves the run `paused`.
- Impact: after a release that strands such a thread, the operator's command ends the lesson for the learner ("Please delete it and start a new lesson") but the 7 credits stay reserved ("being used for lessons being made") until the learner deletes the lesson; deleting it does release them (`settle_open`, M57 caught). A learner who ignores a failed lesson keeps 7 credits unspendable. Only lessons waiting at the Basics check are affected (a Quick check waiting for answers and a mastery choice hold nothing).
- Recommended fix: `StrandedThreads.mark_failed` should also end the lesson's active run and settle it: mark the paused run `failed` and call `ActionMetering().settle_open(lesson, RunOutcome.FAILED)` (the delete path already does), in the same loop. Test: a stranded lesson at `awaiting_prerequisite` with a held reserve; after `mark_failed` the reserve is released.
- Fix size: S
- Related: ST-05, ST-09, B1g-023

### B2g-007 — Dead routes: three lesson endpoints that nothing calls
- Severity: Info
- Confidence: Confirmed (grep of `frontend/lib`, `frontend/components`, `frontend/app`, `e2e`)
- Category: dead-code
- Where: `GET /api/runs/{run_id}` (`views.RunView`, `RunSerializer`), `GET /api/lessons/{id}/test/submission` (`TestSubmissionCurrentView`), `GET /api/lessons/{id}/test/submissions/{sid}` (`TestSubmissionView`)
- Evidence: the learner front end follows a run through `GET /lessons/{id}` (a safety poll in `use-lesson.ts`) and `GET /runs/{id}/events`; it reads attempts through `…/test/attempts[/{aid}]`; the console reads runs through `/console/runs`. The three routes are documented (`api.md` lines 166, 167, 238), routed and tested, and have no caller.
- Impact: none now; each is surface to keep right and to secure (they are owned-by-user, `404` otherwise).
- Recommended fix: remove the two attempt twins (the module docstring of `TestSubmission` already calls the name legacy) with their tests and the `api.md` rows, or keep them on purpose and say so in `api.md`. Keep `GET /runs/{id}`: it is the documented polling twin of the event stream and the fallback if SSE is blocked by a proxy; if kept, give the front end a use for it.
- Fix size: S
- Related: B1g-018 (unused members), B1g-025

### B2g-008 — Decision to revisit: a reserve held by a paused Basics check never expires
- Severity: Info
- Confidence: Confirmed (by the rules: CS A6, `HoldReconciler`)
- Category: design
- Where: `backend/credits/reconcile.py` ("never by age" for `queued`, `running` and `paused`), `backend/lessons/services.py:354-380` (`authorization_for`, `metering.carry`)
- Evidence: a learner who gets 0 to 2 of 10 on the Quick check has the 7 credits of the lesson held when the answers are stored, and the Basics check is a pause: "A pause (the Basics check, the warm-up) is not a settlement" (CS A6).
- Impact: a learner who never opens the Basics check keeps 7 credits reserved indefinitely (the wallet says "being used for lessons being made"); deleting the lesson gives them back. This is the stated design, so it is not a bug. With 30 signup credits, two abandoned Quick checks lock 14 of them.
- Recommended fix: none required. If wanted: a paused-for-the-learner reserve older than N days (a `CreditSettings` value) is released by the hourly pass, and the lesson, when the learner comes back, asks again as a resume, as Retry does.
- Fix size: M
- Related: CS A6, ST-04, B2g-006

### B2g-009 — Corrections and equivalents for the record (B1g and my own survivors)
- Severity: Info
- Confidence: Confirmed
- Category: code-quality
- Where: `B1g-009`, `B1g-028`, mutations M37 and M44
- Evidence and notes:
  1. **B1g-009 is half wrong.** A `1e999` answer is a clean `400` (`{"fields": {"answer": ["Value must be valid JSON."]}}`, proof P6b): DRF's `JSONField` refuses it. The other half holds: a 400-digit integer is stored and locked, and `submit` then raises `OverflowError` (`float(10**400)`), the transaction rolls back, and the attempt stays `in_progress` (proof P6). Treat B1g-009's "and `1e999` is a 500" as refuted.
  2. B1g-028 holds and is quadratic: `NumericalType.NUMBER.match("1" * n + "-")` took 0.038 s (n = 1,000), 0.331 s (3,000), 1.278 s (6,000) in the container (P7); B1g measured 3.6 s at 10,000.
  3. M37 (counting attempts without the `GRADED` test in `AttemptService.history`) and M44 (removing the explicit `X-Content-Type-Options` on media) survived because they change nothing: an attempt that is not graded has no `available` mark, and Django's `SecurityMiddleware` sets nosniff on every response.
- Impact: none; it keeps the B1g list accurate.
- Recommended fix: edit B1g-009's text when the findings are merged.
- Fix size: S
- Related: B1g-008, B1g-009, B1g-028

## 5. B1g Medium races and gaps, verified

No new IDs: these confirm B1g's findings. Proof tests are in `B2g/test_b2g_proofs.py` and `B2g/test_b2g_runner_proof_additions.py`; output in `B2g/proofs-run.txt`.

| B1g finding | Result | Proof |
|---|---|---|
| B1g-001 `advance_to`/`fail` read the stage, then write unconditionally | **Confirmed.** With a worker write landing between the read and the write (a stage-table double that updates the row inside `allowed`), `Lesson.fail()` turns a `ready` lesson into `failed` (P2: stored `failed`), and `advance_to(READY)` overwrites a `failed` lesson and clears its error (P2b: stored `ready`, error `''`). Deterministic interleaving, not a real-thread race; the window is as narrow as B1g said. | P2, P2b |
| B1g-002 delete in flight does not stop the worker, and the erase can be undone | **Confirmed.** The runner test script deletes the lesson (with the real `LessonErasure` over the in-memory checkpointer) during `generate_diagnostic`. The checkpoint thread is gone right after the delete (`set()`), the worker then runs `validate_diagnostic` (running, done) and starts `publish_diagnostic`, raises `DoesNotExist('Lesson matching query does not exist')` out of `execute()`, and one checkpoint thread is back in the store at the end. The run row and the lesson row are gone. (The model call cost of the extra nodes is real; the re-created checkpoint is what the learner asked to be erased.) | P-delete |
| B1g-003 `retry` does not lock | **Confirmed.** Two `retry()` calls released together on one failed lesson: both succeed, 2 retry runs, 2 queued (P1). | P1 |
| B1g-004 the admin delete skips `LessonErasure` | **Confirmed.** `LessonAdmin.delete_model` removes the lesson and leaves its `ModelCall` row (1 left), so the checkpoints are left by the same construction. | P12 |
| B1g-008 non-ASCII `sig` | **Confirmed.** `GET /api/media/{id}?exp=…&sig=é…` raises `TypeError: comparing strings with non-ASCII characters is not supported` (a `500` outside the test client). | P10 |
| B1g-009 huge numerical answer | **Half confirmed** (see B2g-009). | P6, P6b |
| B1g-028 numeric regex | **Confirmed**, quadratic (B2g-009). | P7 |
| B1g-007 "only the follow-up service has a real-thread test" | **Confirmed as a gap, and the locks hold.** Each of these made exactly one winner: two attempt submits (`AttemptSealed` + one `Submitted`), two saves of one answer (`QuestionLocked` + one saved), two Quick check submits (`AlreadyAttempted` + one), two mastery choices and two sheet requests (`RunInProgress` + one run each), two retake starts (one created, one returned, the gate asked once). So no race exists on these paths; what is missing is the test (add P8 to P8d to `tests/lessons`). | P8, P8b, P8c, P8d |
| B1i-001 hedged numerical answer | **Confirmed end to end.** Through `AttemptService.submit`, answer `"4, 11"` to a numerical question whose key is `4` was awarded 2 of 2. | P11 |

## 6. F2b-001 from the backend side (follow-up and quiz-result lessons)

**The claim stands.** What the API sends, and why:

- `FollowupService.create` makes `Lesson(entry="followup", origin="followup", intent="lesson", followup_level=…)` with the default stage `preparing_diagnostic` and one `flow`/`start` run (P5). `LessonService.create` for `entry=quiz_result` does the same with `entry="quiz_result"`, `origin="quiz_result"` and a `recommended_from` of `{quiz_id, attempt_id, topic}`.
- The worker's `entry_router` sends every entry but `diagnostic` to `assess_from_source` (`graph/nodes/entry.py:EntryRouter`, `builders.py:184`): no quiz is ever made, so `results` stays `{diagnostic: null, prerequisite: null}`, no `awaiting_*` stage is ever visited, and the lesson goes `preparing_diagnostic → generating_lesson (route "lesson") → ready`. A Beginner follow-up also plans prerequisites (`level_gate → plan_prerequisites`).
- After `assess_from_source`: `assessment.source = "followup"` (or `"quiz_result"`), `level_source = "test_score"` for a follow-up (`quiz_result` for a quiz-result lesson), `prerequisites_to_cover = []`.

So the backend never runs a quick check for these two entries, and the front end's use of `entry !== "self_rating"` as "had a quick check" is wrong, as F2b-001 says. The backend adds two things the front end cannot know without help: the lesson reads `preparing_diagnostic` for the whole queue wait, and there is no explicit "no quick check" field (B2g-003). A front end fix that keys on `entry` is enough; a stage that is true from the start would remove the first symptom whatever the page does.

## 7. What's good

These are things a fix must not break.

- Ownership is uniform: every lesson, attempt, quiz, sheet, run and event route starts from `Lesson.objects.owned_by(user)` or `GraphRun.objects.owned_by(user)`; M28 and M29 (the filter removed) fail a test at once.
- The learner never receives an answer early: the Quick check and the open attempt go through allow-lists (`Quiz.public_questions`, `AttemptQuestions`), and a mutation that makes `correct_index` public fails (M30).
- The forward-only rule is enforced where it must be, in the database row: `GradableAttempt.seal()` is a conditional update (M14), a saved answer locks its question under `select_for_update` (M12), and the one-open-attempt and one-follow-up-per-level constraints are partial unique indexes.
- Band edges are integer arithmetic (`awarded * 100` against `percent * available`), pinned from both sides (M01, M02), and the lesson's own thresholds are used (M21).
- The follow-up offer rule is a pure class that reads exactly like the spec's pseudocode and its six worked examples, with every branch killed by a mutation (M06 to M10, M34, M35).
- Hold release on failure, Stop, unreachable queue and delete is pinned by tests that fail when the call is removed (M57 to M59); Retry asks the gate again (M56).
- The event stream subscribes before it reads the snapshot and ends a finished run at once; a lost Redis only costs live progress (the page polls `GET /lessons/{id}`).
- Media: only PNG, JPEG, GIF and WebP are stored (sniffed by magic bytes), served `nosniff`, `Cache-Control: private`, behind an HMAC signature; every failure is the same `404`.
- `makemigrations --check --dry-run`: no changes. `manage.py check`: no issues. No `TODO`, `FIXME`, `XXX` or `HACK` in `backend/lessons`.

## 8. Coverage

`pytest --cov=lessons --cov-branch` over the whole `tests/lessons` (`-n 4`, the worktree has no `.env`): **1,158 tests passed**, 0 failed. `lessons`: 3,569 statements, 115 missed, 566 branches, 23 partial: **96%** (`B2g/lessons-coverage.txt`). The misses outside migrations and the data-migration helpers (`first_sets.py` 17%, `renames.py` 81% are the `migration`-marked tests, which the everyday run skips):

| File | Missed | What it is | Verdict |
|---|---|---|---|
| `metering.py:305-309, 316-320, 358-359` | the three swallow-and-log branches around a failing gate | money | B2g-004 |
| `runner.py:43, 148->151, 159-161, 222` | the sandbox failure text; a run cancelled before `begin`; an error after a Stop; a redelivered run whose thread already ended | failure paths | B2g-004 (159-161) |
| `serializers.py:107-112, 114` and `services.py:154, 194-196` | the `entry: quiz_result` branches of `POST /lessons` | these are covered by `tests/quizzes/test_views.py:555-584`, which the lessons-only run did not include | OK |
| `effects.py:49-50` | `QuizAttemptEffect.apply` | covered in `tests/quizzes` | OK |
| `stranded.py:66-68`, `events.py:58`, `followups.py:57`, `models.py:240, 259`, `views.py:737`, `flow.py:165-166`, `reports.py` partials | one-line returns, `__str__`, a renderer body, an operator command branch | none touches money, marks, auth or erasure | no finding |

Auth and erasure code in this slice (`LessonErasure`, `CheckpointThreads`, ownership in `views.py`) is fully covered. Marks code is outside the slice (`graph/questions`, `graph/scoring`, `graph/followups`, `graph/grading`): it was exercised through 13 mutations (M01 to M10, M22, M33, M51), which is the stronger check.

### Mutation spot checks (60, run one at a time in the throwaway worktree)

53 killed, 1 hung a test (killed by hand), 6 survived. The table is `B2g/mutation-table.md`; the script and raw results are `B2g/mutate.py` and `B2g/mutation-results.jsonl`.

| Survivor | Rule | Verdict |
|---|---|---|
| M19 `<` to `<=` on the signed-URL expiry | LS-05 | gap: the exact second is not pinned (B2g-005) |
| M33 `round` to floor in `AttemptTrend.percent` | MK-01 display | gap (B2g-005) |
| M37 `history()` without the `GRADED` test | trend | equivalent (an ungraded attempt has no `available`) |
| M44 the explicit nosniff header removed | LS-05 | equivalent (Django's `SecurityMiddleware` adds it) |
| M46 `best_score` without `reversed` | tie rule | gap (B2g-005) |
| M60 `create` without `metering.guard` | ST-05 | gap, money (B2g-004) |
| M52 a paused run never ends the stream | SSE | hung a test with no timeout (B2g-005) |

## 9. Dead-code inventory

- **vulture at 80%** over `backend/lessons` (run from a scratch install, no change to the project): three hits, all false positives (`signals.py:8` the signal receiver's `sender`, `views.py:736` the renderer interface's `accepted_media_type` and `renderer_context`). At 60% the list is framework noise (admin attributes, `default_code`); the real candidates (`NullActivity`, `QuestionBank.set_first_set`, `replace_in_first_set`, `retire`, `exclusions`, `leftovers`, `ActivityKind.QUIZ_ATTEMPT`, `METERED_ACTION`) each have callers or tests (3 to 30 references), so none is dead. B1g-018 has the members that do not.
- **Routes with no front-end caller:** three, B2g-007 (remove two, keep one on purpose).
- **TODO/FIXME/XXX/HACK:** none in `backend/lessons`.
- **Celery tasks and commands:** `lessons.start_flow` and `lessons.resume_flow` are both queued by `CeleryTaskQueue`; the four management commands (`flow`, `stranded_threads`, `backfill_concept_index`, `setup_checkpointer`) are all documented operator tools (`setup_checkpointer` also runs from `bootstrap`).
- **Migrations:** 22 for `lessons`, no drift. Not reversible without loss: `0003` (reverse is a no-op after it deletes rows), `0021` (reverse is a no-op guard), `0020` contract. The squash before first deployment is B1g-024.

## 10. Coverage ledger

| Unit | Status |
|---|---|
| `models.py`, `stages.py`, `gradable.py` | reviewed line by line; stage table, one-open-attempt and follow-up constraints, `seal()` (M11, M14, P2) |
| `services.py` (`LessonService`, `QuizService`, `MaterialService`, `CodeService`, `RunDispatcher`) | reviewed, probed (B2g-001, B2g-002; P1, P2, Q1, Q2, P8c) |
| `attempts.py` | reviewed, probed (P6, P8, P8b, P8d, P11; M12 to M15, M20, M32, M45, M50) |
| `outcome.py`, `offers.py`, `followups.py` (+ `graph/followups.py`, `graph/scoring.py` read for the rules) | reviewed line by line against `modular-lessons.md` §3.3/§3.4; 13 mutations (M06 to M10, M17, M18, M21, M24, M25, M34, M35, M38, M49) |
| `views.py`, `urls.py`, `serializers.py`, `errors.py` | reviewed (ownership, throttles, schema); B2g-003, B2g-007; M28 to M30 |
| `events.py`, `tasks.py` (SSE) | reviewed; M52 |
| `media_urls.py`, `document.py`, `signals.py`, `erasure.py`, `checkpoints.py` | reviewed, probed (P10, P12, P-delete); M19, M23, M44 |
| `bank.py`, `first_sets.py`, `concept_links.py`, `concept_backfill.py`, `renames.py`, `submissions_cleanup.py`, `reports.py` | reviewed; data migrations and the report are read-only helpers, covered by tests except the `migration`-marked ones the everyday run skips |
| `origins.py`, `sheet_requests.py`, `stop_point.py`, `effects.py` | reviewed, probed (B2g-001, B2g-002; M27, M48) |
| `stranded.py` and the four management commands | reviewed (B2g-006) |
| `admin.py`, `apps.py` | reviewed (B1g-004 proven) |
| Slice a files used as context (`metering.py`, `runner.py`, `idempotency.py`, `activity.py`, `subjects.py`) | partial, by design: read where a rule here depends on them; their findings are B1a/B2a's |
| `tests/lessons/**` | run in full (1,158 passed); mutation-checked on the rules in section 3; headers not re-read file by file (B1g-019) |
| `tests/support/{fixtures,gates,threads,question_data}.py` | used by the proofs |

Not done: no real-thread proof of B1g-001 (the interleaving was forced, so the window's likelihood is B1g's estimate); B1g-005, -006, -013 to -017, -020 to -023, -029 to -033 were not re-verified (design, performance and hygiene, not behaviour); no run against a worker, a real broker or a browser (out of the slice's ownership of the stack).

## 11. Commands run

```
git worktree add ../socra-proof-B2g audit-baseline-2026-11-21        # removed at the end, with files the containers made as root
env -i HOME PATH REDIS_PORT=6392 POSTGRES_PORT=5442 docker compose -p socra-b2g build backend
docker compose -p socra-b2g up -d --wait db-test redis
docker compose -p socra-b2g run --rm --no-deps -T -e POSTGRES_HOST=db-test -e REDIS_HOST=redis backend python -m pytest -c pyproject.toml -p no:cacheprovider -n 0 --reuse-db -q -s /tests/lessons/test_b2g_proofs.py /tests/lessons/test_b2g_runner_proof.py -k B2G     # proofs
... -v <scratch>/covpkg:/cov:ro,z -e PYTHONPATH=/cov python -m pytest -p pytest_cov -n 4 --dist worksteal --reuse-db --cov=lessons --cov-branch --cov-report=term-missing:skip-covered /tests/lessons    # coverage (coverage and pytest-cov installed with `uv pip install --no-deps --target` into the scratch folder)
python3 mutate.py [M01 ...]       # 60 mutations: one edit in the worktree, pytest on 1 to 3 test files with -x, the file restored in a finally
... python manage.py makemigrations --check --dry-run  /  python manage.py check
python3 -I (vulture 2.16 from a scratch install) --min-confidence 80 and 60 over backend/lessons
grep for TODO/FIXME/XXX/HACK, front-end callers of every lessons route, `Idempotency-Key` in the front end
docker compose -p socra-b2g down -v --remove-orphans; docker rmi socra-b2g-backend; git worktree remove --force; chown through the backend image
```

No secret was read or printed; `.env` was neither read nor copied (the worktree had none). One shared-scratch note: the folder `scratchpad/` was shared with earlier agents, and my `mutate.py`, `mutate.log` and `mutation-results.jsonl` replaced earlier files of the same names there (their results are in those agents' own reports; their `*.out` files were not touched).
