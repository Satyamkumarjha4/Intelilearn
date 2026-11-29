"""P5: what a staff session can do on a throwaway learner, what the change log keeps, and what it does not. Synthetic
learner made through the real sign-up. Every change is on that learner or is put back."""
import sys, time, uuid
sys.path.insert(0, ".")
from lib import Session, django, sql
from p3_erasure import register, outbox_code, PW

EMAIL = "audit-f-wallet@example.test"
staff = Session.persona("staff")
t = register(EMAIL, "F Wallet")
time.sleep(1)
t.post("/api/auth/verify", {"email": EMAIL, "code": outbox_code(EMAIL), "purpose": "signup"})
lid = t.get("/api/auth/me").json()
lid = (lid.get("user") or lid)["id"]
entries = lambda: int(sql("select count(*) from console_auditentry;"))
W = f"/api/console/learners/{lid}/wallet"

def adj(amount, reason="Support goodwill after a failed lesson", token=None, path=None):
    body = {"amount": amount, "reason": reason}
    if token is not None:
        body["token"] = token
    r = staff.post(path or f"{W}/adjust", body)
    return r.status_code, (r.json().get("detail") or r.json().get("fields") or r.json().get("balance")) if r.headers.get("content-type", "").startswith("application/json") else r.text[:80]

print("--- wallet adjust bounds (learner balance starts at", staff.get(W).json()["balance"], ")")
for amount in (2**31 - 1, 2**31, 10**12, 2**63, -10**6, 0, 1.5, "7"):
    print("amount", repr(amount), "->", adj(amount))
print("reason 501 chars ->", adj(1, "x" * 501)[0], "| whitespace ->", adj(1, "   ")[0], "| 10 chars ok ->", adj(1, "0123456789")[0])
tok = str(uuid.uuid4())
print("same token twice ->", adj(3, token=tok), adj(3, token=tok))
print("token not a uuid ->", adj(1, token="not-a-uuid")[0])
print("learner balance now:", staff.get(W).json()["balance"])

print("--- change log: what is and is not written")
n0 = entries()
staff.get(f"/api/console/learners/{lid}/verification"); staff.get("/api/console/learners?q=audit"); staff.get("/api/console/runs?q=example")
print("3 reads of learner data (verification panel with IP, learners list, run search): new entries =", entries() - n0)
n0 = entries()
for _ in range(5):
    staff.delete(f"/api/console/learners/{lid}/erasure", {"confirm_email": "wrong@example.test"})
staff.delete(f"/api/console/learners/{staff.get('/api/auth/me').json()['user']['id'] if 'user' in staff.get('/api/auth/me').json() else ''}/erasure", {"confirm_email": "x"})
staff.post(f"{W}/adjust", {"amount": 1, "reason": "short"})
staff.patch("/api/console/flow-settings", {"media_sources": "nope", "band_fail_below": 99})
print("7 refused or failed writes: new entries =", entries() - n0)
print("--- tamper: triggers on the change-log table:", sql("select tgname from pg_trigger where tgrelid='console_auditentry'::regclass and not tgisinternal;") or "none")
print("app role may UPDATE/DELETE console_auditentry:", sql("select has_table_privilege(current_user,'console_auditentry','UPDATE'), has_table_privilege(current_user,'console_auditentry','DELETE');"))
print("ledger trigger for comparison:", sql("select tgname from pg_trigger where tgrelid='credits_credittransaction'::regclass and not tgisinternal;"))
