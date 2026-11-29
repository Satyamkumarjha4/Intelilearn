"""B2g proofs (audit only; lives in a throwaway worktree, never merged). Each test prints a B2G line with what it saw."""

import json
import time

import pytest
from support.gates import CountingGate
from support.lesson_data import make_blueprint_test, make_plan
from support.threads import together

from graph.assessment import AssessmentRequest, FollowupSource
from graph.levels import LevelScheme
from lessons.attempts import AttemptService
from lessons.errors import AttemptSealed, QuestionLocked
from lessons.models import GraphRun, Lesson, Stage, TestSubmission
from lessons.serializers import AssessmentSerializer, LessonDetailSerializer
from lessons.services import LessonService
from lessons.stages import LevelSource, StageTransitions

TEST = make_blueprint_test()
QUESTIONS = TEST["questions"]


def ready(make_lesson, **fields):
    defaults = {"stage": Stage.READY, "final_test": TEST, "plan": make_plan(), "settings_snapshot": {}}
    return make_lesson(**defaults | fields)


def right(question: dict):
    t = question["type"]
    if t == "mcq":
        return question["correct_index"]
    if t == "msq":
        return list(question["correct_indices"])
    if t == "numerical":
        return question["answer"]
    return "x"


# --- P1 B1g-003: two Retry requests at once -------------------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_B2G_P1_two_retries_at_once(make_lesson, queue):
    lesson = make_lesson(stage=Stage.FAILED, error="boom")
    GraphRun.objects.create(lesson=lesson, graph="flow", trigger="start", status="failed")
    gate = CountingGate()

    def retry():
        return LessonService(queue=queue, gate=gate).retry(Lesson.objects.get(pk=lesson.pk))

    outcomes = together([retry, retry])
    runs = GraphRun.objects.filter(lesson=lesson, trigger="retry")
    print("B2G P1 outcomes:", [type(o).__name__ for o in outcomes], "retry runs:", runs.count(), "queued:", len(queue.runs))
    assert runs.count() == 1  # the rule: a second Retry while one is queued is refused (RunInProgress)


# --- P2 B1g-001: Stop racing the worker ------------------------------------------------------------------------------


@pytest.mark.django_db
def test_B2G_P2_fail_overwrites_a_lesson_the_worker_just_finished(make_lesson, monkeypatch):
    lesson = make_lesson(stage=Stage.GENERATING_LESSON)

    class WorkerFinishesInTheWindow(StageTransitions):
        def allowed(self, source, target):
            verdict = super().allowed(source, target)
            Lesson.objects.filter(pk=lesson.pk).update(stage=Stage.READY)  # the worker's write lands here
            return verdict

    monkeypatch.setattr("lessons.models.StageTransitions", WorkerFinishesInTheWindow)
    lesson.fail("Cancelled. Press Retry to continue where it stopped.")
    stored = Lesson.objects.get(pk=lesson.pk).stage
    print("B2G P2 stored stage after Stop raced the worker:", stored)
    assert stored == Stage.READY  # a finished lesson must not become failed


@pytest.mark.django_db
def test_B2G_P2b_advance_overwrites_a_failed_lesson(make_lesson, monkeypatch):
    lesson = make_lesson(stage=Stage.GENERATING_LESSON)

    class StopLandsInTheWindow(StageTransitions):
        def allowed(self, source, target):
            verdict = super().allowed(source, target)
            Lesson.objects.filter(pk=lesson.pk).update(stage=Stage.FAILED, error="Cancelled")
            return verdict

    monkeypatch.setattr("lessons.models.StageTransitions", StopLandsInTheWindow)
    lesson.advance_to(Stage.READY)
    stored = Lesson.objects.get(pk=lesson.pk)
    print("B2G P2b stored stage after the worker raced a Stop:", stored.stage, repr(stored.error))
    assert stored.stage == Stage.FAILED  # the stop was recorded first and READY wins anyway


# --- P4 the recommended discount ----------------------------------------------------------------------------------------


@pytest.mark.django_db
def test_B2G_P4_a_recommendation_discount_works_for_any_topic_and_again_and_again(user, make_lesson, queue, bound_registry):
    source = ready(make_lesson, topic="Binary search")
    attempt = TestSubmission.objects.create(
        lesson=source, attempt_no=1, status="graded", awarded=2, available=20, band="fail",
        result={"complete": True, "score": {"awarded": 2, "available": 20, "percent": 10}, "questions": [],
                "topics_to_revisit": ["Sorting"]},
        questions=QUESTIONS,
    )
    gate = CountingGate()
    made = []
    for topic in ("Quantum field theory", "Medieval French poetry", "Sorting"):
        lesson, _ = LessonService(queue=queue, gate=gate).create(
            user, topic, origin="recommendation", recommended_from={"attempt_id": str(attempt.pk), "topic": "Sorting"}
        )
        made.append((lesson.topic, lesson.origin))
    asked = [(c.size["origin"], c.key.split(":")[0]) for c in gate.authorized]
    print("B2G P4 lessons made from one attempt's one revisit topic:", made, "gate asked:", asked)
    assert len(made) == 3


