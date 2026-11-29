# B1h: Quick quizzes (backend quality, with B2-style rule checks)

Saved by the orchestrator from the agent's hand-back (the agent may not write report files). Evidence and fix text are condensed from the agent's message; finding IDs, severities, places and fixes are kept.

## 1. Header
- Stage B1h, slice h. Agent: audit-backend-quality, Sonnet 5.5. Mode: read-only. Live tokens/spend: 0.
- Baseline: tag `audit-baseline-2026-11-21`, SHA `c56dc680c3c238d948894a63bb2b21cc09182bcb`; HEAD equals the tag (`git diff --stat` over backend and tests is empty). An untracked `backend/.coverage` appeared during the run, not from this agent (another agent running pytest).
- Date 2026-11-23. No tests run, no Docker, no browser.

## 2. Summary
- Slice h follows the project's object model closely: pure domain classes (`QuizConfig`, `SourceSplit`, `DifficultyMix`, `AdaptiveLadder`, `QuizBlueprint`), thin views, the gate asked before rows exist, row locks and conditional updates, answer keys held by allow-lists, thorough tests.
- No Critical or High; no wrong charge, mark, band or answer leak found.
- Rules QZ-01, 02, 04, 05, 06, 08, 09, PR-07, PR-08, GR-03, MK-09, MK-10 read correctly against the code.
- Counts: Critical 0, High 0, Medium 3, Low 15, Info 2.
- Main findings: B1h-001 (QZ-07 lenient join untested), B1h-002 (heavy JSON columns loaded on list/detail), B1h-003 (`topic.traits` budget is per layer, failures never cached).
- ruff: 0 findings. radon: no function D or worse, 5 are C; all files MI grade A. No mypy configured.

## 3. Findings

### B1h-001 — The lenient quiz join (QZ-07) is untested, while a test header claims it
- Severity: Medium · Confidence: Confirmed · Category: test-gap
- Where: `backend/graph/nodes/questions.py:107-142` (`QuestionRound.__init__(strict)`, `close`); `backend/graph/builders.py:518,548` (`QuestionRound(strict=False)`, only `QuickQuizGraphBuilder`); `tests/graph/test_quiz_graph.py:9-24` (header) and `:349-357` (`TestAQuizThatCannotBeFilled`).
- Evidence: the header says a quiz that cannot be filled whole keeps the questions it has, with a warning. The class has only `test_a_quiz_with_no_usable_question_fails`. `grep -rn "strict" tests/graph` finds only an unrelated `test_nullable.py`; the text "The quiz has N of M questions" is in no test. Branch: `if not self.strict and accepted: kept = ctx.warn(...); return RoundResult(COMPLETE, ...)`.
- Impact: the rule that a 9-of-10 quiz is delivered rather than failed is exercised by no test. Flipping `strict` or the `accepted` guard would turn recoverable shortfalls into failed quizzes with refunds, and nothing would go red. It is also the only code path for `persist_attempt` handling gaps in cell indexes.
- Recommended fix: in `TestAQuizThatCannotBeFilled` script `test.generate` so one batch drops its last question each round; assert `persist_attempt` ran, 9 questions in order, quiz `ready`, `state["warnings"]` has "The quiz has 9 of 10 questions", a `warning` event emitted. Add three unit cases on `QuestionRound.close` in `tests/graph/nodes/test_questions.py` (strict=False partial → COMPLETE+warning; strict=False none → SHORT; strict=True partial → SHORT). Fail-without proof in a throwaway worktree: change `builders.py:518,548` to `QuestionRound()`.
- Fix size: S · Related: QZ-07; docs/process/testing.md

