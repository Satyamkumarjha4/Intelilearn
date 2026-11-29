"""PROBE (not run): B3e-003. After a quiz grading fails, can the learner re-run it without limit and without paying?
Local audit stack, MODE=mock only (it uses the fake LLM's failure injection).

    cd docs/audit/2026-11-21/B3e && ../../../../backend/.venv/bin/python p6_regrade_loop.py [rounds=15]

Steps: a 10-question quiz of short and long answers; make every GradeReport call fail
(POST /_control/fail {"mode": "rate_limit", "schema": "GradeReport", "times": -1} on the fake LLM's published port);
submit written answers; the attempt ends `failed`; then POST .../regrade `rounds` times and count the 202s, the grading
runs made and the credits left. Finally the failure rule is reset. Expect, if B3e-003 holds: every regrade is a 202,
the wallet balance does not move, and no 429 appears.
"""

import os
import sys
import time

import httpx

from probe_lib import Learner, wait_for

ROUNDS = int(sys.argv[1]) if len(sys.argv) > 1 else 15
FAKE = f"http://127.0.0.1:{os.environ.get('AUDIT_FAKE_LLM_PORT', '7220')}"
learner = Learner("history")


def balance():
    return learner.get("/api/credits/balance").json()


made = learner.post(
    "/api/quick-quizzes",
    {
        "source": {"type": "topic", "topic": "The water cycle"},
        "num_questions": 10,
        "types": ["short_answer", "long_answer"],
        "level": {"mode": "self_rating", "rating": 3},
    },
)
print("create quiz:", made.status_code, made.text[:160])
if made.status_code != 202:
    raise SystemExit("the quiz was refused; nothing to measure")
quiz_id = made.json()["quiz_id"]
quiz = wait_for(lambda: learner.get(f"/api/quick-quizzes/{quiz_id}").json(),
                lambda q: q.get("open_attempt") and q["open_attempt"]["status"] == "in_progress", "the quiz")
attempt_id = quiz["open_attempt"]["id"]
questions = learner.get(f"/api/quick-quizzes/{quiz_id}/attempts/{attempt_id}").json()["questions"]

httpx.post(f"{FAKE}/_control/fail", json={"mode": "rate_limit", "schema": "GradeReport", "times": -1}, timeout=10)
before = balance()
submitted = learner.post(f"/api/quick-quizzes/{quiz_id}/attempts/{attempt_id}/submit",
                         {"answers": {q["id"]: "a synthetic written answer" for q in questions}})
print("submit:", submitted.status_code)
wait_for(lambda: learner.get(f"/api/quick-quizzes/{quiz_id}/attempts/{attempt_id}").json(),
         lambda a: a.get("status") == "failed", "the grading to fail", 120)
codes = []
for _ in range(ROUNDS):
    reply = learner.post(f"/api/quick-quizzes/{quiz_id}/attempts/{attempt_id}/regrade")
    codes.append(reply.status_code)
    wait_for(lambda: learner.get(f"/api/quick-quizzes/{quiz_id}/attempts/{attempt_id}").json(),
             lambda a: a.get("status") == "failed", "the regrade to fail again", 120)
    time.sleep(0.2)
print("regrade statuses:", codes)
print("balance before:", before, "after:", balance())
httpx.post(f"{FAKE}/_control/reset", timeout=10)
print("failure rule reset. Count the runs: GraphRun with graph='grade_quiz' for this quiz, and ModelCall rows with "
      "node_key='test.grade' (docker compose -p socra-audit exec backend python manage.py shell).")
