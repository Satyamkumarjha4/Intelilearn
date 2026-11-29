"""B3d candidate proofs. NOT RUN YET: they need the docker Postgres (and `redis` only for the publisher swap below, which
avoids it), and this slice was told not to start Docker.

How to run (rules: a throwaway worktree from the tag, never the working tree):

    git worktree add ../socra-proof-B3d audit-baseline-2026-11-21
    # append this file's tests to a COPY of tests/lessons/test_runner.py (they use its fixtures: make_runner, prepared,
    # gateway, ListPublisher, ready_mastery_lesson, new_run) and run only these two:
    cat docs/audit/2026-11-21/B3d/test_b3d_proofs.py | sed '1,/^# ---- append from here/d' >> ../socra-proof-B3d/tests/lessons/test_runner.py
    cd ../socra-proof-B3d && PYTEST_WORKERS=4 make test-for FILE=tests/lessons/test_runner.py   # or: pytest -k B3D -s

Expected (what B3d-001 predicts): the study sheet is saved AND the gate was told `cancelled` (the credits come back),
so the learner got the work for nothing. Stack only ever runs the fake gate (`CountingGate`): no credits, no network.
"""

# ---- append from here ----


class CancelOnNode(ListPublisher):  # noqa: F821 (ListPublisher is defined in tests/lessons/test_runner.py)
    """Presses Stop the instant a node reports `done`, as a learner's click that lands after that node's writes."""

    def __init__(self, node, run_id, cancel):
        super().__init__()
        self.node, self.run_id, self.cancel, self.pressed = node, run_id, cancel, False

    def publish(self, run_id, event):
        super().publish(run_id, event)
        if not self.pressed and event.name == "node" and event.data == {"node": self.node, "status": "done"}:
            self.pressed = True
            self.cancel(GraphRun.objects.get(pk=self.run_id))  # noqa: F821


def test_B3D_PROOF_001_a_stop_after_the_sheet_is_saved_keeps_the_sheet_and_releases_the_hold(
    make_runner, prepared, gateway, queue
):
    from support.gates import CountingGate

    from lessons.effects import RunEffects
    from lessons.metering import AuthorizationSettlement, RunOutcome
    from lessons.services import LessonService, MaterialService

    gate = CountingGate()
    ready_mastery_lesson(prepared)  # noqa: F821
    gateway.script("study.generate", make_revision_sheet())  # noqa: F821
    run = MaterialService(queue=queue, gate=gate).request_extra(Lesson.objects.get(pk=prepared.pk), ["revision_sheet"])  # noqa: F821
    stop = LessonService(queue=queue, gate=gate, events=ListPublisher()).cancel  # noqa: F821
    publisher = CancelOnNode("sheets_join", run.id, stop)  # the node that writes the StudyMaterial row

    make_runner(events=publisher, effects=RunEffects(settlement=AuthorizationSettlement(gate))).execute(run.id)

    run.refresh_from_db()
    sheets = list(StudyMaterial.objects.filter(lesson=prepared).values_list("kind", flat=True))  # noqa: F821
    print("B3D 001 run:", run.status, "| sheets kept:", sheets, "| gate told:", gate.settled)
    assert sheets == ["revision_sheet"]  # the learner has what they asked for
    assert gate.settled == [("sheet.generate", RunOutcome.CANCELLED)]  # and the hold was released, not committed


def test_B3D_PROOF_001b_a_stop_after_a_retake_is_open_keeps_the_attempt_and_releases_the_hold(
    prepared, queue
):
    """The retake variant by hand (no graph): the `question_bank` run's last step has already made the attempt
    `in_progress`; a Stop then deletes only `generating` attempts (`AttemptGenerationEffect`), so the attempt stays."""
    from support.gates import CountingGate

    from lessons.metering import RunOutcome
    from lessons.services import LessonService

    gate = CountingGate()
    lesson = ready_mastery_lesson(prepared)  # noqa: F821  (any ready lesson; the attempt rows are made directly)
    Lesson.objects.filter(pk=lesson.pk).update(route="lesson")  # noqa: F821
    attempt = TestSubmission.objects.create(  # noqa: F821
        lesson=lesson, attempt_no=2, status="generating", questions=[]
    )
    from lessons.metering import ActionMetering, MeteredAction

    authorization = ActionMetering(gate).authorize(
        lesson.owner, MeteredAction.TEST_RETAKE, size={"question_count": 10, "attempt_no": 2}, subject_id=attempt.id
    )
    run = GraphRun.objects.create(  # noqa: F821
        lesson=lesson, graph="question_bank", trigger="retake", status="running",
        payload={"input": {"attempt_id": str(attempt.id)}, **ActionMetering(gate).payload(authorization)},
    )
    # what PersistAttemptNode does as the run's last step:
    TestSubmission.objects.filter(pk=attempt.pk).update(status="in_progress", questions=[{"id": "q1"}])  # noqa: F821

    LessonService(queue=queue, gate=gate, events=ListPublisher()).cancel(GraphRun.objects.get(pk=run.pk))  # noqa: F821

    kept = TestSubmission.objects.filter(pk=attempt.pk, status="in_progress").exists()  # noqa: F821
    print("B3D 001b attempt kept:", kept, "| gate told:", gate.settled)
    assert kept and gate.settled == [("test.retake", RunOutcome.CANCELLED)]


def test_B3D_PROOF_002_two_slow_numerical_answers_and_a_huge_integer_make_every_submit_stall_and_fail(prepared):
    """The request half of B3d-002 (the in-process half is `numeric_stall_chain_inprocess.py`): the attempt stays open
    and locked after a failed submit, so the next submit repeats the stall. Marked slow: about 8 s per submit."""
    import time

    from django.db import transaction

    from lessons.attempts import AttemptService

    lesson = ready_mastery_lesson(prepared)  # noqa: F821
    Lesson.objects.filter(pk=lesson.pk).update(route="lesson")  # noqa: F821
    questions = [
        {"id": f"n{i}", "type": "numerical", "marks": 3, "answer": 3.0, "tolerance": 0.0, "unit": "", "question": f"Q{i}"}
        for i in range(3)
    ]
    attempt = TestSubmission.objects.create(lesson=lesson, attempt_no=1, status="in_progress", questions=questions)  # noqa: F821
    service = AttemptService()
    slow = "1" * 9_999 + "-"
    for qid, value in (("n0", slow), ("n1", slow), ("n2", 10**400)):
        service.save_answer(lesson, attempt.id, qid, value)  # the same call PUT .../answers/{qid} makes

    for round_no in (1, 2, 3):
        started = time.perf_counter()
        with pytest.raises(OverflowError):  # noqa: F821
            with transaction.atomic():
                service.submit(lesson, attempt.id)
        print(f"B3D 002 submit #{round_no}: {time.perf_counter() - started:.1f} s, then a 500")
        attempt.refresh_from_db()
        assert attempt.status == "in_progress" and len(attempt.answers) == 3  # still open, still locked