### B1h-002 — List, detail and recommendation reads load large JSON columns they do not need, and read attempts up to three times
- Severity: Medium · Confidence: Likely (not measured) · Category: performance
- Where: `backend/quizzes/views.py:94` (`get_queryset`); `quizzes/presenters.py:19-36,38-68`; `quizzes/attempts.py:68-76` (`history`); `quizzes/recommendations.py:31` (`select_related("lesson")`).
- Evidence: `prefetch_related("attempts")` loads `questions` (answer keys, rubrics, up to 30), `answers` and `result` for each attempt, though `summary()` reads only status/available/attempt_no. Detail calls `history()`, `open()` and `summary_without_attempts()` (which calls `summary()`), so up to three reads of every attempt with its JSON. Recommendations pull every column of up to 10 `Lesson` rows including `config_snapshot` and `settings_snapshot`.
- Impact: a learner with many attempts at a 30-question written quiz makes each list page (20 quizzes) and each polled detail load pull hundreds of KB to MB. Not a correctness bug.
- Recommended fix: `Prefetch("attempts", queryset=QuickQuizAttempt.objects.only("id","quiz_id","attempt_no","status","awarded","available"))` in `QuizListCreateView.get_queryset`; `.defer("questions","answers","result")` in `QuizAttemptService.history`; build identity fields directly in `QuizPresenter.detail` and delete `summary_without_attempts`, passing loaded attempts to `history`; `.select_related("lesson").only(...)` in recommendations. Tests: `django_assert_max_num_queries` (list ≤ 4, detail ≤ 6), assert deferred fields. Fail-without: revert the prefetch.
- Fix size: S-M · Related: B1h-007

### B1h-003 — `topic.traits` runs inside learner requests with a per-layer budget, no overall cap, and no negative cache
- Severity: Medium · Confidence: Likely (not measured) · Category: performance (robustness)
- Where: `backend/quizzes/traits.py:58-84` (`GatewayTopicTraits.judge`), `:139-148` (`TopicTraitsService.of`); `quizzes/services.py:141-151` (`_source`, calls `traits.of(topic)` inside `create`); `quizzes/views.py:74-78`; `llm_registry/seed.py:112-120`.
- Evidence: the seed binds two layers `[GPT_OSS_SMALL, LITE]`, each `timeout_s: 4`, `max_retries: 0`, `max_attempts: 1`: worst case about 8 s plus up to 1 s rate wait (`RATE_WAIT_S = 1`). `TopicTraitsService.of` caches only successes (`except Exception: return TraitsAnswer(None, "fallback")` skips `cache.put`); test `test_a_failed_judgement_is_a_fallback_that_is_not_cached` pins it. The breaker covers 401/402 only (LLM-02), not timeouts. `create` calls `traits.of(topic)` again on `POST /quick-quizzes`.
- Impact: LS-07 (settled) says 4 s, 1 attempt, safe fallback; the real bound is chain length × 4 s. During a slow provider every wizard topic change (up to 60/min/user) and every quiz creation blocks a worker thread up to about 8 s, and nothing remembers the failure. The learner still gets the correct fallback, only slowly. B3e should check per-user cost limits.
- Recommended fix: a short negative cache (`TraitsCache.put_fallback`, TTL env var `TOPIC_TRAITS_FALLBACK_TTL_S`, default ~60 s, in `.env.example` and settings); one wall-clock cap for the whole judgement (a `deadline_s` on `Gateway.invoke` for request-time nodes, or seed a single layer and document it in `docs/architecture/model-registry.md`). Tests: failing judge asked once across two `of()` calls within TTL; two slow fake layers stay under the cap. Fail-without: remove the sentinel write.
- Fix size: M · Related: LS-07; B3e

### B1h-004 — The band-threshold rule is copied four times, and one copy ignores the quiz's settings snapshot
- Severity: Low · Confidence: Likely · Category: design (duplication)
- Where: `backend/graph/attempt_stores.py:99-104`; `lessons/outcome.py:50-55`; `lessons/offers.py:42`; `quizzes/sources.py:101` (defaults only); `quizzes/results.py:30` (defaults only).
- Evidence: the first two have identical bodies reading `band_fail_below` / `band_excellent_above` from the snapshot. `QuizSources.level_from_score` and `QuizResultFacts.of` fall back to the default 30/90; the fallback fires only when `band` is blank (legacy rows or `available == 0`), so no live wrong band today.
- Impact: BD-01 (settled) decides follow-up offers and levels; a change to snapshot keys or validation must be made in five places.
- Recommended fix: add `Thresholds.from_snapshot(snapshot)` in `graph/scoring.py` (validating classmethod), use it at all five sites, passing `lesson.settings_snapshot` / `quiz.settings_snapshot` where the fallback is used. Tests in `tests/graph/test_scoring.py` and one per call site with a non-default snapshot. Refactor, existing tests stay green.
- Fix size: S · Related: BD-01

