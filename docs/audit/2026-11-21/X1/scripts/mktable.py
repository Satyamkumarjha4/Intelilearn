import json, re, pathlib
S = pathlib.Path("/tmp/claude-1000/-home-satyamkumarjha-WebDev-Lesson-Crafter/0973348b-e72a-4b6d-8455-32212d5fc98f/scratchpad")
spec = json.load(open(S / "spec_ops.json"))
scope = json.load(open(S / "scope_ops.json"))
norm = lambda p: re.sub(r"\{[^}]*\}", "{}", p)
specn = {k.split(" ", 1)[0] + " " + norm(k.split(" ", 1)[1]): (k, v) for k, v in spec.items()}

# ---- error-handling shorthands (what the FE does with a failure of that call)
AUTH = "E-AUTH"
NEWL = "E-NEW"
RAW = "E-RAW"
SILENT = "E-SILENT"
QUIZ = "E-QUIZ"
ATT = "E-ATT"
CON = "E-CON"
LOADERR = "E-LOAD"
PAY = "E-PAY"

# key -> (request fields sent, response TS type read, errors handled, verdict)
M = {
 "GET /api/auth/csrf": ("-", "(none; sets `csrftoken` cookie, 204)", "ignored", "OK"),
 "POST /api/auth/register": ("email, password, name, accept_terms, timezone?, captcha_token?", "(none; 202 `{status}` unread)", AUTH, "OK"),
 "POST /api/auth/verify": ("email, code, purpose", "`{user: User}`", AUTH, "OK"),
 "POST /api/auth/verify/resend": ("email, purpose, captcha_token?", "(none)", AUTH + "; 429 starts the resend clock", "OK"),
 "POST /api/auth/password/forgot": ("email, captcha_token?", "(none)", AUTH, "OK"),
 "POST /api/auth/password/reset": ("email, code, new_password", "`{user: User}`", AUTH + "; fields.new_password", "OK"),
 "GET /api/auth/providers": ("-", "`{providers: SignInProvider[]}` (cleaned)", "any failure = no buttons", "OK"),
 "GET /api/auth/captcha": ("-", "`CaptchaConfig` (parsed defensively)", "any failure = 'off'", "OK"),
 "GET /api/auth/oauth/finish": ("-", "`{email, name}`", "raw detail; `finish_expired` redirect handled in page", "OK (404 body has code `error`, not `not_found`: X1-011)"),
 "POST /api/auth/oauth/finish": ("name, accept_terms, timezone?", "`{user: User}`", "finish_expired, fields", "OK"),
 "POST /api/auth/login": ("email, password", "`{user: User}`", AUTH, "OK"),
 "POST /api/auth/refresh": ("- (X-CSRFToken only)", "ok flag only", "false = the 401 is thrown to the caller; `session_expired` never read (F2a-004)", "OK"),
 "POST /api/auth/logout": ("-", "(204)", "ignored", "OK"),
 "GET /api/auth/me": ("-", "`User`", "401 = signed out; any other failure also = signed out (F2a-008)", "OK"),
 "GET /api/profile": ("-", "`Profile`", LOADERR, "OK"),
 "PUT /api/profile": ("name?, education_level, grade_or_year, field_of_study, learning_preference, goal, preferred_language, notes, timezone?", "`Profile`", "timezone_locked (+`locked_until`), fields, raw detail", "OK"),
 "GET /api/profile/options": ("-", "`Record<string, ApiChoice[]>`", "falls back to built-in lists", "OK"),
 "POST /api/onboarding/topic-suggestions": ("education_level, goal, preferred_language, grade_or_year, field_of_study, page", "`SuggestionPage` (read defensively; `title_en`, `source` unread)", "falls back to catalogue text", "OK"),
 "GET /api/public/pricing": ("-", "`PublicPricing` (runtime-checked)", "null = no number shown", "OK"),
 "GET /api/public/testimonials": ("-", "`PublicTestimonial[]` (cleaned)", "empty = maker's note", "OK"),
 "GET /api/lessons": ("q?, stage? (comma list), cursor?, page_size?", "`Page<LessonSummary>`", LOADERR, "OK (OpenAPI rejects `followup_level: ''`: X1-006)"),
 "POST /api/lessons": ("topic, user_context, entry?, self_rating?, intent?, sheets?, origin?, recommended_from?{attempt_id, topic}; NO Idempotency-Key", "`{lesson_id, run_id}`", NEWL, "OK on shape; duplicate on retry/second tab: X1-003"),
 "GET /api/lessons/{}": ("-", "`LessonDetail`", LOADERR + "; polled every 4 s", "OK (OpenAPI rejects `route/level_source/followup_level: ''`, `assessment` untyped: X1-006)"),
 "DELETE /api/lessons/{}": ("-", "(204)", RAW, "OK"),
 "POST /api/lessons/{}/retry": ("-", "`{run_id}`", RAW + "; 402 toast (global)", "OK"),
 "POST /api/lessons/{}/followups": ("level", "`{lesson_id, run_id}`", "already_exists (+`lesson_id`) opens it; 429; llm_not_configured; wrong_stage; 402/403 text; NO Idempotency-Key", "OK (key unused: X1-003)"),
 "GET /api/lessons/{}/quizzes/{}": ("-", "`QuizForLearner`", "already_attempted, raw detail", "OK"),
 "POST /api/lessons/{}/quizzes/{}/attempt": ("answers {id: index | 'dont_know'}", "`{result: QuizResultSummary, run_id}`", "already_attempted; 402/403 text; raw detail", "OK"),
 "GET /api/lessons/{}/quizzes/{}/review": ("-", "`QuizReview`", RAW, "OK (extra `result.by_concept`, `per_question`, `consistent`, `highest_band_fully_correct` unread)"),
 "POST /api/lessons/{}/choice": ("choice", "`{run_id}`", "any 409 = 'choice already made'; 402/403 text", "OK (message promises a reload that never happens: F2b-010)"),
 "GET /api/lessons/{}/materials": ("-", "`MaterialSummary[]`", RAW, "OK"),
 "POST /api/lessons/{}/materials": ("kind | kinds[]; NO Idempotency-Key", "`{run_id}`", "already_exists (+`kinds`), 402/403 text, raw detail (run_in_progress text is learner-ready)", "OK (key unused: X1-003)"),
 "GET /api/lessons/{}/materials/{}": ("reveal[]? (practice sheet only)", "`StudyMaterial<T>`", RAW, "OK"),
 "POST /api/lessons/{}/materials/practice_sheet/grade": ("answers", "`PracticeGrade`", RAW, "OK (legacy; no live data to compare)"),
 "GET /api/lessons/{}/document": ("-", "`LessonDocument`", RAW, "OK (extra `data.title/topic/level/pages/final_test` read by the sandbox, typed loosely)"),
 "POST /api/lessons/{}/repair": ("error{message, stack?, page?}, code_version", "`{run_id}`", "repair_limit_reached, stale_code_version; else raw", "OK"),
 "GET /api/lessons/{}/versions": ("-", "`LessonVersion[]`", RAW, "OK"),
 "POST /api/lessons/{}/versions/{}/restore": ("-", "`{code_version}`", RAW, "OK"),
 "GET /api/lessons/{}/test": ("-", "`LearnerTest`", ATT, "OK"),
 "GET /api/lessons/{}/test/attempts": ("-", "`AttemptHistory`", RAW, "OK"),
 "POST /api/lessons/{}/test/attempts": ("-", "`AttemptStarted` (201 attempt 1, 200 open, 202 retake)", "E-NEW (402/429 part); " + ATT, "OK (server dedupes: 3 parallel starts = 1 attempt, 2 credits)"),
 "GET /api/lessons/{}/test/attempts/{}": ("-", "`TestSubmission`", RAW, "OK"),
 "PUT /api/lessons/{}/test/attempts/{}/answers/{}": ("answer (index | indices | text | null)", "`AnswerSaved`", ATT, "OK on shape; server stores any value for any question (X1-008)"),
 "POST /api/lessons/{}/test/attempts/{}/submit": ("answers? (last card)", "`AttemptSubmitted`", ATT, "OK on shape; numerical text read by the backend as 'first number' (X1-001)"),
 "POST /api/lessons/{}/test/attempts/{}/regrade": ("-", "`{run_id}`", RAW, "OK"),
 "GET /api/runs/{}/events": ("EventSource, no headers", "`RunEvent` (snapshot, node, model, warning, awaiting_input, done, error, cancelled)", "terminal event closes the stream; readyState CLOSED = synthetic `error {code: connection}`", "OK on shapes (`model` events carry extra `attempt`/`fallback_index`); not in OpenAPI; SSE behind Next unverified: X1-012"),
 "POST /api/runs/{}/cancel": ("-", "(void) but the reply is `202` with an EMPTY body", "RAW; run_ended handled only in attempt-flow", "MISMATCH: X1-002 (`response.json()` of an empty 202 throws)"),
 "GET /api/quick-quizzes": ("cursor?", "`Page<QuizSummary>`", LOADERR, "OK"),
 "POST /api/quick-quizzes": ("source{type, topic|lesson_ids}, num_questions, types[], level{mode, rating?}; NO Idempotency-Key", "`{quiz_id, run_id}`", QUIZ + "; stale hidden kinds are refused with no way to untick (F2c-007)", "OK on shape; duplicates: X1-003"),
 "POST /api/quick-quizzes/topic-traits": ("topic", "`TopicTraits`", "never fails per docs; fallback = every kind", "OK"),
 "GET /api/quick-quizzes/{}": ("-", "`QuizDetail`", RAW, "OK"),
 "DELETE /api/quick-quizzes/{}": ("-", "(204)", RAW, "OK"),
 "GET /api/quick-quizzes/{}/calibration": ("-", "`Calibration`", "409 calibration_over/not_current via the walk's generic 409 handler", "OK"),
 "POST /api/quick-quizzes/{}/calibration/answer": ("question_id, answer (index | null)", "`Calibration`", "409 -> reload the walk; else raw", "OK"),
 "GET /api/quick-quizzes/{}/attempts": ("-", "`AttemptHistory`", RAW, "OK"),
 "POST /api/quick-quizzes/{}/attempts": ("- (retake); NO Idempotency-Key", "`AttemptStarted`", "E-QUIZ (402/429 part); source_missing", "OK (server dedupes)"),
 "GET /api/quick-quizzes/{}/attempts/{}": ("-", "`QuizAttempt`", RAW, "OK"),
 "PUT /api/quick-quizzes/{}/attempts/{}/answers/{}": ("answer", "`AnswerSaved`", ATT, "OK"),
 "POST /api/quick-quizzes/{}/attempts/{}/submit": ("answers?", "`QuizSubmitted`", ATT, "OK"),
 "POST /api/quick-quizzes/{}/attempts/{}/regrade": ("-", "`{run_id}`", RAW, "OK"),
 "POST /api/quick-quizzes/{}/create-lesson": ("attempt_id; NO Idempotency-Key", "`{lesson_id, run_id}`", "QuizMessages.createLesson: 402/403, 429, else raw detail", "OK (key unused: X1-003)"),
 "GET /api/credits/wallet": ("-", "`Wallet`", LOADERR, "OK"),
 "GET /api/credits/balance": ("-", "`Balance`", SILENT + "; 240/min limit vs 60 s poll", "OK"),
 "GET /api/credits/notices": ("-", "`{notices: Notice[]}`", SILENT, "OK"),
 "GET /api/credits/retry-quote": ("lesson", "`Quote`", "cost label hides on failure", "OK (a wrong-user id answers `code: error` + Django text: X1-011)"),
 "POST /api/credits/quote": ("action, size{...hints}", "`Quote`", "cost label hides on failure", "OK (all 18 FE asks priced, X1 probe `b5`)"),
 "GET /api/credits/transactions": ("cursor?", "`Page<Transaction>`", LOADERR, "OK"),
 "GET /api/credits/streak": ("-", "`Streak`", LOADERR, "OK"),
 "POST /api/credits/streak/repair": ("-", "`Repaired`", "402 (message + Buy), nothing_to_repair, repair_limit", "OK"),
 "GET /api/credits/plans": ("-", "`Plans`", LOADERR, "OK"),
 "GET /api/payments/gateways": ("-", "`Gateways`", LOADERR, "OK"),
 "POST /api/payments/orders": ("plan, quantity?, credits?, gateway?; Idempotency-Key (UUID, kept per request body)", "`CreatedOrder` (`Order` + `checkout`)", PAY, "OK"),
 "GET /api/payments/orders/{}": ("-", "`Order`", "404 = 'missing'; polls 2 s then 6 s (limit 60/min)", "OK (a non-UUID id answers an HTML 404)"),
 "GET /api/payments/orders": ("-", "`Order[]` via `{orders}`", "NOT CALLED (`PaymentsApi.orders` is dead)", "unused"),
}
CONSOLE_NOTE = {
 "GET /api/console/overview": ("range?", "`ConsoleOverview`"), "GET /api/console/usage": ("range, start, end, provider, model, node, outcome", "`ConsoleUsage`"),
 "GET /api/console/usage/export.csv": ("same filters (a link, not an API call)", "CSV download (`text/csv`, attachment)"),
 "GET /api/console/runs": ("status[], graph[], q, cursor, page_size", "`Page<RunRow>`"), "GET /api/console/runs/{}": ("-", "`RunDetail`"),
 "POST /api/console/runs/{}/retry": ("-", "`{run_id, lesson_id}`"), "POST /api/console/runs/{}/cancel": ("-", "`{id, status}`"),
 "GET /api/console/providers": ("cursor, page_size", "`Page<ConsoleProvider>`"), "PATCH /api/console/providers/{}": ("rpm_limit?, base_url?, enabled?", "`ConsoleProvider`"),
 "GET /api/console/models": ("cursor, page_size", "`Page<ConsoleModel>`"), "POST /api/console/models": ("`NewModel` (provider, name, ...)", "`ConsoleModel`"),
 "PATCH /api/console/models/{}": ("`ModelChanges`", "`ConsoleModel`"), "DELETE /api/console/models/{}": ("-", "(204) or 409 `model_in_use` + `nodes[]`"),
 "POST /api/console/models/{}/probe": ("-", "`ProbeResult` (always 200)"), "GET /api/console/nodes": ("-", "`ConsoleRouting`"),
 "PUT /api/console/nodes/{}": ("`NodeRoutingInput`", "`NodeRouting`"), "GET /api/console/profiles": ("-", "`RoutingProfile[]`"),
 "POST /api/console/profiles/{}/preview": ("-", "`ProfilePreview` (70 KB)"), "GET /api/console/flow-settings": ("-", "`ConsoleFlowSettings`"),
 "PATCH /api/console/flow-settings": ("changed fields only", "`ConsoleFlowSettings`"), "GET /api/console/learners": ("q, verification, cursor, page_size", "`LearnerPage`"),
 "GET /api/console/audit": ("cursor, page_size", "`Page<AuditEntry>`"), "GET /api/console/testimonials": ("-", "`TestimonialList`"),
 "POST /api/console/testimonials": ("`TestimonialInput`", "`ConsoleTestimonial`"), "PATCH /api/console/testimonials/{}": ("`Partial<TestimonialInput>`", "`ConsoleTestimonial`"),
 "DELETE /api/console/testimonials/{}": ("-", "(204)"), "POST /api/console/testimonials/reorder": ("ids[]", "`TestimonialList`"),
 "GET /api/console/credits": ("-", "`CreditsConfig`"), "PATCH /api/console/credits/prices/{}": ("credits, label?", "`ConsolePrice`"),
 "PATCH /api/console/credits/plans/{}": ("`Partial<ConsolePlan>`", "`ConsolePlan`"), "PATCH /api/console/credits/settings": ("`Partial<Record<string, number>>`", "`ConsoleCreditSettings`"),
 "GET /api/console/learners/{}/wallet": ("-", "`WalletPanel`"), "POST /api/console/learners/{}/wallet/adjust": ("amount, reason, token (UUID)", "`WalletPanel`"),
 "PATCH /api/console/learners/{}/wallet": ("credits_exempt", "`WalletPanel`"), "GET /api/console/learners/{}/erasure": ("-", "`ErasurePreview`"),
 "DELETE /api/console/learners/{}/erasure": ("confirm_email", "`ErasureResult` / 409 cannot_erase_self, staff_account, already_erased"),
 "GET /api/console/payments": ("status, gateway, q, cursor, page_size", "`PaymentPage`"), "GET /api/console/payments/shortfalls": ("-", "`Shortfall[]`"),
 "POST /api/console/payments/{}/refund": ("token (UUID), amount? (rupees as text)", "`RefundResult`"), "POST /api/console/refunds/{}/mark-failed": ("-", "`RefundRow`"),
 "GET /api/console/revenue": ("range, start, end", "`Revenue`"), "GET /api/console/learners/{}/verification": ("-", "`VerificationPanel`"),
 "POST /api/console/learners/{}/verification/resend": ("-", "`VerificationPanel`"), "POST /api/console/learners/{}/verification/unlock": ("-", "`VerificationPanel`"),
 "POST /api/console/learners/{}/verification/mark-verified": ("reason (>= 10 chars)", "`VerificationPanel`"), "GET /api/console/signups": ("q, cursor, page_size", "`PendingSignupPage`"),
 "POST /api/console/signups/{}/resend": ("-", "`SignupActionResult`"), "POST /api/console/signups/{}/unlock": ("-", "`SignupActionResult`"),
 "POST /api/console/signups/{}/approve": ("reason", "`SignupApproved`"), "GET /api/console/abuse": ("-", "`AbuseReport`"),
 "GET /api/console/auth-settings": ("-", "`ChallengeState`"), "PUT /api/console/auth-settings": ("captcha_enabled", "`ChallengeState` / 409 captcha_not_configured"),
}
for k, (rq, ts) in CONSOLE_NOTE.items():
    v = "OK"
    if k == "GET /api/console/learners" or k == "GET /api/console/payments":
        v = "OK (OpenAPI documents a page of pages: X1-006)"
    if k == "POST /api/console/profiles/{}/preview":
        v = "OK (response 70 KB, not stored; shape checked in memory)"
    if k == "PATCH /api/console/flow-settings":
        v = "OK on shape; `media_sources`, `allowed_media_licenses` accept any strings (B2f-002, X1-009)"
    if k == "GET /api/console/usage":
        v = "OK (extra `usd_inr_rate` unread)"
    if k == "POST /api/console/payments/{}/refund":
        v = "OK on shape (`RefundResult` has no serializer; `kind`, `message`, `amount_paise`, `order` checked live)"
    M[k] = (rq, ts, CON, v)

