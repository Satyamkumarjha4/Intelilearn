"""P2b: is `POST /auth/password/forgot` slower for an address that has an account? Interleaved samples, 2 rounds of the
10 personas (the per-email cooldown is waited out between rounds) against 30 fresh addresses."""

import random
import statistics
import time
import uuid

from probe_lib import BACK, Browser, persona

KNOWN = [persona(s) for s in ("new-learner", "zero-credits", "weekly", "monthly", "pro-plus", "streak", "history",
                               "hindi", "google", "staff")]  # fmt: skip
rng = random.Random(11)
known_t, unknown_t = [], []


def once(email):
    b = Browser(BACK)
    t = time.perf_counter()
    r = b.post("/api/auth/password/forgot", {"email": email}, xff=f"203.0.113.{rng.randint(1, 254)}")
    assert r.status_code == 202, r.status_code
    return (time.perf_counter() - t) * 1000


for round_ in range(2):
    for e in KNOWN:
        known_t.append(once(e))
        unknown_t.append(once(f"audit-b3a-t-{uuid.uuid4().hex[:8]}@example.test"))
    if round_ < 1:
        time.sleep(62)

for label, xs in (("known", known_t), ("unknown", unknown_t)):
    xs = sorted(xs)
    print(f"{label:8s} n={len(xs)} min={xs[0]:.1f} p25={xs[len(xs)//4]:.1f} median={statistics.median(xs):.1f} "
          f"p75={xs[3*len(xs)//4]:.1f} max={xs[-1]:.1f} ms")  # fmt: skip
threshold = (statistics.median(known_t) + statistics.median(unknown_t)) / 2
right = sum(t > threshold for t in known_t) + sum(t <= threshold for t in unknown_t)
print(f"one-sample classifier at {threshold:.1f} ms: {right}/{len(known_t) + len(unknown_t)} right")