### B1h-005 — Preset counts, level modes and source kinds are defined twice, with no parity test
- Severity: Low · Confidence: Confirmed · Category: design (duplication)
- Where: `backend/graph/questions/presets.py:8` (`QuizPresets.COUNTS`); `graph/quiz_config.py:37` (`LEVEL_MODES`); `quizzes/models.py:26-28` (`SourceType`); `credits/pricing/rules.py:26,35,143` (`QUIZ_COUNTS`, `SOURCES`, literal level-mode tuple); `credits/pricing/public.py:21` (`QUIZ_LEVEL_MODES`).
- Evidence: `QUIZ_COUNTS = (5, 10, 15, 20, 25, 30)` is a second literal; no test ties the two together.
- Impact: adding a preset (e.g. 40) to `QuizPresets` would validate in `QuizConfig`, then the price rule rejects it via `UnknownHints` late on a money path. Credits must not import `graph`, hence the copy.
- Recommended fix: cheapest, `tests/credits/test_quiz_price_parity.py` asserting `rules.QUIZ_COUNTS == QuizPresets.COUNTS`, level modes equal, `SOURCES == tuple(QuickQuiz.SourceType.values)`. Better: one neutral module (e.g. `core/quiz_constants.py`) imported by both; replace the inline tuple at `rules.py:143`.
- Fix size: S · Related: QZ-01; PR-07

### B1h-006 — Level mode and source type are string switches in about 12 places, against the open/closed rule
- Severity: Low · Confidence: Likely · Category: design
- Where: `graph/quiz_config.py:79,82,104`; `quizzes/services.py:145,164`; `quizzes/sources.py:88`; `quizzes/presenters.py:63`; `quizzes/recommendations.py:20`; `graph/nodes/quiz.py:106-115` (`LevelModeRouter.DESTINATIONS`) and `:243` (`PlanQuizNode.level_of`); `credits/pricing/rules.py:143,148`.
- Evidence: CLAUDE.md says add a variant as a new class in a registry, never an `if kind ==` branch. Assessment sources follow this (`AssessmentSources`); quiz variants do not.
- Impact: nothing wrong today; a fourth level mode or third source kind needs edits across about 12 files with no test catching a forgotten one.
- Recommended fix: `graph/quiz_levels.py` with `LevelMode(ABC)` and a `LevelModes` registry (`self_rating`, `calibration`, `existing_score`), each owning `validate`, `entry_node`, `needs_nodes`, `level_for_source`, `extra_credit`; a small `QuizSourceKind` strategy (topic, lessons). Behaviour-neutral; existing 400+ quiz tests unchanged. Tick it in the design.md refactor backlog.
- Fix size: M · Related: B1h-005

### B1h-007 — `QuizAttemptService` mixes reads and commands, and the presenter drags a command service in for read helpers
- Severity: Low · Confidence: Likely · Category: design (S/I/D)
- Where: `backend/quizzes/attempts.py:38-193`; `quizzes/presenters.py:13-15`; `quizzes/views.py:262,293,233`; `views.py:54-56,84-85` versus `:170,189,213`.
- Evidence: `QuizPresenter.__init__` does `self.attempts = attempts or QuizAttemptService()`, whose constructor builds a `RunDispatcher` (runs `import_string(settings.LESSON_TASK_QUEUE)()`), `RunEffects`, `AnswerGrader`, `ScoreCard`, `AnswerCleaner`, `QuizAttemptStore` and the activity sink. Views call `QuizAttemptService().shown_questions(...)` and `.history(...)` just to format a response. Only two views expose a composition seam (`traits_factory`, `service_factory`).
- Impact: a GET builds a Celery queue and grading collaborators it never uses; read changes touch the class that guards sealing; inconsistent seams make test setup differ per endpoint.
- Recommended fix: split out `QuizAttemptReader` (`get`, `open`, `history`, `summary`, `shown_questions`, `sealed_questions`); keep `save_answer`, `submit`, `regrade` on `QuizAttemptService`; presenter takes the reader; give every quiz view a `service_factory` (or one `QuizServices` object); add to design.md §4.23. Test: `QuizPresenter` can be built with no queue configured.
- Fix size: M · Related: B1h-002

