import json, sys, time, httpx
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from api import Api
CTRL = "http://localhost:7220/_control/"
a = Api("pro-plus")
lessons = a.get("/lessons").json(); items = lessons.get("results") or lessons
lid = next(l["id"] for l in items if l.get("stage") == "awaiting_choice")
b0 = a.get("/credits/balance").json()
httpx.post(CTRL + "fail", json={"mode": "rate_limit", "schema": "PageContent", "times": -1})
r = a.post(f"/lessons/{lid}/choice", {"choice": "lesson"})
mid = a.get("/credits/balance").json()
body, secs = a.wait_lesson(lid, {"failed", "ready"}, 600)
time.sleep(3)
tx = [(t["kind"], t["amount"], t["text"]) for t in a.get("/credits/transactions", params={"page_size": 4}).json()["results"]]
print(json.dumps({"case": "b2-expert-lesson-pages-all-fail", "choice": r.status_code, "before": b0, "during": mid,
  "after": a.get("/credits/balance").json(), "stage": body.get("stage"), "learner_error": (body.get("error") or "")[:400], "secs": round(secs), "tx": tx}, ensure_ascii=False))
httpx.post(CTRL + "reset", json={})