# call sites (file:line), from the extractor, plus the ones it cannot see
SITES = {}
for line in open(S / "callsites.out"):
    line = line.strip()
    if not line or line.startswith("("):
        pass
rows = [eval(l) for l in open(S / "callsites.out") if l.startswith("(")]
for f, ln, meth, path in rows:
    path = re.sub(r"\{\}\{\}$", "{}", path)
    path = path.split("${")[0].rstrip()
    key = f"{meth} /api{path}"
    key = re.sub(r"\{\}\)\}$", "", key); key = re.sub(r"\{\}$", "", key) if key.endswith("{}") and ("console" in key and key.count("{}") == 0) else key
    SITES.setdefault(key, f"{f}:{ln}")
extra_sites = {
 "GET /api/auth/csrf": "lib/api.ts:117 (on demand)", "POST /api/auth/refresh": "lib/api.ts:100", "GET /api/auth/providers": "lib/sign-in-providers.ts:16",
 "GET /api/public/pricing": "lib/landing/public-landing.ts:50 (Next server)", "GET /api/public/testimonials": "lib/landing/public-landing.ts:39 (Next server)",
 "GET /api/runs/{}/events": "lib/run-events.ts:41", "GET /api/console/usage/export.csv": "lib/console-api.ts:84 (link)", "GET /api/lessons": "lib/lessons-api.ts:53",
 "GET /api/quick-quizzes": "lib/quizzes-api.ts:31", "GET /api/credits/transactions": "lib/credits/credits-api.ts:31", "GET /api/credits/retry-quote": "lib/credits/credits-api.ts:27",
 "GET /api/lessons/{}/materials/{}": "lib/lessons-api.ts:123", "GET /api/console/overview": "lib/console-api.ts:76", "GET /api/console/usage": "lib/console-api.ts:80",
 "GET /api/console/runs": "lib/console-api.ts:94", "GET /api/console/providers": "lib/console-api.ts:113", "GET /api/console/models": "lib/console-api.ts:121",
 "GET /api/console/learners": "lib/console-api.ts:174", "GET /api/console/audit": "lib/console-api.ts:178", "GET /api/console/payments": "lib/console-api.ts:250",
 "GET /api/console/revenue": "lib/console-api.ts:267", "GET /api/console/signups": "lib/console-api.ts:292",
}
SITES.update(extra_sites)

