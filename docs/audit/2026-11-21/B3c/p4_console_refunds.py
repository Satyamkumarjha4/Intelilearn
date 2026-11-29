"""P4: console money endpoints as a learner; parallel refunds as staff (distinct tokens, one token); staff self-give."""
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from lib import Session, fake_event, webhook

learner = Session("hindi")
staff = Session("staff")
me = learner.get("/api/auth/me").json()
start = learner.balance()
order = learner.post("/api/payments/orders", {"plan": "one_time", "credits": 100}).json()
print("paid:", webhook(fake_event("succeeded", order)).json(), "balance", start, "->", learner.balance())
oid = order["id"]

# learner on the console's money routes
routes = [("get", "/api/console/payments"), ("get", "/api/console/payments/shortfalls"), ("get", "/api/console/revenue"),
          ("post", f"/api/console/payments/{oid}/refund"), ("post", "/api/console/refunds/1/mark-failed"),
          ("get", "/api/console/credits"), ("patch", "/api/console/credits/prices/lesson.check"),
          ("patch", "/api/console/credits/plans/one_time"), ("patch", "/api/console/credits/settings"),
          ("get", f"/api/console/learners/{me['id']}/wallet"), ("post", f"/api/console/learners/{me['id']}/wallet/adjust"),
          ("get", f"/api/console/learners/{me['id']}/erasure")]
for method, path in routes:
    body = {"credits": 0, "amount": 1000, "reason": "x", "token": str(uuid.uuid4()), "price_paise": 1}
    r = learner.get(path) if method == "get" else getattr(learner, method)(path, body)
    print(f"learner {method.upper():5} {path[:60]:60} {r.status_code}")

# ten different tokens at once, blank amount (= all that remains)
def refund(token):
    r = staff.post(f"/api/console/payments/{oid}/refund", {"token": token, "amount": ""})
    return r.status_code, r.json().get("kind") or r.json().get("code")

with ThreadPoolExecutor(10) as pool:
    res = list(pool.map(refund, [str(uuid.uuid4()) for _ in range(10)]))
print("10 parallel refunds, distinct tokens:", Counter(res))
tok = str(uuid.uuid4())
with ThreadPoolExecutor(5) as pool:
    res = list(pool.map(refund, [tok] * 5))
print("5 parallel refunds, one token:", Counter(res))
rows = staff.get("/api/console/payments", params={"q": order["id"][:0] or "audit-hindi"}).json()["results"]
row = next(r for r in rows if r["id"] == oid)
print("attempts:", [(a["amount_paise"], a["state"]) for a in row["refunds"]], "refunded_paise", row["refunded_paise"])
for amount in ("-5", "0", "1e3", "NaN", "sNaN", "0.001", "99999999999999999999"):
    r = staff.post(f"/api/console/payments/{oid}/refund", {"token": str(uuid.uuid4()), "amount": amount})
    print(f"amount {amount!r:24} -> {r.status_code} {r.json().get('code') if r.headers.get('content-type','').startswith('application/json') else r.text[:40]}")
print("credits before the provider's refund event:", learner.balance())
ref = row["refunds"][0]
body = fake_event("refunded", order, event_id=f"refund:{ref['refund_ref']}")
print("provider refund event:", webhook(body).json(), "balance", learner.balance())

# staff on its own wallet
sme = staff.get("/api/auth/me").json()
b0 = staff.get(f"/api/console/learners/{sme['id']}/wallet").json()["balance"]
r = staff.post(f"/api/console/learners/{sme['id']}/wallet/adjust", {"amount": 1000000, "reason": "self", "token": str(uuid.uuid4())})
print("staff gives itself 1,000,000:", r.status_code, b0, "->", r.json().get("balance"))
r = staff.patch(f"/api/console/learners/{sme['id']}/wallet", {"credits_exempt": True})
print("staff exempts itself:", r.status_code, r.json().get("credits_exempt"))
r = staff.patch(f"/api/console/learners/{sme['id']}/wallet", {"credits_exempt": False})
r = staff.post(f"/api/console/learners/{sme['id']}/wallet/adjust", {"amount": -1000000, "reason": "undo self-give", "token": str(uuid.uuid4())})
print("undo:", r.status_code, r.json().get("balance"))
