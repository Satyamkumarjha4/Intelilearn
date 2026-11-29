"""Mutation spot checks for B2g. Runs only inside the throwaway worktree. Usage: mutate.py [id ...]"""

import json
import pathlib
import subprocess
import sys
import time

WT = pathlib.Path("/home/satyamkumarjha/WebDev/socra-proof-B2g")
OUT = pathlib.Path(__file__).parent / "mutation-results.jsonl"
ENV = {"HOME": "/home/satyamkumarjha", "PATH": "/usr/local/bin:/usr/bin:/bin", "REDIS_PORT": "6392", "POSTGRES_PORT": "5442"}

G = "/tests/graph"
L = "/tests/lessons"

# id, rule, file (relative to worktree), old, new, tests
M = [
    ("M01", "BD-01 Excellent needs MORE than 90%", "backend/graph/scoring.py",
     "if awarded * 100 > thresholds.excellent_above * available:", "if awarded * 100 >= thresholds.excellent_above * available:",
     [f"{G}/test_scoring.py", f"{L}/test_outcome.py"]),
    ("M02", "BD-01 exactly 30% is Normal (not Fail)", "backend/graph/scoring.py",
     "if awarded * 100 < thresholds.fail_below * available:", "if awarded * 100 <= thresholds.fail_below * available:",
     [f"{G}/test_scoring.py", f"{L}/test_outcome.py"]),
    ("M03", "MK-04 MSQ half-right gives full-1 (>= 50%)", "backend/graph/questions/types.py",
     "marks - 1 if len(chosen) * 2 >= len(correct) else 1", "marks - 1 if len(chosen) * 2 > len(correct) else 1",
     [f"{G}/questions/test_msq.py", f"{G}/questions/test_types.py"]),
    ("M04", "MK-04 MSQ any wrong option scores 0", "backend/graph/questions/types.py",
     "if chosen is None or not chosen or chosen - correct:", "if chosen is None or not chosen:",
     [f"{G}/questions/test_msq.py", f"{G}/questions/test_types.py"]),
    ("M05", "MK-05 numerical tolerance bound", "backend/graph/questions/types.py",
     'abs(value - question["answer"]) <= (question["tolerance"] + 1e-9)', 'abs(value - question["answer"]) <= (question["tolerance"] + 0.5)',
     [f"{G}/questions/test_types.py", f"{G}/test_answer_grading.py"]),
    ("M06", "BD-03 passed once means >= 30%", "backend/graph/followups.py",
     "awarded * 100 >= fail_below * available", "awarded * 100 > fail_below * available",
     [f"{G}/test_followups.py", f"{L}/test_offers.py"]),
    ("M07", "BD-03 no Foundation offer after a pass", "backend/graph/followups.py",
     "        if passed_once:\n            return None", "        if False:\n            return None",
     [f"{G}/test_followups.py", f"{L}/test_offers.py"]),
    ("M08", "BD-04 no Advanced offer to a high rater", "backend/graph/followups.py",
     "        if rater is RaterCategory.HIGH:\n            return None", "        if False:\n            return None",
     [f"{G}/test_followups.py", f"{L}/test_offers.py"]),
    ("M09", "BD-03 a low rater gets the inline note, not the pop-up", "backend/graph/followups.py",
     "        if rater is RaterCategory.LOW:\n            return Offer(", "        if False:\n            return Offer(",
     [f"{G}/test_followups.py", f"{L}/test_offers.py"]),
    ("M10", "BD-03 an all-blank attempt gets no offer", "backend/graph/followups.py",
     "        if blank:\n            return None", "        if False:\n            return None",
     [f"{G}/test_followups.py", f"{L}/test_offers.py"]),
    ("M11", "ST stage table: a ready lesson never moves", "backend/lessons/stages.py",
     "Stage.READY: frozenset(),", "Stage.READY: frozenset({Stage.FAILED}),",
     [f"{L}/test_stages.py", f"{L}/test_models.py"]),
    ("M12", "MK-09 an answered question is locked (server forward-only)", "backend/lessons/attempts.py",
     "            if question_id in attempt.answers:\n                raise QuestionLocked()", "            if False:\n                raise QuestionLocked()",
     [f"{L}/test_attempts.py", f"{L}/test_attempt_views.py"]),
    ("M13", "MK-10 an all-blank attempt is not activity", "backend/lessons/attempts.py",
     "        if not attempt.all_blank:", "        if True:",
     [f"{L}/test_attempts.py", f"{L}/test_activity.py"]),
    ("M14", "MK-09 seal() only from in_progress (conditional update)", "backend/lessons/gradable.py",
     "._default_manager.filter(pk=self.pk, status=self.Status.IN_PROGRESS)", "._default_manager.filter(pk=self.pk)",
     [f"{L}/test_attempt_models.py", f"{L}/test_attempts.py"]),
    ("M15", "PR-06 attempt 1 free, attempt 2 metered", "backend/lessons/attempts.py",
     "            if number == 1:", "            if number <= 2:",
     [f"{L}/test_attempts.py", f"{L}/test_attempt_views.py"]),
    ("M16", "PR-03 a perfect Quick check asks nothing until the choice", "backend/lessons/services.py",
     "        if route == Route.MASTERY:\n            return None", "        if False:\n            return None",
     [f"{L}/test_services.py", f"{L}/test_action_gate.py"]),
    ("M17", "BD-07 follow-up name suffix starts at (2)", "backend/lessons/followups.py",
     "            number += 1\n", "            number += 2\n",
     [f"{L}/test_followups.py"]),
    ("M18", "BD-05 a self-rater is placed by stars", "backend/lessons/offers.py",
     "        if lesson.self_rating_halves:", "        if False:",
     [f"{L}/test_offers.py"]),
    ("M19", "LS-05 signed media URL: the expiry instant is still valid", "backend/lessons/media_urls.py",
     "        if expires < self.clock():", "        if expires <= self.clock():",
     [f"{L}/test_media_urls.py"]),
    ("M20", "MK-09 unknown question ids are refused at submit", "backend/lessons/attempts.py",
     "        if unknown:\n            raise InvalidAnswers(f\"Unknown question ids", "        if False:\n            raise InvalidAnswers(f\"Unknown question ids",
     [f"{L}/test_attempts.py"]),
    ("M21", "BD-01 bands read the lesson's own thresholds (snapshot)", "backend/lessons/outcome.py",
     'fail_below=snapshot.get("band_fail_below", self.DEFAULT_THRESHOLDS.fail_below),', "fail_below=self.DEFAULT_THRESHOLDS.fail_below,",
     [f"{L}/test_outcome.py", f"{L}/test_offers.py"]),
    ("M22", "BD-02 route: <= 2 right goes to the Basics check", "backend/graph/grading.py",
     'if result.correct <= settings.get("prereq_trigger_max_correct", 2):', 'if result.correct < settings.get("prereq_trigger_max_correct", 2):',
     [f"{G}/test_grading.py", f"{L}/test_services.py"]),
    ("M23", "RT-05 deleting a lesson erases its checkpoints and model calls", "backend/lessons/services.py",
     "        self.erasure.erase(lesson)\n        lesson.delete()", "        lesson.delete()",
     [f"{L}/test_services.py", f"{L}/test_erasure.py", f"{L}/test_views.py"]),
    ("M24", "BD-06 a follow-up is not made from a sheets-only lesson", "backend/lessons/followups.py",
     "            if parent.sheets_only:\n                raise SheetsOnlyLesson()", "            if False:\n                raise SheetsOnlyLesson()",
     [f"{L}/test_followups.py", f"{L}/test_followup_views.py"]),
    ("M25", "BD-06 a follow-up needs a ready parent", "backend/lessons/followups.py",
     "            if parent.stage != Stage.READY:\n                raise WrongStage", "            if False:\n                raise WrongStage",
     [f"{L}/test_followups.py", f"{L}/test_followup_views.py"]),
    ("M26", "PR-12 a sheet is never made twice", "backend/lessons/services.py",
     "            if existing := [k for k in kinds if StudyMaterial.objects.filter(lesson=lesson, kind=k).exists()]:\n                raise AlreadyExists(existing)",
     "            if False:\n                raise AlreadyExists([])",
     [f"{L}/test_services.py", f"{L}/test_views.py"]),
    ("M27", "IDOR: a recommendation must be the caller's own attempt", "backend/lessons/origins.py",
     "pk=attempt_id, lesson__owner=user, status=TestSubmission.Status.GRADED", "pk=attempt_id, status=TestSubmission.Status.GRADED",
     [f"{L}/test_origins.py"]),
    ("M28", "IDOR: a run is the caller's own", "backend/lessons/views.py",
     "GraphRun.objects.owned_by(request.user).with_subject().get(pk=parse_id(run_id))", "GraphRun.objects.with_subject().get(pk=parse_id(run_id))",
     [f"{L}/test_views.py", f"{L}/test_events.py"]),
    ("M29", "IDOR: a lesson is the caller's own", "backend/lessons/views.py",
     "Lesson.objects.owned_by(request.user).get(pk=parse_id(lesson_id))", "Lesson.objects.get(pk=parse_id(lesson_id))",
     [f"{L}/test_views.py", f"{L}/test_attempt_views.py"]),
    ("M30", "MK-11 the Quick check hides the answers", "backend/lessons/models.py",
     '    PUBLIC_FIELDS = ("id", "band", "question", "options")', '    PUBLIC_FIELDS = ("id", "band", "question", "options", "correct_index")',
     [f"{L}/test_views.py", f"{L}/test_services.py"]),
    ("M31", "ST-05 a Stop on a queued/running run only (conditional)", "backend/lessons/services.py",
     "        stopped = GraphRun.objects.filter(pk=run.pk, status__in=[GraphRun.Status.QUEUED, GraphRun.Status.RUNNING])",
     "        stopped = GraphRun.objects.filter(pk=run.pk)",
     [f"{L}/test_services.py", f"{L}/test_views.py"]),
    ("M32", "LV the retake number is the next one", "backend/lessons/attempts.py",
     "number = (self._latest(lesson).attempt_no + 1) if self._latest(lesson) else 1", "number = 1",
     [f"{L}/test_attempts.py"]),
    ("M33", "BD-01 the displayed trend percent from marks", "backend/graph/scoring.py",
     "return round(100 * awarded / available) if available else 0", "return (100 * awarded // available) if available else 0",
     [f"{G}/test_scoring.py", f"{L}/test_attempts.py"]),
    ("M34", "BD-03 offers read the lesson's own Fail line (snapshot)", "backend/lessons/offers.py",
     'fail_below = (lesson.settings_snapshot or {}).get("band_fail_below", Thresholds().fail_below)', "fail_below = Thresholds().fail_below",
     [f"{L}/test_offers.py", f"{L}/test_outcome.py"]),
    ("M35", "BD-03 only GRADED earlier attempts count as a pass", "backend/lessons/offers.py",
     "            lesson=lesson, status=TestSubmission.Status.GRADED, attempt_no__lt=facts.attempt_no, available__gt=0",
     "            lesson=lesson, attempt_no__lt=facts.attempt_no, available__gt=0",
     [f"{L}/test_offers.py"]),
    ("M36", "GR-03 a Quick check of only I-dont-know is not activity", "backend/lessons/services.py",
     "        if result.dont_know < result.total:", "        if result.dont_know <= result.total:",
     [f"{L}/test_services.py", f"{L}/test_activity.py"]),
    ("M37", "Trend counts graded attempts only", "backend/lessons/attempts.py",
     "graded = [a for a in attempts if a.status == TestSubmission.Status.GRADED and a.available]", "graded = [a for a in attempts if a.available]",
     [f"{L}/test_attempts.py", f"{L}/test_attempt_views.py"]),
    ("M38", "BD-07 a follow-up of a follow-up does not stack its name", "backend/lessons/followups.py",
     "        if not parent.followup_level:\n            return topic\n", "        return topic\n",
     [f"{L}/test_followups.py"]),
    ("M39", "ST-06 only a failed lesson can be retried", "backend/lessons/services.py",
     "        if lesson.stage != Stage.FAILED:\n            raise WrongStage(\"Only a failed lesson can be retried.\")", "        if False:\n            raise WrongStage(\"Only a failed lesson can be retried.\")",
     [f"{L}/test_services.py", f"{L}/test_views.py"]),
    ("M40", "ST-06 no Retry while a run is active", "backend/lessons/services.py",
     "        if has_active_run(lesson):\n            raise RunInProgress()\n        stage, payload = self.stops.of(lesson)", "        stage, payload = self.stops.of(lesson)",
     [f"{L}/test_services.py", f"{L}/test_views.py"]),
    ("M41", "LS-04 the repair cap (>= limit refuses)", "backend/lessons/services.py",
     "            if lesson.runtime_repairs >= limit:", "            if lesson.runtime_repairs > limit:",
     [f"{L}/test_services.py", f"{L}/test_views.py"]),
    ("M42", "A stale code_version is refused for a repair", "backend/lessons/services.py",
     "            if code_version != lesson.code_version:\n                raise StaleCodeVersion()", "            if False:\n                raise StaleCodeVersion()",
     [f"{L}/test_services.py", f"{L}/test_views.py"]),
    ("M43", "A restore gives the restored code a new code_version", "backend/lessons/services.py",
     "            lesson.code_version += 1\n", "",
     [f"{L}/test_services.py", f"{L}/test_views.py"]),
    ("M44", "LS-05 media is served with nosniff", "backend/lessons/views.py",
     '        response["X-Content-Type-Options"] = "nosniff"\n', "",
     [f"{L}/test_media_urls.py"]),
    ("M45", "Answers are capped at 10,000 characters", "backend/lessons/attempts.py",
     "    MAX_ANSWER_CHARS = 10_000", "    MAX_ANSWER_CHARS = 10_000_000",
     [f"{L}/test_attempts.py", f"{L}/test_attempt_views.py"]),
    ("M46", "best score: of two equal ones the earlier", "backend/lessons/serializers.py",
     "            reversed(graded),\n", "            graded,\n",
     [f"{L}/test_views.py", f"{L}/test_attempt_views.py"]),
    ("M47", "A review needs an attempt first", "backend/lessons/services.py",
     "        if attempt is None:\n            raise NotAttempted()", "        if False:\n            raise NotAttempted()",
     [f"{L}/test_services.py", f"{L}/test_views.py"]),
    ("M48", "BD recommendation: the attempt must be GRADED", "backend/lessons/origins.py",
     "pk=attempt_id, lesson__owner=user, status=TestSubmission.Status.GRADED", "pk=attempt_id, lesson__owner=user",
     [f"{L}/test_origins.py"]),
    ("M49", "BD-06 a second follow-up of a level is refused", "backend/lessons/followups.py",
     "            if existing := parent.followups.filter(followup_level=level).first():\n                raise FollowupExists(existing.pk)", "            pass",
     [f"{L}/test_followups.py", f"{L}/test_followup_views.py"]),
    ("M50", "MK-08 a mastery lesson has no test", "backend/lessons/attempts.py",
     "        if lesson.stage != Stage.READY or lesson.route == Route.MASTERY:", "        if lesson.stage != Stage.READY:",
     [f"{L}/test_attempts.py", f"{L}/test_views.py"]),
    ("M51", "MK-10 an empty list is a blank answer", "backend/graph/grading.py",
     "or answer == []", "",
     [f"{G}/test_answer_grading.py", f"{L}/test_attempts.py"]),
    ("M52", "SSE: a paused run ends the stream with awaiting_input", "backend/lessons/events.py",
     '        if status == "paused":\n            return RunEvent("awaiting_input"', '        if status == "paused_x":\n            return RunEvent("awaiting_input"',
     [f"{L}/test_events.py", f"{L}/test_views.py"]),
    ("M53", "PR-03 both sheets after a perfect check are asked as 2", "backend/lessons/services.py",
     'return {"choice": "sheets_only", "perfect": True, "sheets": 2, "grounding": "quiz"}', 'return {"choice": "sheets_only", "perfect": True, "sheets": 1, "grounding": "quiz"}',
     [f"{L}/test_services.py", f"{L}/test_action_gate.py"]),
    ("M54", "PR-02 a self-rated lesson is charged whole (covers all) at the ask", "backend/lessons/services.py",
     '"covers": "diagnostic" if entry == Entry.DIAGNOSTIC else "all",', '"covers": "diagnostic",',
     [f"{L}/test_services.py", f"{L}/test_action_gate.py"]),
    ("M55", "PR-11 a follow-up covers the whole lesson (settles at ready)", "backend/lessons/followups.py",
     '"entry": "followup", "intent": "lesson", "origin": "followup", "covers": "all", "followup_level": level,', '"entry": "followup", "intent": "lesson", "origin": "followup", "covers": "diagnostic", "followup_level": level,',
     [f"{L}/test_followups.py", f"{L}/test_action_gate.py"]),
    ("M56", "ST-06 Retry asks the gate again (never free)", "backend/lessons/services.py",
     "        authorization = self.metering.ask_again(lesson)  # Stop and failure released the last one; a refusal ends here", "        authorization = None",
     [f"{L}/test_services.py", f"{L}/test_action_gate.py"]),
    ("M57", "ST-05 deleting a lesson releases what it held", "backend/lessons/services.py",
     "        self.metering.settle_open(lesson, RunOutcome.CANCELLED)\n", "",
     [f"{L}/test_services.py", f"{L}/test_action_gate.py"]),
    ("M58", "ST-05 Stop releases the hold (effects.on_stopped)", "backend/lessons/services.py",
     '        self.effects.on_stopped(run, "Cancelled before it finished.")\n        self.events.publish(run.id, RunEvent("cancelled", {}))', '        self.events.publish(run.id, RunEvent("cancelled", {}))',
     [f"{L}/test_services.py", f"{L}/test_action_gate.py"]),
    ("M59", "ST-05 an unreachable queue gives the credits back", "backend/lessons/services.py",
     "            self.effects.on_stopped(run, str(exc.detail))\n            raise", "            raise",
     [f"{L}/test_services.py", f"{L}/test_action_gate.py"]),
    ("M60", "ST-05 rows that could not be created release the hold (create)", "backend/lessons/services.py",
     "        with self.metering.guard(authorization), transaction.atomic():\n            lesson = Lesson.objects.create(\n                id=lesson_id,\n                owner=user,", "        with transaction.atomic():\n            lesson = Lesson.objects.create(\n                id=lesson_id,\n                owner=user,",
     [f"{L}/test_services.py", f"{L}/test_action_gate.py"]),
]


