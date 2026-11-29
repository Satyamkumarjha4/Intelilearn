CONTINUE NEEDED from tests/lessons/test_bank.py (optional, expected yield low: only the assertion bodies of the test files marked "partial" in section 5; all source files and the big test files are done)

# B1g — Backend quality: the lessons app (services, views, attempts, follow-ups, documents, events, erasure)

## 1. Header

- **Stage:** B1, slice g (combined with the B2-style spec check) · **Agent:** combined `audit-backend-review` (run as a general-purpose agent following the B1 checklist), Sonnet 5.5, effort high
- **Baseline:** tag `audit-baseline-2026-11-21`, SHA `c56dc680c3c238d948894a63bb2b21cc09182bcb`. Working tree matches (`git status` shows only `docs/audit/2026-11-21/` and `prompt` untracked).
- **Date:** 2026-11-22 · **Mode:** none (read-only; no Docker, no stack, no live calls, no tests run: the suite needs the docker Postgres and Redis) · **Live tokens / spend:** 0 / $0.00
- **Provenance:** this report is a second pass over an earlier run's report. STATUS.md still lists B1g as "not started (interrupted run)", but that run had written this file (findings B1g-001 to B1g-027, finished at 16:24 on 2026-11-22). The second pass re-read every source file of the slice, re-checked each earlier finding against the code (all stand; B1g-005, 009, 011, 019 and 024 were extended, with the added text marked "pass 2" or "Pass 2"), read the test files the first pass had only skimmed (`test_services`, `test_views`, `test_attempt_views`, `test_followups`, `test_events`, `test_admin`, `test_stranded`, the management tests and the support files), and added B1g-028 to B1g-033. The ledger in section 5 says what is still only listed by name.
- **Scope:** `backend/lessons/` minus slice a (`credits`-facing metering files), and `management/commands/*`; the tests of those files (`tests/lessons/` minus slice a's seven files, `tests/lessons/management/`), plus `tests/support/{fixtures,question_data,first_sets}.py` and `tests/conftest.py::make_lesson`. Slice a's files (`metering`, `effects`, `idempotency`, `runner`, `subjects`, `stop_point`, `activity`) were read only where a finding here depends on them.
- Companion reports: `B1a-credits-core.md` (runner, metering seam), `B1c-llm-gateway.md`. IDs below continue as `B1g-001…`.

## 2. Summary

The lessons app is in good shape for its size (about 5,900 lines of source plus 318 of commands). Views are thin and every query starts from `Lesson.objects.owned_by`; learner-facing questions go through an allow-list; the stage table, the one-open-attempt rule, the one-follow-up-per-level rule and the immutable-attempt `seal()` are all enforced in the database or by a conditional update, not only in Python. `ruff check` and `ruff format --check` are clean over `lessons/` and `tests/lessons/` (86 files); the most complex function is McCabe 8 (`RunEventTranslator.translate`, already on the refactor backlog); nothing is rated C or worse. The test files all carry the contract header and use real fakes, not `mock.patch`.

What is weak is the concurrency discipline at the edges and a few places where "the database says no" was not carried through:

- the stage is *checked* against the database but *written* without a condition (`Lesson.advance_to`, `fail`), so a Stop racing the worker can overwrite `failed` with `ready` or the reverse (B1g-001);
- deleting a lesson while it is being built does not stop the worker, and the erase can be undone by the worker's own later writes (B1g-002); the Django admin delete skips the erase altogether (B1g-004);
- `Retry` is the one state-changing use case that does not lock the lesson, and the run lock is per run, not per thread (B1g-003);
- the lesson detail page loads every attempt (with its questions, answers and score card) six times, and the list loads every sheet's content just to count it (B1g-005);
- the "ask the gate, create lesson and run, dispatch" pipeline is hand-copied nine times in this slice (B1g-006);
- only the follow-up service has a real-thread concurrency test (B1g-007).

Pass 2 added one Medium that pass 1 missed: a numerical answer of 10,000 characters takes the grading regex 3.6 s (measured), with the GIL held, so one submit of a quantitative test stalls the whole web process for about 11 s (B1g-028). It also found that the lesson media-file clean-up and two admin screens have no test at all (B1g-031), that `restore` can be used to grow the database without a limit (B1g-029), and re-checked the spec rules in `00-product-brief.md` §3 that touch this slice (PR-06, PR-09 to PR-12, ST-02 to ST-06, BD-01 to BD-07, MK-09 to MK-11, LS-05, RT-05): the code agrees with each of them; the gaps are in the race, erasure and test findings above.

Counts: **Critical 0 · High 0 · Medium 8 · Low 20 · Info 5**.

One Low (B1g-008) is an unauthenticated 500 on `GET /api/media/{id}` (the failing call is confirmed by Python semantics; the HTTP request was not made).

## 3. Findings

### Medium

### B1g-001 — `Lesson.advance_to` and `Lesson.fail` check the stored stage, then write without a condition
- Severity: Medium
- Confidence: Likely (clear from code; the window is narrow and I did not reproduce it)
- Category: correctness
- Where: `backend/lessons/models.py:130-151` (`advance_to`, `fail`, `record`); callers: 15 `advance_to` calls across `graph/nodes/*` and `lessons/services.py`, and `LessonService.cancel` (`services.py:265-274`)
- Evidence:
  ```python
  current = Lesson.objects.values_list("stage", flat=True).get(pk=self.pk)   # read
  if not StageTransitions().allowed(current, stage): raise IllegalTransition(...)
  self.record(stage=stage, error="", **fields)   # Lesson.objects.filter(pk=self.pk).update(...)  <- no stage=current
  ```
  The docstring says the move is "judged against the database, not this instance, because graph nodes and API calls run in different processes". That is exactly the case where a read followed by an unconditional write is not safe.
- Impact: a learner presses Stop in the instant the worker finishes. Either (a) the API's `fail()` reads `generating_lesson`, the worker then writes `ready`, and the API's `record(stage=FAILED)` overwrites it: a finished lesson shows as failed, its hold is released, and Retry finds "the thread already ran to its end" and succeeds without moving the stage; or (b) the reverse order, where `READY` overwrites `FAILED` after the credits were released, so the learner keeps a lesson that cost nothing. Both are rare, but the codebase otherwise guards every such window (`seal()` is a conditional update, `GraphRunRecorder.finish` is a conditional update).
- Recommended fix: make the write conditional on the stage that was checked.
  1. In `models.py`, change `advance_to` to `updated = Lesson.objects.filter(pk=self.pk, stage=current).update(updated_at=now, stage=stage, error="", **fields)`; when `updated == 0`, re-read and either return (target already reached) or raise `IllegalTransition`. Do the same in `fail`. Keep `record` for content-only writes.
  2. Tests in `tests/lessons/test_models.py`: a test that moves the stored stage between the read and the write (subclass or a `StageTransitions` double that changes the row inside `allowed`) and asserts that `READY` is not overwritten by `FAILED` and that `advance_to` raises; and a real-thread variant (barrier) like `TestTwoRequestsAtOnce`.
  3. Fail-without proof: remove the `stage=current` filter; the new test must fail.
- Fix size: S
- Related: B1a-008 (runner failure paths), ST-05/ST-10 (credits-system §3); the same pattern exists in `quizzes` (`quiz.advance_to`, B1h to check)

### B1g-002 — Deleting a lesson while a run is in flight does not stop the worker, and the erase can be undone by it
- Severity: Medium
- Confidence: Likely (code reading; not reproduced)
- Category: correctness / privacy
- Where: `backend/lessons/services.py:276-288` (`LessonService.delete`); `backend/lessons/runner.py:90-91` (`GraphRunRecorder.is_cancelled`) and `runner.py:201-202` (`_stream`'s break); `backend/lessons/erasure.py:40-48`
- Evidence:
  ```python
  active.update(status=GraphRun.Status.CANCELLED)          # services.py:284
  self.metering.settle_open(lesson, RunOutcome.CANCELLED)
  self.erasure.erase(lesson)                                # checkpoints + ModelCall
  lesson.delete()                                           # cascades the GraphRun rows too
  ...
  def is_cancelled(self, run):                              # runner.py:90
      return GraphRun.objects.filter(pk=run.pk, status=GraphRun.Status.CANCELLED).exists()
  ```
- Impact: the delete marks the run `cancelled` and then removes the run row with the lesson. The worker only learns of a cancel by asking `is_cancelled`, which answers `False` once the row is gone ("does not exist" is read as "not cancelled"). So the worker carries on with the node it is in and the following ones until a node touches the lesson row and fails on the missing row; models are called (cost) meanwhile. Whatever the worker writes after the erase re-creates what the learner asked to delete: LangGraph checkpoint rows (they hold the topic, the learner's quiz answers and the lesson text) and `ModelCall` rows (plain `lesson_id`, no FK). Nothing deletes them again. Deleting a lesson that is still being built is a normal action (the Stop-then-delete flow, or a mistyped topic). `docs/architecture/data-model.md` promises that deleting a lesson removes its checkpoints and model calls (RT-05).
- Recommended fix:
  1. `GraphRunRecorder.is_cancelled` returns `True` when the run row no longer exists: `return not GraphRun.objects.filter(pk=run.pk).exclude(status=GraphRun.Status.CANCELLED).exists()`. (File is slice a's; coordinate with B1a.)
  2. In `FlowRunner.execute`'s `finally`, if the subject no longer exists (`run.subject_id` has no row), call `LessonErasure().erase_threads(run)` for this run's thread and delete `ModelCall` rows for that id, so a worker that finished after the delete cleans up after itself. Put the "erase by id" part on `LessonErasure` (it currently needs the `Lesson` object).
  3. Tests in `tests/lessons/test_runner.py` and `test_services.py`: a graph double that deletes the lesson between two stream chunks; assert the stream stops at the next chunk, no checkpoint rows remain for the thread, and no `ModelCall` rows with that `lesson_id` remain. Fail-without proof: revert step 1.
- Fix size: M
- Related: B1a runner findings; RT-05; B1g-004

### B1g-003 — `LessonService.retry` does not lock the lesson, and the run lock is per run: two concurrent Retry requests can run one thread twice
- Severity: Medium
- Confidence: Likely (code reading; narrow window)
- Category: correctness / design
- Where: `backend/lessons/services.py:244-263` (`retry`); `backend/lessons/runner.py:100-107` (`RunLock.key(run_id)`); `backend/lessons/metering.py:261-269,289-298` (`authorize(resume=True)`, `ask_again`)
- Evidence: every other state-changing use case takes `Lesson.objects.select_for_update().get(pk=...)` first (`QuizService.submit`, `MaterialService.choose`, `request_extra`, `CodeService.request_repair`, `restore`, `AttemptService.start`, `regrade`, `FollowupService.create`). `retry` does `has_active_run(lesson)` and then `advance_to` + `GraphRun.objects.create` with no lock. The authorization key is `f"{action}:{subject}:resume{count}"`, where `count` is the number of earlier authorized runs, so two requests that read the same count get the same key and the gate returns the same hold to both (ST-07: "a repeated ask while held returns the same authorization").
- Impact: two Retry requests inside the same few milliseconds (a double click, two tabs) each pass `has_active_run`, each create a run, and each is enqueued. The run lock key is `flow-run-lock:{run_id}`, so the two workers do not exclude one another even though they resume the *same* LangGraph thread (`thread_id = lesson id`). Result: duplicated model spend and two writers on one thread. Credits are not double-charged (one hold), which is why this is Medium and not High.
- Recommended fix: in `retry`, wrap the check and the create in `with transaction.atomic(): lesson = Lesson.objects.select_for_update().get(pk=lesson.pk)` as the siblings do (the lesson lock then also orders `ask_again`). Optionally make `RunLock` key by thread (`FlowRunner.thread_id(run)`), which also covers redelivery of a different run for the same thread. Tests: a real-thread test in the style of `TestTwoRequestsAtOnce` (barrier, two `retry` calls on one failed lesson, assert exactly one run is queued and the second gets `RunInProgress`).
- Fix size: S
- Related: B1g-007 (no thread tests); B1a-024

### B1g-004 — Deleting a lesson (or its owner) in the Django admin skips `LessonErasure` and the run clean-up
- Severity: Medium
- Confidence: Likely (code reading: no `delete_model`, `delete_queryset` or `pre_delete` handler exists)
- Category: privacy / design
- Where: `backend/lessons/admin.py:29-42` (`LessonAdmin` has the default delete action); `backend/lessons/signals.py` (only `MediaAsset` has a delete receiver); `backend/lessons/models.py:44` (`owner … on_delete=CASCADE`)
- Evidence: `grep -rn "pre_delete\|delete_model\|delete_queryset" backend --include=*.py` finds nothing for lessons. The one correct deletion path is `LessonService.delete` (view, `credits/erasure.py:230`, console runs).
- Impact: a staff user who deletes a lesson from the admin (or runs the bulk "Delete selected lessons" action) removes the rows but not the LangGraph checkpoints (they hold the learner's words) or the `ModelCall` rows, and does not cancel an active run. This is the same promise B1g-002 is about, broken by a second door. The hold is released later by the reconciler (orphan after 30 minutes), so money is fine.
- Recommended fix: the simplest rule that cannot be bypassed is a `pre_delete` receiver on `Lesson` that calls `LessonErasure().erase(instance)` (idempotent: it deletes by thread ids and `lesson_id`). Then `LessonService.delete` can drop its explicit call. Alternatively `LessonAdmin.has_delete_permission` returns `False` and the changelist offers a "Delete with erasure" action that calls the service. Tests in `tests/lessons/test_admin.py`: delete from the admin through the changelist action and assert no checkpoint rows and no `ModelCall` rows remain.
- Fix size: S
- Related: B1g-002; RT-05; `credits/erasure.py` (account erasure uses the service, so it is covered)

### B1g-005 — The lesson detail loads every attempt six times; the list loads every sheet's content to count it
- Severity: Medium
- Confidence: Likely (counted from the code; no database, so not measured)
- Category: performance
- Where: `backend/lessons/serializers.py:191-241` (`LessonSummarySerializer._attempts` and the six `get_*` that call it), `:326-354` (`LessonDetailSerializer.get_followups`, `get_results`, `get_active_run_id`, `get_materials`); `backend/lessons/views.py:109-116` (`get_queryset`) and `:168-172` (`LessonDetailView.get`)
- Evidence: `LessonDetailView` fetches one `Lesson` with no prefetch. `_attempts` does `list(lesson.submissions.all())`; `get_test_status`, `get_test_score` (via `get_latest_score` and `_graded`), `get_latest_score`, `get_best_score`, `get_attempts_count` and `get_has_open_attempt` each call it, so one detail request runs that query six times. A `TestSubmission` row carries `questions`, `answers` and `result` (kilobytes each). Add `material_count`, `materials`, `results`, `followups`, `followup_of`, `active_run_id`, `sheets_asked`: about 14 queries for one lesson. The list view's `prefetch_related("submissions", "materials")` loads every attempt's JSON and every sheet's `content` (a sheet is tens of kilobytes) for 20 lessons, only to compute a count and three scores. `test_views.py:175` pins the list at 8 queries, not at what they load; the detail has no query-count test.
  Pass 2 adds two more places that read whole attempt rows to show a few numbers: `AttemptService.history` (`attempts.py:146-152`: `TestSubmission.objects.filter(lesson=lesson)` loads `questions`, `answers` and `result` of every attempt to build a table of ids, marks and bands; `.only(...)` or `.values(...)` would do) and `LessonDetailSerializer.get_results` (`QuizAttempt` with `answers` and `result`, per request).
- Impact: the lesson page is the app's most requested read (it is refetched on every run event). With a few retakes, each request moves several hundred kilobytes out of Postgres and through Python to produce a response of a few kilobytes. It does not break anything today; it caps how many learners one backend can serve and will show in the console's latency.
- Recommended fix:
  1. Load the attempts once per serializer instance: in `LessonSummarySerializer`, a `cached_property`-style memo keyed by `lesson.pk` (a small `AttemptDigest` value class built from `values("status", "awarded", "available", "result__score")`, not the whole row).
  2. In the list: `Prefetch("submissions", queryset=TestSubmission.objects.only("id", "lesson_id", "status", "attempt_no", "awarded", "available", "submitted_at", "result"))` is not enough (`result` is large); better to store/serve `awarded`/`available` (already columns) and drop `result` from the summary path, and replace the `materials` prefetch with `annotate(material_count=Count("materials"))`.
  3. In the detail: `select_related("created_from_lesson")`, and fetch followups, active run and quiz results in one query each.
  4. Tests: in `tests/lessons/test_views.py` add `django_assert_max_num_queries(12)` for the detail with three attempts and two sheets; assert the attempt query runs once (`CaptureQueriesContext`, count queries containing `lessons_testsubmission`).
- Fix size: M
- Related: B1a-019 (admin N+1), B1f (console list queries)

### B1g-006 — The "ask the gate, create lesson and run, dispatch" pipeline is copied nine times in this slice (thirteen in the repo), over a payload dict nobody owns
- Severity: Medium
- Confidence: Confirmed (counted)
- Category: design / duplication
- Where: `GraphRun.objects.create(` in `services.py:179,256,342,458,496,590`, `attempts.py:208,345`, `followups.py:114` (and `quizzes/attempts.py:188`, `quizzes/services.py:132,197,307`); lesson construction with the two snapshots in `services.py:166-178` and `followups.py:100-113`
- Evidence: each site repeats `authorization = metering.authorize(...)`, `with metering.guard(authorization): GraphRun.objects.create(lesson=…, graph=…, trigger=…, payload={…, **metering.payload(authorization)})`, then `dispatcher.dispatch(run)` after the transaction. The run `payload` is a free dict with the keys `input`, `resume`, `resume_for`, `authorization`, `stopped_in` read in four modules (`runner.py:_input`, `stop_point.py`, `metering.py`, `attempts._generating_run`'s `payload__input__attempt_id`). `FollowupService` reaches into `LessonService` for `.resolver`, `.metering` and `.dispatcher`. `LessonService.create` and `FollowupService.create` each build a `Lesson` with `config_snapshot=snapshot.to_json()` and `settings_snapshot=FlowSettings.load().snapshot()`.
- Impact: any change to what a run carries (a new payload key, a new snapshot, the order of guard and transaction) must be made in nine places; `retry` (B1g-003) already differs from its siblings by one forgotten lock. The CLAUDE.md design asks for a Template Method where an algorithm is shared.
- Recommended fix: introduce one class, `lessons/run_starts.py`:
  - `RunPayload` (frozen dataclass: `input: dict`, `resume: object | None`, `resume_for: str | None`, `authorization: dict | None`, `stopped_in: str | None`) with `to_json()` / `from_json()`; the runner, `StopPoint` and the ledger read it instead of raw dict keys.
  - `MeteredRunStart` (ABC, Template Method): `start(subject, action, size, graph, trigger, payload, client_key)` does lock → checks → authorize → guard(create run) → returns the run; `dispatch` after commit stays in the caller. Subclasses override `checks(subject)` only.
  - `LessonFactory.new(owner, topic, …, snapshot)` for the two lesson constructions.
  Do it one call site at a time with the existing tests green (`test_services.py`, `test_attempts.py`, `test_followups.py` pin the behaviour); add the new class to `docs/architecture/design.md` §4 in the same change.
- Fix size: L (done in steps)
- Related: B1a-009 (idempotency-key formats), B1a-025 (hint copies), B1h (quizzes duplicates the same skeleton)

### B1g-007 — Only the follow-up service has a real-thread concurrency test; the other lesson-lock critical sections are tested one call after another
- Severity: Medium
- Confidence: Confirmed (`grep -n "threading\|transaction=True" tests/lessons/*.py` finds one concurrency test outside slice a)
- Category: test-gap
- Where: `tests/lessons/test_followups.py:264-295` is the only one. Untested races: `AttemptService.start` (two starts of attempt 1 and of a retake: `one_open_attempt_per_lesson`), `AttemptService.submit` (double submit: second must be `attempt_sealed`), `save_answer` (two saves of one question: `locked`), `QuizService.submit` (double click: `already_attempted`), `MaterialService.request_extra` (two requests for one sheet: one run), `CodeService.request_repair` (the cap under two requests), `restore`.
- Impact: these are the places where the code relies on `select_for_update` plus a database constraint. The unit tests prove each branch, but not that the lock is the thing preventing the second writer. Removing a `select_for_update` today would leave the suite green for six of the seven. `docs/process/test-audit.md` G1-G7 added such tests for money, not for the lesson flow.
- Recommended fix: add `tests/lessons/test_lesson_races.py` with the `TestTwoRequestsAtOnce` shape (barrier, two threads, `connection.close()`), one test per row above, plus the `retry` race of B1g-003. Each test asserts both the outcome (one run, one hold) and that the loser got the documented 409. Fail-without proof for each: delete the `select_for_update` line in a throwaway worktree and watch it fail.
- Fix size: M
- Related: B1a-024 (the same gap for the metering seam)

### B1g-028 — A 10,000-character numerical answer makes the grading regex run for seconds with the GIL held (one submit stalls the whole web process)
- Severity: Medium
- Confidence: Confirmed for the regex (measured); Likely for the request path (read, not run: needs the stack)
- Category: security (availability) / performance
- Where: `backend/graph/questions/types.py:108,146` (`NumericalType.NUMBER`, `number`), reached from `backend/lessons/attempts.py:237-271` (`AttemptService.submit` → `_seal` → `AnswerGrader.grade_all`) with the input cap in `attempts.py:82` (`AnswerCleaner.MAX_ANSWER_CHARS = 10_000`); also `MaterialService.grade_practice` (`services.py:526`), whose answers have no length cap at all, and quick quizzes (`quizzes/attempts.py:19,53` reuse `AnswerCleaner`)
- Evidence:
  ```python
  NUMBER = re.compile(r"^\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*([^\d\s.+-].*)?$")
  # python3 -I: NUMBER.match("1"*n + "-")   (a trailing +, - fails the match, so the engine backtracks)
  #   n=1000 -> 0.031 s    n=3000 -> 0.319 s    n=10000 -> 3.607 s     (quadratic)
  ```
  `\d+\.?\d*` can split a digit run between `\d+` and `\d*` in n ways, and the engine tries each. `AnswerCleaner.one` accepts any string up to 10,000 characters, `save_answer` stores it, and `submit` calls `NumericalType.score` for every numerical question inside `transaction.atomic()`. The lesson test of a quantitative topic has three numerical cells (`LessonTestBlueprint.QUANTITATIVE`: standard, difficult, expert).
- Impact: Python's `re` does not release the GIL, so while the pattern runs, nothing else in that uvicorn process runs: no other learner's request, no event stream heartbeat. One crafted submit of a quantitative test (three numerical answers of 10,000 characters) costs about 11 s of the process, repeated at will: attempt 1 of every lesson is free, a retake costs 2 credits. It needs a signed-in account and a quantitative lesson, which any learner has. A practice sheet grade has no length cap, so a body of a few hundred kilobytes would run for hours, but only a lesson that still has a practice sheet (none can be made now) reaches it.
- Recommended fix:
  1. `graph/questions/types.py`: make the pattern unambiguous, `(?:\d+(?:\.\d*)?|\.\d+)`, which is linear; and refuse an answer longer than 64 characters before the regex (`number()` returns `None`), because no real answer is longer. (File is slice h/i's; the cap belongs in `AnswerCleaner` too.)
  2. `lessons/attempts.py`: `AnswerCleaner.MAX_ANSWER_CHARS` stays 10,000 for text; add `MAX_NUMBER_CHARS = 64` applied when the question is numerical, or in `PracticeGradeRequestSerializer` (`max_length`) at least.
  3. Tests: `tests/graph/questions/test_types.py` (a 10,000-digit answer ending in `-` scores 0 in under 50 ms: use `time.perf_counter` with a generous bound, or count regex steps by running with a 50 ms alarm), `tests/lessons/test_attempts.py` (a 10,000-character numerical answer is refused or scored 0 quickly), a view test for the practice grade with an oversized answer. Fail-without proof: restore the old pattern in a throwaway worktree.
- Fix size: S
- Related: B1g-009 (same input path, different failure); MK-05, MK-06 (B2i/B3 test inputs with several numbers; any change to how a number is read must stay linear); B3d

### Low

### B1g-008 — `GET /api/media/{id}` returns 500 for a signature with a non-ASCII character
- Severity: Low
- Confidence: Likely (Python semantics confirmed: `hmac.compare_digest("abc", "é")` raises `TypeError: comparing strings with non-ASCII characters is not supported`; I did not make the HTTP request)
- Category: correctness
- Where: `backend/lessons/media_urls.py:25-32` (`MediaUrlSigner.verify`), called from `views.py:801-804` (`MediaView.get`, `AllowAny`, no throttle)
- Evidence: `return hmac.compare_digest(self._signature(asset_id, expires), str(sig))`. `sig` comes straight from `request.query_params`; `exp` only has to parse as an int and be in the future. The five other `compare_digest` calls in the backend (`accounts/identity/tokens.py:126`, `state.py:70`, `payments/fake.py:48`, `stripe_events.py:40`, `razorpay_events.py:37`) all `.encode()` both sides. `tests/lessons/test_media_urls.py` tampers with ASCII only (`"0"*64`, `"zz"*32`).
- Impact: an unauthenticated request such as `?exp=9999999999&sig=%C3%A9` is an unhandled `TypeError`, a 500 and a logged traceback on a public endpoint whose documented contract is "every way of failing is the same 404". No data is exposed.
- Recommended fix: compare bytes: `hmac.compare_digest(self._signature(...).encode(), str(sig).encode())`. Test: add `lambda a, e, s: (a, e, "é" * 64)` to `test_anything_changed_fails` and a view test expecting 404.
- Fix size: S
- Related: B3 (public endpoint hygiene)

### B1g-009 — A huge integer as a numerical answer makes the attempt impossible to submit (and `1e999` is a 500)
- Severity: Low
- Confidence: Likely (the failing calls are confirmed in Python: `float(10**400)` raises `OverflowError`, `json.loads('{"a": 1e999}')` gives `inf` and `json.dumps` writes it as `Infinity`; the request path is from reading; crafted API call only, the UI cannot send it)
- Category: correctness
- Where: `backend/lessons/attempts.py:79-94` (`AnswerCleaner.one` accepts any `int` and any `float`), `backend/graph/questions/types.py:140-148` (`NumericalType.number` does `float(answer)`), `attempts.py:252-271` (`_seal`)
- Evidence: `PUT …/answers/{qid}` with `{"answer": 99…9}` (400 digits) is stored and locked. `submit` calls `grade_all` inside the transaction, `float()` raises `OverflowError`, the response is a 500, the transaction rolls back and the attempt stays `in_progress` with a locked bad answer. Added in pass 2: `{"answer": 1e999}` parses to `inf`, passes `AnswerCleaner.one` (a `float`) and reaches the JSONB `UPDATE` as `Infinity`, which Postgres refuses (`DataError`, a 500; not confirmed against the database). That one is not stored, so it does not lock the attempt.
- Impact: the learner's own request blocks their own attempt: it cannot be submitted, and because one attempt may be open, no retake can start. Only the learner can do it. Same code is used by the quick quizzes (slice h).
- Recommended fix: in `AnswerCleaner.one`, reject `int`/`float` outside ±1e15, and any non-finite `float` (`math.isfinite`), with `InvalidAnswers`; in `NumericalType.number`, catch `OverflowError` and return `None`. Tests: `test_attempts.py` (save is a 400 for a 400-digit int and for `1e999`) and `graph/questions/test_types.py` (400-digit int is a wrong answer, not an error).
- Fix size: S
- Related: MK-05, MK-06

### B1g-010 — The admin can edit a sealed attempt's questions, status and score
- Severity: Low
- Confidence: Confirmed
- Category: design
- Where: `backend/lessons/admin.py:80-93` (`TestSubmissionAdmin`), `:60-64` (`QuizAdmin`), `:67-70` (`QuizAttemptAdmin`)
- Evidence: `readonly_fields = ["id", "submitted_at", "graded_at", "answers", "result", "error"]`; `questions`, `status`, `awarded`, `available`, `band`, `followup` and `attempt_no` are editable. `Quiz.questions` (the answer keys) and `QuizAttempt` have no read-only fields at all.
- Impact: the invariant "every attempt is immutable once submitted; `seal()` is the only exit" (data-model.md, MK-09) is stated as absolute and enforced against code, but a staff edit bypasses it without an audit entry (the console's change log is not written by the admin).
- Recommended fix: make every field of the three admins read-only (`readonly_fields = [f.name for f in model._meta.fields]`, `has_add_permission` False) unless there is a named support need; if there is, route the edit through the console's `AuditTrail`.
- Fix size: S
- Related: MK-09; B1g-004

### B1g-011 — `LessonService.cancel` makes three writes that are not one unit
- Severity: Low
- Confidence: Likely
- Category: data and transactions
- Where: `backend/lessons/services.py:265-274`
- Evidence: the conditional `update(status=CANCELLED)`, then `self.stops.remember(run)`, then `run.subject.fail(...)` (B1g-001's unconditional write), then `effects.on_stopped`. There is no `transaction.atomic()`. Pass 2: `LessonService.delete` (`services.py:276-288`) has the same shape: it marks the active runs `cancelled`, `settle_open` releases the hold, `erasure.erase` runs, and only then `lesson.delete()`, each in its own transaction. `TestDelete.test_a_failed_erasure_leaves_the_lesson_to_be_deleted_again` proves the lesson survives a failed erase, but not what state it is left in: the runs are already cancelled and the hold already released.
- Impact: a crash or a database error after the first write leaves a `cancelled` run on a lesson that is still in a working stage: Retry needs `failed`, so the learner sees a lesson that is neither running nor retryable; only Delete works (and, after a failed erase, the worker may carry on with a lesson whose runs were cancelled). Money is safe (`HoldReconciler` releases a cancelled run's hold).
- Recommended fix: wrap the three database writes of `cancel` in `with transaction.atomic():` and leave `effects.on_stopped` and the publish after it. For `delete`, keep the order (erase before the row goes is deliberate: a failed erase must leave something to retry), but put the run cancel and `settle_open` in one `atomic()` so they are all-or-nothing, and rely on B1g-002 step 1 so the worker stops once the runs are cancelled. Test: make `stops.remember` raise and assert the run is still `running`; make `settle_open` raise during a delete and assert no run was left `cancelled`.
- Fix size: S

### B1g-012 — A crash between "commit" and "enqueue" leaves a run that is queued and never started
- Severity: Low
- Confidence: Likely
- Category: Celery / data
- Where: the `self.dispatcher.dispatch(run)` that follows each `transaction.atomic()` in `services.py:188,262,350,464,505,596`, `attempts.py:192,248,284`, `followups.py:120`; `lessons/tasks.py:33-39`; `credits/reconcile.py` ("queued/running/paused → never by age", ST-09)
- Evidence: the run row is committed, then `apply_async` is called as a separate step (not `on_commit`, not an outbox). If the process dies between them, the run stays `queued`; `has_active_run` is true for it, so `retry`, `submit`, `request_extra`, `restore` and `request_repair` all answer `RunInProgress` for that lesson. The only exit is the learner's Stop.
- Impact: tiny window, and the failure of a *reachable-but-down* broker is handled (`QueueUnavailable` → run and lesson failed). A deploy that restarts the web process at that instant is the realistic trigger.
- Recommended fix: add to `HoldReconciler`/`credits.tick` (or a new `RunReconciler` in `lessons/`) a step that re-enqueues a run that is `queued`, has an empty `celery_task_id` and is older than five minutes (`start`/`resume` are idempotent per run lock). Test in `tests/lessons/test_tasks.py`: a queued run with no task id is re-dispatched once, a run with a task id is left alone.
- Fix size: M
- Related: B1a-006 (tick), ST-09, ST-10

### B1g-013 — The Celery tasks have no time limit, are two identical functions, and their runner is a module global swapped by tests
- Severity: Low
- Confidence: Confirmed
- Category: Celery
- Where: `backend/lessons/tasks.py:12-21`; `backend/config/settings.py:171-172` (`FLOW_RUN_LOCK_TTL_S`, `visibility_timeout`)
- Evidence: `start_flow` and `resume_flow` both call `RUNNER().execute(run_id)`; the only difference is the name, which `CeleryTaskQueue.enqueue` picks by `run.trigger`. There is no `soft_time_limit` or `time_limit` on either task, and no `CELERY_TASK_TIME_LIMIT` in settings. `RUNNER = FlowRunner  # swapped in tests` is replaced with `monkeypatch.setattr(tasks, "RUNNER", …)` (`test_tasks.py:36`).
- Impact: the settings comment says the lock TTL "must exceed the longest single step of a graph"; nothing enforces it. A step that hangs (a provider client without a client-side timeout, `supports_client_timeout` is per kind) holds one of four worker slots (two on the audit stack) until the process is killed, and after 600 s the lock lapses so Redis redelivers the task to a second worker. The two-task split carries no behaviour.
- Recommended fix: one task `lessons.run_flow` (keep the two names as aliases until the queue is drained, since an in-flight message names the old task); add `soft_time_limit` a little under `FLOW_RUN_LOCK_TTL_S` times the longest legitimate run, handled in `FlowRunner` as a failure with a retryable message; give `FlowRunner` to the task through a small factory (`RunnerFactory.default()`) rather than a global. Test: a runner double that sleeps past the soft limit fails the run and releases the hold.
- Fix size: M
- Related: B1a-006 (same gap on `credits.tick`)

### B1g-014 — The lesson app and the quizzes app import each other; run infrastructure lives in `lessons`
- Severity: Low
- Confidence: Confirmed
- Category: architecture
- Where: `lessons` → `quizzes`: `services.py:22-23` (`quizzes.models`, `quizzes.results`), `origins.py:15` (`quizzes.models`), `events.py:21` (`quizzes.stages`). `quizzes` → `lessons`: 17 imports in `quizzes/` (`attempts`, `services`, `views`, `models`, `erasure`, `sources`, `errors`, `stages`, `presenters`), including `lessons.views` helpers (`parse_id`, `IDEMPOTENCY_KEY`, `LessonCursorPagination`) and `lessons.runner.FlowRunner` (only for `thread_id`).
- Evidence: the shared things are generic: `GraphRun`, `GradableAttempt`, `RunDispatcher`, `TaskQueue`, `has_active_run`, `RunEffects`, `metering`, `IdempotentRequest`, `CheckpointThreads`. They sit in `lessons` because lessons came first. No module-level cycle exists today (`lessons.models` imports nothing from `quizzes`), so it works; but `lessons.erasure` imports `lessons.runner`, which imports the graph registry, just to call a static method.
- Impact: a new importer in the wrong place makes an import-time cycle (`graph` also imports `lessons.models`, and `lessons.services` imports `graph.*`: a third edge). It also means a view helper change in `lessons.views` can break the quiz API. B1a-007 reports the same shape for `credits` and `console`.
- Recommended fix: extract the generic parts into `backend/runs/` (or a package inside `core`): `GraphRun` and its queryset stay (it is a model; moving needs a migration state step, so do it last), then `dispatcher.py`, `effects.py`, `idempotency.py`, `events.py`, `threads.py` (`thread_id` and `CheckpointThreads`), `api_support.py` (`parse_id`, the OpenAPI parameter constants, `LessonCursorPagination`). Leave re-export shims in `lessons` for one release. Add `docs/architecture/design.md` §4 for `runs/`. Do not start before B1h so the quizzes side is read.
- Fix size: L
- Related: B1a-007; `docs/architecture/design.md` refactor backlog

### B1g-015 — `TestSubmissionAdmin`, `GraphRunAdmin`, `QuizAttemptAdmin` and `LessonAdmin` do not select related rows, and `LessonAdmin` renders every user in a dropdown
- Severity: Low
- Confidence: Likely
- Category: performance
- Where: `backend/lessons/admin.py:29-60`
- Evidence: `list_display = ["lesson", …]` / `["quiz", …]` call `Lesson.__str__` (`get_stage_display`) and `Quiz.__str__` (`self.lesson.topic`) per row with no `list_select_related`; `LessonAdmin` has no `raw_id_fields = ["owner"]`, so the change form builds a `<select>` of all users.
- Impact: two queries per changelist row; the change form for a lesson loads the whole user table once there are many learners. Staff-only and small today.
- Recommended fix: `list_select_related = ["lesson"]` (`["quiz__lesson"]` for attempts), `raw_id_fields = ["owner"]`. Test: `test_admin.py` renders each changelist with 20 rows under `django_assert_max_num_queries`.
- Fix size: S
- Related: B1a-019 (same fault in the wallet admin)

### B1g-016 — Media files are deleted inside the delete transaction
- Severity: Low
- Confidence: Likely
- Category: data and transactions
- Where: `backend/lessons/signals.py:7-11`
- Evidence: the `post_delete` receiver calls `instance.file.storage.delete(...)` immediately. `Collector.delete` sends `post_delete` inside its atomic block, so a later failure in the same delete rolls the rows back after the file has gone. Django's documented advice is `transaction.on_commit`.
- Impact: a rare failed delete leaves `MediaAsset` rows whose files are missing; the media view then answers 404 for them (it handles `FileNotFoundError`), so the lesson shows missing figures. Empty `lesson-media/<id>/` directories are also left behind.
- Recommended fix: `transaction.on_commit(lambda: storage.delete(name))`; test with `django_capture_on_commit_callbacks`.
- Fix size: S

### B1g-017 — The run event stream has no per-user cap and no maximum lifetime
- Severity: Low
- Confidence: Likely
- Category: performance / resource
- Where: `backend/lessons/views.py:759-765` (`RunEventsView.get`), `events.py:127-152` (`RunEventStream.events`)
- Evidence: the stream ends only on a terminal event or a client disconnect; each open stream holds one Redis connection (`redis.asyncio.Redis.from_url` per request) and a pub/sub subscription. The route has no throttle (the product brief's early warning 6 lists other unthrottled routes). A run that never ends (a stuck worker) keeps its streams open forever.
- Impact: a script, or a browser tab left on a stuck lesson, can accumulate connections against Redis's client limit. The `finally` block cleans up correctly on disconnect; the gap is only the missing ceiling.
- Recommended fix: end the stream after a maximum (for example 15 minutes, with a final `retry:` hint so `EventSource` reconnects with a fresh snapshot), and share one `redis.asyncio` connection pool per process. Test: a stream with `max_s=0.2` ends and closes its pub/sub.
- Fix size: S
- Related: B3 (throttle policy)

### B1g-018 — Dead code: unused members, an unused exception, a duplicated report helper, and a test that pins a constant nobody reads
- Severity: Low
- Confidence: Confirmed (`grep` outside tests)
- Category: dead-code
- Where: `LessonQuerySet.active` (`models.py:37-39`), `GraphRun.TERMINAL` (`models.py:394`, pinned by `test_models.py:202-208`, which asserts the constant equals the same literal), `MaterialService.kinds` (`services.py:512-513`), `QuestionBank.retire` (`bank.py:63-64`), `errors.AttemptInProgress` (`errors.py:135`), `MaterialsSection.size` (`reports.py:139-146`; `lines()` re-implements it with a lambda table), `SubmissionDeduplicator` (used only by migration 0003).
- Impact: small. `TERMINAL` is also misleading (it contains `PAUSED`, which is not final, and `events.TERMINAL_EVENTS` means something different).
- Recommended fix: delete the first six and the test that pins `TERMINAL`; make `MaterialsSection.lines` call `self.size`.
- Fix size: S

### B1g-019 — Tests: stale headers list use cases that have no test, and one guard test is blind to the code it guards
- Severity: Low
- Confidence: Confirmed
- Category: test-gap
- Where: (a) `tests/lessons/test_services.py:49-52` ("the test can be submitted once… two submits slip past the first check together… unique constraint") and `tests/lessons/test_models.py:21-22` ("a test submission starts as grading and goes with its lesson", "a lesson has at most one test submission"): no test in either file matches these (attempts replaced the single submission). (b) `tests/lessons/test_attempts.py:433-455` (`TestOnlySealWritesAnAttemptsAnswers`).
- Evidence for (b): the AST scan looks for `.update(answers=…|questions=…)` in files that contain the text `TestSubmission`. The one real writer of the sealed fields, `GradableAttempt.seal` in `lessons/gradable.py:69-84`, uses `type(self)._default_manager….update(answers=…)` and the file does not contain `TestSubmission`, so the scan never opens it; the allow-list still names `lessons/models.py` as the home of `seal`. The scan also misses `bulk_update`, `save(update_fields=…)` and `update(**fields)`, and it takes 13.5 s (test-audit §1). It would stay green if another module wrote answers through any of those.
  Pass 2 confirmed (b) by reading the guard: its allow-list names `lessons/models.py`, but `seal` now lives in `lessons/gradable.py`, whose text never contains `TestSubmission`, so the scan skips the one file that does write `answers=`; and the same guard's line 453 only matches calls whose receiver text contains `TestSubmission`, which `type(self)._default_manager.filter(…).update(…)` does not. Also stale: `tests/lessons/test_admin.py` header ("and is blank before grading": no such test, see B1g-031).
- Impact: contract drift in headers (CLAUDE.md: "each use case has a test and each test belongs to a use case"), and a guard that looks stronger than it is.
- Recommended fix: delete the stale header bullets; replace the scan with a database guard that does the real job (the cheapest is a test that every write path goes through `seal`: a `TestSubmission` subclass whose `Meta.default_manager` records `update` kwargs, or a Postgres trigger like the ledger's) or, if a text scan stays, scan for the three call shapes above in every file that references either `GradableAttempt` or `_default_manager`, and fix the allow-list.
- Fix size: S–M

### B1g-020 — FlowSettings defaults are retyped as literals in about a dozen places
- Severity: Low
- Confidence: Confirmed
- Category: configuration
- Where: `lessons/services.py:564` (`DEFAULT_REPAIR_LIMIT = 2`), `lessons/outcome.py:41` / `lessons/offers.py` (`Thresholds()` 30/90), `graph/grading.py:118-135` (`2`, `True`), `graph/questions/planner.py:35-37` (5/1/2), `graph/alignment.py:26,33` (3/2), `graph/validators/diagnostic.py:19,30`, `graph/prompts/diagnose.py:23-24`, `graph/nodes/author.py:200`, `graph/validators/lesson.py:129`, `graph/attempt_stores.py:100-103`
- Evidence: each does `settings.get("key", <literal>)` over `lesson.settings_snapshot`, and each literal repeats the model field's `default=` (`lessons/models.py:469-520`). Some are needed (a lesson made before a setting existed has no key), but the fallback is "the default at the time", which is a value of its own, not a copy of today's.
- Impact: low today; the next default change (say the Fail line) has to be made in the model and in up to three fallbacks.
- Recommended fix: one `FlowSettingsSnapshot` class (`lessons/flow_settings.py`) with typed accessors and a `LEGACY_DEFAULTS` table, built from a snapshot dict; callers take the object. Test: every `FlowSettings` field has an entry (the `StoredRenames` guard idea, but for a live need).
- Fix size: M

### B1g-021 — Files and modules over the size line, and untyped public signatures
- Severity: Low
- Confidence: Confirmed
- Category: code-quality
- Where: `views.py` 813 lines (27 views), `serializers.py` 710, `services.py` 624 (five service classes with no shared state), `models.py` 549; tests `test_services.py` 1,322 and `test_views.py` 1,151. `ruff --select ANN001,ANN201` (migrations excluded): 186 untyped arguments and 75 untyped public returns in `lessons/`. mypy is not configured.
- Impact: navigation and review cost; `services.py` mixes the lesson, quiz, sheets and code use cases and `AttemptService`'s collaborators.
- Recommended fix: split behaviour-neutrally: `services/lesson.py`, `quiz.py`, `materials.py`, `code.py`, `dispatch.py` behind the current import path (`services/__init__.py` re-exports), `views/` by tag (the file already groups by `*_TAG`), `serializers/` the same. Do it with B1g-006 so a file is moved once. Type the constructors' `RegistryResolver`/`EventPublisher` and the `lesson`/`user` arguments first.
- Fix size: M
- Related: B1a-022 (linters)

### B1g-022 — Docstrings broken mid-sentence by a re-wrap, and one with a stray quote
- Severity: Low
- Confidence: Confirmed
- Category: code-quality
- Where: `lessons/gradable.py:1-3` ("…the learner's" / "answers…"), `lessons/followups.py:75-78` ("…two requests at" / "once make one lesson…"), `lessons/offers.py:30-33` ("follow-up is" / "a low rater…"), `lessons/models.py:351-353` (`GraphRunQuerySet.owned_by`: the docstring contains `for"` newline `" lessons.` because two string pieces were joined)
- Impact: cosmetic; same cause as B1a-010 (a one-off re-wrap).
- Recommended fix: re-join by hand (CLAUDE.md forbids a bulk script).
- Fix size: S
- Related: B1a-010

### B1g-023 — Operator, migration and report code that runs in no learner path stays in the runtime package
- Severity: Low
- Confidence: Confirmed
- Category: code-quality
- Where: `lessons/renames.py` (140 lines), `first_sets.py` (83), `submissions_cleanup.py` (31): used only by migrations 0003, 0006, 0008 and 0019; their guard `tests/lessons/test_renames.py:126-139` fails the suite when any lessons model gains a JSON column that is not listed in `StoredRenames.UNTOUCHED_COLUMNS` (a production-code constant); migrations 0008 and `first_sets.py` import `graph.questions.dedupe.StemHash` although the comment says a migration "must not depend on later code".
- Evidence: adding any new JSON column to a lessons model fails a test about a rename done in October and sends the developer to edit a runtime class.
- Impact: a recurring small tax, and a migration that breaks if `StemHash` moves.
- Recommended fix: see B1g-024 (squash). Short of that, move the four helper modules to `lessons/migration_support/`, copy `StemHash` into the migration, and turn the column guard into a plain list in the test file.
- Fix size: S
- Related: B1g-024; `docs/process/test-audit.md` decision 9

### B1g-029 — `POST /lessons/{id}/versions/{n}/restore` is unthrottled and each call stores a full copy of the lesson code
- Severity: Low
- Confidence: Likely (code reading; not run)
- Category: security (abuse) / data
- Where: `backend/lessons/services.py:602-624` (`CodeService.restore`), `backend/lessons/views.py:452-463` (`LessonVersionRestoreView`; no `get_throttles`, no default throttle class in `REST_FRAMEWORK`)
- Evidence: every call does `LessonVersion.objects.create(lesson=…, code_version=lesson.code_version, code=lesson.code, code_parts=lesson.code_parts, …)` and then bumps `code_version`. Once a lesson has one earlier version (one repair has happened), the learner can restore version 1, then the version just saved, and so on without a limit; each call adds a row of the size of the lesson document. There is no cap like the repair cap (`max_auto_runtime_repairs`).
- Impact: an authenticated learner can grow their own lesson's version table by a document per request (a lesson's code is tens to hundreds of kilobytes). It costs the owner nothing, so it is storage abuse rather than a bug in normal use.
- Recommended fix: keep at most N versions per lesson (say 10, in `FlowSettings` as `max_kept_versions`): after creating the new row, delete the oldest beyond N; and give the restore view a scoped throttle (`lesson_restore`, 30/hour, added to `DEFAULT_THROTTLE_RATES` and `.env.example`). Test: restoring 12 times leaves 10 versions and the 31st call in an hour is a 429.
- Fix size: S
- Related: product brief early warning 6 (unthrottled routes); B3d

### B1g-030 — A runtime-repair request spends the lesson's repair allowance even when the queue was down and nothing ran
- Severity: Low
- Confidence: Likely
- Category: correctness
- Where: `backend/lessons/services.py:575-597` (`CodeService.request_repair`), `services.py:72-86` (`RunDispatcher.dispatch`)
- Evidence: `Lesson.objects.filter(pk=…).update(runtime_repairs=lesson.runtime_repairs + 1)` and the run row are written in the transaction; `dispatch` follows. When the broker is unreachable, `dispatch` marks the run failed and calls `run.subject.fail(...)`, which does nothing for a `ready` lesson, and the counter is not given back. The docstring says "each request counts … whether or not the repair succeeds, so a crash the model cannot fix cannot loop"; a request that never reached a worker is not that case.
- Impact: after two broker blips during a lesson's life, a learner whose lesson crashes in the browser can no longer be repaired (`409 repair_limit_reached`). Rare; the learner's only way out is to start another lesson.
- Recommended fix: in `RunDispatcher.dispatch`'s `except QueueUnavailable`, for a `runtime_repair` run, give the count back (`Lesson.objects.filter(pk=…, runtime_repairs__gt=0).update(runtime_repairs=F("runtime_repairs") - 1)`), or make `RunEffects.on_stopped` do it for the `RUNTIME_REPAIR` graph. Test in `tests/lessons/test_services.py::TestRequestRepair`: a broken queue leaves `runtime_repairs` at 0.
- Fix size: S

### B1g-031 — Tests: behaviour with no test, a vacuous test, a conditional assertion, and header lines that no test backs
- Severity: Low
- Confidence: Confirmed
- Category: test-gap
- Where:
  1. `backend/lessons/signals.py:7-11` (`delete_media_file`, the only thing that removes a lesson's image and GIF files, promised by `docs/architecture/data-model.md:189` and by `LessonService.delete`'s docstring): `grep -rn "delete_media_file\|post_delete\|storage.delete" tests/` finds no test of it, so deleting a lesson or an account could leave the files behind with every test green.
  2. `tests/lessons/test_attempt_views.py:491-492` (`test_the_gate_helper_is_a_counting_gate`): `assert SharedCountingGate.authorized == [] and RefusingGate is not None`. It tests a test helper, and `RefusingGate is not None` cannot fail (the module imports it).
  3. `tests/lessons/test_attempt_views.py:170`: `assert gate.actions_asked() == ["test.retake"] if hasattr(gate, "actions_asked") else len(gate.authorized) == 1`. `SharedCountingGate` has no `actions_asked` (nor `actions`), so only the `else` branch ever runs and it counts asks without checking which action was asked; the test name says "asks the gate once" for a retake.
  4. `tests/lessons/test_admin.py` header: "the test submissions changelist shows each score … and is blank before grading": no test renders a submission with no result.
  5. `tests/support/fixtures.py:RecordingQueue.runs` is a class-level list shared by every instance and reset only by the `queue` fixture; a test that builds a service without that fixture appends to it silently. `RecordingQueue.enqueue` also never sets `celery_task_id`, which `CeleryTaskQueue` does (nothing reads that column but the admin; B1g-012's fix would be the first reader).
- Impact: small each; the first one is a promise (RT-05 / data-model) with nothing behind it.
- Recommended fix: (1) add `tests/lessons/test_signals.py`: create a `MediaAsset` with a file in a temporary `MEDIA_ROOT`, delete its lesson (and, separately, the owner), assert the file is gone; (2) delete the test; (3) add the `actions` property that `CountingGate` has (`[str(context.action) for context in …]`) to `SharedCountingGate` and assert `gate.actions == ["test.retake"]`; (4) add the blank-score case; (5) make `RecordingQueue.runs` an instance list and let `queue` install the instance.
- Fix size: S
- Related: B1g-019, B1g-016

### B1g-032 — `manage.py flow start` does not turn a refusal into a command error, and it charges the learner's credits through the real gate
- Severity: Low
- Confidence: Confirmed (code reading)
- Category: code-quality
- Where: `backend/lessons/management/commands/flow.py:74-80` (`StartFlow.run`); compare `AnswerFlow`, `ChooseFlow`, `SheetFlow` and `RetryFlow`, which all catch `APIException`
- Evidence: `LessonService(queue=self.queue(options)).create(...)` is called bare. `create` raises `LessonNotConfigured` (503), `ActionRefused` or `InsufficientCredits` (402) as `APIException`s, so the operator sees a stack trace where the other verbs print `CommandError: <reason>`. The service is built with the configured gate (`ACTION_GATE`), so `flow start --email learner@…` asks the credit gate and spends that learner's 3 credits (or 10 for a self-rated lesson), unless the account is `credits_exempt`.
- Impact: operator surprise only; but a staff member using the command against a real account takes credits without a ledger reason that says "operator".
- Recommended fix: wrap the call like its siblings; add `--free` that builds the service with `OpenGate` (the documented no-credits gate) and print which gate is used; document in the command help that the real gate is the default. Tests in `tests/lessons/management/commands/test_flow.py`: a refusal prints the reason as a `CommandError`.
- Fix size: S

### Info

### B1g-024 — Decision to revisit: squash the 22 lessons migrations before the first deployment
- Severity: Info
- Confidence: Likely
- Category: design
- Where: `backend/lessons/migrations/0001…0022` (1,236 lines; 8 `RunPython` steps), `tests/lessons/test_{migrations,attempt_migrations,first_set_migration,retire_three_sheets_migration}.py`, `test_lesson_entry_columns.py::TestMigrations`, `test_followup_columns.py::TestMigration` (≈ 60 s of suite, marked `migration`)
- Evidence: `docs/process/test-audit.md` decision 9 keeps the legacy readers "until you say all stored data is migrated". The product has not been deployed (the runbook calls this the first deployment), so no production data exists to migrate. Pass 2 measured how much test code serves the legacy shape (a lesson test with short and long answers that no new lesson can have, graded later by the `grade_test` graph): `TestSubmitLessonTest`, `TestRegrade`, `TestGradingStops` and the `final_test=make_final_test()` fixtures in `test_services.py` (about 270 lines), `TestLessonTest` in `test_views.py` (about 145 lines), the legacy cases in `test_attempts.py`, `TestRegrade` in `test_attempt_views.py`, and `submissions_cleanup.py`, `renames.py`, `first_sets.py` with their tests (about 650 lines). For a lesson test the route they cover (`AttemptService._seal` with `pending`, `regrade`, `AttemptOutcome.graded`) never runs for a lesson made today; quick quizzes (slice h) still use the same `grading` and `failed` statuses, so only the lesson-side half can go.
- Impact: none today; after launch every data migration has to stay forever.
- Recommended fix (a decision, not a bug): before the first deploy, regenerate `0001_initial` from the models (one `squashmigrations` or a fresh `makemigrations` on an empty database), delete the `RunPython` data steps and their five test files, and delete `renames.py`, `first_sets.py`, `submissions_cleanup.py` and `test_renames.py`. Only valid if every developer database (and the Supabase one) can be recreated; tell the user first.
- Fix size: M

### B1g-025 — Already planned: `if kind` chains and module-level helpers
- Severity: Info
- Where: `lessons/events.py:54-76` (`RunEventTranslator.translate`, McCabe 8, the only function in the slice above 7), `lessons/reports.py` (`MaterialsSection`), module functions `has_active_run`, `parse_id`, `channel`
- Note: both rows are in `design.md`'s refactor backlog as open. Close them when `events.py` is next touched; add the Open/Closed registry in B1g-014's `runs/` package.

### B1g-026 — Cross-slice pointers (not findings of this slice)
- Severity: Info
- `FlowRunner`'s failure text reaches `Lesson.error` and `RunSerializer.error`, which this slice's serializers expose to the learner: B1a-008.
- The throttle gaps on retry, choice, materials, quiz attempt and repair (product brief early warning 6): B3; `LessonRepairView` is bounded by `max_auto_runtime_repairs`, retry/choice/sheets by credits.
- `MaterialService.size_of("sheets")` hard-codes `"sheets": 2`, a second copy of `len(SheetKinds.CHOICE)` that pricing depends on: B1a-025.
- The documented lock order (order row → wallet row → buckets) does not mention the lesson row, which five services take before the wallet lock (`QuizService.submit`, `choose`, `request_extra`, `AttemptService.start`, `FollowupService.create`); no inverse order exists in the code I read, but `docs/architecture/design.md` §4.26 should say "lesson → wallet".

### B1g-027 — Linter summary
- Severity: Info
- `ruff check backend/lessons tests/lessons` → no findings; `ruff format --check` → 86 files formatted; `ruff --select C901` over `backend/lessons`: one function above 7 (`translate`, 8), `QuizService.submit` at 7, and nine at 6 (`events`, `forward`, `forwards`, `verify`, `_walk`, `_apply`, `of`, `_execute`, `check_quiz_result`); `PLR0913` too many arguments: `AttemptService.__init__` (8), `LessonService.create` (10, keyword-only), `FlowRunner.__init__` (9, slice a); `ANN001`/`ANN201`: 186/75 (B1g-021). No mypy configuration exists.

### B1g-033 — Pointer for B4 and D1: lesson media files live on the local disk and are shared only by the development bind mount
- Severity: Info
- Where: `backend/lessons/models.py:225` (`MediaAsset.file`, default storage), `backend/config/settings.py:133-134` (`MEDIA_ROOT`), `docker-compose.yml` (`backend` and `worker` both mount `./backend:/app`, so `backend/media` is one directory), `docs/architecture/data-model.md:189` ("Local `MEDIA_ROOT` for now. Swappable to Supabase Storage through `django-storages` later")
- Note: the worker writes a lesson's images and the web process serves them (`MediaView`). That works in the development stack because both containers bind-mount the same folder. A production deployment that runs the web process and the worker as separate containers or hosts without a shared volume would show lesson images as `404` (the rows exist, the files are on the other machine), and a redeploy with no volume loses them. This is a known, documented "for now" (not a bug), but it is a launch dependency: B4 and D1 should confirm the production plan (a shared volume, or `django-storages` with `MediaView` redirecting to a signed object URL) and that `MEDIA_ROOT` is on it. `LessonService.delete` and B1g-016 rely on the same storage.

## 4. What's good

Keep these when fixing the above:

- **Ownership by construction.** `Lesson.objects.owned_by(user)` and `GraphRun.objects.owned_by(user)` are the only way the views start a query, and a stranger's id is a 404. Every view carries `@extend_schema` (tags, summary, request and response).
- **Learners never see keys.** `Quiz.public_questions` and `AttemptQuestions.SHOWN` over `public_question` are allow-lists, not strip-lists; tests assert no response carries an answer key (`test_attempt_views.py` `LEAKS`, `SECRETS` in `test_attempts.py`).
- **The database backs the rules.** `one_open_attempt_per_lesson`, `unique_attempt_no_per_lesson`, `one_followup_per_level`, `a_followup_has_a_level`, `a_run_belongs_to_one_subject`, `unique_first_set_position`, `self_rating_is_one_to_ten_halves`; `GradableAttempt.seal()` is a conditional update that does nothing twice.
- **Lock, then look.** `select_for_update` on the lesson before checking stage, run and existing sheets (`QuizService.submit`, `MaterialService`, `CodeService`, `AttemptService`, `FollowupService`), and the real-thread test for follow-ups (`TestTwoRequestsAtOnce`) is the model for B1g-007.
- **Refusal before creation.** The gate is asked before any row exists (`LessonService.create`, `FollowupService.create`, `_begin_retake`), `guard()` releases it when row creation fails, and tests assert a refusal creates nothing.
- **One error shape.** Every domain refusal is an `APIException` with a stable `code`, `extra` for what the client acts on (`already_exists` with `kinds` or `lesson_id`), formatted once by `ApiErrorFormatter`.
- **Origins cannot be probed.** `OriginVerifier` answers a missing, someone else's and an ungraded attempt with the same words; a client cannot claim a follow-up or a quiz-result origin.
- **Signed media.** HMAC with an expiry, magic-byte sniffing of the downloaded file (raster types only), `nosniff`, `private` cache, and one 404 for every failure (apart from B1g-008).
- **The stream subscribes before it reads the snapshot**, so nothing published in between is lost; a late connection gets the snapshot then the terminal event (`events.py:127-152`).
- **Real-thing tests where they matter.** Checkpoint erasure runs against the real LangGraph Postgres saver; `test_stranded.py` builds real LangGraph threads (so a LangGraph upgrade that renames `branch:to:` fails a test); `FakeThreads`, `RecordingQueue`, `CountingGate`, `RefusingGate` are injected fakes, not patches. Test files all start with the contract header, and names state behaviour.
- **The spec rules of this slice hold.** Pass 2 compared the lesson-side half of these rules with the code (the prices and the ledger are B1a/B2a): PR-06 (attempt 1 free, a retake asks `test.retake` before any row exists), PR-09 to PR-12 (the services pass the size hints the price rules read: `sheets`, `grounding`, `choice`, `perfect`, `attempt_no`; both kinds in one request, `409 already_exists` naming the kinds, no practice sheet), ST-02 to ST-06 (the gate is asked before creation; `guard()` releases it when creation fails; Stop and delete settle `cancelled`; Retry asks again as a resume), BD-01 to BD-07 (bands on whole marks through `Thresholds` from the lesson's own snapshot; the Foundation offer counts only earlier graded attempts at or above the Fail line; one follow-up per level by constraint and by lock; the name is a template with a suffix, never a link to an existing lesson), MK-09 to MK-11 (forward-only answers, `seal()` conditional, an all-blank attempt stored, scored 0 and not reported as activity; quiz keys never served before the attempt), LS-05 (signed media, 6 h) and RT-05 (checkpoint threads `<id>` and `<id>:<run>` and `ModelCall` rows erased before the row goes). Findings on these rules are only about races (B1g-001 to 003), the erase being undone (002, 004) and missing tests (007, 031).
- **Retake timing is right.** `started_at` is reset when a retake's questions are ready (`graph/nodes/bank.py:132`), so `duration_s` excludes the generation wait.
- **Operator tooling is clean.** `manage.py flow` is a Command pattern (`Subcommand` ABC, one class per verb); `stranded_threads`, `backfill_concept_index` and `setup_checkpointer` are thin and injectable.

## 5. Coverage ledger

Source (all read in full unless noted):

| Unit | Status |
|---|---|
| `lessons/models.py` | reviewed |
| `lessons/stages.py` | reviewed |
| `lessons/services.py` (`RunDispatcher`, `LessonService`, `QuizService`, `MaterialService`, `CodeService`) | reviewed |
| `lessons/views.py` (27 views) | reviewed |
| `lessons/serializers.py` | reviewed |
| `lessons/attempts.py`, `gradable.py` | reviewed |
| `lessons/bank.py`, `followups.py`, `offers.py`, `origins.py`, `outcome.py` | reviewed |
| `lessons/first_sets.py`, `renames.py`, `submissions_cleanup.py` | reviewed |
| `lessons/events.py`, `reports.py`, `document.py`, `media_urls.py` | reviewed |
| `lessons/erasure.py`, `checkpoints.py`, `stranded.py` | reviewed |
| `lessons/concept_backfill.py`, `concept_links.py`, `sheet_requests.py` | reviewed |
| `lessons/signals.py`, `tasks.py`, `urls.py`, `admin.py`, `apps.py`, `errors.py` | reviewed |
| `lessons/management/commands/{flow,backfill_concept_index,setup_checkpointer,stranded_threads}.py` | reviewed |
| `lessons/migrations/0001`–`0022` | partial — read 0008, 0010, 0016, 0020, 0021, 0022 in full and the rest by size and `RunPython` list; no dangerous live-table operation found (no non-concurrent index on a large table, no backfill loop in a schema step); `makemigrations --check` not run (B2e) |
| Slice-a files read only for context: `runner.py`, `metering.py` (lines 255-330), `idempotency.py` (fingerprint line), `tasks`→`config/settings.py` Celery block | context only (owned by B1a) |
| `graph/questions/types.py` (lines 100-200), `graph/questions/blueprint.py` (1-80), `graph/followups.py` (`Passes`), `graph/scoring.py` (`ScoreBand`), `graph/grading.py` (lines 40-250), `graph/nodes/bank.py:130`, `core/exceptions.py`, `config/settings.py` (Celery, throttle, media blocks) | context only, for B1g-009, B1g-028, B1g-001 and the error shape |

Tests (`tests/lessons/` and support):

| Unit | Status |
|---|---|
| `test_attempts.py` | reviewed (all 489 lines) |
| `test_erasure.py`, `test_tasks.py` | reviewed (full) |
| `test_media_urls.py` | reviewed (tamper list and view tests) |
| `test_services.py` | reviewed (pass 2: all 1,322 lines) |
| `test_views.py` | reviewed (pass 2: all 1,151 lines) |
| `test_attempt_views.py` | reviewed (pass 2: all 492 lines) |
| `test_offers.py` | reviewed (pass 2: all 227 lines; the worked examples pin BD-03 to BD-05) |
| `test_admin.py`, `management/commands/test_setup_checkpointer.py` | reviewed (full) |
| `test_followups.py` | partial — header, all test names, `TestTwoRequestsAtOnce` in full; bodies of `TestNames`, `TestCreate`, `TestTheGate`, `TestModelsNeeded` not read |
| `test_events.py` | partial — header, names, `TestPublisher`, `TestStream` and `TestRunSnapshot` in full; `TestRunEvent` and `TestTranslator` bodies not read |
| `test_stranded.py` | partial — header, all test names, imports; bodies not read |
| `management/commands/test_flow.py` | partial — header, all 19 test names, first 50 lines; bodies not read |
| `test_models.py`, `test_stages.py` | partial — header, names, the `TERMINAL` and `advance_to` tests; `test_stages.py` by name only |
| `test_bank.py`, `test_origins.py`, `test_outcome.py` | partial — header and all test names; assertions not read |
| `test_document.py`, `test_checkpoints.py`, `test_concept_backfill.py`, `test_concept_links.py`, `test_reports.py`, `test_followup_views.py`, `test_attempt_models.py`, `test_lesson_entry_columns.py`, `test_followup_columns.py`, `test_submissions_cleanup.py`, `test_renames.py` (guard test read) | partial — header and test-name list only |
| `test_migrations.py`, `test_attempt_migrations.py`, `test_first_set_migration.py`, `test_retire_three_sheets_migration.py` | partial — header only (marked `migration`, skipped in the everyday run) |
| Every file above, by script (pass 2) | a scan for tests with no `assert`: four, all "must not raise" tests (`test_the_default_settings_are_valid`, `test_a_batch_of_five_to_ten_is_accepted`, `test_a_database_without_checkpoint_tables_has_nothing_to_delete`, `test_a_publisher_failure_never_breaks_the_run`), which is what they say they are; 802 test functions in `tests/lessons/` in all (slice a's included) |
| `tests/support/fixtures.py`, `tests/support/first_sets.py`, `tests/support/gates.py`, `tests/support/question_data.py` (first 60 lines), `tests/conftest.py::make_lesson` | reviewed |
| `test_action_gate.py`, `test_metering.py`, `test_effects.py`, `test_idempotency.py`, `test_runner.py`, `test_run_subject.py`, `test_activity.py` | not in this slice (B1a) |

Tests were not run (they need the docker Postgres and Redis, and this agent does not own the stack). The only part that needs neither is the pure-Python timing and exception checks listed in section 6.

What is still open for a continuation (optional, expected yield low): the assertion bodies of the test files marked "partial" above (about 1,900 lines, mostly migration, report, legacy-rename and name-only files). Every finding of this report comes from files that were read in full.

## 6. Commands run (no secret output)

- `git status --short`; reads of `docs/audit/AUDIT-RULES.md`, `RUNBOOK.md`, `STATUS.md`, `00-product-brief.md`, `00-scope-map.md` §1 and §4.1, `docs/architecture/design.md` (refactor backlog), `docs/process/test-audit.md` (first 80 lines)
- `wc -l` over every file in scope
- `backend/.venv/bin/ruff check lessons ../tests/lessons --statistics` and `ruff format --check lessons ../tests/lessons`
- `ruff check lessons --isolated --select C901 --config 'lint.mccabe.max-complexity=7'` (and `=5`, 10 of them listed above), `--select PLR0913,PLR0915,PLR0912`, `--select ANN001,ANN201 --exclude '*/migrations/*'`
- `grep -rn` for `GraphRun.objects.create(`, `select_for_update`, `pre_delete|post_delete|delete_model|delete_queryset`, `compare_digest`, `TIME_LIMIT`, `.advance_to(`, `settings_snapshot|settings.get(`, unused members (`.active()`, `.kinds(`, `.retire(`, `TERMINAL`)
- `python3` (stdlib only, in `/tmp`): `hmac.compare_digest("abc", "é")` raises `TypeError`; `float(10**400)` raises `OverflowError`; a 400-digit integer parses as a JSON `int`
- Pass 2: `python3 -I` with `re` only: `NumericalType.NUMBER.match("1"*n + "-")` took 0.031 s (n=1,000), 0.319 s (3,000), 3.607 s (10,000), so it is quadratic (B1g-028); `json.loads('{"a": 1e999}')` gives `inf` and `json.dumps` writes `Infinity` (B1g-009)
- Pass 2: `ruff check` and `ruff format --check` over `backend/lessons` and `tests/lessons` re-run: clean (86 files formatted); `ruff --select C901` at 6: only `translate` (8) and `submit` (7)
- Pass 2: an AST scan of `tests/lessons` for test functions with no `assert` (four, all "must not raise"); `grep -rn` for `delete_media_file|post_delete|storage.delete` in `tests/` (none), `celery_task_id` (written in `tasks.py`, read only by the admin), `AnswerCleaner` (shared by `quizzes/attempts.py`), `GraphRun.objects.create(` and `select_for_update` over `lessons/` and `quizzes/`
- `radon` and `mypy` were not run: `radon` is not in the project venv and the attempt to fetch it with `uvx` was refused by the sandbox (no network package fetch allowed in this run); McCabe numbers come from `ruff --select C901`; mypy is not configured (B1g-021)
- No Docker, no stack, no network, no live model call, no secret read.
