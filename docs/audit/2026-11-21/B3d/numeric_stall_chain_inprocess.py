"""B3d-002: the grading half of the "free, repeatable stall" chain, in this process only (no server, no database, no
network). It calls the same class AttemptService._seal calls: AnswerGrader.grade_all.

Run:  cd /tmp && /path/to/backend/.venv/bin/python -I numeric_stall_chain_inprocess.py
(`-I` ignores the working directory, so the script puts `backend/` on sys.path itself.)

Question order is the order the attempt serves them. Two numerical answers of 10,000 characters that end in "-" cost
the regex about 4 s each; a 400-digit integer on the LAST numerical question then raises OverflowError, which in the
request rolls the submit back (the attempt stays in_progress and its answers stay locked), so the next submit starts
again from the first stall.
"""

import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..", "backend"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django  # noqa: E402

django.setup()

from graph.grading import AnswerGrader  # noqa: E402


def numerical(qid: str) -> dict:
    return {"id": qid, "type": "numerical", "marks": 3, "answer": 3.0, "tolerance": 0.0, "question": qid}


questions = [numerical("q1"), numerical("q2"), numerical("q3")]
poison_text = "1" * 9_999 + "-"  # 10,000 characters, the most `AnswerCleaner.MAX_ANSWER_CHARS` allows
answers = {"q1": poison_text, "q2": poison_text, "q3": 10**400}

for round_no in (1, 2):
    started = time.perf_counter()
    try:
        AnswerGrader().grade_all(questions, answers)
        outcome = "graded (no error)"
    except Exception as exc:  # the request would answer 500 and roll back
        outcome = f"{type(exc).__name__}: {exc}"
    print(f"submit #{round_no}: {time.perf_counter() - started:.1f} s of one thread holding the GIL -> {outcome}")
