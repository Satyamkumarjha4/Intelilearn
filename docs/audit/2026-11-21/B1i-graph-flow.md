# B1i — Graph I: flow, Stage A, levels, grading, the questions pipeline, sheets (B1 quality + B2-style spec checks)

- **Stage:** B1 slice i (combined B1 code quality/design/SOLID and B2-style checks against the specs and the business-rules digest) · **Agent:** backend-quality reviewer · **Model/effort:** Sonnet 5.5, default effort
- **Baseline:** `audit-baseline-2026-11-21` = `c56dc680c3c238d948894a63bb2b21cc09182bcb` (HEAD and tag agree; `git diff` of `backend/` and `tests/` against the tag is empty) · **Date:** 2026-11-23 · **Mode:** read-only, no Docker, no browser, no live LLM calls, no tracing settings touched · **Live tokens/spend:** none
- Method note: the test suite was **not run** (it needs the docker Postgres, which another agent owns). Findings marked Confirmed were reproduced with pure-Python probes of the production classes (`python3 -I`, no Django, no database, nothing written to the repo).
- Continuation (same day, same baseline, read-only): read in full the 34 test files that the first pass had only skimmed (about 6,000 further lines; with the first pass every test file named in the ledger is now read completely; two further files of `tests/graph/` belong to other slices and were not read). Each header's use cases were checked one by one against a test of that name; new findings are B1i-016 to B1i-019 and small additions to B1i-003, -005, -006, -012 and -014 (marked "Continuation").

## 1. Summary

