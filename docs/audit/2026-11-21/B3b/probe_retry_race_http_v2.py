"""B3b-001 HTTP probe, v2 (waits before Stop and for `failed`; otherwise the original). Local audit stack in mock mode only: `make audit-up MODE=mock` (fake LLM, FakeGateway).

    uv run --no-project --with httpx python -I docs/audit/2026-11-21/B3b/probe_retry_race_http.py [persona-slug]

Talks only to 127.0.0.1 through B3a's probe_lib (Next proxy at :7200). Prints statuses and credit numbers only, never
a cookie, token or password. Default persona: `monthly` (has credits). Expected on the baseline:
  - several of the parallel retries answer 202 and their runs carry one reserve (balance drops by 10 once);
  - after cancelling all but one queued run the balance is back where it started;
  - the surviving run reaches `ready` and the balance is still where it started (a whole lesson for 0 credits).
"""

import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "B3a"))
from probe_lib import Browser, persona, persona_password  # noqa: E402

slug = sys.argv[1] if len(sys.argv) > 1 else "monthly"
b = Browser()
assert b.post("/api/auth/login", {"email": persona(slug), "password": persona_password()}).status_code == 200


def balance():
    body = b.get("/api/credits/balance").json()
    return body["balance"], body["reserved"]


start = balance()
print("start balance/reserved:", start)
made = b.post("/api/lessons", {"topic": "Probe topic: the water cycle", "entry": "self_rating", "self_rating": 3})
print("create:", made.status_code)
lesson_id, run_id = made.json()["lesson_id"], made.json()["run_id"]
time.sleep(float(sys.argv[2]) if len(sys.argv) > 2 else 4)  # v2: let the first run get going before Stop (see B3b addendum)
print("cancel first run:", b.post(f"/api/runs/{run_id}/cancel").status_code, "balance:", balance())
for _ in range(40):  # v2: wait for the lesson to be `failed`, the only stage a Retry accepts
    if b.get(f"/api/lessons/{lesson_id}").json().get("stage") == "failed":
        break
    time.sleep(1)
print("stage after Stop:", b.get(f"/api/lessons/{lesson_id}").json().get("stage"))

# Ten Retries at once. The Browser shares one httpx client; httpx.Client is thread-safe for requests.
with ThreadPoolExecutor(max_workers=10) as pool:
    replies = list(pool.map(lambda _: b.post(f"/api/lessons/{lesson_id}/retry"), range(10)))
runs = [r.json()["run_id"] for r in replies if r.status_code == 202]
print("retry statuses:", sorted(r.status_code for r in replies), "| runs made:", len(runs), "| balance:", balance())

for extra in runs[:-1]:
    print("cancel duplicate:", b.post(f"/api/runs/{extra}/cancel").status_code)
print("after cancelling duplicates:", balance())

deadline = time.monotonic() + 600
stage = None
while time.monotonic() < deadline:
    stage = b.get(f"/api/lessons/{lesson_id}").json().get("stage")
    if stage in ("ready", "failed"):
        break
    time.sleep(3)
print("final stage:", stage, "| balance/reserved:", balance(), "| started at:", start)
print("history (types, amounts):", [(t.get("kind"), t.get("amount")) for t in b.get("/api/credits/transactions").json().get("results", [])][:8])
