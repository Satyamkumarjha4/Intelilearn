"""P1: session cookies, CSRF, logout, refresh rotation/replay. Local audit stack only."""

import httpx
from probe_lib import BACK, Browser, cookie_flags, persona, persona_password

b = Browser()
email = persona("hindi")

# CSRF: login without the header
r = b.post("/api/auth/login", {"email": email, "password": persona_password()}, csrf=False)
print("login without X-CSRFToken:", r.status_code, r.json().get("code"))

r = b.post("/api/auth/login", {"email": email, "password": persona_password()})
print("login:", r.status_code)
for line in cookie_flags(r):
    print("   Set-Cookie", line)
access = b.http.cookies.get("lc_access")
refresh = b.http.cookies.get("lc_refresh", path="/api/auth") or b.http.cookies.get("lc_refresh")

# cookie-authenticated unsafe request without CSRF header
r = b.http.patch("/api/profile", json={"notes": "b3a"})
print("PATCH /profile with cookie, no CSRF header:", r.status_code, r.json().get("detail", "")[:60])
r = b.http.patch("/api/profile", json={"notes": "b3a"}, headers={"X-CSRFToken": b.csrf})
print("PATCH /profile with cookie + CSRF header:", r.status_code)

# Bearer path: no CSRF needed (not a browser credential)
r = httpx.patch(f"{BACK}/api/profile", json={"notes": "b3a2"}, headers={"Authorization": f"Bearer {access}"})
print("PATCH /profile with Bearer, no CSRF:", r.status_code)

# Refresh rotation and replay
r1 = b.post("/api/auth/refresh")
print("refresh #1:", r1.status_code)
r2 = httpx.post(
    f"{BACK}/api/auth/refresh",
    cookies={"lc_refresh": refresh, "csrftoken": b.csrf},
    headers={"X-CSRFToken": b.csrf},
)
print("replay of the rotated (old) refresh token:", r2.status_code, r2.json().get("code"))

# Logout: refresh blacklisted, access token still works until it expires
access_now = b.http.cookies.get("lc_access")
refresh_now = b.http.cookies.get("lc_refresh")
r = b.post("/api/auth/logout")
print("logout:", r.status_code)
r = httpx.get(f"{BACK}/api/auth/me", headers={"Authorization": f"Bearer {access_now}"})
print("GET /auth/me with the access token after logout:", r.status_code)
r = httpx.post(
    f"{BACK}/api/auth/refresh",
    cookies={"lc_refresh": refresh_now, "csrftoken": b.csrf},
    headers={"X-CSRFToken": b.csrf},
)
print("refresh with the logged-out refresh token:", r.status_code, r.json().get("code"))
