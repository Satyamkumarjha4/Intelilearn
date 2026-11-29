"""P2: account enumeration by status, body, cookies and timing (register, forgot, login, resend).

Known = the seeded personas; unknown = fresh synthetic addresses on example.test. Each request uses its own
X-Forwarded-For (TEST-NET) so the per-address limits do not interfere; the per-email limits are respected by using each
address once. Django is called directly (BACK) to keep the Next proxy's noise out of the timing.
"""

import random
import statistics
import time
import uuid

from probe_lib import BACK, Browser, persona

KNOWN = [persona(s) for s in ("new-learner", "zero-credits", "weekly", "monthly", "pro-plus", "streak", "history",
                               "hindi", "google", "staff")]  # fmt: skip
rng = random.Random(7)


def xff():
    return f"198.51.100.{rng.randint(1, 254)}"


def shape(r):
    names = sorted(c.split("=", 1)[0] for c in r.headers.get_list("set-cookie"))
    return (r.status_code, r.text[:80], tuple(names))


def run(path, body_for, emails):
    shapes, times = set(), []
    for e in emails:
        b = Browser(BACK)
        t = time.perf_counter()
        r = b.post(path, body_for(e), xff=xff())
        times.append((time.perf_counter() - t) * 1000)
        shapes.add(shape(r))
    return shapes, times


def report(label, known, unknown):
    (ks, kt), (us, ut) = known, unknown
    print(f"{label}")
    print(f"   known   shapes={ks}  median={statistics.median(kt):.1f} ms  (n={len(kt)})")
    print(f"   unknown shapes={us}  median={statistics.median(ut):.1f} ms  (n={len(ut)})")


fresh = lambda: [f"audit-b3a-enum-{uuid.uuid4().hex[:8]}@example.test" for _ in range(10)]  # noqa: E731
reg = lambda e: {"email": e, "password": "Correct-Horse-9-Battery", "name": "Enum Probe", "accept_terms": True}  # noqa

report("register", run("/api/auth/register", reg, KNOWN), run("/api/auth/register", reg, fresh()))
time.sleep(61)  # the per-email cooldown (1/min) before the next code-sending endpoint for the same addresses
report(
    "forgot", run("/api/auth/password/forgot", lambda e: {"email": e}, KNOWN),
    run("/api/auth/password/forgot", lambda e: {"email": e}, fresh()),
)  # fmt: skip
report(
    "login (wrong password vs unknown)",
    run("/api/auth/login", lambda e: {"email": e, "password": "Wrong-Password-123"}, KNOWN),
    run("/api/auth/login", lambda e: {"email": e, "password": "Wrong-Password-123"}, fresh()),
)
time.sleep(61)
report(
    "resend login code (verified accounts vs unknown)",
    run("/api/auth/verify/resend", lambda e: {"email": e, "purpose": "login"}, KNOWN),
    run("/api/auth/verify/resend", lambda e: {"email": e, "purpose": "login"}, fresh()),
)