### B1h-008 — Two-way coupling between `quizzes` and `lessons`, and views that import another app's views
- Severity: Low · Confidence: Confirmed · Category: design (layering)
- Where: `backend/quizzes/views.py:11-13` (`from lessons.views import IDEMPOTENCY_KEY, LessonCursorPagination, parse_id`); `quizzes/erasure.py:7-9` (`lessons.runner.FlowRunner` for a static `thread_id`); reverse: `lessons/effects.py:11`, `lessons/events.py:20`, `lessons/origins.py:14`, `lessons/services.py:22-23`, `graph/nodes/entry.py:14-15` import `quizzes`; `graph/attempt_stores.py:13-15` imports both apps' models.
- Evidence: no import-time cycle (suite is green), but `quizzes.models` imports `lessons.models` while `lessons.effects` imports `quizzes.models`.
- Impact: a change to a lessons view helper silently changes the quizzes API; renaming quiz pieces needs edits in lessons. The design says `RunSubject` was the port to avoid this.
- Recommended fix: move `IDEMPOTENCY_KEY`, `parse_id`, the cursor pagination to a neutral module (e.g. `core/api.py`); let `QuizzesConfig.ready()` register quiz entries in `RunEffects` so `lessons/effects.py` stops importing `QuickQuizAttempt`. Add an import-graph test failing if `lessons` imports `quizzes` outside allowed modules.
- Fix size: M · Related: design.md §4.23

### B1h-009 — `persist_attempt` is not idempotent: a redelivery can fail a delivered quiz and refund it
- Severity: Low · Confidence: Suspected (narrow window) · Category: correctness
- Where: `backend/graph/nodes/quiz.py:253-272` (`PersistQuizAttemptNode.run`).
- Evidence: `started = QuickQuizAttempt.objects.filter(pk=..., status=GENERATING).update(... status=IN_PROGRESS ...)`; `if not started: raise RunFailed("That quiz was cancelled.")`. With `acks_late` and `reject_on_worker_lost`, a worker killed after the DB commit but before the checkpoint write reruns the node; the attempt is already `in_progress`, so the run fails with a wrong message, and `AuthorizationSettlement.on_stopped` releases credits for a quiz the learner received.
- Impact: tiny platform loss (1-3 credits), misleading error, red run in the console. Very unlikely.
- Recommended fix: on `started == 0`, look up the attempt; if `in_progress` with `questions`, return `{}`; raise only if gone or in another state. Tests: run the node twice, second returns `{}`; "attempt deleted gives cancelled" still passes. Fail-without: revert the guard.
- Fix size: S · Related: ST-10; B1a

