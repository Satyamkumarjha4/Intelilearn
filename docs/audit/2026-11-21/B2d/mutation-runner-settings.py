import pathlib, subprocess, sys
APP = pathlib.Path("/app")
S = "config/settings.py"
M = [
 ("S01 code lives 60 min", S, 'env.int("AUTH_CODE_TTL_MINUTES", default=10)', 'env.int("AUTH_CODE_TTL_MINUTES", default=60)'),
 ("S02 50 tries per code", S, 'env.int("AUTH_CODE_MAX_ATTEMPTS", default=5)', 'env.int("AUTH_CODE_MAX_ATTEMPTS", default=50)'),
 ("S03 lock after 30 dead codes", S, 'env.int("AUTH_LOCK_STRIKES", default=3)', 'env.int("AUTH_LOCK_STRIKES", default=30)'),
 ("S04 lock window 600 min", S, 'env.int("AUTH_LOCK_MINUTES", default=60)', 'env.int("AUTH_LOCK_MINUTES", default=600)'),
 ("S05 pending sign-up lives 240 h", S, 'env.int("PENDING_SIGNUP_HOURS", default=24)', 'env.int("PENDING_SIGNUP_HOURS", default=240)'),
 ("S06 ticket lives 240 h", S, 'env.int("SIGNUP_TICKET_MINUTES", default=60 * 24)', 'env.int("SIGNUP_TICKET_MINUTES", default=60 * 240)'),
 ("S07 send per email 500/h", S, '"AUTH_CODE_SEND_EMAIL_RATE", default="5/hour"', '"AUTH_CODE_SEND_EMAIL_RATE", default="500/hour"'),
 ("S08 send per address 2000/h", S, '"AUTH_CODE_SEND_IP_RATE", default="20/hour"', '"AUTH_CODE_SEND_IP_RATE", default="2000/hour"'),
 ("S09 cooldown 100/min", S, '"AUTH_CODE_COOLDOWN_RATE", default="1/min"', '"AUTH_CODE_COOLDOWN_RATE", default="100/min"'),
 ("S10 check per email 1500/h", S, '"AUTH_CODE_CHECK_EMAIL_RATE", default="15/hour"', '"AUTH_CODE_CHECK_EMAIL_RATE", default="1500/hour"'),
 ("S11 check per address 6000/h", S, '"AUTH_CODE_CHECK_IP_RATE", default="60/hour"', '"AUTH_CODE_CHECK_IP_RATE", default="6000/hour"'),
 ("S12 auth per address 2000/min", S, 'env("AUTH_THROTTLE_RATE", default="20/min")', 'env("AUTH_THROTTLE_RATE", default="2000/min")'),
 ("S13 login per email 1000/min", S, 'env("AUTH_ACCOUNT_THROTTLE_RATE", default="10/min")', 'env("AUTH_ACCOUNT_THROTTLE_RATE", default="1000/min")'),
 ("S14 refresh 6000/min", S, 'env("AUTH_REFRESH_THROTTLE_RATE", default="60/min")', 'env("AUTH_REFRESH_THROTTLE_RATE", default="6000/min")'),
 ("S15 oauth 3000/min", S, '"AUTH_OAUTH_RATE", default="30/min"', '"AUTH_OAUTH_RATE", default="3000/min"'),
 ("S16 access token 300 min", S, 'env.int("JWT_ACCESS_MINUTES", default=30)', 'env.int("JWT_ACCESS_MINUTES", default=300)'),
 ("S17 refresh token 70 days", S, 'env.int("JWT_REFRESH_DAYS", default=7)', 'env.int("JWT_REFRESH_DAYS", default=70)'),
 ("S18 code has 4 digits", S, 'env.int("AUTH_CODE_DIGITS", default=6)', 'env.int("AUTH_CODE_DIGITS", default=4)'),
 ("S19 mail log kept 300 days", S, 'env.int("MAIL_LOG_RETENTION_DAYS", default=30)', 'env.int("MAIL_LOG_RETENTION_DAYS", default=300)'),
 ("S20 signup records kept 300 days", S, 'env.int("SIGNUP_RECORD_RETENTION_DAYS", default=30)', 'env.int("SIGNUP_RECORD_RETENTION_DAYS", default=300)'),
 ("S21 auth events kept 300 days", S, '"AUTH_EVENT_RETENTION_DAYS", default=30', '"AUTH_EVENT_RETENTION_DAYS", default=300'),
 ("S22 spent codes kept 70 days", S, 'env.int("CODE_LOG_RETENTION_DAYS", default=7)', 'env.int("CODE_LOG_RETENTION_DAYS", default=70)'),
 ("S23 lock window mapped from code ttl", "accounts/verification/config.py", "lock_window=timedelta(minutes=settings.AUTH_LOCK_MINUTES)", "lock_window=timedelta(minutes=settings.AUTH_CODE_TTL_MINUTES)"),
 ("S24 ticket ttl mapped from pending hours", "accounts/verification/config.py", "ticket_ttl=timedelta(minutes=settings.SIGNUP_TICKET_MINUTES)", "ticket_ttl=timedelta(minutes=settings.PENDING_SIGNUP_HOURS)"),
 ("S25 oauth state 100 min", S, 'env.int("OAUTH_STATE_MINUTES", default=10)', 'env.int("OAUTH_STATE_MINUTES", default=100)'),
 ("S26 min password length validator dropped", S, '    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},\n', ''),
 ("S27 common password validator dropped", S, '    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},\n', ''),
]
for name, rel, old, new in M:
    path = APP / rel
    src = path.read_text()
    if src.count(old) != 1:
        print((name, "SKIP: pattern count %d" % src.count(old)), flush=True); continue
    path.write_text(src.replace(old, new))
    try:
        r = subprocess.run(["pytest", "-c", "pyproject.toml", "/tests/accounts", "/tests/config", "-x", "-q", "-n", "4", "--reuse-db", "-p", "no:cacheprovider",
                            "--ignore=/tests/accounts/test_b2d_proofs.py"], capture_output=True, text=True, cwd="/app")
        first = next((l for l in r.stdout.strip().splitlines() if l.startswith("FAILED") or l.startswith("ERROR")), "")
        print((name, "CAUGHT" if r.returncode != 0 else "SURVIVED", first[:150]), flush=True)
    finally:
        path.write_text(src)
