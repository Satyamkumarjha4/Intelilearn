"""P5: an unverified account (as `require_reverification` makes every legacy account) is signed into with a code alone.
Nobody knows its password (a random one was set and never printed). The 'attacker' asks for a login code with only the
email (`/auth/verify/resend`, purpose login) and enters it (`/auth/verify`, purpose login): signed in, no password.
In production the code goes to the owner's inbox; reading it from the outbox here stands in for guessing it (see the
guessing budget measured in p6)."""

from probe_lib import FRONT, Browser, outbox_code, outbox_count

email = "audit-b3a-unverified@example.test"
attacker = Browser(FRONT, xff="198.51.100.66")
before = outbox_count(email, "login_code")
r = attacker.post("/api/auth/verify/resend", {"email": email, "purpose": "login"})
print("resend purpose=login with no password, no ticket:", r.status_code, r.json())
code = outbox_code(email, "login_code", after=before)
print("a login code was mailed:", code is not None)
r = attacker.post("/api/auth/verify", {"email": email, "code": code, "purpose": "login"})
print("verify purpose=login with the code only:", r.status_code, sorted(r.json().get("user", {}).keys()))
me = attacker.get("/api/auth/me")
print("GET /auth/me:", me.status_code, me.json().get("email"))
