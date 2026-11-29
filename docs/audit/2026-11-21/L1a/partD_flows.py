"""L1a Part D (mock): when every layer fails, the learner gets a clear error and the credits back. Host side."""
import json, sys, time
import httpx
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from api import Api

CTRL = "http://localhost:7220/_control/"
def fail(mode, schema, times=-1): httpx.post(CTRL + "fail", json={"mode": mode, "schema": schema, "times": times}).raise_for_status()
def reset(): httpx.post(CTRL + "reset", json={}).raise_for_status()
def out(**kw): print(json.dumps(kw, ensure_ascii=False), flush=True)

def wallet(a): return a.get("/credits/balance").json()
def tx(a, n=4): return [(t["kind"], t["amount"], t["text"]) for t in a.get("/credits/transactions", params={"page_size": n}).json()["results"]]

a = Api("pro-plus")
# (a) Quick check: every layer fails on the diagnostic
reset(); fail("rate_limit", "DiagnosticBundle")
b0 = wallet(a)
r = a.post("/lessons", {"topic": "Photosynthesis", "entry": "diagnostic"}, idem=True); lid = r.json()["lesson_id"]
mid = wallet(a)
body, secs = a.wait_lesson(lid, {"failed", "awaiting_diagnostic"}, 300)
time.sleep(3)
out(case="a-quick-check-all-fail", create=r.status_code, before=b0, during=mid, after=wallet(a), stage=body.get("stage"),
    learner_error=body.get("error"), secs=round(secs), tx=tx(a))
reset()
# (b) Continue: Quick check served (3 committed), then every layer fails on the pages
b0 = wallet(a)
r = a.post("/lessons", {"topic": "Fractions and decimals", "entry": "diagnostic"}, idem=True); lid = r.json()["lesson_id"]
body, _ = a.wait_lesson(lid, {"awaiting_diagnostic", "failed"}, 300)
served = wallet(a)
quiz = a.get(f"/lessons/{lid}/quizzes/diagnostic").json()
fail("rate_limit", "PageContent")
ans = {q["id"]: (i % 4) for i, q in enumerate(quiz["questions"])}
r2 = a.post(f"/lessons/{lid}/quizzes/diagnostic/attempt", {"answers": ans})
body, _ = a.wait_lesson(lid, {"awaiting_prerequisite", "failed", "ready", "awaiting_choice"}, 300)
if body.get("stage") == "awaiting_prerequisite":
    pq = a.get(f"/lessons/{lid}/quizzes/prerequisite").json()
    a.post(f"/lessons/{lid}/quizzes/prerequisite/attempt", {"answers": {q["id"]: 0 for q in pq["questions"]}})
    body, _ = a.wait_lesson(lid, {"failed", "ready"}, 400)
time.sleep(3)
out(case="b-continue-pages-all-fail", before=b0, after_serve=served, attempt=r2.status_code, after=wallet(a), stage=body.get("stage"),
    learner_error=body.get("error"), tx=tx(a, 5))
reset()
# (c) Quick quiz: every layer fails on the question batches
b0 = wallet(a)
fail("rate_limit", "QuestionBatch")
r = a.post("/quick-quizzes", {"source": {"type": "topic", "topic": "Photosynthesis"}, "num_questions": 5, "types": ["mcq"],
                              "level": {"mode": "self_rating", "rating": 3}}, idem=True)
qid = r.json().get("quiz_id")
for _ in range(100):
    q = a.get(f"/quick-quizzes/{qid}").json()
    if q.get("stage") in ("failed", "ready"): break
    time.sleep(3)
time.sleep(3)
out(case="c-quick-quiz-all-fail", create=r.status_code, before=b0, after=wallet(a), stage=q.get("stage"), learner_error=q.get("error"),
    attempts=len(q.get("attempts") or []), tx=tx(a))
reset()
# (g) Stop: a Quick check stopped while it is being written
b0 = wallet(a)
fail("timeout", "DiagnosticBundle", 1)
r = a.post("/lessons", {"topic": "Asexual reproduction", "entry": "diagnostic"}, idem=True); lid, run = r.json()["lesson_id"], r.json()["run_id"]
time.sleep(4)
c = a.post(f"/runs/{run}/cancel")
body, _ = a.wait_lesson(lid, {"failed"}, 200)
time.sleep(3)
out(case="g-stop", cancel=c.status_code, before=b0, after=wallet(a), stage=body.get("stage"), learner_error=body.get("error"), tx=tx(a))
reset()
# (d) Retake and (e) sheet on the history persona's built lesson
h = Api("history")
lessons = h.get("/lessons").json()
ready = [l for l in (lessons.get("results") or lessons) if l.get("stage") == "ready"]
lid = ready[0]["id"]
b0 = wallet(h)
fail("rate_limit", "QuestionBatch")
r = h.post(f"/lessons/{lid}/test/attempts", idem=True)
run = r.json().get("run_id")
for _ in range(100):
    st = h.get(f"/runs/{run}").json()
    if st.get("status") in ("failed", "succeeded", "cancelled"): break
    time.sleep(3)
time.sleep(3)
out(case="d-retake-all-fail", create=r.status_code, before=b0, after=wallet(h), run_status=st.get("status"), run_error=st.get("error"),
    attempts=[x["status"] for x in h.get(f"/lessons/{lid}/test/attempts").json()["attempts"]], tx=tx(h))
reset()
mats = [m["kind"] for m in h.get(f"/lessons/{lid}/materials").json()]
kind = "revision_sheet" if "revision_sheet" not in mats else "cheat_sheet"
b0 = wallet(h)
fail("rate_limit", "RevisionSheet"); fail("rate_limit", "CheatSheet")
r = h.post(f"/lessons/{lid}/materials", {"kind": kind}, idem=True)
run = r.json().get("run_id")
for _ in range(100):
    st = h.get(f"/runs/{run}").json()
    if st.get("status") in ("failed", "succeeded", "cancelled"): break
    time.sleep(3)
time.sleep(3)
out(case="e-sheet-all-fail", kind=kind, existing=mats, create=r.status_code, before=b0, after=wallet(h), run_status=st.get("status"),
    run_error=st.get("error"), tx=tx(h))
reset()
