"""P1: price/plan tampering on POST /payments/orders, cross-user order access, anonymous access."""
import httpx
from lib import BACK, Session

a = Session("new-learner")
b = Session("zero-credits")
cases = {
    "price fields ignored": {"plan": "one_time", "credits": 10, "amount_paise": 1, "price_paise": 1, "currency": "USD",
                             "user": "x", "status": "fulfilled"},
    "credits over max": {"plan": "one_time", "credits": 5001},
    "credits under min": {"plan": "one_time", "credits": 9},
    "credits bool": {"plan": "one_time", "credits": True},
    "credits float": {"plan": "one_time", "credits": 10.5},
    "credits string": {"plan": "one_time", "credits": "10"},
    "weekly quantity 13": {"plan": "weekly_pro", "quantity": 13},
    "weekly quantity 0": {"plan": "weekly_pro", "quantity": 0},
    "weekly with credits": {"plan": "weekly_pro", "credits": 1000},
    "monthly quantity 2": {"plan": "monthly_pro", "quantity": 2},
    "unknown plan": {"plan": "free_forever"},
    "gateway stripe (not enabled)": {"plan": "one_time", "credits": 10, "gateway": "stripe"},
}
made = []
for name, body in cases.items():
    r = a.post("/api/payments/orders", body)
    j = r.json() if r.headers.get("content-type", "").startswith("application/json") else r.text[:80]
    keep = {k: j.get(k) for k in ("status", "amount_paise", "currency", "credits", "code", "detail")} if isinstance(j, dict) else j
    print(f"{name:32} {r.status_code} {keep}")
    if r.status_code == 201:
        made.append(j)
order = made[0]
print("A's order id prefix", str(order["id"])[:8])
r = b.get(f"/api/payments/orders/{order['id']}")
print("B reads A's order:", r.status_code, r.json())
r = b.get("/api/payments/orders")
print("B's order list contains A's?", any(o["id"] == order["id"] for o in r.json()["orders"]))
r = httpx.get(f"{BACK}/api/payments/orders/{order['id']}")
print("anonymous reads A's order:", r.status_code)
r = httpx.post(f"{BACK}/api/payments/orders", json={"plan": "one_time", "credits": 10})
print("anonymous creates order:", r.status_code)
r = a.get("/api/payments/orders")
print("A's own list:", r.status_code, len(r.json()["orders"]), "orders; checkout field in list rows:",
      any("checkout" in o for o in r.json()["orders"]))