The slice is in good shape: small single-purpose classes, Strategy/registry and Template Method used the way `design.md` says, a pure integer score band (BD-01 holds exactly), a MSQ marking rule that matches ML §6.3 for every combination, a bounded `ast` expression evaluator, and tests that use real DB rows and the `FakeGateway` instead of `mock.patch` (0 uses of mock/patch in the slice's tests). `ruff check` is clean on all 62 source files; the worst cyclomatic complexity is C(15), average A(3.2).

The one finding that matters before launch is in the numerical-answer reader: `NumericalType.number` takes the first number and ignores whatever follows it, so a learner who writes "3 or 4", "3, 4", "3;4" or "3/4" scores full marks when the key is 3, and "1,000" or "1,00,000" scores as 1 (wrong marks for an Indian learner). That is exactly the case the settled MK-06 decision says is High. The tests say "and nothing else" but never pin any of these inputs.

Second-order issues: the stored numerical answer is rounded while the model-chosen tolerance is neither bounded nor tied to the rounding (the exact value can be marked wrong); the 75-key `FlowState`, `SHARED_KEYS` and `Branch` are three copies that already drifted, and LangGraph silently drops undeclared keys (an earlier incident); percent shown to the learner can contradict the band at the edges. The rest is Low.

Continuation (all test bodies now read): the tests are good (headers match tests in all but two files, names state outcomes, real rows and `FakeGateway`, independent oracles for the marks table, MSQ and the rebalancer, no `mock.patch`). What they do not do is pin the High and the two Mediums: no test feeds a hedged, fractional or separator-grouped answer to the numerical reader (B1i-001), none bounds the tolerance (B1i-002), none checks a node's keys against `FlowState` outside `load_context` (B1i-003), and there is no test of the displayed percent at an edge (B1i-005). Four Low test-quality findings were added (stale headers and a missing "resume at the old choice" test, a few assertions that cannot fail, no direct tests of the Stage A and grading schemas with a doubled level list, duplicated graph-run helpers).

Findings by severity: **Critical 0 · High 1 · Medium 2 · Low 13 · Info 3** (19 in all).

## 2. Findings

### B1i-001 — A numerical answer is read as "the first number, then anything": hedged answers and fractions earn full marks, "1,000" is read as 1
- Severity: High
- Confidence: Confirmed (reproduced against the production class)
- Category: correctness
- Where: `backend/graph/questions/types.py:151-181` (`NumericalType.NUMBER`, `NumericalType.number`, `NumericalType.score`); used by `AnswerGrader.grade` (`backend/graph/grading.py:189-194`) for the lesson Test, retakes and every quick quiz
- Evidence:
```python
NUMBER = re.compile(r"^\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*([^\d\s.+-].*)?$")   # types.py:123
# group 2 (the "unit") is "any character that is not a digit/space/./+/-, then anything at all"
>>> q = {"answer": 3.0, "tolerance": 0.0, "marks": 3};  NumericalType().score(q, a).awarded
'3, 4' -> 3   '3 or 4' -> 3   '3;4' -> 3   '3,4,5' -> 3   '3 (or 4)' -> 3   '3/4' -> 3
'3 4 5' -> 0  'between 3 and 5' -> 0  '-3 3' -> 0  '3-4' -> 0                     # the cases that happen to fail
>>> {"answer": 1000.0}:  '1,000' -> 0   '1,00,000' -> 0     # read as 1.0 and 1.0
>>> {"answer": 0.75, "tolerance": 0.01}:  '3/4' -> 0         # a correct fraction is marked wrong; "2^10" is read as 2
```
- Impact: the settled decision MK-06 (product brief 3.10) says: "inputs with several numbers (`3 4 5`, `between 3 and 5`, `3, 4`, `3 or 4`, `-3 3`): if any can score full marks, High". Two of the five (`3, 4`, `3 or 4`) score full marks. In both directions the mark is wrong: a hedging learner is paid for naming the right number first, and a learner who types a thousands separator (`1,000`, or the Indian `1,00,000`) or a fraction (`3/4` for 0.75) loses the marks on any numerical question, which every quantitative topic's Test and quizzes contain (MK-08: 2-3 numerical cells). It is in the marking path of every numerical answer, with no workaround for the learner. The Test is retakeable, so this is wrong marks, not lost money.
- Recommended fix: make the learner's answer grammar explicit instead of "number then anything".
  1. In `backend/graph/questions/types.py` replace `NUMBER` with a full-match grammar: optional sign, digits with optional thousands separators (`,` groups of 3, and the Indian 3-2-2 grouping) or plain digits, optional decimal part, optional exponent, then an optional **unit that contains no digit and no `,;/^` and no whitespace-separated second number** (the unit is one token such as `steps`, `m/s` handled by the `unit` field of the question rather than by free text). Anything that does not full-match returns `None` (wrong, never an exception).
  2. Decide the unit rule against the question's own `unit` (the question already stores `unit`): accept a trailing token only when it equals the stored unit, case-insensitively, or is empty. This closes "3 or 4", "3, 4" and "3/4" without a hand-written blacklist.
  3. Accept `1,000` and `1,00,000` explicitly (strip separators only when the grouping is valid) and reject `1,5`.
  4. Tests (extend `tests/graph/questions/test_types.py::TestScoring` and `tests/graph/test_answer_grading.py::TestNumerical`): a parametrised "wrong" list `["3, 4", "3 or 4", "3;4", "3,4,5", "3 (or 4)", "3/4", "2^10", "between 3 and 5", "3 4 5", "-3 3", "3-4"]` against key 3, and a "right" list `["1,000", "1,00,000", "1000", "1 000"?]` against key 1000 (decide on the last with the product owner). Fail-without proof: run the new list against the baseline class in a throwaway worktree; `3, 4`, `3 or 4`, `3;4`, `3,4,5`, `3 (or 4)`, `3/4` must score full marks there.
  5. Update ML §6.4 ("a trailing unit is fine") to say the unit must be the question's own.
- Fix size: S-M
- Related: MK-05, MK-06 (settled 2026-11-21); B1i-002, B1i-004, B1i-012. Test header of `types.py` says the reader "understands `4`, `4.0`, `4 steps` and `1e2`, and nothing else"; the tests only pin `four`, empty and `4 5`.

### B1i-002 — The stored numerical answer is rounded, the tolerance is chosen by the model and tied to nothing: the exact value can be marked wrong, and a huge tolerance accepts anything
- Severity: Medium
- Confidence: Confirmed (reproduced)
- Category: correctness
- Where: `backend/graph/questions/finisher.py:47` (`done["answer"] = round(value, question.get("decimal_precision") or 0)`), `backend/graph/schemas/lesson.py:125-129` (`tolerance`, `decimal_precision` written by the model), `backend/graph/questions/types.py:111-118` (`missing_fields` checks only `tolerance >= 0`), `NumericalType.score`
- Evidence:
```python
sqrt(2), tolerance 0.001, decimal_precision 1  -> stored answer 1.4
  score(1.4142)  -> 0 marks      score("1.41") -> 0 marks            # the exact value is wrong
22/7,   tolerance 0,     decimal_precision 2  -> stored answer 3.14
  score(22/7)    -> 0 marks      score("3.14") -> 2 marks
```
  No validator, prompt or test relates `tolerance` to `decimal_precision` or to the size of the answer (`grep tolerance` in `graph/validators`, `graph/prompts`: no hit).
- Impact: MK-02 says marks are never decided by a model; the tolerance decides whether an answer is right, and it is. A model that picks `tolerance` below half a unit of the last kept digit makes a learner who types the correct exact value lose the marks; a model that picks a tolerance of 1000 for an answer of 5 awards every plausible wrong number. The settled MK-06 text ("the tolerance decides") does not cover a tolerance that is smaller than the rounding error or larger than the answer. Likelihood depends on the model: the generator is told only "tolerance, decimal_precision (0-6)". Lessons with numerical cells are every quantitative topic.
- Recommended fix:
  1. In `QuestionFinisher._finish_one` (the one place that already computes `value`), keep the exact value (`answer_exact`) or score against it, and treat `answer` as display only; or, simpler, widen the effective tolerance: `tolerance = max(tolerance, 0.5 * 10 ** -precision)`.
  2. Add a bound check to `NumericalType.problems` (so it also guards stored questions): `tolerance <= max(abs(answer) * 0.05, 10 ** -precision)` otherwise a problem "tolerance is too wide for the answer"; the problem goes back to the generator as feedback like every other.
  3. Tell the generator the rule in `NumericalType.guidance`.
  4. Tests in `tests/graph/questions/test_finisher.py` and `test_types.py`: exact value accepted whatever precision and tolerance; tolerance above 5% of the answer is a named problem; tolerance 0 with precision 2 still accepts the rounded key.
- Fix size: S
- Related: MK-02, MK-05, MK-06; B1i-001

### B1i-003 — `FlowState` (75 keys, seven graphs), `SHARED_KEYS` and `Branch` are three hand-kept copies that already disagree, and LangGraph drops undeclared keys silently
- Severity: Medium
- Confidence: Confirmed (drift measured); the failure class is documented by the repo's own test header
- Category: design
- Where: `backend/graph/state.py:43-151` (`FlowState`, `Branch`), `backend/graph/nodes/branches.py:6-10` (`SHARED_KEYS`), `tests/graph/nodes/test_diagnose.py::TestLoadContext::test_every_key_it_returns_is_declared_in_the_flow_state`
- Evidence:
```
SHARED_KEYS not in Branch:   ['concepts', 'final_test', 'grounding', 'user_context']
Branch not in SHARED_KEYS:   ['feedback', 'item', 'key']
len(get_type_hints(FlowState)) == 75      # one TypedDict shared by flow, study_material, runtime_repair, grade_*, question_bank, quick_quiz
```
  `Branch` is not used as a type anywhere (`grep -rn "Branch\b"`: only a docstring mention in `author.py` and a comment in `media_agent.py`). The test header says a lesson made from a quiz result "lost its attempt id this way and failed at its first step".
- Impact: adding a key to a node's return value without adding it to `FlowState` loses it with no error; only `LoadContextNode` is guarded by a test. Adding a key to a `Send` branch means editing `FlowState`, `SHARED_KEYS` and (if anyone trusted it) `Branch`. `Branch` is misleading documentation today. Seven graphs sharing one schema also means a node of one graph can read a key another graph writes, with nothing saying so.
- Recommended fix:
  1. Delete `Branch` or generate it: `SHARED_KEYS` must be a subset of `FlowState` (assert in `branches.py` at import, or in a test `tests/graph/nodes/test_branches.py`, which does not exist yet).
  2. Add a contract test that runs every graph in `tests/graph/test_builders.py`, `test_entry_graph.py`, `test_sheets_graph.py`, `test_bank_graph.py`, `test_grade_graph.py` through one autouse fixture that wraps `Node.__call__` (a recording subclass, no mock needed) and asserts `set(update) <= set(get_type_hints(FlowState))` for every node's return. That generalises the one existing guard to all 70+ nodes. Continuation: the cheapest seam already exists: `GraphDriver.stream` in `tests/support/driver.py:27-32` iterates `node, update` for every node of the five graph test files that use it; add `assert set(update or {}) <= FLOW_STATE_KEYS` there (one line; `QuestionBankGraphBuilder`, `GradeAttemptGraphBuilder` and `StudyMaterialGraphBuilder` tests have their own stream loops, see B1i-019, which this fix would also collapse into the driver).
  3. Longer term, split `FlowState` per graph (`LessonFlowState`, `QuizState`, `GradingState` as TypedDict subclasses of a small `CommonState`); each `GraphBuilder.state_schema` already exists to hold it.
- Fix size: S (1, 2) / M (3)
- Related: test-quality item in B1i-011

### B1i-004 — A huge whole-number answer raises `OverflowError` in the grader
- Severity: Low
- Confidence: Confirmed at unit level (`float(10**400)`); the request path is Likely (from reading `AnswerCleaner.one`)
- Category: correctness
- Where: `backend/graph/questions/types.py:171-173` (`NumericalType.number`: `float(answer)` for an `int`); `backend/lessons/attempts.py:79-94` (`AnswerCleaner.one` caps text at 10,000 characters but lets any `int` through)
- Evidence:
```python
>>> NumericalType().score({"answer": 4.0, "tolerance": 0.01, "marks": 3}, 10**400)
OverflowError: int too large to convert to float
```
- Impact: a learner (or a script) who submits a 400-digit JSON integer as a numerical answer gets a server error at submit instead of a wrong mark. Self-inflicted, no data loss expected; it is a robustness hole in the marking path (B3d/B3e can decide the HTTP effect).
- Recommended fix: in `NumericalType.number` return `None` when `isinstance(answer, int)` and `abs(answer) > 10**15`, or catch `OverflowError`; test `score(q, 10**400) == Score(False, 0)` in `test_types.py`.
- Fix size: S
- Related: B1i-001

### B1i-005 — The percent shown can contradict the band at the edges, and it is rounded half-to-even
- Severity: Low
- Confidence: Confirmed
- Category: spec-mismatch
- Where: `backend/graph/grading.py:243-247` (`ScoreCard.build`), `backend/graph/scoring.py:88-89` (`AttemptTrend.percent`), used by `quizzes/presenters.py:105`, `lessons/serializers.py:230`
- Evidence:
```python
percent = round(100 * awarded / available)           # float round(), banker's rounding
19/21 -> shows 90%, band "excellent"      8/27 -> shows 30%, band "fail"      1/8 -> 12, 3/8 -> 38
```
- Impact: BD-01 (settled): exactly 90% is Normal and Excellent needs more than 90%; exactly 30% passes. A learner shown "90%" next to "Excellent", or "30%" next to a Fail, sees a rule that contradicts the product. It cannot happen with the two lesson-Test totals (18 and 20) but does for quick-quiz totals (sums of 1-6 marks). `AttemptTrend` also picks the "best attempt" by this rounded value, so two different marks can tie.
- Continuation: `tests/graph/test_attempt_trend.py` uses only totals 20 and 15 (`12/15` and `16/20`, both exact whole percents), so rounding is never exercised; its header says "percentages are compared, not marks", which is the behaviour that lets two different marks tie.
- Recommended fix: one `Percent` value in `graph/scoring.py` (integer arithmetic, round half up, and clamped so it never reaches 30 or 90 from the wrong side); use it in `ScoreCard.build` and `AttemptTrend.percent`; compare marks (cross-multiplied) for the best attempt. Tests: the three pairs above plus a parametrised sweep over totals 1-60 asserting `band_of(percent)` equals `ScoreBand.of(marks)` whenever the percent is not exactly 30 or 90.
- Fix size: S
- Related: BD-01

### B1i-006 — `SheetsJoinNode` saves the sheets one by one with no transaction, though its test header promises "both or neither"
- Severity: Low
- Confidence: Likely (from the code)
- Category: design
- Where: `backend/graph/nodes/sheets.py:140-146` (`SheetsJoinNode.run`); promise in `tests/graph/nodes/test_sheets.py` header ("must save both or neither")
- Evidence:
```python
for kind in kinds:
    StudyMaterial.objects.update_or_create(lesson_id=..., kind=kind, defaults={"content": state["sheets"][kind]})
if not state.get("extra_material"):
    self.lesson(state).advance_to(Stage.READY)
```
- Continuation: `tests/graph/nodes/test_sheets.py::TestSheetsJoin` proves "both or neither" only for the validation outcome (a sheet with problems means nothing is saved), never for a database failure between the two saves; the header's "must save both or neither" is therefore stronger than what is pinned.
- Impact: a DB error between the first and second save leaves one sheet stored and the lesson not ready; a Retry rewrites both through `update_or_create`, so it heals, but an extra-sheet run (lesson already ready) would show a half result. Rare.
- Recommended fix: wrap the loop (and `advance_to(READY)`) in `transaction.atomic()` as `PersistAttemptNode` does; test with a forced failure on the second `update_or_create` (a subclass of `StudyMaterial` manager is not needed: use a sheet whose `content` is not JSON-serialisable for the second kind) and assert neither exists.
- Fix size: S
- Related: ST-02

### B1i-007 — The graph package's pure modules reach into the ORM and into the node layer
- Severity: Low
- Confidence: Confirmed
- Category: design
- Where: `backend/graph/grounding.py:15-42` (`SheetGrounding.of` runs `Lesson.objects.get`; imports `.nodes.mastery.DiagnosticConcepts`), `backend/graph/nodes/mastery.py:48-54` (`DiagnosticConcepts.of` queries `Quiz`), `backend/graph/nodes/base.py:18` (every node imports `lessons.models`); 16 modules under `graph/` import `lessons`/`quizzes`
- Evidence: `grep -rn "^from lessons\|^from quizzes" backend/graph` lists 16 files; `graph/grounding.py` (not a node) imports from `graph/nodes/`.
- Impact: `design.md` allows nodes to be the I/O adapters, so most of these are by design; the exceptions are `SheetGrounding` and `DiagnosticConcepts`, which sit with the pure modules but hit the database, so they cannot be unit-tested without a DB and are called from three places (`PlanSheetsNode`, `SheetWriter` through state, the prompt). A non-node module importing from `nodes/` is a layering inversion (a cycle waiting for the next import).
- Recommended fix: `PlanSheetsNode` loads the lesson (it already does through `self.lesson(state)`) and passes the plan/pages/quiz concepts into `SheetGrounding.of(lesson_facts, state)`, a pure function; move `DiagnosticConcepts` to a pure helper that takes the quiz questions. Tests in `tests/graph/test_sheet_grounding.py` then need no DB.
- Fix size: M
- Related: design.md §4.20, §4.23

### B1i-008 — Flow-setting defaults are restated in twelve places, and the band thresholds are validated by two different rules
- Severity: Low
- Confidence: Confirmed
- Category: duplication
- Where: `graph/grading.py:118-135` (3 defaults, read 5 times), `graph/validators/diagnostic.py:19,30`, `graph/prompts/diagnose.py:23-24`, `graph/questions/planner.py:35-37`, `graph/context.py` (`max_attempts or 2`), against `lessons/models.py:469-488`; `graph/scoring.py:17-24` (`Thresholds`: `fail_below > excellent_above` refused, equal allowed) against BD-01 / `FlowSettings.clean` (30 < 90 strictly)
- Evidence: `settings.get("prereq_trigger_max_correct", 2)` appears in `RoutingPolicy.thresholds` and `route_for`; `settings.get("diagnostic_questions_per_band", 2)` in the validator, the prompt and `thresholds`; `test_scoring.py::test_equal_thresholds_are_allowed` pins the looser rule.
- Impact: changing a default in the model without the code (or the reverse) makes the validator, the prompt and the router disagree; the snapshot is complete for new lessons so the code defaults only matter for old snapshots, which is exactly where a mismatch would hide. Equal thresholds make a band that is Excellent and Fail-free with no Normal band.
- Recommended fix: a frozen `StageASettings.of(snapshot)` dataclass in `graph/` (defaults in one place, shared with `FlowSettings` through a constant), passed to `RoutingPolicy`, `DiagnosticValidator`, `DiagnosticPrompt`, `BatchPlanner`; make `Thresholds` refuse `fail_below >= excellent_above` and change that one test.
- Fix size: M
- Related: BD-01, BD-02

### B1i-009 — Assessment sources repeat one document three times and carry a pytest hack and a catch-all request
- Severity: Low
- Confidence: Confirmed
- Category: code-quality
- Where: `backend/graph/assessment.py:77-117` (`SelfRatingSource.assess`, `FollowupSource.assess` build the same dict that `ScoredAssessment.document` builds at `:144-155`), `:166-171` (`TestScoreSource.__test__ = False` in production code), `:21-33` (`AssessmentRequest`, ten optional fields, each source reads its own)
- Impact: a new field of the stored assessment (it has been extended before) must be added three times; `AssessmentRequest` lets a source be handed a request that lacks what it needs and only finds out at run time (each source raises a `ValueError` by hand). Not a bug today.
- Recommended fix: have `SelfRatingSource` and `FollowupSource` call a shared `AssessmentDocument.for_level(level, known, gaps, confidence)` (the existing `ScoredAssessment.document`, moved to a base); give each source its own small request dataclass (`RatingRequest`, `FollowupRequest`, `ScoreRequest`) and keep `AssessmentRequest` as a union only where a node needs it. Tests in `tests/graph/test_assessment.py` stay green unchanged.
- Fix size: S-M
- Related: design.md §4.20

### B1i-010 — `ExpressionEvaluator.MAX_DEPTH` counts the chain length of a plain sum
- Severity: Low
- Confidence: Confirmed
- Category: correctness
- Where: `backend/graph/questions/expressions.py:57-60` (`_walk`), `MAX_DEPTH = 20`
- Evidence: `"1+1+...+1"` with 51 terms (101 characters) -> `ExpressionError: The expression is nested too deeply.`; the parser builds a left-leaning tree, so 21 terms already exceed the limit.
- Impact: a legitimate answer expression with more than ~20 operators (a long sum or a polynomial) is refused with a message about nesting that the generator cannot act on; the question is retried and may end `short`. Rare, and the 200-character cap already bounds the work.
- Recommended fix: count only parenthesis/call depth (the existing `_paren_depth` does) and give the tree walk a separate, larger node budget (for example 200 nodes). Test: a 30-term sum evaluates; 25 nested parentheses stays refused.
- Fix size: S

### B1i-011 — Stale and hard-wrapped comments, and a prompt with stray indentation
- Severity: Low
- Confidence: Confirmed
- Category: code-quality
- Where: `backend/graph/levels.py:1-5` ("They are not wired into the flow yet: the lesson code still uses its own level and difficulty names" is false: `LoadContextNode`, `LevelGate`, `shapes`, `assessment` all use them); `backend/graph/prompts/study.py:1`, `validators/study.py:1`, `schemas/study.py:1` ("the three study sheets", "the mastery path": there are two sheets and the sheets are also written for sheets-only lessons and extra sheets); `backend/graph/followups.py` (docstrings wrapped mid-sentence: "stop on\n their own", "never\n gets\n an offer"), `graph/questions/traits.py:10-13`, `graph/prompts/diagnose.py:62-64` (a `\` continuation inside a triple-quoted f-string leaves 12 spaces in the text sent to the model: "(not\n            parts of the topic itself)"); `graph/sheets.py:49` compares with the literal `"practice_sheet"` beside the constant `PRACTICE_SHEET`
- Impact: misleading reading of the code for the next person; the prompt whitespace is harmless but unintended.
- Recommended fix: fix the four docstrings; join the prompt line; use the constant. One commit, no behaviour change (the existing prompt tests would pin the new text).
- Fix size: S

### B1i-012 — Test gaps in the slice's own tests
- Severity: Low
- Confidence: Confirmed
- Category: test-gap
- Where / what:
  1. `tests/graph/questions/test_types.py` and `tests/graph/test_answer_grading.py` pin `four`, `""`, `4 5`, `nan`, `inf`, `True` as wrong but none of the inputs in B1i-001 (hedges, fractions, separators); the header claims "nothing else".
  2. `BankRouter` (`graph/nodes/bank.py:96-110`) and `BankBatchesRouter` have no direct tests (they are reached only through `test_bank_graph.py` and the quick-quiz graph); the `case _: return []` branch (an unknown outcome ends the run silently) is never exercised and has no failure message.
  3. `ScoreCard._row` zips `question["criteria"]` with `given["awards"]` using `strict=False` (`graph/grading.py:~282`): a model answer with fewer awards than criteria silently loses the later criteria. `GradeReportValidator` prevents it today, but no `ScoreCard` test shows what happens if a report from before the validator is read.
  4. No test runs a node's returned keys against `FlowState` except for `load_context` (see B1i-003).
  5. 35+ `# fmt: skip` blocks in the slice's tests (hand-formatted tables) hide long lines from ruff's format check; harmless but note it for `make lint`.
  6. Continuation: `tests/graph/schemas/test_study.py` pins `tolerance >= 0` and `decimal_precision <= 6` for a numerical question but nothing relates them (B1i-002), and no test pins the 51-term sum limit (B1i-010); `test_expressions.py` tests nesting only at 10 (works) and 40-60 (refused), so the real boundary (about 20 operators in a plain sum) is untested either way.
- Recommended fix: add the tests named; make `BankRouter` raise `RunFailed("The retake ended in an unknown state")` for an unknown outcome and test it.
- Fix size: S
- Related: B1i-001, B1i-003

### B1i-016 — Two test headers promise use cases that no test in the file covers
- Severity: Low
- Confidence: Confirmed
- Category: test-gap
- Where: `tests/graph/test_entry_graph.py` header, last use case; `tests/graph/test_builders.py` header, use cases 4 and 5
- Evidence:
  - `test_entry_graph.py:28`: "a lesson already waiting at the old choice still resumes with one sheet kind, in both the old and the new form". The file has `TestSelfRated`, `TestFollowup`, `TestQuickCheck` and `TestMasteryChoice` (pause, Expert lesson, both sheets, a sheet written again, a sheet that stays bad); none resumes a thread at the old choice. The behaviour was reversed since: `AwaitChoiceNode.accept` (`graph/nodes/mastery.py:34-39`) now refuses `cheat_sheet`, `revision_sheet` and `practice_sheet` (`tests/graph/nodes/test_mastery.py:37-38` pins that), and a migration (`tests/lessons/test_retire_three_sheets_migration.py`) stops while any lesson waits at the old choice. The header says the opposite of the code.
  - `test_builders.py:12-13`: "the chosen sheet is written, checked and saved" and "an invalid sheet is regenerated with feedback; one that stays invalid fails the run and Retry resumes at generation" are tested in `test_entry_graph.py::TestMasteryChoice`, not in this file (only the extra-sheet failure is here). A reader trusting the header looks in the wrong file.
  - `test_entry_graph.py::test_a_thread_from_before_self_rating_is_a_quick_check` says "checkpointed" but only starts a run with no `entry`; it does not load an old checkpoint (fine, the effect is the same, but the name overstates).
- Impact: the testing contract (`docs/process/testing.md`: every use case has a test and every test a use case) is broken in two places, and a header that describes removed behaviour misleads whoever next touches the choice.
- Recommended fix: delete the stale use case from `test_entry_graph.py`, replace it with "a resume with a sheet kind of the old choice is refused with a reason" and add a graph-level test that resumes at `await_choice` with `{"choice": "cheat_sheet"}` and expects the run to fail readably (the node test pins only the exception). Re-point the two `test_builders.py` use cases at `test_entry_graph.py`. Headers only plus one test; no behaviour change.
- Fix size: S
- Related: B1i-012, B1i-013

### B1i-017 — A few assertions in the slice's tests cannot fail
- Severity: Low
- Confidence: Confirmed (by reading; none was mutated)
- Category: test-gap
- Where / what:
  1. `tests/graph/nodes/test_grading.py:179` `assert stored.band in ("fail", "normal", "excellent")`: any value the field can hold passes, so a wrong band mapping on persist is not caught; the test's name says "by the same rule as a submit". Assert the exact band for the marks used (or compare with `ScoreBand.of(stored.awarded, stored.available)` from an independent table).
  2. `tests/graph/nodes/test_grading.py:105-108`: `"   " not in content.split("learner_answer")[-1][:5]` looks at five characters that are always `": "…` in JSON, so it asserts nothing about the blank long answer; the blank answer is already excluded by the `grading_items` check in `TestLoad`, so delete the clause or assert the id `LONG` is absent from the prompt.
  3. `tests/graph/validators/test_diagnostic.py:364` `any("different" in p or "same" in p or "distinct" in p ...)`; `tests/graph/questions/test_criteria.py:60` `"whole number of marks" in p or "describe" in p`; `tests/graph/prompts/test_prompts.py:244` `"multiple select" in system.lower() or "correct_indices" in system`: alternatives hide which message was produced; assert the one real message (the code produces one).
  4. `tests/graph/validators/test_grading.py:100` `assert len(problems) == 4` pins a count, not the four problems; list them like the sibling tests.
  5. `tests/graph/nodes/test_grading.py:181-189` (the "questions graded are the ones this attempt was served" test) tests `LoadSubmissionNode` but sits in `TestPersist`; move it to `TestLoad`.
- Impact: low individually; together they are places where a regression in the band, the checks or a message would stay green, in the marking path.
- Recommended fix: change the five assertions as above, in one commit, and confirm each now fails against a throwaway worktree where the production line is altered (for 1: change `ScoreBand.of`'s edge; for 4: drop one problem).
- Fix size: S
- Related: B1i-012

### B1i-018 — The Stage A and grading schemas have no direct tests, and the level list is declared twice
- Severity: Low
- Confidence: Confirmed
- Category: test-gap
- Where: `backend/graph/schemas/diagnostic.py` (`DiagnosticQuestion`, `PrerequisiteQuestion`, `PrerequisiteList`, `DiagnosticBundle`, `LearnerAssessment`), `backend/graph/schemas/grading.py` (`GradeReport`); `diagnostic.py:63` and `graph/schemas/lesson.py:21` (`LevelName`) both spell `Literal["beginner", "foundation", "proficient", "expert"]`; `tests/graph/schemas/` holds only `test_study.py` and `test_nullable.py`
- Evidence: `grep -rln DiagnosticQuestion tests` finds only `tests/graph/test_option_repair.py` (as a schema object passed to a fake call). The constraints MK-03 and LS-01 rely on (`options` exactly 4, `correct_index` 0-3, a band from `BANDS`) are not tested on the quiz schema; only `PrerequisiteList` (3 to 6) is, in `tests/graph/validators/test_diagnostic.py::TestPrerequisiteList`. `get_args(LevelName)` and `get_args(LearnerAssessment.model_fields["level"].annotation)` are both hand-typed beside `graph.levels.Level`; nothing checks they agree.
- Impact: a schema edit (a `max_length=5` for options, a wider `ge/le`, a fifth level added to `Level` and `LessonShapes` but not to the two Literals) would pass the suite and surface as a model reply that the schema refuses or accepts wrongly. The shapes test header claims "a fifth level would be one new class and one registry line"; today it is also two Literals.
- Recommended fix: add `tests/graph/schemas/test_diagnostic.py` (header with use cases): a question with 3 or 5 options, `correct_index` 4 or -1, a band outside `BANDS` are refused; `GradeReport` takes whole-number awards only; `assert set(get_args(LevelName)) == {l.value for l in Level} == set(get_args(<LearnerAssessment.level>))`. A `Literal` cannot be built from the enum for type checkers, so keep both Literals and keep this test as the guard.
- Fix size: S
- Related: MK-03, LS-01; design.md §4.20

### B1i-019 — Graph test helpers are copied four times, with other small test-hygiene points
- Severity: Low
- Confidence: Confirmed
- Category: code-quality
- Where / what:
  1. The "stream a graph and collect node names" loop exists in `tests/support/driver.py:25-33` (`GraphDriver.stream`) and again, hand-written, in `tests/graph/test_bank_graph.py:55-61`, `tests/graph/test_grade_graph.py:48-54`, `tests/graph/test_sheets_graph.py:208-214` (`TestAnExtraSheet.invoke`) and `tests/graph/test_builders.py:128-130` (`ExtraRun.run`). `GraphDriver` takes only a `FlowGraphBuilder`, so the three small graphs cannot use it. Accept a builder in `GraphDriver` (or add `SmallGraphDriver`) and delete the four copies; this is also the seam for the B1i-003 contract check.
  2. `tests/graph/test_builders.py`: a function named `Run` (capitalised, `:43`), imports inside four test bodies (`:98, 134, 150, 163`), `ASSESSMENT` with a model-made `prerequisites_to_cover` used as an input trap (fine, keep, but it repeats `test_entry_graph.MODEL_ASSESSMENT`); `test_entry_graph.py` keeps module-level mutable `SEEN` cleared by an autouse fixture; `by_kind`, `mastery_bundle`/`quiz_bundle`, `PLANNED`, `ASSESSMENT` are each defined in three or four test modules (`test_entry_graph`, `test_sheets_graph`, `test_retry_stage`, `test_builders`) and belong in `tests/support/`.
  3. About 138 `# fmt: skip` markers in `tests/graph` (35+ in this slice) hide hand-formatted tables from `ruff format`; long lines inside them are not checked at all (the repo rule says a long line is fixed by hand).
  4. `tests/graph/prompts/test_prompts.py` asserts prose substrings of prompts (`"3 to 6 prerequisites"`, `"took no quiz"`, `"ALREADY KNOWS this topic well"`): intended (the header says the instructions are pinned), but a reword that keeps the meaning breaks six tests while a semantic regression with the same words does not. Keep, and prefer the structural checks already used elsewhere (a message count, a feedback block, a JSON-encoded answer).
- Impact: none today; each copy drifts (the next graph test will copy the loop a fifth time).
- Recommended fix: do (1) and the `support/` moves together in one `refactor`/`test` commit with the suite green before and after; (3) fix as files are touched.
- Fix size: S-M
- Related: B1i-003

### B1i-013 — The practice-sheet writing path is kept for queued legacy runs only
- Severity: Info
- Confidence: Confirmed
- Category: dead-code
- Where: `graph/sheets.py:14,31,49-50`, `graph/prompts/study.py:15-21`, `graph/validators/study.py:61-77`, `graph/schemas/study.py:60-63`; `lessons/sheet_requests.py` refuses it ("The practice sheet is not offered any more")
- Impact: LS-08 (settled): the practice sheet is retired. The code that can still write one is reachable only by a run queued before the change (`SheetKinds.of` reads `sheet_kinds` from state). `PracticeGradeView` still opens existing ones, so the reader must stay. Per the roadmap's "legacy readers kept on purpose", no action now; remove the writer, prompt and validator with the next `seed`/queue drain and their tests.
- Continuation, the tests that go with it: `tests/graph/validators/test_study.py::TestPracticeSheet` (and the practice parts of `TestCoverage`/`TestLatex`), the `practice_sheet` rows in `tests/graph/schemas/test_study.py` and `tests/graph/prompts/test_prompts.py::test_study_prompt_carries_the_instructions_for_the_chosen_sheet`, and `SheetKinds` legacy case in `tests/graph/test_sheet_grounding.py` (about 100 lines of tests in all).
- Fix size: S (later)
- Related: LS-08

### B1i-014 — Decision to revisit: the Quick-check "reveals the answer" rule trips on the topic's own name
- Severity: Info
- Confidence: Likely (reproduced at unit level)
- Category: llm-quality
- Where: `backend/graph/validators/diagnostic.py:51-62` (`DiagnosticValidator._independence`)
- Evidence: with the topic "Binary search", question 1 whose correct option is "Binary search" and question 2 "What is the worst-case time of binary search?" gives `['Question q2 reveals the answer to q1 ("binary search"); questions must be independent.']`. The check is a plain substring of at least 6 characters on the normalised text.
- Continuation: `tests/graph/validators/test_diagnostic.py::TestIndependence` pins six cases (a reveal by words, by symbols, symbols not matched by shared words, values, short/numeric answers) but none where the answer is the topic's own name, so the behaviour is not pinned in either direction; add the case with the decision.
- Impact: LS-01 requires "no question revealing another's answer", so the rule is intended; but when the answer is the topic's own name every other question on the topic will mention it, which makes the quiz retry (three attempts) with a problem the model cannot fix without avoiding the topic's name. The roadmap's live follow-up (Binary search failing the Quick check in 3 of 5 live runs) attributes the failures to options; this is a second candidate to measure in the live run (L1) before changing it.
- Recommended fix: exclude the lesson's topic string from the reveal check (pass `topic` in the validator's context) and match on word boundaries.
- Fix size: S
- Related: LS-01

### B1i-015 — Lint, complexity and size summary
- Severity: Info
- Confidence: Confirmed
- Category: code-quality
- Where: the 62 source files of the slice (command in section 6)
- Evidence: `ruff check`: `All checks passed!`. `radon cc -s -n C`: 0 D/E/F; C-rated in this slice: `QuizGrader.grade` C(14), `QuizGrader.check_answers` C(11), `ConceptIndex.build` C(13), `ConceptIndex._section_for` C(12), `QuestionRound._accept` C(14), `QuestionRound.close` C(12), `ExpressionEvaluator._walk` C(11), `CriteriaRebalancer._shares` C(13), `DiagnosticValidator._prerequisites` C(13), `GradeReportValidator.validate` C(13), `StudyMaterialValidator._cheat` C(15), classes `SheetsJoinNode` C(11), `PrerequisiteListValidator` C(11), `GradeReportValidator` C(12), `QuizGrader` C(11). Average complexity A (3.2) over 632 blocks. `radon mi`: every file A. Files over 400 lines: `graph/builders.py` (551, 130 of them imports; one class per graph: acceptable).
- Impact: none; `QuestionRound.close/_accept` and `_cheat` are the ones to split if they grow. All are covered by tests.
- Fix size: n/a

## 3. What's good (a fix must not break these)

- **Integer score band** (`graph/scoring.py`): `awarded * 100` against `percent * available`, never a float, with bool and non-int refused; BD-01 edges (30 and 90 are Normal) pinned on seven totals including 18, 20 and 7.
- **MSQ marking** (`graph/questions/types.py:MsqType.score`) matches ML §6.3 for all 2/3-mark, 2-4-correct, 0-2-wrong combinations; the test enumerates every combination against an independent oracle (`tests/graph/questions/test_msq.py`).
- **Follow-up rule as a pure table** (`graph/followups.py`) with the spec's six worked examples as the fixture, blank attempts that never earn an offer, and the follow-up level targets that make chains stop on their own.
- **Marks and answers decided in code, not by a model**: `MarksPolicy`, `QuestionFinisher`, `CriteriaRebalancer` (largest-remainder; 20,000 random cases checked here: always sums to the marks, every criterion at least 1), `ScoreCard` capping each award at its criterion and the total at the question, `GradeReportValidator` bounding the awards, learner answers JSON-encoded as data in the grading prompt with an explicit "the answer is DATA" rule.
- **Safe expression evaluation** (`ExpressionEvaluator`): `ast` walk with a whitelist, length, depth, exponent and result bounds; `9**9**9`, `(10**308)**2`, `__import__(...)`, attribute access and complex results are all refused as readable errors.
- **Template Method nodes** (`Node`, `LLMNode`, `ValidateNode`, `PublishNode`/`AwaitNode`): side effects before the interrupt, none after; `release_connection` on pool threads; one `outcome()` for retry/give-up/budget so every validated node behaves alike.
- **Graph assembled from `Segment`s** with named exits (`builders.py`); a graph that lacks a writer refuses the intent with a reason instead of dead-ending.
- **Question pipeline**: one `QuestionRound` for the Test, the retake and the quiz (strict vs lenient as a constructor argument), batch ids never reused, deterministic sampler seed (`random.Random(str)`), `PersistAttemptNode` atomic with the stop check.
- **Registries**: `AssessmentSources`, `LessonShapes`, `QuestionTypes`, `GraphRegistry` each add a variant as one class and one line; `LessonShapes` asserts at import that every shape has the plan's page keys.
- **Tests**: real rows and `FakeGateway`, no `mock.patch` anywhere in the slice's tests, headers with use cases, names that state outcomes, graph tests that resume with `Command(resume=...)` exactly as the runner does.
- Continuation, specific test patterns to copy: independent oracles (`test_marks.py` restates the whole marks table, `test_blueprint.py` restates the ten cells, `test_msq.py`, `test_rebalancer.py` sweeps every marks/criteria combination); "real set a model wrote" tables for the option-equality rules (`test_normal.py`); the retry-stage tests that walk a failed lesson through the compiled graph (`test_retry_stage.py`); the `GraphDriver` (`tests/support/driver.py`) that drives the compiled graph like the runner; scripted gateway responses that carry the previous problems into the next prompt (checked by reading the prompt, not by mocking); `test_expressions.py` listing 40 refused constructs including `__import__`, attribute access and walrus; "the input is not changed" tests on every pure transform.

## 4. Spec checks against the business-rules digest (B2-style)

| Rule | Result |
|---|---|
| BD-01 bands, both edges Normal, integer arithmetic | OK in code and tests (see B1i-005 for the displayed percent) |
| BD-02 routing (≤ 2 of 10 -> Basics; 10/10 or 9 with the hard band right -> mastery; sheets-only skips both) | OK: `RoutingPolicy.route_for`, `LevelRouter`; relaxed rule needs every hard question right |
| BD-03/BD-04 follow-up pop-ups, cross cases, blank attempts | OK: `FollowupPolicy`, worked examples pinned |
| BD-05 rater categories, follow-up levels | OK: `RaterCategory.of`, `FollowupTargets` |
| LV-01/LV-02 stars and levels, shapes | OK: all ten halves, bool/0/5.5/2.3/NaN refused |
| LV-04 perfect-score Expert choice, gaps from the quiz | OK: `DiagnosticSource`, `AssessmentGuard` |
| LV-05 quiz-result level moved one step | OK: `BandShift` (clamped by `Level.shifted`) |
| MK-01 integer marks, no negative marking | OK (`Score`, `ScoreCard` clamps awards to `[0, criterion]`) |
| MK-02 marks table, never from a model | OK: `MarksPolicy`, `QuestionFinisher`; tolerance is not a mark but is model-set: B1i-002 |
| MK-03 MCQ exactly 4 options | OK in code (`missing_fields`, `Field(min_length=4, max_length=4)` on the quiz schema); the test-question schema is pinned (`tests/graph/schemas/test_study.py`), the Stage A quiz schema has no direct test (B1i-018) |
| MK-04 MSQ partial marks | OK, every combination tested |
| MK-05/MK-06 numerical | **High: B1i-001**; Medium: B1i-002; neither is pinned by a test (the numerical reader's tests and `test_expressions.py` are otherwise thorough) |
| MK-07 AI-graded, bounded, rebalanced criteria | OK (validator and card both bound; delimiting by JSON) |
| MK-08 fixed blueprint 20 / 18 marks | OK: verified 20 (quantitative) and 18 |
| MK-10 blank answers | OK in `ScoreCard` (blank detection, `0` is not blank) |
| MK-12 dedupe 0.80 | OK, accepted decision; not re-reported |
| LS-01, LS-02, LS-03 (Quick check rules, Basics, prerequisites plan) | OK in code; B1i-014 notes one check to measure live |

## 5. Coverage ledger

Source (every file read completely): `graph/levels.py`, `scoring.py`, `grading.py`, `assessment.py`, `shapes.py`, `followups.py`, `profile.py`, `normal.py`, `option_repair.py`, `concept_index.py`, `grounding.py`, `sheets.py`, `state.py`, `builders.py` (the slice's segments and the study-material, grading, bank and quiz builders), `builder_base.py`, `registry.py`, `errors.py`, `__init__.py` — **reviewed**. `graph/nodes/base.py`, `branches.py`, `diagnose.py`, `entry.py`, `mastery.py`, `sheets.py`, `routers.py`, `failure.py`, `grading.py`, `bank.py`, `questions.py` — **reviewed**. `graph/questions/` (`base, blueprint, blueprints, concepts, criteria, dedupe, expressions, finisher, legacy, marks, planner, presets, registry, sampler, traits, types, __init__`; `quiz_blueprint.py` read as a dependency, slice h owns it) — **reviewed**. `graph/prompts/{base,diagnose,grading,study,scope,__init__}.py` — **reviewed**. `graph/validators/{base,diagnostic,grading,questions,study,__init__}.py` — **reviewed**. `graph/schemas/{diagnostic,grading,study,alignment,__init__}.py` — **reviewed**.

Graph nodes of the slice (each node class named in `builders.py`): `load_context`, `generate_diagnostic`, `validate_diagnostic` (with `OptionRepair` and the optional reviewer), `publish_diagnostic`, `await_diagnostic`, `grade_diagnostic`, `publish_prerequisite`, `await_prerequisite`, `grade_prerequisite`, `assess_learner`, `entry_router`, `assess_from_source`, `level_gate`, `plan_prerequisites`, `validate_prerequisites`, `intent_router`, `publish_mastery_options`, `await_choice`, `plan_sheets`, `generate_sheet`, `sheets_join`, `fail_study_material`, `load_submission`, `grade_open`, `validate_grade`, `persist_grade`, `fail_grade`, `load_bank`, `plan_batches`, `generate_questions`, `questions_join`, `persist_attempt`, `fail_attempt`, `mark_failed`, `await_retry` — all **reviewed**. Routers: `CheckRouter`, `LevelRouter`, `EntryRouter`, `LevelGate`, `IntentRouter`, `ChoiceRouter`, `PlanSheetsRouter`, `SheetsRouter`, `OpenItemsRouter`, `BankBatchesRouter`, `BankRouter` — **reviewed**.

Business rules: BD-01 to BD-05, LV-01, LV-02, LV-04, LV-05, MK-01 to MK-08, MK-10, MK-12, LS-01 to LS-03 — **reviewed** against the code (section 4). LV-03 (the ten star sentences) is frontend text: **not reviewed** (F2). MK-09 (attempt immutability) and MK-11 (answers never sent early) live in `lessons/` (slice g): **not reviewed**.

Tests:

| File | Status |
|---|---|
| `tests/graph/questions/test_types.py`, `test_msq.py`, `test_finisher.py` | reviewed (read completely) |
| `tests/graph/test_answer_grading.py`, `test_scoring.py`, `test_score_card.py`, `test_grading.py`, `test_followups.py` | reviewed (read completely) |
| `tests/graph/nodes/test_diagnose.py`, `test_mastery.py`, `test_routers.py`, `test_failure.py`, `test_questions.py` | reviewed (read completely) |
| `tests/graph/test_levels.py`, `test_assessment.py`, `test_shapes.py`, `test_normal.py`, `test_option_repair.py`, `test_concept_index.py`, `test_sheet_grounding.py`, `test_attempt_trend.py` | reviewed (continuation: read completely; every header use case has a test; test_attempt_trend gap noted in B1i-005) |
| `tests/graph/nodes/test_base.py`, `test_entry.py`, `test_sheets.py`, `test_grading.py` | reviewed (continuation: read completely; weak assertions in `test_grading.py`: B1i-017; "both or neither" untested for a DB failure in `test_sheets.py`: B1i-006) |
| `tests/graph/validators/test_diagnostic.py` | reviewed (continuation: read completely; one disjunctive assertion B1i-017; topic-name reveal not pinned B1i-014) |
| `tests/graph/questions/test_expressions.py` | reviewed (continuation: read completely; boundary of the node limit untested: B1i-012 item 6) |
| `tests/graph/test_entry_graph.py`, `test_sheets_graph.py`, `test_bank_graph.py`, `test_grade_graph.py`, `test_builders.py`, `test_retry_stage.py`, `test_registry.py` | reviewed (continuation: read completely; stale header use cases: B1i-016; duplicated run helpers: B1i-019) |
| `tests/graph/questions/test_blueprint.py`, `test_criteria.py`, `test_dedupe.py`, `test_marks.py`, `test_planner.py`, `test_question_concepts.py`, `test_rebalancer.py`, `test_sampler.py` | reviewed (continuation: read completely; header use cases all covered; independent oracles; one disjunction in `test_criteria.py`: B1i-017) |
| `tests/graph/validators/test_grading.py`, `test_study.py`; `tests/graph/schemas/test_study.py`, `test_nullable.py`; `tests/graph/prompts/test_prompts.py` (491 lines) | reviewed (continuation: read completely; B1i-017 items 3-4, B1i-018, B1i-013 for the practice-sheet tests) |
| Total: every test file listed in this table is now read completely. Two files in `tests/graph/` that the first pass did not count in the slice were not read here and belong to other slices: `validators/test_lesson.py` (Stage B validators) and `prompts/test_quiz_prompts.py` (quiz prompts) | none; the continuation is complete for B1i |

## 6. Commands run

```
git rev-parse HEAD 'audit-baseline-2026-11-21^{commit}'; git diff --stat audit-baseline-2026-11-21 -- backend tests
cd backend && uvx ruff check graph/{levels,scoring,grading,assessment,shapes,followups,profile,normal,option_repair,concept_index,grounding,sheets,state,builders,builder_base,registry,errors}.py graph/nodes/{base,branches,diagnose,entry,mastery,sheets,routers,failure,grading,bank,questions}.py graph/questions graph/prompts/{base,diagnose,grading,study,scope}.py graph/validators graph/schemas/{diagnostic,grading,study,alignment}.py
uvx radon cc -s -n C <same files>; uvx radon cc -s -a <same files>; uvx radon mi -s <same files>
python3 -I  (pure-Python probes of NumericalType.score, QuestionFinisher, ExpressionEvaluator, CriteriaRebalancer,
             LegacyQuestionAdapter, ScoreBand, AttemptTrend, DiagnosticValidator._independence; sys.path = backend/, no Django)
grep -rn "^from lessons\|^from quizzes" backend/graph;  grep -rn "Branch\b" backend/graph backend/lessons
python3 -I  (SHARED_KEYS vs Branch vs FlowState key sets)
```
Continuation: `Read` of the 34 remaining test files; `grep` for `pytestmark`, `fmt: skip`, `DiagnosticQuestion`, `Literal["beginner"`, the old-choice use case; `od -c` on one line of `test_normal.py` to confirm the narrow no-break space is really in the string (it is, so that case is not a vacuous equality). No code run.
Not run: the test suite, `mypy`, `make check` (docker Postgres is owned by another agent), anything touching the network.
