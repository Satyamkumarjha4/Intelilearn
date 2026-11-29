from chk import *
import io, contextlib
def page(t): return R("Page", t)
def obj(**k): return ("obj", {a: (False, b) for a, b in k.items()}, None)
S = ("prim", "string")
PAIRS = [
 ("lessons-list", page(R("LessonSummary")), 200), ("lesson-detail", R("LessonDetail"), 200), ("lesson-detail-awaiting-diagnostic", R("LessonDetail"), 200),
 ("lesson-detail-ready-after-diag", R("LessonDetail"), 200), ("lesson-detail-followup", R("LessonDetail"), 200), ("lesson-detail-failed", R("LessonDetail"), 200),
 ("lesson-detail-cancelled", R("LessonDetail"), 200), ("flow-prereq-detail-awaiting", R("LessonDetail"), 200), ("flow-prereq-detail-ready", R("LessonDetail"), 200),
 ("flow-mastery-detail-awaiting-choice", R("LessonDetail"), 200), ("flow-mastery-detail-sheets", R("LessonDetail"), 200), ("flow-sheets-detail", R("LessonDetail"), 200),
 ("materials-list", ("arr", R("MaterialSummary")), 200), ("material-cheat_sheet", R("StudyMaterial", R("CheatSheet")), 200),
 ("flow-sheets-cheat_sheet", R("StudyMaterial", R("CheatSheet")), 200), ("flow-sheets-revision_sheet", R("StudyMaterial", R("RevisionSheet")), 200),
 ("lesson-document", R("LessonDocument"), 200), ("lesson-versions", ("arr", R("LessonVersion")), 200),
 ("lesson-quiz-diagnostic-live", R("QuizForLearner"), 200), ("flow-prereq-review", R("QuizReview"), 200), ("flow-prereq-review2", R("QuizReview"), 200),
 ("quiz-submit-ok", obj(result=R("QuizResultSummary"), run_id=S), 202),
 ("lesson-test", R("LearnerTest"), 200), ("test-none", R("LearnerTest"), 200), ("test-open", R("LearnerTest"), 200), ("test-attempts", R("AttemptHistory"), 200),
 ("test-attempts-live", R("AttemptHistory"), 200), ("test-attempt-1", R("TestSubmission"), 200), ("test-attempt-fail", R("TestSubmission"), 200),
 ("test-attempt-start", R("AttemptStarted"), 201), ("test-retake-start", R("AttemptStarted"), 202), ("test-answer-save", R("AnswerSaved"), 200),
 ("test-submit", R("AttemptSubmitted"), 200), ("test-submit-fail", R("AttemptSubmitted"), 200),
 ("quizzes-list", page(R("QuizSummary")), 200), ("quiz-detail", R("QuizDetail"), 200), ("quiz-detail-awaiting-calibration", R("QuizDetail"), 200), ("quiz-detail-ready", R("QuizDetail"), 200),
 ("quiz-calibration-1", R("Calibration"), 200), ("quiz-attempt-open", R("QuizAttempt"), 200), ("quiz-attempt-graded", R("QuizAttempt"), 200), ("quiz-submit", R("QuizSubmitted"), 202),
 ("quiz-attempts", R("AttemptHistory"), 200), ("quiz-topic-traits", R("TopicTraits"), 200),
 ("credits-wallet", R("Wallet"), 200), ("credits-balance", R("Balance"), 200), ("credits-notices", obj(notices=("arr", R("Notice"))), 200),
 ("credits-transactions", page(R("Transaction")), 200), ("credits-transactions-weekly", page(R("Transaction")), 200), ("credits-streak", R("Streak"), 200),
 ("credits-plans", R("Plans"), 200), ("credits-retry-quote", R("Quote"), 200), ("credits-retry-quote-failed", R("Quote"), 200), ("quote-lesson-create", R("Quote"), 200), ("streak-repair", R("Repaired"), 200),
 ("payments-gateways", R("Gateways"), 200), ("payments-orders-2", obj(orders=("arr", R("Order"))), 200), ("order-create-one-time", R("CreatedOrder"), 201), ("order-get", R("Order"), 200),
 ("profile-get", R("Profile"), 200), ("profile-put-onboarding", R("Profile"), 200), ("profile-put-tz", R("Profile"), 200), ("auth-me", R("User"), 200), ("auth-me-newuser", R("User"), 200),
 ("anon-public-pricing", R("PublicPricing"), 200), ("anon-auth-captcha", R("CaptchaConfig"), 200),
 ("con-overview", R("ConsoleOverview"), 200), ("con-overview-30d", R("ConsoleOverview"), 200), ("con-usage", R("ConsoleUsage"), 200), ("con-runs", page(R("RunRow")), 200),
 ("con-run-detail", R("RunDetail"), 200), ("con-run-detail-failed", R("RunDetail"), 200), ("con-providers", page(R("ConsoleProvider")), 200), ("con-models", page(R("ConsoleModel")), 200),
 ("con-nodes", R("ConsoleRouting"), 200), ("con-profiles", ("arr", R("RoutingProfile")), 200), ("con-flow-settings", R("ConsoleFlowSettings"), 200), ("con-learners", R("LearnerPage"), 200),
 ("con-wallet", R("WalletPanel"), 200), ("con-erasure", R("ErasurePreview"), 200), ("con-verification", R("VerificationPanel"), 200), ("con-signups-live", R("PendingSignupPage"), 200),
 ("con-abuse", R("AbuseReport"), 200), ("con-auth-settings", R("ChallengeState"), 200), ("con-credits", R("CreditsConfig"), 200), ("con-payments", R("PaymentPage"), 200),
 ("con-shortfalls", ("arr", R("Shortfall")), 200), ("con-revenue", R("Revenue"), 200), ("con-testimonials", R("TestimonialList"), 200), ("con-audit", page(R("AuditEntry")), 200),
 ("con-m-provider-patch", R("ConsoleProvider"), 200), ("con-m-model-patch", R("ConsoleModel"), 200), ("con-m-model-create", R("ConsoleModel"), 201), ("con-m-model-probe", R("ProbeResult"), 200),
 ("con-m-flow-patch", R("ConsoleFlowSettings"), 200), ("con-m-price-patch", R("ConsolePrice"), 200), ("con-m-plan-patch", R("ConsolePlan"), 200), ("con-m-settings-patch", R("ConsoleCreditSettings"), 200),
 ("con-m-wallet-adjust", R("WalletPanel"), 200), ("con-m-testimonial-create", R("ConsoleTestimonial"), 201), ("con-m-testimonial-reorder", R("TestimonialList"), 200),
 ("con-m-signup-resend", R("SignupActionResult"), 200), ("con-m-signup-approve", R("SignupApproved"), 200),
]
if __name__ == "__main__":
    buf = io.StringIO(); bad = 0; n = 0
    for f, node, st in PAIRS:
        if not (P / (f + ".json")).exists(): print("missing probe", f); continue
        n += 1
        with contextlib.redirect_stdout(buf):
            chk(f, node, status=st)
    txt = buf.getvalue(); open("conformance.txt", "w").write(txt)
    print(n, "probes checked;", txt.count("[ok]"), "ok;", txt.count("[MISMATCH]"), "mismatch;", txt.count("status "), "status notes")
    print("\n".join(l for l in txt.splitlines() if "MISMATCH" in l or l.startswith("     ") or "status" in l))