# --- P5 F2b-001 from the backend side -----------------------------------------------------------------------------------


@pytest.mark.django_db
def test_B2G_P5_what_the_api_sends_for_a_followup(user, make_lesson, queue, bound_registry):
    from lessons.followups import FollowupService

    parent = ready(make_lesson, topic="Binary search")
    lesson, run = FollowupService(queue=queue, gate=CountingGate()).create(parent, "foundation")
    detail = LessonDetailSerializer(Lesson.objects.get(pk=lesson.pk)).data
    keys = ("stage", "route", "entry", "origin", "level_source", "intent", "followup_level", "assessment", "results")
    print("B2G P5 follow-up detail at creation:", {k: detail[k] for k in keys})
    assessment = FollowupSource().assess(AssessmentRequest(followup_level="foundation"))
    shown = AssessmentSerializer(LevelScheme.upgraded(assessment)).data
    print("B2G P5 assessment.source sent for a follow-up:", shown["source"], "| allowed by the schema enum:", sorted(LevelSource.values))
    quiz_run = GraphRun.objects.filter(lesson=lesson).values_list("graph", "trigger")
    print("B2G P5 runs:", list(quiz_run))
    assert shown["source"] in LevelSource.values


# --- P6 B1g-009 numeric edges ------------------------------------------------------------------------------------------


@pytest.mark.django_db
def test_B2G_P6_a_huge_integer_answer_blocks_the_attempt(make_lesson, queue):
    lesson = ready(make_lesson)
    service = AttemptService(queue=queue, gate=CountingGate())
    attempt = service.start(lesson).attempt
    numerical = next(q for q in attempt.questions if q["type"] == "numerical")
    service.save_answer(lesson, attempt.pk, numerical["id"], 10**400)
    try:
        service.submit(lesson, attempt.pk)
        outcome = "submitted"
    except Exception as exc:
        outcome = type(exc).__name__
    attempt.refresh_from_db()
    print("B2G P6 submit with a 400-digit integer answer ->", outcome, "| attempt status:", attempt.status)
    assert outcome == "submitted"


@pytest.mark.django_db
def test_B2G_P6b_infinity_over_http(signed_in_client, make_lesson, queue):
    lesson = ready(make_lesson)
    started = signed_in_client.post(f"/api/lessons/{lesson.pk}/test/attempts", format="json")
    attempt = started.json()
    numerical = next(q for q in attempt["questions"] if q["type"] == "numerical")
    response = signed_in_client.generic(
        "PUT",
        f"/api/lessons/{lesson.pk}/test/attempts/{attempt['attempt_id']}/answers/{numerical['id']}",
        '{"answer": 1e999}',
        content_type="application/json",
    )
    print("B2G P6b PUT answer 1e999 ->", response.status_code, response.content[:120])
    assert response.status_code == 400


def test_B2G_P7_the_number_regex_is_quadratic():
    from graph.questions.types import NumericalType

    timings = {}
    for n in (1000, 3000, 6000):
        started = time.perf_counter()
        NumericalType.NUMBER.match("1" * n + "-")
        timings[n] = round(time.perf_counter() - started, 3)
    print("B2G P7 seconds for a digit run ending in '-':", timings)
    assert timings[6000] < 0.2


# --- P8 positive concurrency checks (these are expected to PASS: they show the lock holds) -----------------------------


@pytest.mark.django_db(transaction=True)
def test_B2G_P8_two_submits_at_once_seal_once(make_lesson, queue):
    lesson = ready(make_lesson)
    service = AttemptService(queue=queue, gate=CountingGate())
    attempt = service.start(lesson).attempt

    def submit():
        return AttemptService(queue=queue, gate=CountingGate()).submit(Lesson.objects.get(pk=lesson.pk), attempt.pk)

    outcomes = together([submit, submit])
    print("B2G P8 two submits:", [type(o).__name__ for o in outcomes])
    assert sorted(type(o).__name__ for o in outcomes) == ["AttemptSealed", "Submitted"]


@pytest.mark.django_db(transaction=True)
def test_B2G_P8b_two_saves_of_the_same_question_lock_once(make_lesson, queue):
    lesson = ready(make_lesson)
    service = AttemptService(queue=queue, gate=CountingGate())
    attempt = service.start(lesson).attempt
    qid = attempt.questions[0]["id"]

    def save(value):
        return lambda: AttemptService(queue=queue, gate=CountingGate()).save_answer(
            Lesson.objects.get(pk=lesson.pk), attempt.pk, qid, value
        )

    outcomes = together([save(0), save(1)])
    stored = TestSubmission.objects.get(pk=attempt.pk).answers
    print("B2G P8b two saves:", [type(o).__name__ for o in outcomes], "stored:", stored)
    assert sorted(type(o).__name__ for o in outcomes) == ["QuestionLocked", "TestSubmission"]


