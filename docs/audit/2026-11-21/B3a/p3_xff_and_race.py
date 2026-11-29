"""P3: (a) the per-address login limit (20/min) through the Next proxy with a client-chosen X-Forwarded-For;
(b) the per-email login limit (10/min) under parallel requests (DRF's throttle is read-then-write, not atomic).
Fresh synthetic addresses only; nothing here can sign anyone in."""

import collections
import concurrent.futures as cf
import time
import uuid

from probe_lib import FRONT, Browser


def fresh():
    return f"audit-b3a-x-{uuid.uuid4().hex[:8]}@example.test"


def login(b, email, xff=None):
    return b.post("/api/auth/login", {"email": email, "password": "Wrong-Password-123"}, xff=xff).status_code


b = Browser(FRONT)
fixed = collections.Counter(login(b, fresh(), xff="198.51.100.77") for _ in range(25))
print("25 logins, one X-Forwarded-For (198.51.100.77), through Next:", dict(fixed))
rotating = collections.Counter(login(b, fresh(), xff=f"198.51.100.{100 + i}") for i in range(25))
print("25 logins, a new X-Forwarded-For each, through Next:        ", dict(rotating))
b2 = Browser(FRONT)
none = collections.Counter(login(b2, fresh()) for _ in range(25))
print("25 logins, no X-Forwarded-For, through Next:                ", dict(none))

time.sleep(61)
# (b) per-email limit under concurrency: 40 parallel wrong-password logins for ONE address, each from its own address
target = fresh()
browsers = [Browser(FRONT) for _ in range(40)]


def one(i):
    return login(browsers[i], target, xff=f"203.0.113.{10 + i}")


with cf.ThreadPoolExecutor(max_workers=40) as pool:
    burst = collections.Counter(pool.map(one, range(40)))
print("40 parallel logins for one email (limit 10/min):", dict(burst))
serial = collections.Counter(login(Browser(FRONT), target, xff=f"203.0.113.{120 + i}") for i in range(5))
print("5 more, one by one, right after:", dict(serial))
