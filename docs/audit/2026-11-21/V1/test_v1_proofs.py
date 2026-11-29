"""V1 skeptic proofs (throwaway worktree only). Each test PASSES when the defect it names is present.

- B3b-001: parallel POST /api/lessons/{id}/retry over the real views share one reserve; Stopping the duplicates over the
  API gives it back while the survivor's success is ignored
- B3d-001: a Stop that lands after persist_lesson wrote READY releases the reserve and the lesson stays READY
- B3b-002: a calibration quick quiz parks plan credits across their expiry; deleting it puts them in a fresh 30-day
  refund bucket
"""

from datetime import timedelta

import pytest
from rest_framework.test import APIClient
from support.threads import together

from credits.models import CreditBucket, CreditHold
from lessons.effects import RunEffects
from lessons.metering import AuthorizationSettlement
from lessons.models import GraphRun, Lesson, Stage
from lessons.services import LessonService

PASSWORD = "correct horse battery staple"


class Silent:
    def publish(self, run_id, event):
        pass


def client_for(user):
    from conftest import PASSWORD as PW

    c = APIClient()
    assert c.post("/api/auth/login", {"email": user.email, "password": PW}, format="json").status_code == 200
    return c


@pytest.mark.django_db(transaction=True)
def test_V1_B3b001_parallel_retries_over_http_then_stops_give_a_free_lesson(credits_on, user, queue, bound_registry):
    credits_on.fund(user, 30)
    svc = LessonService(queue=queue, events=Silent())
    lesson, first = svc.create(user, "Binary search", entry="self_rating", self_rating_halves=6)
    svc.cancel(first)
    assert Lesson.objects.get(pk=lesson.pk).stage == Stage.FAILED and credits_on.balance(user) == 30

    clients = [client_for(user) for _ in range(8)]
    replies = together([lambda c=c: c.post(f"/api/lessons/{lesson.id}/retry") for c in clients])
    statuses = sorted(r.status_code for r in replies)
    runs = [r.json()["run_id"] for r in replies if r.status_code == 202]
    reserves = {GraphRun.objects.get(pk=r).payload["authorization"]["id"] for r in runs}
    print("V1 B3b-001 retry statuses:", statuses, "| runs:", len(runs), "| reserves:", len(reserves),
          "| balance:", credits_on.balance(user))
    assert len(runs) >= 2 and len(reserves) == 1

    for extra in runs[:-1]:
        assert clients[0].post(f"/api/runs/{extra}/cancel").status_code == 202
    print("V1 B3b-001 after API stops:", credits_on.balance(user))
    survivor = GraphRun.objects.get(pk=runs[-1])
    GraphRun.objects.filter(pk=survivor.pk).update(status=GraphRun.Status.SUCCEEDED)
    Lesson.objects.filter(pk=lesson.pk).update(stage=Stage.READY, error="")
    RunEffects(settlement=AuthorizationSettlement()).on_finished(GraphRun.objects.get(pk=survivor.pk), ended=True)
    holds = sorted(h.status for h in CreditHold.objects.filter(user=user))
    print("V1 B3b-001 final: stage", Lesson.objects.get(pk=lesson.pk).stage, "| balance", credits_on.balance(user),
          "| holds", holds)
    assert Lesson.objects.get(pk=lesson.pk).stage == Stage.READY and credits_on.balance(user) == 30
    assert "committed" not in holds


