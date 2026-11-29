"""P2: webhook forgery, tampering, duplicate and parallel delivery, ordering (fake gateway, audit stack)."""
import json
from concurrent.futures import ThreadPoolExecutor

import httpx
from lib import BACK, Session, fake_event, sign, webhook

b = Session("zero-credits")
print("start balance", b.balance())
r = b.post("/api/payments/orders", {"plan": "one_time", "credits": 50})
order = r.json(); print("order", r.status_code, order["status"], order["amount_paise"])

# --- forgery
ok_body = fake_event("succeeded", order)
print("no signature header      ", httpx.post(f"{BACK}/api/payments/webhooks/fake", content=ok_body).status_code)
print("wrong signature          ", webhook(ok_body, "0" * 64).status_code)
print("empty signature          ", webhook(ok_body, "").status_code)
print("settings.py default secret", webhook(ok_body, sign(ok_body, "fake-gateway-dev-secret")).status_code)
reformatted = json.dumps(json.loads(ok_body), indent=2).encode()
print("sig of body A, body B sent", webhook(reformatted, sign(ok_body)).status_code)
print("uppercase hex signature   ", webhook(ok_body, sign(ok_body).upper()).status_code)
print("unknown gateway 'stripe'  ", webhook(ok_body, gateway="stripe").status_code)
print("unknown gateway 'paypal'  ", webhook(ok_body, gateway="paypal").status_code)
big = b" " * (256 * 1024 + 1)
print("body 256 KB + 1           ", webhook(big).status_code)
print("balance after forgeries", b.balance(), b.get(f"/api/payments/orders/{order['id']}").json()["status"])

# --- tampering (correctly signed, i.e. an attacker who has the secret, or a provider bug)
print("amount 1 paisa  ", webhook(fake_event("succeeded", order, amount=1)).json(), b.balance())
print("amount USD      ", webhook(fake_event("succeeded", order, currency="USD")).json(), b.balance())
print("amount x2       ", webhook(fake_event("succeeded", order, amount=order["amount_paise"] * 2)).json(), b.balance())
print("refund while pending", webhook(fake_event("refunded", order)).json(),
      b.get(f"/api/payments/orders/{order['id']}").json()["status"])

# --- the same event 20 times at once, then 20 distinct success events at once
same = fake_event("succeeded", order, event_id="evt_same_one")
with ThreadPoolExecutor(20) as pool:
    codes = list(pool.map(lambda _: webhook(same).status_code, range(20)))
print("20 x same event:", sorted(set(codes)), "balance", b.balance())
with ThreadPoolExecutor(20) as pool:
    codes = list(pool.map(lambda _: webhook(fake_event("succeeded", order)).status_code, range(20)))
print("20 x distinct success events:", sorted(set(codes)), "balance", b.balance())
print("failed after fulfilled", webhook(fake_event("failed", order)).status_code,
      b.get(f"/api/payments/orders/{order['id']}").json()["status"], b.balance())

# --- 10 distinct full refunds at once
with ThreadPoolExecutor(10) as pool:
    codes = list(pool.map(lambda _: webhook(fake_event("refunded", order)).status_code, range(10)))
o = b.get(f"/api/payments/orders/{order['id']}").json()
print("10 x full refund at once:", sorted(set(codes)), "refunded", o["refunded_paise"], "of", o["amount_paise"],
      "balance", b.balance())
print("refund over the amount again", webhook(fake_event("refunded", order, amount=10**6)).status_code, b.balance())
