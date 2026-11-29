"""P1: the 404 contract on every console route, for four callers, plus a staff GET on every read route.

Callers: anonymous; a junk Bearer token; a signed-in learner (cookie + CSRF header); a signed-in learner whose unsafe
request has no CSRF header. Expected by the brief: 404 for all (B2f-007 says the last two differ)."""

import collections
import sys

from lib import ZERO, Session

U = ZERO
ROUTES = [
    ("GET", "overview"), ("GET", "usage"), ("GET", "usage/export.csv"), ("GET", "runs"), ("GET", f"runs/{U}"),
    ("POST", f"runs/{U}/retry"), ("POST", f"runs/{U}/cancel"), ("GET", "providers"), ("PATCH", "providers/gemini"),
    ("GET", "models"), ("POST", "models"), ("PATCH", "models/1"), ("DELETE", "models/1"), ("POST", "models/1/probe"),
    ("GET", "nodes"), ("PUT", "nodes/lesson.plan"), ("GET", "profiles"), ("POST", "profiles/default/preview"),
    ("GET", "flow-settings"), ("PATCH", "flow-settings"), ("GET", "learners"), ("GET", f"learners/{U}/wallet"),
    ("PATCH", f"learners/{U}/wallet"), ("POST", f"learners/{U}/wallet/adjust"), ("GET", f"learners/{U}/erasure"),
    ("DELETE", f"learners/{U}/erasure"), ("GET", f"learners/{U}/verification"),
    ("POST", f"learners/{U}/verification/resend"), ("POST", f"learners/{U}/verification/unlock"),
    ("POST", f"learners/{U}/verification/mark-verified"), ("GET", "signups"), ("POST", f"signups/{U}/resend"),
    ("POST", f"signups/{U}/unlock"), ("POST", f"signups/{U}/approve"), ("GET", "abuse"), ("GET", "auth-settings"),
    ("PUT", "auth-settings"), ("GET", "credits"), ("PATCH", "credits/prices/lesson.plan"),
    ("PATCH", "credits/plans/weekly-pro"), ("PATCH", "credits/settings"), ("GET", "payments"),
    ("GET", "payments/shortfalls"), ("POST", f"payments/{U}/refund"), ("POST", "refunds/1/mark-failed"),
    ("GET", "revenue"), ("GET", "testimonials"), ("POST", "testimonials"), ("POST", "testimonials/reorder"),
    ("PATCH", "testimonials/1"), ("DELETE", "testimonials/1"), ("GET", "audit"),
    # wrong verbs and look-alike paths: they must not tell a learner anything either
    ("DELETE", "overview"), ("OPTIONS", "overview"), ("HEAD", "overview"), ("GET", ""), ("GET", "nope"),
    ("GET", "learners/not-a-uuid/wallet"),
]
BODY = {"POST": {}, "PATCH": {}, "PUT": {}, "DELETE": {}}


def main():
    anon, junk = Session(), Session()
    learner, learner_nocsrf = Session.persona("new-learner"), Session.persona("new-learner")
    staff = Session.persona("staff")
    callers = {
        "anon": lambda m, p: anon.request(m, p, BODY.get(m), csrf=False),
        "junk-bearer": lambda m, p: junk.request(m, p, BODY.get(m), csrf=False, headers={"Authorization": "Bearer x.y.z"}),
        "learner+csrf": lambda m, p: learner.request(m, p, BODY.get(m)),
        "learner-no-csrf": lambda m, p: learner_nocsrf.request(m, p, BODY.get(m), csrf=False),
    }
    for name, call in callers.items():
        seen, odd = collections.Counter(), []
        for method, path in ROUTES:
            full = f"/api/console/{path}"
            code = call(method, full).status_code
            seen[code] += 1
            if code != 404:
                odd.append(f"{method} {path or '/'} -> {code}")
        print(f"{name:16} {dict(seen)}")
        for line in odd[:14]:
            print(f"    not 404: {line}")
        if len(odd) > 14:
            print(f"    ... and {len(odd) - 14} more")
    # a bearer token of a real learner (not just junk): the header path has no CSRF check
    # staff: every read route answers 200 (writes are covered by the other probes)
    bad = []
    for method, path in ROUTES:
        if method == "GET" and "not-a-uuid" not in path and path not in ("", "nope") and ZERO not in path:
            r = staff.get(f"/api/console/{path}")
            if r.status_code != 200:
                bad.append(f"GET {path} -> {r.status_code}")
    print("staff GET on list/read routes not 200:", bad or "none")
    # wrong verb as staff is a 405, as a learner a 404 (the learner learns nothing)
    print("staff DELETE /overview ->", staff.delete("/api/console/overview").status_code)
    print("staff GET /api/console/ (index) ->", staff.get("/api/console/").status_code)
    print("Cache-Control on a 404 for a learner:", learner.get("/api/console/overview").headers.get("cache-control"))
    print("Cache-Control on a staff 200:", staff.get("/api/console/overview").headers.get("cache-control"))
    print("Server/X-Powered-By on 404:", learner.get("/api/console/overview").headers.get("server"))


if __name__ == "__main__":
    sys.exit(main())