### B1h-010 — Dead or write-only code in the slice
- Severity: Low · Confidence: Confirmed (grep over `backend/`, excluding migrations) · Category: dead-code
- Where: `graph/ladder.py:78-81` `AdaptiveLadder.difficulty_of` (no caller outside tests; `BandDifficulty` import exists only for it); `quizzes/stages.py:23` `QuizStageTransitions.MAKING` (tests only); `graph/questions/registry.py:43-46` `QuestionTypes.for_calibration` (tests only); `graph/questions/presets.py:9` `QuizPresets.DEFAULT` (one test only); `quizzes/models.py:38` `config_hash` (written at creation, in `IMMUTABLE`, indexed, never read; QZ-08 says compare "within the same configuration" but attempts hang off one quiz); `quizzes/serializers.py:29-33` `TopicTraitsRequestSerializer.num_questions` (accepted, validated, ignored); `graph/questions/traits.py:18` `TopicTraits.everything()` sets `programming=True`, contradicting "code is never assumed" (used only by `QuestionTypes.for_topic`, which ignores `programming`).
- Impact: small; reader time, a write per quiz plus an index, and a misleading idea of "same configuration".
- Recommended fix: delete `difficulty_of`, `MAKING`, `for_calibration`, `QuizPresets.DEFAULT` (and their tests) or wire them in; drop the `config_hash` index (column in a later migration) or use it ("you already made this quiz"); mark `num_questions` accepted-and-ignored in OpenAPI or drop it; change `everything()` to `programming=False`.
- Fix size: S · Related: QZ-08

### B1h-011 — Five functions are complexity C
- Severity: Low · Confidence: Confirmed (`uvx radon cc -s -n C`) · Category: code-quality
- Where: `quizzes/recommendations.py:24` `QuizRecommendations._lessons` (15); `graph/quiz_config.py:58` `QuizConfig._kinds` (14); `quizzes/results.py:26` `QuizResultFacts.of` (13); `quizzes/services.py:285` `CalibrationService.answer` (12); `graph/questions/quiz_blueprint.py:76` `QuizBlueprint.from_json` (11).
- Impact: all well tested and readable today; the next places a rule change needs care.
- Recommended fix (optional, behaviour-neutral): extract `_group_by_lesson`/`_advice_for`; `_known`/`_offered_or_raise`; `_band`/`_known_concepts`; `_mark`/`_resume_if_done`; `_check_cells`.
- Fix size: S

### B1h-012 — A few assertions cannot fail, or promise more than they check
- Severity: Low · Confidence: Confirmed · Category: test-gap
- Where: `tests/graph/test_grade_quiz_graph.py:89` (`assert stored.band in ("fail","normal","excellent")` is true for any graded attempt; scripted marks give an exact band); `:103` (`assert not hasattr(QuickQuizAttempt.objects.get(...), "followup")` passes whatever `QuizAttemptStore.save` did; inject an `AttemptOutcome` fake and assert it is never called); `tests/quizzes/test_views.py:359-371` (name says "all are shown after", asserts only the open state); `tests/quizzes/test_models.py:55,62` (`pytest.raises(Exception, ...)` should be `IllegalTransition`); `tests/graph/prompts/test_quiz_prompts.py:99-102` (`"only" in system and "lesson" in system` matches almost any prompt).
- Impact: false comfort; would not catch regressions in their areas.
- Recommended fix: tighten each; fail-without by changing the guarded production line in a worktree.
- Fix size: S · Related: docs/process/test-audit.md (does not list these)

### B1h-013 — Some branches and races have no test
- Severity: Low · Confidence: Confirmed (grep) · Category: test-gap
- Where: `quizzes/services.py:305-306` (`if has_active_run(quiz): raise RunInProgress()` in `CalibrationService.answer`; only `QuizAttemptService.regrade` is tested for it); `select_for_update` guards in `retake` (`services.py:179`), `CalibrationService.answer` (`:290`), `save_answer`/`submit`/`regrade` (`attempts.py:105,125,158`) have no concurrency test (unlike `tests/credits/test_ledger_concurrency.py`); `QuickQuizService.delete` tested only with a RUNNING run, not a quiz paused in `awaiting_calibration` (hold still open); `QuizSources.level_from_score` has no test for an all-blank graded test attempt (see B1h-017).
- Impact: locks and the paused-delete path protect credits and double submits, and nothing would fail if removed. The partial unique constraint on open attempts is a backstop, so risk is low.
- Recommended fix: `tests/quizzes/test_concurrency.py` with the threaded pattern of `tests/support/threads.py` (transaction=True): two simultaneous retakes give one attempt and one hold; two submits give one `AttemptSealed`; two calibration answers give one `NotTheCurrentQuestion`. Add the paused-calibration delete case (hold released) to `TestDeleting`, and the `RunInProgress` calibration case.
- Fix size: M · Related: ST-01, MK-09

