"""B2e: attribute each test that failed under the perturbed .env (run2) to the variable group that breaks it.

For each group: write a throwaway worktree .env with ONLY that group's (fake, non-default) values plus the network block,
run only the tests that failed in run 2, and record which still fail. No secret is real; nothing leaves the machine.
"""
import os, subprocess, sys, xml.etree.ElementTree as ET, json, pathlib

WT = "/home/satyamkumarjha/WebDev/socra-proof-B2e"
HERE = pathlib.Path(__file__).parent
BLOCK = """HTTP_PROXY=http://127.0.0.1:9
HTTPS_PROXY=http://127.0.0.1:9
ALL_PROXY=http://127.0.0.1:9
http_proxy=http://127.0.0.1:9
https_proxy=http://127.0.0.1:9
all_proxy=http://127.0.0.1:9
NO_PROXY=db-test,db,redis,localhost,127.0.0.1,fake-llm.lan,backend,frontend
no_proxy=db-test,db,redis,localhost,127.0.0.1,fake-llm.lan,backend,frontend
POSTGRES_PORT=5440
REDIS_PORT=6390
"""
GROUPS = {
 "A_AUTH_CODE_DIGITS": ["AUTH_CODE_DIGITS=7"],
 "B_code_and_signup_rules": ["AUTH_CODE_TTL_MINUTES=11","AUTH_CODE_MAX_ATTEMPTS=6","AUTH_LOCK_STRIKES=4","AUTH_LOCK_MINUTES=61","PENDING_SIGNUP_HOURS=25","SIGNUP_TICKET_MINUTES=1441"],
 "C_oauth_cookie_minutes": ["OAUTH_STATE_MINUTES=11","OAUTH_FINISH_MINUTES=16"],
 "D_code_send_check_rates": ["AUTH_CODE_SEND_EMAIL_RATE=6/hour","AUTH_CODE_SEND_IP_RATE=21/hour","AUTH_CODE_COOLDOWN_RATE=2/min","AUTH_CODE_CHECK_EMAIL_RATE=16/hour","AUTH_CODE_CHECK_IP_RATE=61/hour"],
 "E_other_throttle_rates": ["AUTH_THROTTLE_RATE=21/min","AUTH_ACCOUNT_THROTTLE_RATE=11/min","AUTH_REFRESH_THROTTLE_RATE=61/min","AUTH_OAUTH_RATE=31/min","PUBLIC_PAGES_THROTTLE_RATE=61/min","CONSOLE_THROTTLE_RATE=121/min","TOPIC_SUGGESTIONS_THROTTLE_RATE=31/min","LESSON_CREATE_THROTTLE_RATE=31/hour","TEST_ATTEMPT_THROTTLE_RATE=31/hour","QUIZ_CREATE_THROTTLE_RATE=31/hour","TOPIC_TRAITS_THROTTLE_RATE=61/min","CREDITS_QUOTE_THROTTLE_RATE=121/min","CREDITS_BALANCE_THROTTLE_RATE=241/min","PAYMENT_ORDER_THROTTLE_RATE=11/hour","PAYMENT_STATUS_THROTTLE_RATE=61/min","PAYMENT_WEBHOOK_THROTTLE_RATE=601/min"],
 "F_llm_reasoning_budgets": ["LLM_REASONING_BUDGET_LOW=2049","LLM_REASONING_BUDGET_MEDIUM=8193","LLM_REASONING_BUDGET_HIGH=24577"],
 "G_contact_and_mail": ["CONTACT_EMAIL=other@example.test","MAIL_FROM=Other <other@example.test>","MAIL_BACKEND=brevo","BREVO_API_KEY=fake-b2e-brevo","MAIL_ALLOW_OUTBOX=true","MAIL_TIMEOUT_S=11"],
 "H_retention_days": ["MAIL_LOG_RETENTION_DAYS=31","CODE_LOG_RETENTION_DAYS=8","SIGNUP_RECORD_RETENTION_DAYS=31","AUTH_EVENT_RETENTION_DAYS=31","REJECTED_OUTPUT_RETENTION_DAYS=15"],
 "I_console_budget_and_fx": ["CONSOLE_MONTHLY_BUDGET_USD=26","USD_INR_RATE=91"],
 "J_payments_flags": ["PAYMENT_GATEWAYS_ENABLED=stripe,razorpay","PAYMENT_DEFAULT_GATEWAY=razorpay","PAYMENT_ALLOW_FAKE_GATEWAY=true","PAYMENT_RETURN_BASE_URL=https://example.test/","STRIPE_SECRET_KEY=sk_test_b2efake","RAZORPAY_KEY_ID=rzp_test_b2efake","RAZORPAY_KEY_SECRET=b2efakesecret"],
 "K_action_gate_and_sink": ["ACTION_GATE=lessons.metering.OpenGate","ACTIVITY_SINK=lessons.activity.NullActivity"],
 "L_provider_keys_present": ["GEMINI_API_KEY=fake-b2e-gemini","GROQ_API_KEY=fake-b2e-groq","OPENAI_API_KEY=fake-b2e-openai","ANTHROPIC_API_KEY=fake-b2e-anthropic","GIPHY_API_KEY=fake-b2e-giphy"],
 "M_misc_runtime": ["DJANGO_SECRET_KEY=b2e-perturbed-secret-key-not-the-dev-one","DJANGO_DEBUG=true","AUTH_COOKIE_SECURE=true","TRUSTED_PROXY_COUNT=2","JWT_ACCESS_MINUTES=31","JWT_REFRESH_DAYS=8","AUTH_PROVIDERS_ENABLED=google","AUTH_ALLOW_FAKE_PROVIDER=true","AUTH_PUBLIC_BASE_URL=https://example.test","FRONTEND_PORT=3333","BACKEND_PORT=8333","MEDIA_URL_TTL_S=21601","SSE_HEARTBEAT_S=16","FLOW_RUN_LOCK_TTL_S=601","IDEMPOTENCY_TTL_S=86401","ONBOARDING_SUGGESTION_TTL_S=2592001","TOPIC_TRAITS_TTL_S=2592001","MEDIA_ALLOW_PRIVATE_HOSTS=true"],
}

