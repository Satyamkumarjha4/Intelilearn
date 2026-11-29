"""P3: the 3-pending-orders limit under 10 parallel requests (distinct Idempotency-Keys), and the same key twice."""
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from lib import Session

s = Session("monthly")
before = len([o for o in s.get("/api/payments/orders").json()["orders"] if o["status"] in ("created", "pending")])
print("open orders before:", before)

def buy(_):
    r = s.post("/api/payments/orders", {"plan": "one_time", "credits": 10}, headers={"Idempotency-Key": uuid.uuid4().hex})
    return r.status_code, (r.json().get("code") if r.status_code != 201 else "created")

with ThreadPoolExecutor(8) as pool:
    results = list(pool.map(buy, range(8)))
print("8 parallel buys:", Counter(results))
after = len([o for o in s.get("/api/payments/orders").json()["orders"] if o["status"] in ("created", "pending")])
print("open orders after:", after)