@pytest.mark.django_db
def test_V1_B3d001_stop_after_ready_write_releases_and_keeps_the_lesson(credits_on, user, queue, bound_registry):
    credits_on.fund(user, 30)
    svc = LessonService(queue=queue, events=Silent())
    lesson, run = svc.create(user, "Binary search", entry="self_rating", self_rating_halves=6)
    GraphRun.objects.filter(pk=run.pk).update(status=GraphRun.Status.RUNNING)
    Lesson.objects.filter(pk=lesson.pk).update(stage=Stage.GENERATING_LESSON)
    Lesson.objects.get(pk=lesson.pk).advance_to(Stage.READY)  # what persist_lesson does, before the runner finishes
    assert credits_on.balance(user) == 20

    svc.cancel(GraphRun.objects.get(pk=run.pk))
    # the worker then sees is_cancelled and calls _stopped -> on_stopped (already settled: a no-op)
    RunEffects(settlement=AuthorizationSettlement()).on_stopped(GraphRun.objects.get(pk=run.pk), "Cancelled")
    print("V1 B3d-001: stage", Lesson.objects.get(pk=lesson.pk).stage, "| balance", credits_on.balance(user),
          "| hold", CreditHold.objects.get(user=user).status)
    assert Lesson.objects.get(pk=lesson.pk).stage == Stage.READY and credits_on.balance(user) == 30


@pytest.mark.django_db
def test_V1_B3b002_calibration_quiz_parks_plan_credits_past_expiry(
    signed_in_client, credits_on, user, queue, bound_registry, monkeypatch, traits_for
):
    from graph.questions.traits import TopicTraits
    from quizzes.models import QuickQuiz
    from quizzes.services import QuickQuizService
    from quizzes.views import QuizListCreateView

    judge = traits_for(TopicTraits(quantitative=False, programming=False))
    monkeypatch.setattr(QuizListCreateView, "service_factory", staticmethod(lambda: QuickQuizService(traits=judge)))
    plan = credits_on.fund(user, 10, days=1, source="subscription")  # a plan period's credits, lapsing tomorrow
    body = {"source": {"type": "topic", "topic": "Binary search"}, "num_questions": 20, "types": ["mcq"],
            "level": {"mode": "calibration"}}
    made = signed_in_client.post("/api/quick-quizzes", body, format="json")
    assert made.status_code in (201, 202), made.json()
    quiz = QuickQuiz.objects.get(owner=user)
    run = GraphRun.objects.get(quick_quiz=quiz)
    hold = CreditHold.objects.get(user=user)
    print("V1 B3b-002 quiz price held:", hold.amount, "| from buckets:", [p["bucket"] for p in hold.allocations])
    # the start run wrote the pool and paused at the walk: not the run's end, so no settlement
    GraphRun.objects.filter(pk=run.pk).update(status=GraphRun.Status.PAUSED)
    RunEffects(settlement=AuthorizationSettlement()).on_finished(GraphRun.objects.get(pk=run.pk), ended=False)
    assert CreditHold.objects.get(pk=hold.pk).status == "held"

    # the plan period ends while the reserve is parked
    bucket = CreditBucket.objects.get(pk=plan.row.allocations[0]["bucket"]) if hasattr(plan, "row") else None
    CreditBucket.objects.filter(user=user, source="subscription").update(
        expires_at=credits_on.ledger.clock.now() - timedelta(minutes=1)
    )
    assert signed_in_client.delete(f"/api/quick-quizzes/{quiz.pk}").status_code == 204
    refund = CreditBucket.objects.filter(user=user, source="refund").first()
    print("V1 B3b-002 after delete: balance", credits_on.balance(user), "| refund bucket",
          refund and (refund.amount_remaining, (refund.expires_at - credits_on.ledger.clock.now()).days), bucket)
    assert refund is not None and refund.amount_remaining == hold.amount
    assert (refund.expires_at - credits_on.ledger.clock.now()) > timedelta(days=29)


def test_V1_B3a001_two_ipv6_addresses_of_one_slash64_get_separate_send_budgets(rf):
    from accounts.throttling import CodeSendAddressThrottle

    class View:
        throttle_email = "a1@catchall.example"

    keys = set()
    for host in ("2001:db8:b3a::1", "2001:db8:b3a::2"):
        request = rf.post("/api/auth/register", HTTP_X_FORWARDED_FOR=host, REMOTE_ADDR="10.0.0.5")
        throttle = CodeSendAddressThrottle()
        throttle.view_email = View.throttle_email
        keys.add(throttle.get_cache_key(request, View()))
    print("V1 B3a-001 send keys:", keys)
    assert len(keys) == 2
