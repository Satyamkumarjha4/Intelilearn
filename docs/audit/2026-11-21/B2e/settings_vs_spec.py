"""B2e: compare the settings defaults a process gets with NO environment against the numbers the product brief and the
specs state (digest sections 3.13, 3.14, 3.15, 3.18 and the configuration inventory in section 5).

Run inside the backend container, with no .env:
    docker compose run --rm -T backend python /audit/settings_vs_spec.py   (or: python manage.py shell < this file)
Prints one line per check: OK / DIFF. Reads no secret (the secret key is compared with the dev constant by identity only).
"""

import os
import sys
from decimal import Decimal

sys.path.insert(0, "/app")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django  # noqa: E402

django.setup()
from django.conf import settings as s  # noqa: E402

rates = s.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]

CHECKS = [
    # (rule, what, actual, expected)
    ("AU-01", "AUTH_CODE_DIGITS", s.AUTH_CODE_DIGITS, 6),
    ("AU-01", "AUTH_CODE_TTL_MINUTES", s.AUTH_CODE_TTL_MINUTES, 10),
    ("AU-01", "AUTH_CODE_MAX_ATTEMPTS", s.AUTH_CODE_MAX_ATTEMPTS, 5),
    ("AU-02", "AUTH_LOCK_STRIKES", s.AUTH_LOCK_STRIKES, 3),
    ("AU-02", "AUTH_LOCK_MINUTES", s.AUTH_LOCK_MINUTES, 60),
    ("AU-03", "auth_code_cooldown", rates["auth_code_cooldown"], "1/min"),
    ("AU-03", "auth_code_send_email", rates["auth_code_send_email"], "5/hour"),
    ("AU-03", "auth_code_send_ip", rates["auth_code_send_ip"], "20/hour"),
    ("AU-03", "auth_code_check_email", rates["auth_code_check_email"], "15/hour"),
    ("AU-03", "auth_code_check_ip", rates["auth_code_check_ip"], "60/hour"),
    ("AU-04", "PENDING_SIGNUP_HOURS", s.PENDING_SIGNUP_HOURS, 24),
    ("AU-04", "SIGNUP_TICKET_MINUTES", s.SIGNUP_TICKET_MINUTES, 1440),
    ("AU-10", "JWT access minutes", int(s.SIMPLE_JWT["ACCESS_TOKEN_LIFETIME"].total_seconds() // 60), 30),
    ("AU-10", "JWT refresh days", s.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].days, 7),
    ("AU-10", "ROTATE_REFRESH_TOKENS", s.SIMPLE_JWT["ROTATE_REFRESH_TOKENS"], True),
    ("AU-10", "BLACKLIST_AFTER_ROTATION", s.SIMPLE_JWT["BLACKLIST_AFTER_ROTATION"], True),
    ("AU-11", "auth", rates["auth"], "20/min"),
    ("AU-11", "auth_account", rates["auth_account"], "10/min"),
    ("AU-11", "auth_refresh", rates["auth_refresh"], "60/min"),
    ("AU-11", "auth_oauth", rates["auth_oauth"], "30/min"),
    ("RL-01", "lesson_create", rates["lesson_create"], "30/hour"),
    ("RL-01", "test_attempt", rates["test_attempt"], "30/hour"),
    ("RL-01", "quiz_create", rates["quiz_create"], "30/hour"),
    ("RL-01", "topic_traits", rates["topic_traits"], "60/min"),
    ("RL-01", "topic_suggestions", rates["topic_suggestions"], "30/min"),
    ("RL-01", "credits_quote", rates["credits_quote"], "120/min"),
    ("RL-01", "credits_balance", rates["credits_balance"], "240/min"),
    ("RL-01", "payment_order", rates["payment_order"], "10/hour"),
    ("RL-01", "payment_status", rates["payment_status"], "60/min"),
    ("RL-01", "payment_webhook", rates["payment_webhook"], "600/min"),
    ("RL-01", "public_pages", rates["public_pages"], "60/min"),
    ("RL-01", "console", rates["console"], "120/min"),
    ("RT-01", "MAIL_LOG_RETENTION_DAYS", s.MAIL_LOG_RETENTION_DAYS, 30),
    ("RT-01", "CODE_LOG_RETENTION_DAYS", s.CODE_LOG_RETENTION_DAYS, 7),
    ("RT-01", "SIGNUP_RECORD_RETENTION_DAYS", s.SIGNUP_RECORD_RETENTION_DAYS, 30),
    ("RT-01", "AUTH_EVENT_RETENTION_DAYS", s.AUTH_EVENT_RETENTION_DAYS, 30),
    ("RT-01", "REJECTED_OUTPUT_RETENTION_DAYS", s.REJECTED_OUTPUT_RETENTION_DAYS, 14),
    ("RT-03", "ONBOARDING_SUGGESTION_TTL_S", s.ONBOARDING_SUGGESTION_TTL_S, 30 * 86400),
    ("RT-03", "TOPIC_TRAITS_TTL_S", s.TOPIC_TRAITS_TTL_S, 30 * 86400),
    ("RT-03", "IDEMPOTENCY_TTL_S (24 h)", s.IDEMPOTENCY_TTL_S, 86400),
    ("LS-05", "MEDIA_URL_TTL_S (6 h)", s.MEDIA_URL_TTL_S, 6 * 3600),
    ("LLM-06", "USD_INR_RATE", s.USD_INR_RATE, Decimal("90")),
    ("ST-10", "FLOW_RUN_LOCK_TTL_S", s.FLOW_RUN_LOCK_TTL_S, 600),
    ("4.4", "visibility_timeout = lock TTL", s.CELERY_BROKER_TRANSPORT_OPTIONS["visibility_timeout"], 600),
    ("4.4", "credits.tick every 3600 s", s.CELERY_BEAT_SCHEDULE["credits.tick"]["schedule"], 3600.0),
    ("4.4", "payments.reconcile every 300 s", s.CELERY_BEAT_SCHEDULE["payments.reconcile"]["schedule"], 300.0),
    ("4.4", "accounts.purge every 86400 s", s.CELERY_BEAT_SCHEDULE["accounts.purge"]["schedule"], 86400.0),
    ("DOC-01", "ACTION_GATE", s.ACTION_GATE, "credits.gate.CreditGate"),
    ("DOC-01", "ACTIVITY_SINK", s.ACTIVITY_SINK, "credits.activity.CreditsActivitySink"),
    ("5", "LLM_REASONING_BUDGETS", s.LLM_REASONING_BUDGETS, {"low": 2048, "medium": 8192, "high": 24576}),
    ("5", "CONSOLE_MONTHLY_BUDGET_USD", str(s.CONSOLE_MONTHLY_BUDGET_USD), "25"),
    ("5", "SSE_HEARTBEAT_S", s.SSE_HEARTBEAT_S, 15),
    ("5", "DEBUG default off", s.DEBUG, False),
    ("5", "AUTH_COOKIE_SECURE default", s.AUTH_COOKIE_SECURE, False),
    ("5", "TRUSTED_PROXY_COUNT (NUM_PROXIES)", s.REST_FRAMEWORK["NUM_PROXIES"], 1),
    ("5", "PAYMENT_DEFAULT_GATEWAY", s.PAYMENT_DEFAULT_GATEWAY, "stripe"),
    ("5", "PAYMENT_GATEWAYS_ENABLED (buying closed)", s.PAYMENT_GATEWAYS_ENABLED, []),
    ("5", "PAYMENTS_LIVE_MODE", s.PAYMENTS_LIVE_MODE, False),
    ("5", "PAYMENT_ALLOW_FAKE_GATEWAY", s.PAYMENT_ALLOW_FAKE_GATEWAY, False),
    ("5", "MAIL_ALLOW_OUTBOX", s.MAIL_ALLOW_OUTBOX, False),
    ("5", "AUTH_ALLOW_FAKE_PROVIDER", s.AUTH_ALLOW_FAKE_PROVIDER, False),
    ("5", "MEDIA_ALLOW_PRIVATE_HOSTS", s.MEDIA_ALLOW_PRIVATE_HOSTS, False),
    ("5", "LLM_TRACING", s.LLM_TRACING, "none"),
    ("5", "CONTACT_EMAIL", s.CONTACT_EMAIL, "satyamjha4@gmail.com"),
    ("5", "MAIL_BACKEND", s.MAIL_BACKEND, "console"),
    ("5", "TIME_ZONE", s.TIME_ZONE, "UTC"),
    ("5", "USE_TZ", s.USE_TZ, True),
]

bad = 0
for rule, what, actual, expected in CHECKS:
    ok = actual == expected
    bad += not ok
    print(f"{'OK  ' if ok else 'DIFF'} {rule:7} {what}: {actual!r}" + ("" if ok else f"  (spec: {expected!r})"))
print(f"{len(CHECKS) - bad} OK, {bad} DIFF")
