"""PROBE (not run): B3e verdict on B1h-013 (the quiz locks have no concurrency test). Do parallel requests ever spend or
seal the same thing twice?  Local audit stack, MODE=mock only.

    cd docs/audit/2026-11-21/B3e && ../../../../backend/.venv/bin/python p8_quiz_races.py

Three races, 8 parallel requests each, then the numbers a double spend would change:
  A. PUT the same answer 8 times       expect: one 200, seven 409 `locked`
  B. POST submit 8 times               expect: one 200 or 202, seven 409 `attempt_sealed`
  C. POST a retake 8 times (no key)    expect: one attempt id in all replies, one run id, the balance down by ONE retake
                                       price once the run has ended
Print-only: a run of this probe never changes a rule.
"""

import collections
import threading

from probe_lib import Learner, wait_for

learner = Learner("history")


def fire(n, call):
    out, lock = [], threading.Lock()

    def one():
        reply = call()
        with lock:
            out.append(reply)

    threads = [threading.Thread(target=one) for _ in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return out


def balance():
    body = learner.get("/api/credits/balance").json()
    return body.get("balance", body)


made = learner.post(
    "/api/quick-quizzes",
    {
        "source": {"type": "topic", "topic": "Counting synthetic marbles"},
        "num_questions": 5,
        "types": ["mcq"],
        "level": {"mode": "self_rating", "rating": 3},
    },
)
print("create quiz:", made.status_code)
quiz_id = made.json()["quiz_id"]
quiz = wait_for(lambda: learner.get(f"/api/quick-quizzes/{quiz_id}").json(),
                lambda q: q.get("open_attempt") and q["open_attempt"]["status"] == "in_progress", "the quiz")
attempt_id = quiz["open_attempt"]["id"]
base = f"/api/quick-quizzes/{quiz_id}/attempts/{attempt_id}"
question = learner.get(base).json()["questions"][0]["id"]

replies = fire(8, lambda: learner.put(f"{base}/answers/{question}", {"answer": 0}))
print("A. same answer x8:", dict(collections.Counter(r.status_code for r in replies)),
      sorted({r.json().get("code") for r in replies if r.status_code != 200}))

replies = fire(8, lambda: learner.post(f"{base}/submit", {}))
print("B. submit x8:", dict(collections.Counter(r.status_code for r in replies)),
      sorted({r.json().get("code") for r in replies if r.status_code >= 400}))

before = balance()
replies = fire(8, lambda: learner.post(f"/api/quick-quizzes/{quiz_id}/attempts", {}))
print("C. retake x8:", dict(collections.Counter(r.status_code for r in replies)),
      "attempt ids:", len({r.json().get("attempt_id") for r in replies}),
      "run ids:", len({r.json().get("run_id") for r in replies}))
wait_for(lambda: learner.get(f"/api/quick-quizzes/{quiz_id}").json(),
         lambda q: q.get("open_attempt") and q["open_attempt"]["status"] == "in_progress", "the retake", 180)
print("balance before the retakes:", before, "after:", balance(), "(the price of ONE retake is the quiz.retake price)")
