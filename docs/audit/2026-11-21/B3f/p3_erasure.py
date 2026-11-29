"""P3: erasure completeness, end to end on the audit stack. Two synthetic learners are made through the real sign-up,
given a lesson, notes, a staff-typed credit reason, a testimonial and an approved sign-up reason, then erased from the
console. The whole database is dumped before and after and searched for the markers: any table that still holds one is
a trace. (Synthetic data only; the learners are made by this script and are not seeded personas.)"""

import re
import subprocess
import sys
import time

from lib import COMPOSE, ROOT, Session, persona_password, sh

PW = persona_password()
SUF = sys.argv[1] if len(sys.argv) > 1 else "a"
TARGET = f"audit-erase-target{SUF}@example.test"
PENDING = f"audit-erase-pending{SUF}@example.test"
MARKERS = {
    "email": "audit-erase-target",
    "pending email": "audit-erase-pending",
    "name": "ZZErase Target",
    "topic": "ZZERASETOPIC",
    "notes": "ZZERASENOTES",
    "credit reason": "ZZREASONADJUST",
    "approve reason": "ZZREASONAPPROVE",
    "testimonial": "ZZTESTIMONIAL",
    "pending name": "ZZPending Person",
}


def dump_hits() -> dict[str, dict[str, int]]:
    cmd = f"{COMPOSE} exec -T db sh -c 'pg_dump -U \"$POSTGRES_USER\" -d \"$POSTGRES_DB\" --data-only'"
    out = subprocess.run(cmd, shell=True, cwd=ROOT, capture_output=True, text=True, timeout=300).stdout
    table, hits = "?", {}
    for line in out.splitlines():
        m = re.match(r"COPY public\.(\w+) ", line)
        if m:
            table = m.group(1)
            continue
        for label, marker in MARKERS.items():
            if marker.lower() in line.lower():
                hits.setdefault(label, {}).setdefault(table, 0)
                hits[label][table] += 1
    return hits


def outbox_code(email: str) -> str:
    r = Session().http.get("/api/dev/outbox", params={"email": email}).json()
    return re.search(r"\b(\d{6})\b", r["messages"][0]["text"]).group(1)


def register(email: str, name: str) -> Session:
    s = Session()
    s.http.get("/api/auth/csrf")
    r = s.post("/api/auth/register", {"email": email, "password": PW, "name": name, "accept_terms": True})
    assert r.status_code in (200, 201, 202), (r.status_code, r.text[:200])
    return s


def main():
    staff = Session.persona("staff")
    # --- the target: real sign-up, profile, lesson ---
    t = register(TARGET, MARKERS["name"])
    time.sleep(1)
    v = t.post("/api/auth/verify", {"email": TARGET, "code": outbox_code(TARGET), "purpose": "signup"})
    print("target verified:", v.status_code)
    me = t.get("/api/auth/me").json()
    target_id = me["user"]["id"] if "user" in me else me["id"]
    pr = t.patch("/api/profile", {"notes": MARKERS["notes"], "goal": "exam"})
    print("profile patch:", pr.status_code, pr.text[:160] if pr.status_code != 200 else "")
    lesson = t.post("/api/lessons", {"topic": f"{MARKERS['topic']} photosynthesis", "entry": "self_rating", "self_rating": 4})
    print("lesson create:", lesson.status_code)
    # --- the pending person: registered, never verified, then approved by staff with a typed reason ---
    register(PENDING, MARKERS["pending name"])
    rows = staff.get("/api/console/signups", params={"q": f"audit-erase-pending{SUF}"}).json()["results"]
    pending_id = rows[0]["id"]
    appr = staff.post(f"/api/console/signups/{pending_id}/approve", {"reason": f"{MARKERS['approve reason']} phoned her mother 98765"})
    print("approve:", appr.status_code)
    approved_id = appr.json()["learner_id"]
    # --- staff-typed free text about the target, and a testimonial quoting them ---
    adj = staff.post(f"/api/console/learners/{target_id}/wallet/adjust", {"amount": 5, "reason": f"{MARKERS['credit reason']} Mr Target phoned on 98765 43210"})
    print("adjust:", adj.status_code)
    tm = staff.post("/api/console/testimonials", {"name": "ZZErase T.", "context": "Class 10", "quote": f"{MARKERS['testimonial']} loved it", "consent_confirmed": True, "is_published": True})
    print("testimonial:", tm.status_code)
    time.sleep(3)
    before = dump_hits()
    print("BEFORE hits:", {k: sorted(v) for k, v in before.items()})
    # --- the erasure ---
    print("preview:", {k: v for k, v in staff.get(f"/api/console/learners/{target_id}/erasure").json().items() if k not in ("learner",)})
    print("wrong email ->", staff.delete(f"/api/console/learners/{target_id}/erasure", {"confirm_email": "nobody@example.test"}).status_code)
    print("blank body ->", staff.delete(f"/api/console/learners/{target_id}/erasure", {}).status_code)
    r = staff.delete(f"/api/console/learners/{target_id}/erasure", {"confirm_email": TARGET.upper()})
    print("erase target:", r.status_code, r.json())
    r2 = staff.delete(f"/api/console/learners/{approved_id}/erasure", {"confirm_email": PENDING})
    print("erase approved:", r2.status_code)
    print("erase again ->", staff.delete(f"/api/console/learners/{target_id}/erasure", {"confirm_email": TARGET}).status_code)
    time.sleep(2)
    after = dump_hits()
    print("AFTER hits (marker -> tables still holding it):")
    for label in MARKERS:
        print(f"  {label:16} {after.get(label, 'none')}")
    print("target still signs in? ", Session().http.post("/api/auth/login", json={"email": TARGET, "password": PW}).status_code)
    print("old access cookie still works?", t.get("/api/auth/me").status_code)
    print(sh(f"{COMPOSE} exec -T db sh -c 'true'") or "")


if __name__ == "__main__":
    sys.exit(main())