def ids(junit):
    s = ET.parse(junit).getroot(); s = s if s.tag == "testsuite" else s.find("testsuite")
    out = []
    for tc in s.iter("testcase"):
        if tc.find("failure") is not None or tc.find("error") is not None:
            parts = tc.get("classname").split(".")
            i = next(k for k, p in enumerate(parts) if p.startswith("test_"))
            path = "/tests/" + "/".join(parts[: i + 1]) + ".py"
            out.append(path + "".join("::" + c for c in parts[i + 1 :]) + "::" + tc.get("name"))
    return out

def names(junit):
    s = ET.parse(junit).getroot(); s = s if s.tag == "testsuite" else s.find("testsuite")
    return [tc.get("name") for tc in s.iter("testcase") if tc.find("failure") is not None or tc.find("error") is not None]


failing = ids(HERE / "run2-junit.xml")
(HERE / "run2-failing-ids.txt").write_text("\n".join(failing) + "\n")
result = {}
only = sys.argv[1:] or list(GROUPS)
for g in only:
    pathlib.Path(WT, ".env").write_text("\n".join(GROUPS[g]) + "\n" + BLOCK)
    xml = f"/app/b2e-bisect-{g}.xml"
    cmd = ["docker", "compose", "-p", "socra-b2e", "run", "--rm", "-T", "-e", "POSTGRES_HOST=db-test", "backend",
           "pytest", "-p", "no:cacheprovider", "-c", "pyproject.toml", "-n", "4", "-q", "-m", "not live and not payments_live",
           f"--junitxml={xml}", *failing]
    env = {"HOME": os.environ["HOME"], "PATH": os.environ["PATH"], "REDIS_PORT": "6390", "POSTGRES_PORT": "5440"}
    subprocess.run(cmd, cwd=WT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    xmlpath = pathlib.Path(WT, "backend", f"b2e-bisect-{g}.xml")
    result[g] = names(xmlpath) if xmlpath.exists() else ["<no result>"]
    print(g, len(result[g]), flush=True)
    (HERE / "run2-bisect.json").write_text(json.dumps(result, indent=1))