### B1h-014 — Docstrings and OpenAPI descriptions were hard-wrapped mid-sentence
- Severity: Low · Confidence: Confirmed · Category: code-quality
- Where: `quizzes/services.py:142-144,248-250,261-265,286-287`; `quizzes/stages.py:18-20`; `quizzes/results.py:1-4`; `graph/attempt_stores.py:65-67`; `graph/questions/traits.py:9-11`; `graph/nodes/quiz.py:47-48,129-130`; `graph/prompts/quiz.py:10-12`; `quizzes/views.py` `description=(...)` strings at about 66-68, 111-114, 121-125, 197-199, 241-244, 282-286, 325-329, 383-386.
- Evidence: `services.py:286-287` splits a docstring across `"""… resume the quiz"` / `" once."""`. `graph/prompts/quiz.py:25-28` is an f-string whose `\` continuation leaves eight spaces in the model-visible system prompt (`"…below, in\n        this order"`); harmless.
- Impact: ragged docs and a few stray prompt tokens; looks like a rewrap leftover (CLAUDE.md: fix long lines by hand).
- Recommended fix: reflow by hand (documentation only); keep the prompt sentence on one line and run `test_quiz_prompts.py`.
- Fix size: S

### B1h-015 — `QuizTitle` can cut off the "+ N more" suffix
- Severity: Low · Confidence: Likely · Category: correctness
- Where: `backend/quizzes/sources.py:31-40` (`QuizTitle.of`).
- Evidence: `title = first if len(topics) == 1 else f"{first} + {len(topics) - 1} more"; return title[: cls.MAX]`.
- Impact: if the first topic is 195+ characters (the field allows 200), the suffix is truncated; a 3-lesson quiz then has the same title as one from lesson 1 alone. Rare, cosmetic.
- Recommended fix: truncate `first` to `MAX - len(suffix)` before joining; test with a 200-character topic and 3 lessons expecting a title ending "+ 2 more", ≤ 200 characters.
- Fix size: S

### B1h-016 — The shown percent is rounded half-even, but the band uses exact integer comparison
- Severity: Low · Confidence: Likely · Category: ux (spec edge)
- Where: `quizzes/attempts.py:80`; `graph/scoring.py:88-89` (`round(100 * awarded / available)`); `graph/grading.py:226`; band at `graph/scoring.py:41-42` (`awarded * 100 < fail_below * available`).
- Evidence: 47 of 52 is 90.38%, band Excellent (4700 > 4680), learner sees "90%" beside "Excellent"; BD-01 (settled) says exactly 90 is Normal and Excellent needs more than 90. Same at 30: 29.6% shows "30%" and Fail.
- Impact: rare, visible inconsistency with a settled rule's wording; the band itself is right. Affects lessons and quizzes alike.
- Recommended fix: show one decimal at the edges or floor for display when rounded equals a threshold; better, one `AttemptTrend.percent` / `ScoreCard` rule next to `Thresholds`, called by `QuizAttemptService.summary` (which duplicates the expression). Tests for 47/52 and 29/98.
- Fix size: S · Related: BD-01

### B1h-017 — An all-blank test attempt counts as the score that sets a quiz level
- Severity: Low · Confidence: Suspected (needs a product decision) · Category: spec-mismatch
- Where: `backend/quizzes/sources.py:92-103` (`QuizSources.level_from_score`).
- Evidence: `TestSubmission.objects.filter(lesson=lesson, status=GRADED, available__gt=0).order_by("-attempt_no").first()` with no `all_blank` filter.
- Impact: MK-10 says an all-blank attempt is stored, scores 0 and is "not study"; if the latest Test attempt was blank, the Fail band lowers that lesson's quiz level a step. Rare; the learner chose the mode. ML §5.1 says only "use that lesson's test score".
- Recommended fix: decide, then `.filter(all_blank=False)` (fall back to "no graded test yet") or document that blank counts; add a test either way.
- Fix size: S · Related: MK-10

### B1h-018 — `design.md` §4.23 disagrees with the code in three places
- Severity: Low · Confidence: Confirmed · Category: spec-mismatch (docs)
- Where: `docs/architecture/design.md:2718`; the diagram at about 2654-2655, 2703-2705 and the `CalibrationService` box.
- Evidence: text says `TraitsAnswer` falls back to `TopicTraits.everything()`; code (`quizzes/traits.py:124`) and `docs/reference/api.md` say numerical on, code off (`TopicTraits(True, False)`). Diagram shows `CalibrationService.next(quiz)`, `answer(quiz, qid, choice)`, `TopicTraitsService.traits(topic)`; code has `current(quiz)`, `answer(quiz, question_id, answer)`, `of(topic)`.
- Impact: a reader trusts the binding object model and finds different names. Separate from the settled "outdated docs" list.
- Recommended fix: edit §4.23 text and diagram to match; update with B1h-010's `everything()` change.
- Fix size: S · Related: B1h-010

### B1h-019 — A quiz paused at the calibration walk keeps credits reserved indefinitely, and its pool with answer keys stays in the row
- Severity: Info (decision to revisit) · Confidence: Likely · Category: design
- Where: `credits/reconcile.py` (ST-09: paused runs never released by age); `backend/quizzes/services.py:274-316` (`CalibrationService`); `backend/quizzes/models.py:41` (`calibration` JSON).
- Evidence: a learner who closes the tab during the warm-up leaves the `quiz.create` hold (1-3 credits plus the +1) reserved until they return or delete the quiz (by design, CS A6). After the walk, `quiz.calibration["pool"]` (ten questions with `correct_index`) stays for the quiz's life; only `walk` is read again.
- Impact: held credits are a UX and support cost, not a loss; retained keys are server-side only and erased with the quiz.
- Recommended fix: consider a daily sweep settling quizzes stuck in `awaiting_calibration` for N days as cancelled; clear `calibration["pool"]` in `LevelFromWalkNode` once the level is derived; test that `quiz.calibration` has no `pool` after `level_from_walk`.
- Fix size: S · Related: ST-09, CS A6

### B1h-020 — Linter and typing summary
- Severity: Info · Confidence: Confirmed · Category: code-quality
- Evidence: `uvx ruff check` over every slice source file plus `tests/quizzes`, `tests/graph/test_quiz_config.py`, `tests/graph/test_quiz_graph.py`: 0 findings. `uvx radon mi`: all grade A (lowest `quizzes/services.py` 40.8, `quizzes/views.py` 45.2, `quizzes/serializers.py` 46.5). `radon cc -n C`: the 5 in B1h-011. Only `quizzes/views.py` (406 lines, mostly OpenAPI text) is over about 400 lines. No mypy configured; `QuickQuizService.create` takes untyped `num_questions`, `types`, `level` by design (`QuizConfig.validate` takes `Any`).
- Fix size: S · Related: B1h-011

## 4. What's good (keep these)
- Pure, exhaustively tested rule classes (`QuizConfig`, `SourceSplit`, `DifficultyMix`, `AdaptiveLadder`, `QuizBlueprint`): all 32 five-answer walks against the table, every level × preset for the difficulty mix, largest-remainder and tie-to-easier cases. Keep the "table in code equals the plan" pins.
- Gate before rows, release on failure: `QuickQuizService.create` validates, snapshots, asks the gate, then creates rows inside `with metering.guard(authorization), transaction.atomic()`; a refusal creates nothing.
- State changes use the right primitives: `select_for_update` on retake, calibration answers and attempts; `GradableAttempt.seal` is a conditional update; `QuickQuiz.record` writes only named fields and refuses immutable ones; `advance_to` judges against the stored stage.
- One ownership choke point, `OwnedQuizzes.quiz_of`, filters by user and 404s across every route (`test_another_learners_quiz_is_a_404_on_every_route`).
- Answer keys do not leak: `AttemptQuestions.SHOWN` allow-list; calibration serializes only id, question, options; exact key-set assertions; a parametrised leak test per question kind; `QuizErasure` also deletes the LangGraph checkpoints holding the pool.
- The traits judge fails soft: Protocol seam, a cache that cannot raise, stored value checked before use, logs only the exception type name, topic passed as quoted data with an "ignore instructions" line.
- Shared pipeline: the quiz graph reuses the lesson test's question nodes and the grading graph via the `AttemptStore` Strategy.
- Test craft: header use-case lists match the tests (except B1h-001); fakes (`FakeTopicTraits`, `CountingGate`, `ScriptedQuestions`, `InMemorySaver`); graph tests drive the compiled graph.
- Run-subject port: `QuickQuiz` satisfies `RunSubject`; a failed retake leaves a ready quiz usable and removes only its attempt.

## 5. Coverage ledger
Source (all `reviewed`, read in full):
- `backend/quizzes/`: `models.py`, `services.py`, `attempts.py`, `views.py`, `serializers.py`, `presenters.py`, `traits.py`, `sources.py`, `recommendations.py`, `results.py`, `stages.py`, `errors.py`, `erasure.py`, `urls.py`, `apps.py`, `migrations/0001_initial.py`, empty `__init__.py` files.
- `backend/graph/quiz_config.py`, `quiz_sources.py`, `ladder.py`, `difficulty_mix.py`, `attempt_stores.py`; `graph/nodes/quiz.py` (all 15 nodes and routers); `graph/prompts/quiz.py`; `graph/questions/quiz_blueprint.py`, `presets.py`, `traits.py`.

Context read for judgement only (not audited here): `lessons/gradable.py`, `metering.py` (`guard`, `settle_open`, `carry`), `effects.py`, `outcome.py`, `offers.py`, `services.py` (`RunDispatcher`, `quiz_result_level`), `idempotency.py`, `attempts.py`; `graph/scoring.py`, `grading.py`, `nodes/questions.py`, `builders.py` (`QuickQuizGraphBuilder`); `graph/questions/registry.py`; `credits/pricing/rules.py`; `llm_registry/seed.py`; `config/settings.py` (throttles).

Tests read in full: all 11 files in `tests/quizzes/` (`test_services`, `test_attempts`, `test_calibration`, `test_views`, `test_runner`, `test_models`, `test_recommendations`, `test_topic_traits`, `test_retake_hint`, `test_stages`, `test_migrations`); `tests/graph/` `test_quiz_assessment`, `test_quiz_config`, `test_quiz_graph`, `test_quiz_sources`, `test_ladder`, `test_difficulty_mix`, `test_grade_quiz_graph`, `questions/test_quiz_blueprint`, `questions/test_type_offer`, plus adjacent `prompts/test_quiz_prompts`. `tests/support/quiz_data.py`, `quiz_fixtures.py`: partial — helpers read only where tests use them.

Business rules: QZ-01 code OK (count duplicated in pricing, B1h-005); QZ-02 OK; QZ-03 not reviewed — `BatchPlanner` is slice i; QZ-04 OK; QZ-05 OK; QZ-06 OK (levels fixed at creation, retakes do not refresh); QZ-07 code OK, test gap (B1h-001); QZ-08 hash written never read (B1h-010); QZ-09 OK; PR-07/PR-08 OK (`quiz.retake` carries only count and source type); GR-03 OK; MK-09/MK-10 OK; LS-07 allowed exception, budget caveat in B1h-003.

Not run: the test suite (no Docker). Ruff and radon only.

## 6. Commands run (no secrets in output)
- `git rev-parse HEAD audit-baseline-2026-11-21^{commit}`
- `git diff --stat audit-baseline-2026-11-21 -- backend tests`
- `git status --short`
- `uvx radon cc -s -n C|B <slice source>`, `uvx radon mi -s <slice source>`, `uvx ruff check <slice source and tests>`
- `grep` for call sites, dead code, test coverage of `strict`, `QUIZ_COUNTS` and `config_hash`