def run(mid):
    entry = next(m for m in M if m[0] == mid)
    _, rule, rel, old, new, tests = entry
    path = WT / rel
    original = path.read_text()
    if original.count(old) != 1:
        return {"id": mid, "rule": rule, "result": "BAD MUTATION", "matches": original.count(old)}
    path.write_text(original.replace(old, new))
    started = time.time()
    cmd = [
        "docker", "compose", "-p", "socra-b2g", "run", "--rm", "--no-deps", "-T", "-e", "POSTGRES_HOST=db-test", "-e", "REDIS_HOST=redis",
        "backend", "python", "-m", "pytest", "-c", "pyproject.toml", "-p", "no:cacheprovider", "-n", "0", "--reuse-db", "-q", "--no-header",
        "-x", *tests,
    ]
    try:
        done = subprocess.run(cmd, cwd=WT, env=ENV, capture_output=True, text=True, timeout=900)
        tail = done.stdout.strip().splitlines()[-6:]
        failed = [line for line in done.stdout.splitlines() if line.startswith("FAILED")]
        result = "KILLED" if done.returncode == 1 else ("SURVIVED" if done.returncode == 0 else f"ERROR rc={done.returncode}")
        return {"id": mid, "rule": rule, "file": rel, "result": result, "failed": failed[:3], "tail": tail[-2:], "secs": round(time.time() - started)}
    finally:
        path.write_text(original)


if __name__ == "__main__":
    ids = sys.argv[1:] or [m[0] for m in M]
    for mid in ids:
        outcome = run(mid)
        print(json.dumps(outcome), flush=True)
        with OUT.open("a") as handle:
            handle.write(json.dumps(outcome) + "\n")
