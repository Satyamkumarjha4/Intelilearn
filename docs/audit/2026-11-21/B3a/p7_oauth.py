"""P7: sign in with the stand-in provider (`fake`): the real start, state check, callback, linking policy and cookies.
Cases: the open-redirect `next` end to end; link to an owner-proved account; staff refused; unverified email refused;
take-over of an unverified account; a replayed/foreign state; the last step's cookie replayed."""

import json
from urllib.parse import parse_qs, urlsplit

from probe_lib import FRONT, Browser, persona


def dance(b, ident=None, next_value=None, tamper_state=False):
    params = {}
    if next_value is not None:
        params["next"] = next_value
    if ident is not None:
        params["fake"] = json.dumps(ident)
    r = b.get("/api/auth/oauth/fake/start", params=params)
    assert r.status_code == 302, r.status_code
    loc = urlsplit(r.headers["location"])
    q = loc.query
    if tamper_state:
        qs = parse_qs(q)
        q = f"code={qs['code'][0]}&state=forged"
    r = b.get(f"{loc.path}?{q}")
    return r


def where(r):
    return r.status_code, r.headers.get("location")


b = Browser(FRONT)
r = dance(b, next_value="/.//evil.com")
print("new person, next=/.//evil.com -> callback:", where(r))
r = dance(b, next_value="/%2e%2e//evil.com")
print("new person, next=/%2e%2e//evil.com -> callback:", where(r))

# an owner-proved (code) account: linked and signed in, by email
b = Browser(FRONT)
r = dance(b, {"subject": "b3a-g-1", "email": persona("new-learner"), "email_verified": True}, next_value="/.//evil.com")
print("proved account (code), Google identity with its email -> ", where(r),
      "session set:", "lc_access" in b.http.cookies)  # fmt: skip
me = b.get("/api/auth/me")
print("   /auth/me as:", me.status_code, me.json().get("email"))
g = b.get("/auth", params={"next": "//evil.com"})
print("   then the signed-in browser opens /auth?next=//evil.com (what the backend handed over):", where(g))
g = b.get("/auth?next=%2F.%2F%2Fevil.com")
print("   and /auth?next=/.//evil.com (the raw value):", where(g))

# alias of an existing account (+tag dropped for every domain): a Google identity named victim+x@domain
b = Browser(FRONT)
r = dance(b, {"subject": "b3a-g-2", "email": persona("hindi").replace("@", "+other@"), "email_verified": True})
me = b.get("/api/auth/me")
print("Google identity audit-hindi+other@ (an alias by our rule) ->", where(r), "signed in as:", me.json().get("email"))

# staff
b = Browser(FRONT)
print("staff address ->", where(dance(b, {"subject": "b3a-g-3", "email": persona("staff"), "email_verified": True})))
# unverified email at the provider
b = Browser(FRONT)
print("email_verified false ->", where(dance(b, {"subject": "b3a-g-4", "email": "audit-b3a-g4@example.test",
                                                  "email_verified": False})))  # fmt: skip
# forged state
b = Browser(FRONT)
print("forged state ->", where(dance(b, tamper_state=True)))
# no lc_oauth cookie at all (login CSRF: someone else's callback URL opened in this browser)
b1, b2 = Browser(FRONT), Browser(FRONT)
r = b1.get("/api/auth/oauth/fake/start", params={"fake": json.dumps({"subject": "b3a-g-5", "email": "audit-b3a-g5@example.test", "email_verified": True})})  # noqa: E501
loc = urlsplit(r.headers["location"])
print("callback URL opened in another browser (no lc_oauth) ->", where(b2.get(f"{loc.path}?{loc.query}")))

# take-over of an account nobody proved
b = Browser(FRONT)
r = dance(b, {"subject": "b3a-g-6", "email": "audit-b3a-takeover@example.test", "email_verified": True})
print("unverified (legacy) account -> ", where(r), "signed in as:", b.get("/api/auth/me").json().get("email"))

# the last step: finish, then replay the same lc_finish cookie in a fresh browser
b = Browser(FRONT)
r = dance(b, {"subject": "b3a-g-7", "email": "audit-b3a-g7@example.test", "email_verified": True, "name": "G Seven"})
finish = b.http.cookies.get("lc_finish")
r = b.post("/api/auth/oauth/finish", {"name": "G Seven", "accept_terms": True})
print("finish:", r.status_code, "balance:", b.get("/api/credits/balance").json().get("balance"))
c = Browser(FRONT)
c.http.cookies.set("lc_finish", finish, domain="127.0.0.1", path="/api/auth/oauth")
r = c.post("/api/auth/oauth/finish", {"name": "Someone", "accept_terms": True})
print("same lc_finish replayed in another browser after use:", r.status_code,
      "signed in as:", c.get("/api/auth/me").json().get("email"))  # fmt: skip
