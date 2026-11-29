"""B2g proofs that need the fixtures of tests/lessons/test_runner.py: append this to a COPY of that file (in a throwaway
worktree) and run it with `-k B2G`. Only the additions are kept here."""


class ThreadsInSaver:
    """What `LessonErasure` needs, over the in-memory checkpointer the runner tests use."""

    def __init__(self, saver):
        self.saver = saver

    def delete(self, thread_ids):
        for thread_id in thread_ids:
            self.saver.delete_thread(thread_id)


def test_B2G_PROOF_delete_while_running_does_not_stop_the_worker(make_runner, prepared, gateway, publisher, checkpoints, valid_bundle):
    from lessons.erasure import LessonErasure

    run = new_run(prepared)
    seen = {}

    def delete_while_generating(messages):
        service = LessonService(erasure=LessonErasure(threads=ThreadsInSaver(checkpoints._saver)), gate=None)
        service.delete(Lesson.objects.get(pk=prepared.pk))
        seen["threads_after_delete"] = {key[0] for key in checkpoints._saver.storage}
        return valid_bundle

    gateway.script("diagnostic.generate", delete_while_generating)
    error = None
    try:
        make_runner().execute(run.id)
    except Exception as exc:  # what the Celery task would see
        error = repr(exc)

    nodes = [e.data for e in (ev for _, ev in publisher.published) if e.name == "node"]
    print("B2G nodes after the delete:", [n for n in nodes if n["node"] in ("validate_diagnostic", "review_diagnostic", "publish_diagnostic")])
    print("B2G events:", publisher.names())
    print("B2G raised:", error)
    print("B2G run row still there:", GraphRun.objects.filter(pk=run.pk).exists(), "lesson still there:", Lesson.objects.filter(pk=prepared.pk).exists())
    print("B2G threads right after the erase:", seen["threads_after_delete"])
    print("B2G threads at the end:", {key[0] for key in checkpoints._saver.storage})


class DownQueue:
    def enqueue(self, run):
        from lessons.errors import QueueUnavailable

        raise QueueUnavailable()


def test_B2G_PROOF_answer_while_the_queue_is_down_then_retry(make_runner, prepared, gateway, publisher, valid_bundle, queue):
    from lessons.errors import QueueUnavailable
    from lessons.services import QuizService

    gateway.script("diagnostic.generate", valid_bundle).script("learner.assess", ASSESSMENT)
    make_runner().execute(new_run(prepared).id)  # the Quick check is served; the thread waits at its question
    quiz = Quiz.objects.get(lesson=prepared, kind="diagnostic")
    answers = {q["id"]: q["correct_index"] if n < 5 else (q["correct_index"] + 1) % 4 for n, q in enumerate(quiz.questions)}

    with pytest.raises(QueueUnavailable):
        QuizService(queue=DownQueue()).submit(Lesson.objects.get(pk=prepared.pk), "diagnostic", answers)
    lesson = Lesson.objects.get(pk=prepared.pk)
    print("B2G Q1 after the 503: stage", lesson.stage, "| attempt stored:", QuizAttempt.objects.filter(quiz=quiz).exists())

    retry_run = LessonService(queue=queue).retry(lesson)  # the queue is back
    print("B2G Q1 retry payload keys:", sorted(retry_run.payload))
    make_runner().execute(retry_run.id)
    retry_run.refresh_from_db()
    lesson.refresh_from_db()
    print("B2G Q1 retry run:", retry_run.status, "|", retry_run.error[:120], "| lesson:", lesson.stage, lesson.route)
    assert retry_run.status != GraphRun.Status.FAILED


def test_B2G_PROOF_expert_choice_while_the_queue_is_down_then_retry(make_runner, prepared, gateway, publisher, valid_bundle, queue):
    from lessons.errors import QueueUnavailable
    from lessons.services import MaterialService

    gateway.script("diagnostic.generate", valid_bundle)
    make_runner().execute(new_run(prepared).id)
    answered = attempt(prepared, "diagnostic", right=10)  # a perfect Quick check
    resume = new_run(prepared, GraphRun.Trigger.RESUME_DIAGNOSTIC, {"resume": str(answered.id)})
    make_runner().execute(resume.id)
    lesson = Lesson.objects.get(pk=prepared.pk)
    print("B2G Q2 after the perfect Quick check: stage", lesson.stage, "route", lesson.route)

    with pytest.raises(QueueUnavailable):
        MaterialService(queue=DownQueue()).choose(lesson, "lesson")  # the learner picked the Expert lesson
    lesson.refresh_from_db()
    print("B2G Q2 after the 503: stage", lesson.stage)
    stopped_payload = GraphRun.objects.filter(lesson=lesson, trigger="resume_choice").first().payload
    print("B2G Q2 the failed run's payload:", {k: v for k, v in stopped_payload.items() if k != "authorization"})

    retry_run = LessonService(queue=queue).retry(lesson)
    print("B2G Q2 retry payload keys:", sorted(retry_run.payload))
    try:
        make_runner().execute(retry_run.id)
    except Exception as exc:
        print("B2G Q2 execute raised", type(exc).__name__)
    retry_run.refresh_from_db()
    lesson.refresh_from_db()
    print("B2G Q2 retry run nodes:", {n: s for n, s in retry_run.node_status.items() if n in ("plan_sheets", "assess_learner", "await_choice")}, "| lesson stage:", lesson.stage, "route:", lesson.route, "| status:", retry_run.status)
