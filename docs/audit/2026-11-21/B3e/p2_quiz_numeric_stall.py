"""B3e-002: B3d-002's grading stall, multiplied by the number of numerical questions a quick quiz can have.

In this process only (no server, no database, sockets blocked). It calls the same class `QuizAttemptService._seal`
calls: `AnswerGrader.grade_all`, with the same question shape a numerical cell gives. A quiz picks its kinds in turn
(`QuizBlueprint._cells`), so `types: ["numerical"]` on a quantitative topic makes every one of its 5..30 questions
numerical.

Run:  cd /tmp && /path/to/backend/.venv/bin/python -I p2_quiz_numeric_stall.py
"""

import os
import socket
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "..", "backend"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")


def _blocked(*args, **kwargs):
    raise OSError("network blocked by the audit probe")


socket.socket.connect = _blocked

import django  # noqa: E402

django.setup()

from graph.grading import AnswerGrader  # noqa: E402
from lessons.attempts import AnswerCleaner  # noqa: E402


def numerical(qid: str) -> dict:
    return {"id": qid, "type": "numerical", "marks": 3, "answer": 3.0, "tolerance": 0.0, "question": qid}


POISON = "1" * 9_999 + "-"  # 10,000 characters: the most AnswerCleaner.MAX_ANSWER_CHARS lets through
cleaner = AnswerCleaner()
cleaner.one("q", POISON)  # accepted: no error here is the point
cleaner.one("q", 10**400)  # accepted too (B1g-009)

per_answer = None
for count in (1, 3, 6):
    questions = [numerical(f"q{i}") for i in range(count)]
    answers = {q["id"]: POISON for q in questions}
    started = time.perf_counter()
    AnswerGrader().grade_all(questions, answers)
    took = time.perf_counter() - started
    per_answer = took / count
    print(f"{count:2d} numerical questions, each answered with a 10,000-character string: grade_all {took:5.1f} s "
          f"({per_answer:.2f} s per answer)")

print(f"extrapolated, linear in the number of answers: 30 questions = {30 * per_answer:.0f} s of one thread holding the GIL")

# the repeat: the LAST numerical answer is a 400-digit integer, so grading raises and the submit rolls back
questions = [numerical(f"q{i}") for i in range(3)]
answers = {"q0": POISON, "q1": POISON, "q2": 10**400}
started = time.perf_counter()
try:
    AnswerGrader().grade_all(questions, answers)
    outcome = "graded"
except Exception as exc:
    outcome = f"{type(exc).__name__}: {exc}"
print(f"poison chain (2 slow answers then a 400-digit int): {time.perf_counter() - started:.1f} s -> {outcome}")
