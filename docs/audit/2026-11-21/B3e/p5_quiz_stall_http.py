"""PROBE (not run): B3e-002. One quiz submit with poison numerical answers: how long does the whole API stall, and does
the failed submit repeat for free?  Local audit stack, MODE=mock only. RUN THIS LAST: it freezes the backend process.

    cd docs/audit/2026-11-21/B3e && ../../../../backend/.venv/bin/python p5_quiz_stall_http.py [questions=10]

Steps: make a quantitative-topic quiz of N numerical questions (the fake LLM must write numerical cells: if the quiz is
refused, the script says so), wait until its first attempt is in progress, then send ONE submit whose body carries a
10,000-character poison string for every numerical question except the last, which gets a 400-digit integer.
While it runs, a second thread times `GET /api/auth/providers`. The submit is expected to answer 500 after about
4.7 s x (N-1) and roll back, so the attempt is still in_progress: the script sends it a second time.
In-process numbers for the grading half: B3e/p2_quiz_numeric_stall.out (4.66 s per answer).
"""

import sys
import threading
import time

import httpx

from probe_lib import BACK, Learner, wait_for

N = int(sys.argv[1]) if len(sys.argv) > 1 else 10
learner = Learner("new-learner")

made = learner.post(
    "/api/quick-quizzes",
    {
        "source": {"type": "topic", "topic": "Solving linear equations"},
        "num_questions": N if N in (5, 10, 15, 20, 25, 30) else 10,
        "types": ["numerical"],
        "level": {"mode": "self_rating", "rating": 3},
    },
)
print("create quiz:", made.status_code, made.text[:200])
if made.status_code != 202:
    raise SystemExit("the quiz was refused (see above); nothing to measure")
quiz_id = made.json()["quiz_id"]
quiz = wait_for(lambda: learner.get(f"/api/quick-quizzes/{quiz_id}").json(),
                lambda q: q.get("open_attempt") and q["open_attempt"]["status"] == "in_progress", "the quiz")
attempt_id = quiz["open_attempt"]["id"]
attempt = learner.get(f"/api/quick-quizzes/{quiz_id}/attempts/{attempt_id}").json()
ids = [q["id"] for q in attempt["questions"]]
print("questions served:", len(ids), "types:", sorted({q["type"] for q in attempt["questions"]}))

poison = "1" * 9_999 + "-"
answers = {qid: poison for qid in ids[:-1]}
answers[ids[-1]] = 10**400

pings: list[float] = []
stop = threading.Event()


def ping():
    with httpx.Client(base_url=BACK, timeout=600) as client:
        while not stop.is_set():
            started = time.perf_counter()
            client.get("/api/auth/providers")
            pings.append(time.perf_counter() - started)
            time.sleep(0.25)


thread = threading.Thread(target=ping, daemon=True)
thread.start()
for round_no in (1, 2):
    started = time.perf_counter()
    reply = learner.post(f"/api/quick-quizzes/{quiz_id}/attempts/{attempt_id}/submit", {"answers": answers})
    print(f"submit #{round_no}: {reply.status_code} after {time.perf_counter() - started:.1f} s")
    state = learner.get(f"/api/quick-quizzes/{quiz_id}/attempts/{attempt_id}").json()
    print(f"   attempt status afterwards: {state.get('status')}")
stop.set()
thread.join(timeout=5)
print(f"cheap public call during the two submits: max {max(pings):.1f} s over {len(pings)} calls "
      f"(idle it is a few ms)")
