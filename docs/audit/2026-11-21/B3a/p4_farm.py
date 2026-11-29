"""P4: signup-credit farming from one machine. 25 sign-ups on one domain (example.test stands in for a domain with a
catch-all mailbox: the code is read from the outbox, as a catch-all owner reads every inbox), each through the Next
proxy with its own client-chosen X-Forwarded-For. The per-address send limit is 20/hour."""

import collections
import uuid

from probe_lib import FRONT, Browser, outbox_code

made, statuses = [], collections.Counter()
for i in range(25):
    email = f"audit-b3a-farm-{uuid.uuid4().hex[:6]}@example.test"
    xff = f"2001:db8:b3a::{i + 1:x}"  # one IPv6 /64, a new /128 each time
    b = Browser(FRONT, xff=xff)
    r = b.post("/api/auth/register", {"email": email, "password": "Farm-Probe-2026-x", "name": "Farm Probe",
                                      "accept_terms": True})  # fmt: skip
    statuses[f"register {r.status_code}"] += 1
    if r.status_code != 202:
        continue
    code = outbox_code(email, "signup_code")
    r = b.post("/api/auth/verify", {"email": email, "code": code, "purpose": "signup"})
    statuses[f"verify {r.status_code}"] += 1
    if r.status_code == 200:
        bal = b.get("/api/credits/balance").json()
        made.append(bal.get("balance", bal))
print(dict(statuses))
print("accounts made:", len(made), "credits each:", collections.Counter(str(x) for x in made))

# control: the same from ONE address stops at the per-address limit
ctrl = collections.Counter()
for i in range(22):
    b = Browser(FRONT, xff="198.51.100.200")
    r = b.post("/api/auth/register", {"email": f"audit-b3a-ctrl-{uuid.uuid4().hex[:6]}@example.test",
                                      "password": "Farm-Probe-2026-x", "name": "Ctrl", "accept_terms": True})  # fmt: skip
    ctrl[r.status_code] += 1
print("control, one address, 22 registers:", dict(ctrl))
