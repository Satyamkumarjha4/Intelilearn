"""P8: password reset on a synthetic farm account (password known to the probe): old refresh token refused after the
reset, old access token still accepted until it expires, reset code is single use, a Google-only account gets no code."""

import sys

import httpx
from probe_lib import BACK, FRONT, Browser, outbox_code, outbox_count, persona

email = sys.argv[1]
old = Browser(FRONT, xff="2001:db8:b3a:a::1")
r = old.post("/api/auth/login", {"email": email, "password": "Farm-Probe-2026-x"})
print("login with the old password:", r.status_code)
old_access, old_refresh = old.http.cookies.get("lc_access"), old.http.cookies.get("lc_refresh")

b = Browser(FRONT, xff="2001:db8:b3a:a::2")
before = outbox_count(email, "reset_code")
print("forgot:", b.post("/api/auth/password/forgot", {"email": email}).status_code)
code = outbox_code(email, "reset_code", after=before)
r = b.post("/api/auth/password/reset", {"email": email, "code": code, "new_password": "Farm-Probe-2026-y"})
print("reset:", r.status_code, "session set:", "lc_access" in b.http.cookies)
r = b.post("/api/auth/password/reset", {"email": email, "code": code, "new_password": "Farm-Probe-2026-z"})
print("same code again:", r.status_code, r.json().get("code"))
r = httpx.post(f"{BACK}/api/auth/refresh", cookies={"lc_refresh": old_refresh, "csrftoken": old.csrf},
               headers={"X-CSRFToken": old.csrf})  # fmt: skip
print("old refresh token after the reset:", r.status_code, r.json().get("code"))
r = httpx.get(f"{BACK}/api/auth/me", headers={"Authorization": f"Bearer {old_access}"})
print("old ACCESS token after the reset:", r.status_code)

g = persona("google")
before = outbox_count(g)
print("forgot for the Google-only persona:", b.post("/api/auth/password/forgot", {"email": g}, xff="2001:db8:b3a:a::3").status_code)
outbox_code(g, after=before, wait_s=8)
r = httpx.get(f"{BACK}/api/dev/outbox", params={"email": g}).json()["messages"][0]
print("   it was mailed:", r["kind"])