def codes(key):
    meth, path = key.split(" ", 1)
    sp = specn.get(f"{meth} {norm(path)}")
    codes = []
    if sp:
        codes = sorted(sp[1][1].keys())
    sc = scope.get(f"{meth} {norm(path)}") or {}
    extra = []
    auth = sc.get("auth", "")
    if auth.startswith("Cookie") and meth != "GET" and "console" not in path:
        extra += ["401", "403 (CSRF)"]
    elif auth.startswith("Cookie"):
        extra += ["401"]
    if "console" in path:
        extra += ["404 (non-staff)", "429"]
    if any(w in sc.get("thr", "") for w in ("Throttle", "Limits")) and "429" not in codes and "console" not in path:
        extra += ["429"]
    pay = {"POST /api/lessons", "POST /api/lessons/{}/followups", "POST /api/lessons/{}/materials", "POST /api/lessons/{}/choice", "POST /api/lessons/{}/retry",
           "POST /api/lessons/{}/test/attempts", "POST /api/quick-quizzes", "POST /api/quick-quizzes/{}/attempts", "POST /api/quick-quizzes/{}/create-lesson", "POST /api/credits/streak/repair"}
    if key in pay:
        extra += ["402 (not in OpenAPI)"]
    if "5" not in "".join(codes):
        extra += ["5xx (HTML)"]
    return ", ".join(dict.fromkeys(codes + extra))