# --- more positives and probes -----------------------------------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_B2G_P8c_two_quiz_submits_two_chooses_two_sheet_requests(make_lesson, queue):
    from lessons.models import Quiz
    from lessons.services import MaterialService, QuizService
    from support.quiz_data import make_questions

    lesson = make_lesson(stage=Stage.AWAITING_DIAGNOSTIC, settings_snapshot={"prereq_trigger_max_correct": 2})
    quiz = Quiz.objects.create(lesson=lesson, kind="diagnostic", questions=make_questions())
    answers = {q["id"]: q["correct_index"] if n < 5 else (q["correct_index"] + 1) % 4 for n, q in enumerate(quiz.questions)}

    def submit():
        return QuizService(queue=queue, gate=CountingGate()).submit(Lesson.objects.get(pk=lesson.pk), "diagnostic", answers)

    outcomes = together([submit, submit])
    print("B2G P8c two quiz submits:", [type(o).__name__ for o in outcomes], "runs:", GraphRun.objects.filter(lesson=lesson).count())

    mastery = make_lesson(stage=Stage.AWAITING_CHOICE, route="mastery")

    def choose():
        return MaterialService(queue=queue, gate=CountingGate()).choose(Lesson.objects.get(pk=mastery.pk), "sheets")

    outcomes = together([choose, choose])
    print("B2G P8c two chooses:", [type(o).__name__ for o in outcomes], "runs:", GraphRun.objects.filter(lesson=mastery).count())

    done = ready(make_lesson)

    def ask():
        return MaterialService(queue=queue, gate=CountingGate()).request_extra(Lesson.objects.get(pk=done.pk), "cheat_sheet")

    outcomes = together([ask, ask])
    print("B2G P8c two sheet requests:", [type(o).__name__ for o in outcomes], "runs:", GraphRun.objects.filter(lesson=done).count())


@pytest.mark.django_db(transaction=True)
def test_B2G_P8d_two_retake_starts_at_once(make_lesson, queue):
    lesson = ready(make_lesson)
    service = AttemptService(queue=queue, gate=CountingGate())
    first = service.start(lesson).attempt
    service.submit(lesson, first.pk)
    gate = CountingGate()

    def start():
        return AttemptService(queue=queue, gate=gate).start(Lesson.objects.get(pk=lesson.pk))

    outcomes = together([start, start])
    print("B2G P8d two retakes:", [getattr(o, "created", type(o).__name__) for o in outcomes], "asked:", len(gate.authorized),
          "attempts:", TestSubmission.objects.filter(lesson=lesson).count())


@pytest.mark.django_db
def test_B2G_P10_media_signature_with_a_non_ascii_character(api_client, make_lesson):
    from lessons.models import MediaAsset
    from lessons.media_urls import MediaUrlSigner

    lesson = make_lesson()
    asset = MediaAsset.objects.create(lesson=lesson, spec_id="s", kind="image", file="lesson-media/x/y.png", mime_type="image/png", source="wikimedia")
    exp = int(time.time()) + 100
    try:
        response = api_client.get(f"/api/media/{asset.id}", {"exp": str(exp), "sig": "é" * 8})
        print("B2G P10 non-ASCII sig ->", response.status_code)
    except Exception as exc:
        print("B2G P10 non-ASCII sig raised", type(exc).__name__, exc)


@pytest.mark.django_db
def test_B2G_P11_a_hedged_numerical_answer_through_the_attempt_service(make_lesson, queue):
    lesson = ready(make_lesson)
    service = AttemptService(queue=queue, gate=CountingGate())
    attempt = service.start(lesson).attempt
    numerical = next(q for q in attempt.questions if q["type"] == "numerical")
    right_value = numerical["answer"]
    answers = {numerical["id"]: f"{right_value:g}, {right_value + 7:g}"}
    done = service.submit(lesson, attempt.pk, answers).attempt
    row = next(r for r in done.result["questions"] if r["id"] == numerical["id"])
    print("B2G P11 numerical key", right_value, "answer", answers[numerical["id"]], "-> awarded", row["awarded"], "of", row["marks"])


@pytest.mark.django_db
def test_B2G_P12_the_admin_delete_leaves_model_calls(make_lesson):
    from django.contrib import admin
    from django.test import RequestFactory
    from lessons.admin import LessonAdmin
    from llm_registry.models import ModelCall

    lesson = make_lesson()
    lesson_id = lesson.id
    ModelCall.objects.create(lesson_id=lesson_id, node_key="n", provider_key="p", model_name="m", attempt=1, fallback_index=0, status="ok", latency_ms=1)
    model_admin = LessonAdmin(Lesson, admin.site)
    model_admin.delete_model(RequestFactory().post("/"), lesson)
    print("B2G P12 after the admin delete: lesson rows", Lesson.objects.filter(pk=lesson.pk).count(), "model calls", ModelCall.objects.filter(lesson_id=lesson_id).count())
