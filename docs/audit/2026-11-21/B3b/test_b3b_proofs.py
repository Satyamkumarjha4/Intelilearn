"""B3b candidate proofs. NOT RUN YET (B3b was code-reading only; B3a owned the stack and Docker).

How to run (audit rules: a throwaway worktree from the tag, never the working tree; the docker test Postgres only):

    git worktree add ../socra-proof-B3b audit-baseline-2026-11-21
    # these tests reuse the helpers and fixtures of tests/credits/test_gate_call_sites.py (service, effects, statuses,
    # Silent, credits_on, user, queue, bound_registry), so append them to a COPY of that file:
    sed '1,/^# ---- append from here/d' docs/audit/2026-11-21/B3b/test_b3b_proofs.py \
        >> ../socra-proof-B3b/tests/credits/test_gate_call_sites.py
    cd ../socra-proof-B3b && PYTEST_WORKERS=4 make test-for FILE=tests/credits/test_gate_call_sites.py   # or -k B3B
    cd - && git worktree remove ../socra-proof-B3b

Every test PASSES when the defect is present (each asserts the bad outcome). No network, no LLM: the queue is the
fixture's list, the gate is the real `CreditGate` on the test database.

PROOF_001 replays the interleaving of two parallel Retry requests by hand (request 2 runs entirely while request 1
is between its `ask_again` and its run create; no check is patched); PROOF_001_THREADS does it with real threads and a
barrier, as tests/credits/test_ledger_concurrency.py does, and reports how many of 6 parallel Retries shared a reserve.
"""

# ---- append from here ----


def _b3b_failed_self_rated_lesson(credits_on, user, queue):
    """A self-rated lesson (10 credits, committed only at `ready`), stopped while queued: released, failed, no work."""
    from lessons.models import Stage

    credits_on.fund(user, 30)  # the signup grant
    svc = service(queue)  # noqa: F821
    lesson, first = svc.create(user, "Binary search", entry="self_rating", self_rating_halves=6)
    svc.cancel(first)
    lesson.refresh_from_db()
    assert lesson.stage == Stage.FAILED and credits_on.balance(user) == 30
    return svc, lesson


def _b3b_finish(run, lesson):
    """What `FlowRunner._execute` does when the surviving run reaches its end with the lesson ready."""
    from lessons.models import GraphRun, Lesson, Stage

    GraphRun.objects.filter(pk=run.pk).update(status=GraphRun.Status.SUCCEEDED)
    Lesson.objects.filter(pk=lesson.pk).update(stage=Stage.READY, error="")
    effects().on_finished(GraphRun.objects.get(pk=run.pk), ended=True)  # noqa: F821


def _b3b_two_interleaved_retries(svc, lesson):
    """Request 2 runs entirely while request 1 is between its `ask_again` and its run create: the interleaving two
    parallel `POST /lessons/{id}/retry` produce when there is no lesson lock. Nothing is patched in the checks:
    request 2 really reads "no active run", the same last flow run and the same number of authorized runs."""
    from lessons.models import Lesson

    seen_by_1, seen_by_2 = Lesson.objects.get(pk=lesson.pk), Lesson.objects.get(pk=lesson.pk)  # both views read FAILED
    real_ask_again, inner = svc.metering.ask_again, {}

    def ask_again_then_let_request_2_in(subject):
        authorization = real_ask_again(subject)
        if not inner:
            svc.metering.ask_again = real_ask_again  # request 2 runs the real code end to end
            inner["run"] = svc.retry(seen_by_2)
        return authorization

    svc.metering.ask_again = ask_again_then_let_request_2_in
    r1 = svc.retry(seen_by_1)
    return r1, inner["run"]


def test_B3B_PROOF_001_two_retries_share_one_reserve_and_stopping_one_frees_the_other(
    credits_on, user, queue, bound_registry
):
    from lessons.models import GraphRun, Lesson, Stage

    svc, lesson = _b3b_failed_self_rated_lesson(credits_on, user, queue)
    r1, r2 = _b3b_two_interleaved_retries(svc, lesson)

    a1, a2 = r1.payload["authorization"]["id"], r2.payload["authorization"]["id"]
    print("B3B 001 runs queued:", len(queue.runs), "| same reserve:", a1 == a2, "| balance:", credits_on.balance(user))
    assert a1 == a2 and len(credits_on.live_holds(user)) == 1 and credits_on.balance(user) == 20

    svc.cancel(GraphRun.objects.get(pk=r1.pk))  # Stop the first while it is still queued: its worker does nothing
    assert credits_on.balance(user) == 30  # the shared reserve is back

    _b3b_finish(r2, lesson)  # the second run builds the whole lesson
    print("B3B 001 lesson:", Lesson.objects.get(pk=lesson.pk).stage, "| balance:", credits_on.balance(user),
          "| holds:", statuses(credits_on, user))  # noqa: F821
    assert Lesson.objects.get(pk=lesson.pk).stage == Stage.READY
    assert credits_on.balance(user) == 30  # a whole self-rated lesson for 0 credits
    assert statuses(credits_on, user) == ["released", "released"]  # noqa: F821


def test_B3B_PROOF_001b_without_a_stop_the_run_that_ends_first_decides(credits_on, user, queue, bound_registry):
    """Same two runs on one reserve; the duplicate fails first (two workers on one LangGraph thread), so the reserve
    is released and the survivor's success is ignored (`HoldNotHeld`, logged at INFO)."""
    from lessons.models import GraphRun, Lesson, Stage

    svc, lesson = _b3b_failed_self_rated_lesson(credits_on, user, queue)
    r1, r2 = _b3b_two_interleaved_retries(svc, lesson)

    GraphRun.objects.filter(pk=r1.pk).update(status=GraphRun.Status.RUNNING)
    effects().on_stopped(GraphRun.objects.get(pk=r1.pk), "boom")  # noqa: F821
    _b3b_finish(r2, lesson)

    assert credits_on.balance(user) == 30 and Lesson.objects.get(pk=lesson.pk).stage == Stage.READY


@pytest.mark.django_db(transaction=True)  # noqa: F821
def test_B3B_PROOF_001_THREADS_parallel_retries_make_several_runs_on_one_reserve(
    credits_on, user, queue, bound_registry
):
    """No monkeypatching: 6 Retry calls released together on 6 connections. Prints how many runs were made and how
    many distinct reserves they carry. The defect is shown when runs > reserves (expected: runs >= 2, reserves == 1)."""
    from support.threads import together

    from lessons.models import GraphRun, Lesson

    svc, lesson = _b3b_failed_self_rated_lesson(credits_on, user, queue)
    copies = [Lesson.objects.get(pk=lesson.pk) for _ in range(6)]

    results = together([lambda c=c: svc.retry(c) for c in copies])

    runs = [r for r in results if isinstance(r, GraphRun)]
    reserves = {r.payload["authorization"]["id"] for r in runs}
    print("B3B 001 threads:", [type(r).__name__ for r in results], "| runs:", len(runs), "| reserves:", len(reserves))
    assert len(runs) >= 2 and len(reserves) == 1