def cell(s): return str(s).replace("|", "\\|").replace("\n", " ")
out = []
out.append("| # | Call site | Method + path | Request fields sent | Response read (TS type) | Errors the frontend handles | Backend view; serializers in/out | Permission; throttle | Status codes the backend can return | Verdict |")
out.append("|---|---|---|---|---|---|---|---|---|---|")
order = list(M.keys())
n = 0
for key in order:
    meth, path = key.split(" ", 1)
    rq, ts, er, vd = M[key]
    sc = scope.get(f"{meth} {norm(path)}") or {}
    sp = specn.get(f"{meth} {norm(path)}")
    inout = "-"
    if sp:
        r = sp[1][0]; resp = ", ".join(f"{c}:{v}" for c, v in sp[1][1].items() if v and c.startswith("2")) or "-"
        inout = f"in `{r}`; out {resp}"
    view = sc.get("view", "(Next route handler)" if "session" in path else "-")
    perm = (sc.get("perm", "-") + "; " + sc.get("thr", "-")) if sc else "-"
    n += 1
    site = SITES.get(key, "-")
    out.append(f"| {n} | `{site}` | {meth} `{path}` | {cell(rq)} | {cell(ts)} | {cell(er)} | `{view}`; {cell(inout)} | {cell(perm)} | {codes(key)} | {cell(vd)} |")
open(S / "table.md", "w").write("\n".join(out) + "\n")
print(n, "rows")
missing = [k for k in order if k not in SITES]
print("no site:", missing)
