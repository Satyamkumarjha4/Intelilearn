"""P6b: are the per-email code limits exact under parallel requests? DRF's SimpleRateThrottle reads the history, decides
and writes it back with no lock, so requests that arrive together can all pass.
(a) 40 parallel code checks for one fresh address (limit 15/hour): how many are not 429?
(b) 20 parallel forgot requests for one persona (cooldown 1/minute, 5/hour): how many reset mails are queued?"""

import collections
import concurrent.futures as cf
import time
import uuid

from probe_lib import FRONT, Browser, outbox_count, persona

target = f"audit-b3a-race-{uuid.uuid4().hex[:6]}@example.test"
pool_browsers = [Browser(FRONT, xff=f"2001:db8:b3a:7::{i + 1:x}") for i in range(40)]
with cf.ThreadPoolExecutor(40) as pool:
    got = collections.Counter(
        pool.map(
            lambda i: pool_browsers[i]
            .post("/api/auth/verify", {"email": target, "code": "000000", "purpose": "login"})
            .status_code,
            range(40),
        )
    )
print("(a) 40 parallel checks, limit 15/hour per email:", dict(got))

email = persona("zero-credits")
before = outbox_count(email, "reset_code")
browsers = [Browser(FRONT, xff=f"2001:db8:b3a:8::{i + 1:x}") for i in range(20)]
with cf.ThreadPoolExecutor(20) as pool:
    got = collections.Counter(
        pool.map(lambda i: browsers[i].post("/api/auth/password/forgot", {"email": email}).status_code, range(20))
    )
time.sleep(8)
print("(b) 20 parallel forgot for one address, cooldown 1/min:", dict(got),
      "reset mails queued:", outbox_count(email, "reset_code") - before)  # fmt: skip
