"""P5: a refund while part of the purchase is reserved by unfinished work, then the reserve is released (a Stop or a
failure). The reserve is placed with the real `Ledger.place_hold` inside the backend container (the lesson path needs
a worker that this memory-short machine could not run), everything else over HTTP.
  case A: full refund, 3 of 10 reserved   -> expected: balance 0 after the release (the refunded credits do not return)
  case B: 50% refund, 8 of 10 reserved    -> what a learner who paid for 5 is left with after the release
"""
import subprocess
import uuid

from lib import Session, fake_event, webhook

COMPOSE = ["docker", "compose", "-p", "socra-audit", "-f", "../../../../docker-compose.yml", "-f",
           "../../../../docker-compose.audit.yml", "-f", "../../../../docker-compose.audit-mock.yml"]


def shell(code: str) -> str:
    out = subprocess.run([*COMPOSE, "exec", "-T", "backend", "python", "manage.py", "shell", "-c", code],
                         capture_output=True, text=True)
    return (out.stdout.strip().splitlines() or [out.stderr[-300:]])[-1]


def hold(email, amount):
    return shell(f"""
from accounts.models import User; from credits.ledger import Ledger; import uuid
u = User.objects.get(email='{email}'); h = Ledger().place_hold(u, {amount}, 'lesson.create', 'b3c:'+uuid.uuid4().hex)
print(h.hold.pk if hasattr(h, 'hold') else h)""")


def release(hold_id):
    return shell(f"""
from credits.ledger import Ledger; from credits.models import CreditHold
m = Ledger().release(CreditHold.objects.get(pk='{hold_id}').pk, 'b3c-release:{hold_id}'); print(m.row.amount, m.row.balance_after)""")


s, staff = Session("zero-credits"), Session("staff")
email = "audit-zero-credits@example.test"
for name, reserve, amount in (("A full refund", 3, ""), ("B half refund", 8, "10.00")):
    w0 = s.get("/api/credits/wallet").json()["balance"]
    order = s.post("/api/payments/orders", {"plan": "one_time", "credits": 10}).json()
    webhook(fake_event("succeeded", order))
    hid = hold(email, reserve)
    w = s.get("/api/credits/wallet").json()
    print(f"[{name}] paid 10 (start {w0}); reserved {w['reserved']}, spendable {w['balance']}")
    r = staff.post(f"/api/console/payments/{order['id']}/refund", {"token": str(uuid.uuid4()), "amount": amount})
    ref = r.json()["order"]["refunds"][0]
    webhook(fake_event("refunded", order, amount=ref["amount_paise"], event_id=f"refund:{ref['refund_ref']}"))
    w = s.get("/api/credits/wallet").json()
    o = s.get(f"/api/payments/orders/{order['id']}").json()
    print(f"[{name}] refunded {o['refunded_paise']}/{o['amount_paise']} paise; spendable {w['balance']}, reserved {w['reserved']}")
    print(f"[{name}] release of the reserve -> (amount, balance_after):", release(hid))
    w = s.get("/api/credits/wallet").json()
    print(f"[{name}] after the release: spendable {w['balance']}, reserved {w['reserved']}")
    sf = [x for x in staff.get("/api/console/payments/shortfalls").json() if x["order"] == order["id"]]
    print(f"[{name}] recorded shortfall:", [x["shortfall_credits"] for x in sf])
