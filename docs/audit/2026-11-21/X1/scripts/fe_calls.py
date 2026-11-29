# every method+path template the frontend can call (static reading of lib/*-api.ts, components/*, app/*), spec style
FE = """
GET /api/auth/csrf
POST /api/auth/register
POST /api/auth/verify
POST /api/auth/verify/resend
POST /api/auth/password/forgot
POST /api/auth/password/reset
GET /api/auth/providers
GET /api/auth/captcha
GET /api/auth/oauth/finish
POST /api/auth/oauth/finish
GET /api/auth/oauth/{provider}/start
POST /api/auth/login
POST /api/auth/refresh
POST /api/auth/logout
GET /api/auth/me
GET /api/profile
PUT /api/profile
GET /api/profile/options
POST /api/onboarding/topic-suggestions
GET /api/public/pricing
GET /api/public/testimonials
GET /api/lessons
POST /api/lessons
GET /api/lessons/{lesson_id}
DELETE /api/lessons/{lesson_id}
POST /api/lessons/{lesson_id}/retry
POST /api/lessons/{lesson_id}/followups
GET /api/lessons/{lesson_id}/quizzes/{kind}
POST /api/lessons/{lesson_id}/quizzes/{kind}/attempt
GET /api/lessons/{lesson_id}/quizzes/{kind}/review
POST /api/lessons/{lesson_id}/choice
GET /api/lessons/{lesson_id}/materials
POST /api/lessons/{lesson_id}/materials
POST /api/lessons/{lesson_id}/materials/practice_sheet/grade
GET /api/lessons/{lesson_id}/materials/{kind}
GET /api/lessons/{lesson_id}/document
POST /api/lessons/{lesson_id}/repair
GET /api/lessons/{lesson_id}/versions
POST /api/lessons/{lesson_id}/versions/{number}/restore
GET /api/lessons/{lesson_id}/test
GET /api/lessons/{lesson_id}/test/attempts
POST /api/lessons/{lesson_id}/test/attempts
GET /api/lessons/{lesson_id}/test/attempts/{attempt_id}
PUT /api/lessons/{lesson_id}/test/attempts/{attempt_id}/answers/{question_id}
POST /api/lessons/{lesson_id}/test/attempts/{attempt_id}/submit
POST /api/lessons/{lesson_id}/test/attempts/{attempt_id}/regrade
GET /api/runs/{run_id}/events
POST /api/runs/{run_id}/cancel
GET /api/quick-quizzes
POST /api/quick-quizzes
POST /api/quick-quizzes/topic-traits
GET /api/quick-quizzes/{quiz_id}
DELETE /api/quick-quizzes/{quiz_id}
GET /api/quick-quizzes/{quiz_id}/calibration
POST /api/quick-quizzes/{quiz_id}/calibration/answer
GET /api/quick-quizzes/{quiz_id}/attempts
POST /api/quick-quizzes/{quiz_id}/attempts
GET /api/quick-quizzes/{quiz_id}/attempts/{attempt_id}
PUT /api/quick-quizzes/{quiz_id}/attempts/{attempt_id}/answers/{question_id}
POST /api/quick-quizzes/{quiz_id}/attempts/{attempt_id}/submit
POST /api/quick-quizzes/{quiz_id}/attempts/{attempt_id}/regrade
POST /api/quick-quizzes/{quiz_id}/create-lesson
GET /api/credits/wallet
GET /api/credits/balance
GET /api/credits/notices
GET /api/credits/retry-quote
POST /api/credits/quote
GET /api/credits/transactions
GET /api/credits/plans
GET /api/credits/streak
POST /api/credits/streak/repair
GET /api/payments/gateways
POST /api/payments/orders
GET /api/payments/orders/{order_id}
GET /api/console/overview
GET /api/console/usage
GET /api/console/usage/export.csv
GET /api/console/runs
GET /api/console/runs/{run_id}
POST /api/console/runs/{run_id}/retry
POST /api/console/runs/{run_id}/cancel
GET /api/console/providers
PATCH /api/console/providers/{key}
GET /api/console/models
POST /api/console/models
PATCH /api/console/models/{model_id}
DELETE /api/console/models/{model_id}
POST /api/console/models/{model_id}/probe
GET /api/console/nodes
PUT /api/console/nodes/{key}
GET /api/console/profiles
POST /api/console/profiles/{name}/preview
GET /api/console/flow-settings
PATCH /api/console/flow-settings
GET /api/console/learners
GET /api/console/learners/{learner_id}/wallet
PATCH /api/console/learners/{learner_id}/wallet
POST /api/console/learners/{learner_id}/wallet/adjust
GET /api/console/learners/{learner_id}/erasure
DELETE /api/console/learners/{learner_id}/erasure
GET /api/console/learners/{learner_id}/verification
POST /api/console/learners/{learner_id}/verification/resend
POST /api/console/learners/{learner_id}/verification/unlock
POST /api/console/learners/{learner_id}/verification/mark-verified
GET /api/console/signups
POST /api/console/signups/{signup_id}/resend
POST /api/console/signups/{signup_id}/unlock
POST /api/console/signups/{signup_id}/approve
GET /api/console/abuse
GET /api/console/auth-settings
PUT /api/console/auth-settings
GET /api/console/credits
PATCH /api/console/credits/prices/{key}
PATCH /api/console/credits/plans/{key}
PATCH /api/console/credits/settings
GET /api/console/payments
GET /api/console/payments/shortfalls
POST /api/console/payments/{order_id}/refund
POST /api/console/refunds/{attempt_id}/mark-failed
GET /api/console/revenue
GET /api/console/testimonials
POST /api/console/testimonials
POST /api/console/testimonials/reorder
PATCH /api/console/testimonials/{testimonial_id}
DELETE /api/console/testimonials/{testimonial_id}
GET /api/console/audit
GET /api/media/{asset_id}
GET /api/session
"""
import re, json
def norm(p): return re.sub(r"\{[^}]+\}", "{}", p)
fe = {tuple(l.split(" ",1)) for l in FE.strip().splitlines()}
fe_n = {(m, norm(p)) for m,p in fe}
D = json.load(open("/home/satyamkumarjha/WebDev/Lesson Crafter/docs/audit/2026-11-21/X1/openapi.json"))
be = {}
for p,item in D["paths"].items():
    for m in item:
        if m in ("get","post","put","patch","delete"): be[(m.upper(), norm(p))]=p
print("backend ops", len(be), "FE ops", len(fe_n))
print("BACKEND, NO FE CALL:")
for k in sorted(be):
    if k not in fe_n: print("  ", k[0], be[k])
print("FE, NOT IN SPEC:")
for k in sorted(fe_n):
    if k not in be: print("  ", k)
