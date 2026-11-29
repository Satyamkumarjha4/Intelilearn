"""P6: how many code guesses one email gets, and whether parallel guesses spend more tries than allowed.
Target: the synthetic unverified account audit-b3a-legacy@example.test (nobody knows its password). Each guess comes
from its own X-Forwarded-For, so only the per-email rules apply (as for an attacker with an IPv6 /64). The real code is
read from the outbox only to make sure no guess is accidentally right. Counts of compared tries come from the database
(printed by the companion shell command in the report)."""

import concurrent.futures as cf
import time

from probe_lib import FRONT, Browser, outbox_code, outbox_count

email = "audit-b3a-legacy@example.test"
n = 0


def xff():
    global n
    n += 1
    return f"2001:db8:b3a:6::{n:x}"


def new_code():
    before = outbox_count(email, "login_code")
    r = Browser(FRONT, xff=xff()).post("/api/auth/verify/resend", {"email": email, "purpose": "login"})
    return r.status_code, outbox_code(email, "login_code", after=before, wait_s=10)


def guess(code):
    return Browser(FRONT, xff=xff()).post("/api/auth/verify", {"email": email, "code": code, "purpose": "login"})


def wrong(real, i):
    return f"{(int(real) + 1 + i) % 1_000_000:06d}"


log = []
# code 1: 20 parallel wrong guesses
status, real = new_code()
with cf.ThreadPoolExecutor(20) as pool:
    results = list(pool.map(lambda i: guess(wrong(real, i)).status_code, range(20)))
log.append(f"code 1 (resend {status}): 20 parallel wrong guesses -> {sorted(set(results))}")
r = guess(real)
log.append(f"code 1: the RIGHT code after the parallel burst -> {r.status_code} (dead after 5 tries)")
for k in (2, 3, 4):
    time.sleep(61)  # the 1/min per-email cooldown on sends
    status, real = new_code()
    codes = [guess(wrong(real, i)).status_code for i in range(5)] if real else []
    log.append(f"code {k} (resend {status}, mailed={real is not None}): 5 wrong guesses -> {codes}")
if real:
    r = guess(real)
    log.append(f"code 4: the RIGHT code -> {r.status_code} {r.json().get('code')}")
print("\n".join(log))
