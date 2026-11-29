"""P7: mass assignment on the console's writes, the provider key variable, resend spam, and the console throttle."""
import sys, time
sys.path.insert(0, ".")
from lib import Session, django, sql

staff = Session.persona("staff")
fl = sql("select id from accounts_user where email='audit-f-wallet@example.test';")
print("--- fields a client must not be able to set")
tries = [
    ("PATCH", "/api/console/providers/fake", {"api_key_env": "DJANGO_SECRET_KEY"}),
    ("PATCH", "/api/console/providers/fake", {"kind": "groq"}),
    ("PATCH", "/api/console/models/1", {"provider": "fake", "id": 99}),
    ("PATCH", "/api/console/models/1", {"default_params": {"api_key": "x"}}),
    ("PATCH", "/api/console/models/1", {"default_params": {"base_url": "http://127.0.0.1:9999"}}),
    ("PATCH", "/api/console/models/1", {"default_params": {"model_kwargs": {"extra_headers": {"x": "y"}}}}),
    ("PATCH", f"/api/console/learners/{fl}/wallet", {"credits_exempt": True, "balance": 999999, "user": fl, "is_staff": True}),
    ("PATCH", "/api/console/testimonials/1", {"is_sample": True, "position": 0, "id": 99, "created_at": "2001-01-01T00:00:00Z"}),
    ("PATCH", "/api/console/credits/plans/weekly-pro", {"key": "x", "id": 5}),
    ("PATCH", "/api/console/credits/settings", {"id": 77}),
]
for method, path, body in tries:
    r = staff.request(method, path, body)
    print(f"{method} {path.replace('/api/console/', '')[:42]:42} {str(body)[:70]:70} -> {r.status_code} {str(r.json())[:90] if r.status_code >= 400 else ''}")
print("wallet after mass-assign attempt: exempt/balance/is_staff of learner:", sql(f"select w.credits_exempt, u.is_staff from credits_wallet w join accounts_user u on u.id=w.user_id where u.id='{fl}';"))
staff.patch(f"/api/console/learners/{fl}/wallet", {"credits_exempt": False})
node = staff.get("/api/console/nodes").json()["phases"][0]["nodes"][0]
body = {k: node[k] for k in ("enabled", "reasoning_effort", "max_attempts", "max_tool_steps", "timeout_s", "params_override")}
body["bindings"] = [{"model": b["model"], "enabled": b["enabled"], "max_retries": b["max_retries"], "overrides": {"params": {"base_url": "http://127.0.0.1:9999"}, "reasoning_effort": ""}, "max_output_tokens": None, "timeout_s": None, "structured_mode": "", "fall_through_on": []} for b in node["bindings"]]
r = staff.put(f"/api/console/nodes/{node['key']}", body)
print("PUT node binding overrides.params.base_url ->", r.status_code, str(r.json())[:160])

print("--- verification resend: is the learner-facing send cooldown applied?")
django(f"from accounts.models import User; User.objects.filter(pk='{fl}').update(email_verified_at=None, email_verification_source='')")
before = int(sql("select count(*) from accounts_outboundmail where to_email='audit-f-wallet@example.test';"))
codes = [staff.post(f"/api/console/learners/{fl}/verification/resend").status_code for _ in range(8)]
after = int(sql("select count(*) from accounts_outboundmail where to_email='audit-f-wallet@example.test';"))
print("8 quick resends ->", codes, "| mails queued:", after - before)
django(f"from accounts.models import User; from django.utils import timezone; User.objects.filter(pk='{fl}').update(email_verified_at=timezone.now(), email_verification_source='code')")

print("--- throttle: 130 reads in a row as staff (limit 120/min), then a learner's 130 console calls")
time.sleep(61)
codes = [staff.get("/api/console/audit?page_size=1").status_code for _ in range(130)]
print("staff:", {c: codes.count(c) for c in sorted(set(codes))}, "first 429 at request", codes.index(429) + 1 if 429 in codes else None)
r = staff.get("/api/console/audit?page_size=1")
print("429 body:", r.status_code, r.headers.get("retry-after"), r.text[:100])
l = Session.persona("new-learner")
codes = [l.get("/api/console/overview").status_code for _ in range(200)]
print("learner 200 console calls:", {c: codes.count(c) for c in sorted(set(codes))})
