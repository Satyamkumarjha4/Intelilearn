# 00 — Scope map (Stage 0)

- **Stage:** 0, scope map, slice plan and L1 live-call matrix · **Agent:** `audit-product-brief` (Opus, high)
- **Baseline:** `audit-baseline-2026-11-21` = `c56dc680c3c238d948894a63bb2b21cc09182bcb` · **Date:** 2026-11-21 · **Mode:** none
- Companion: [`00-product-brief.md`](00-product-brief.md) (journeys, business-rules digest, architecture, configuration, decisions, early warnings).

## 1. Inventory

`cloc` is not installed; counts are `wc -l` over source files (all lines, comments and blanks included), **excluding migrations, `__pycache__`, `node_modules`, `.next`, `sandbox/dist` and data files** (the 10,186-line disposable-domain list and `onboarding/catalogue.json`, 983 lines, are data).

### 1.1 Backend (`backend/`, Python)

| App | Files | Lines | Models | Tasks | Notes |
|---|---|---|---|---|---|
| `accounts` | 66 | 4,709 | 10 (User, Profile, AuthSettings, OutboundMail, PendingSignup, VerificationCode, EmailLock, SignupRecord, ExternalIdentity, AuthEvent) | 2 (`accounts.purge`, `accounts.send_mail`) | + `data/disposable_email_domains.txt`, `school_allowlist.txt` |
| `config` | 6 | 507 | — | — | settings, urls, asgi, celery, databases |
| `console` | 50 | 5,508 | 1 (AuditEntry) | — | 44 endpoints |
| `core` | 25 | 1,295 | — | 1 (`core.ping`) | health, checks, sync, proxy probe, `core/audit/` (personas, seed, spend) |
| `credits` | 58 | 4,721 | 11 (Wallet, CreditBucket, CreditTransaction, CreditHold, Plan, PlanPurchase, PlanPeriod, StreakDay, StreakState, ActionPrice, CreditSettings) | 1 (`credits.tick`) | ledger, gate, pricing, earning, plans, erasure |
| `graph` | 102 | 9,993 | — | — | 7 graphs, 78 node classes, prompts, validators, schemas, questions, media |
| `lessons` | 45 | 6,467 | 10 (Lesson, Quiz, QuizAttempt, StudyMaterial, MediaAsset, LessonVersion, Question, TestSubmission, GraphRun, FlowSettings) | 2 (`lessons.start_flow`, `lessons.resume_flow`) | 27 endpoints (23 under `/lessons`, 3 `/runs` incl. SSE, 1 `/media`) |
| `llm_registry` | 32 | 3,822 | 6 (Provider, LLMModel, ModelPrice, NodeConfig, NodeModelBinding, ModelCall) | — | 19 node specs |
| `marketing` | 12 | 294 | 1 (Testimonial) | — | 2 public endpoints |
| `onboarding` | 16 | 868 | — | — | + `catalogue.json` |
| `payments` | 27 | 2,520 | 3 (PaymentOrder, PaymentEventLog, RefundAttempt) | 1 (`payments.reconcile`) | Stripe, Razorpay, fake |
| `quizzes` | 16 | 1,899 | 3 (QuickQuiz, QuickQuizSource, QuickQuizAttempt) | — | 11 endpoints |
| `media` | 0 | 0 | — | — | stored files only |
| **Total** | **455** | **42,603** | **45** | **7** (+ 3 on beat) | |

- **Endpoints:** **120** API routes (section 2) + **210** Django-admin routes. `manage.py show_urls` is not available (no django-extensions); the list was produced by walking `get_resolver()`.
- **Graphs:** 7 (`flow`, `study_material`, `runtime_repair`, `grade_test`, `grade_quiz`, `question_bank`, `quick_quiz`). **Graph nodes:** 78 node/router classes. **LLM node keys:** 19 (product brief §4.5).
- **Management commands:** 18 (accounts 2: `refresh_disposable_domains`, `require_reverification`; core 5: `audit_seed`, `audit_spend`, `bootstrap`, `probe_forwarded_header`, `sync_to_supabase`; credits 3: `credits_audit`, `erase_account`, `grant_signup_credits`; lessons 4: `backfill_concept_index`, `flow`, `setup_checkpointer`, `stranded_threads`; llm_registry 3: `export_registry`, `probe_models`, `seed_registry`; marketing 1: `seed_sample_testimonials`).
- **System checks:** `accounts.E001`–`E008`, `core.E001`–`E002` (deploy), `llm_registry.E001`–`E002`, `W001`–`W003`, `W010`–`W012`, `I001`, `payments.E001`–`E005`.
- **`sandbox/`** (Node, shared runtime and checks): `scripts/` + `src/` 1,127 lines; fixtures `good/`, `bad/`.
- **Backend tests** (`tests/`, Python, mirroring `backend/`): accounts 43 files / 6,537 · config 4 / 205 · console 23 / 6,074 · core 14 / 1,430 · credits 44 / 9,514 · e2e (fake LLM server, failures, registry) 7 / 1,863 · graph 76 / 14,210 · lessons 41 / 10,832 · live 8 / 1,254 · llm_registry 33 / 4,163 · marketing 3 / 333 · onboarding 12 / 1,361 · payments 21 / 4,656 · quizzes 11 / 2,587 · support 26 / 1,840 — **≈ 67,000 lines**. Last local gate (Stage −1): `make check` 7,527 passed, 5 skipped.

### 1.2 Frontend (`frontend/`, TypeScript)

| Folder | Files | Lines | Of which tests |
|---|---|---|---|
| `app/` | 68 | 3,575 | 0 |
| `components/` | 194 (171 `.tsx`) | 15,362 | 0 |
| `lib/` | 291 | 28,980 | 140 files (≈ 16,400 lines); source ≈ 12,500 |
| `content/` (legal text) | 3 | 282 | — |
| root (`proxy.ts`, `next.config.ts`, `next-env.d.ts`) | 3 | 46 | — |
| **Total** | **559** | **≈ 48,250** | |

- **Components:** 171 `.tsx` files (+ 23 hooks/helpers); folders `console` 73 files / 5,985, `lessons` 49 / 4,212, `ui` 15 / 1,273, `quizzes` 7 / 974, `landing` 14 / 849, `profile` 5 / 342, `credits` 8 / 385, `payments` 5 / 239, `contact` 2 / 147, `onboarding` 1 / 143, `legal` 1 / 119, `brand` 1 / 39, top level 13 / 655.
- **e2e** (`e2e/`, Playwright, bun): 18 specs + `warm-up.setup.ts`, `support/` 13 files, the spec map and its guard.

## 2. Endpoint list

120 API routes (plus 210 Django-admin routes under `/admin/`, not listed: session auth, `is_staff`).
Generated by walking `get_resolver()` with the backend's own Django settings (no database, no request); the
class-level `authentication_classes`, `permission_classes` and `throttle_classes`/`throttle_scope` are read from
each view, and the method-level `get_throttles()` overrides were read from the code by hand. CSRF: DRF enforces it
for cookie-authenticated unsafe methods (`CookieJWTAuthentication`); the webhook and the public auth views have no
authentication class, so DRF's CSRF check does not run on them (unknown whether `_PublicAuthView` adds its own: B3).

| Method | Path | View | Auth | Permission | Throttle |
|---|---|---|---|---|---|
| GET | `/api/health` | `core.views.HealthView` | none (known) | AllowAny (known) | none at view level (known) |
| GET | `/api/auth/csrf` | `accounts.views.CsrfView` | none (known) | AllowAny (known) | none at view level (known) |
| POST | `/api/auth/register` | `accounts.views.RegisterView` | none (known) | AllowAny (known) | AuthRateThrottle[auth] (known) + CodeLimits.SEND (cooldown/send_email/send_ip) in the view |
| POST | `/api/auth/verify` | `accounts.views.VerifyView` | none (known) | AllowAny (known) | AuthRateThrottle[auth] (known) + CodeLimits.CHECK (check_email/check_ip) in the view |
| POST | `/api/auth/verify/resend` | `accounts.views.VerifyResendView` | none (known) | AllowAny (known) | AuthRateThrottle[auth] (known) + CodeLimits.SEND in the view |
| POST | `/api/auth/password/forgot` | `accounts.views.ForgotPasswordView` | none (known) | AllowAny (known) | AuthRateThrottle[auth] (known) + CodeLimits.SEND in the view |
| POST | `/api/auth/password/reset` | `accounts.views.ResetPasswordView` | none (known) | AllowAny (known) | AuthRateThrottle[auth] (known) + CodeLimits.CHECK in the view |
| GET | `/api/auth/providers` | `accounts.views.ProvidersView` | none (known) | AllowAny (known) | ScopedRateThrottle[public_pages] (known) |
| GET | `/api/auth/captcha` | `accounts.views.CaptchaConfigView` | none (known) | AllowAny (known) | ScopedRateThrottle[public_pages] (known) |
| GET/POST | `/api/auth/oauth/finish` | `accounts.views.OAuthFinishView` | none (known) | AllowAny (known) | AuthRateThrottle[auth_oauth] (known) |
| GET | `/api/auth/oauth/<str:provider>/start` | `accounts.views.OAuthStartView` | none (known) | AllowAny (known) | AuthRateThrottle[auth_oauth] (known) |
| GET | `/api/auth/oauth/<str:provider>/callback` | `accounts.views.OAuthCallbackView` | none (known) | AllowAny (known) | AuthRateThrottle[auth_oauth] (known) |
| POST | `/api/auth/login` | `accounts.views.LoginView` | none (known) | AllowAny (known) | AuthRateThrottle,LoginAccountThrottle[auth] (known) + CodeLimits.SEND (allows(), only when a login code is mailed) |
| POST | `/api/auth/refresh` | `accounts.views.RefreshView` | none (known) | AllowAny (known) | AuthRateThrottle[auth_refresh] (known) |
| POST | `/api/auth/logout` | `accounts.views.LogoutView` | none (known) | AllowAny (known) | none at view level (known) |
| GET | `/api/auth/me` | `accounts.views.MeView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| GET | `/api/dev/outbox` | `accounts.views.DevOutboxView` | none (known) | AllowAny (known) | none at view level (known) |
| GET/PUT/PATCH | `/api/profile` | `accounts.views.ProfileView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| GET | `/api/profile/options` | `accounts.views.ProfileOptionsView` | none (known) | AllowAny (known) | none at view level (known) |
| GET/POST | `/api/lessons` | `lessons.views.LessonListCreateView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | POST: ScopedRateThrottle[lesson_create] (get_throttles); GET: none (known) |
| GET/DELETE | `/api/lessons/<str:lesson_id>` | `lessons.views.LessonDetailView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| POST | `/api/lessons/<str:lesson_id>/retry` | `lessons.views.LessonRetryView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| POST | `/api/lessons/<str:lesson_id>/followups` | `lessons.views.FollowupView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | ScopedRateThrottle[lesson_create] (get_throttles) (known) |
| GET | `/api/lessons/<str:lesson_id>/quizzes/<str:kind>` | `lessons.views.QuizView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| POST | `/api/lessons/<str:lesson_id>/quizzes/<str:kind>/attempt` | `lessons.views.QuizAttemptView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| GET | `/api/lessons/<str:lesson_id>/quizzes/<str:kind>/review` | `lessons.views.QuizReviewView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| POST | `/api/lessons/<str:lesson_id>/choice` | `lessons.views.MaterialChoiceView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| GET/POST | `/api/lessons/<str:lesson_id>/materials` | `lessons.views.MaterialRequestView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| POST | `/api/lessons/<str:lesson_id>/materials/practice_sheet/grade` | `lessons.views.PracticeGradeView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| GET | `/api/lessons/<str:lesson_id>/materials/<str:kind>` | `lessons.views.MaterialView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| GET | `/api/lessons/<str:lesson_id>/document` | `lessons.views.LessonDocumentView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| POST | `/api/lessons/<str:lesson_id>/repair` | `lessons.views.LessonRepairView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| GET | `/api/lessons/<str:lesson_id>/versions` | `lessons.views.LessonVersionsView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| POST | `/api/lessons/<str:lesson_id>/versions/<int:number>/restore` | `lessons.views.LessonVersionRestoreView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| GET | `/api/lessons/<str:lesson_id>/test` | `lessons.views.LessonTestView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| GET/POST | `/api/lessons/<str:lesson_id>/test/attempts` | `lessons.views.AttemptsView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | POST: ScopedRateThrottle[test_attempt] (get_throttles); GET: none (known) |
| GET | `/api/lessons/<str:lesson_id>/test/attempts/<str:attempt_id>` | `lessons.views.AttemptView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| PUT | `/api/lessons/<str:lesson_id>/test/attempts/<str:attempt_id>/answers/<str:question_id>` | `lessons.views.AttemptAnswerView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| POST | `/api/lessons/<str:lesson_id>/test/attempts/<str:attempt_id>/submit` | `lessons.views.AttemptSubmitView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| POST | `/api/lessons/<str:lesson_id>/test/attempts/<str:attempt_id>/regrade` | `lessons.views.AttemptRegradeView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| GET | `/api/lessons/<str:lesson_id>/test/submission` | `lessons.views.TestSubmissionCurrentView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| GET | `/api/lessons/<str:lesson_id>/test/submissions/<str:submission_id>` | `lessons.views.TestSubmissionView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| GET | `/api/media/<str:asset_id>` | `lessons.views.MediaView` | none (known) | AllowAny (known) | none at view level (known) |
| GET | `/api/runs/<str:run_id>` | `lessons.views.RunView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| GET | `/api/runs/<str:run_id>/events` | `lessons.views.RunEventsView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| POST | `/api/runs/<str:run_id>/cancel` | `lessons.views.RunCancelView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| GET/POST | `/api/quick-quizzes` | `quizzes.views.QuizListCreateView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | POST: ScopedRateThrottle[quiz_create] (get_throttles); GET: none (known) |
| POST | `/api/quick-quizzes/topic-traits` | `quizzes.views.TopicTraitsView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | ScopedRateThrottle[topic_traits] (get_throttles) (known) |
| GET/DELETE | `/api/quick-quizzes/<str:quiz_id>` | `quizzes.views.QuizDetailView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| GET | `/api/quick-quizzes/<str:quiz_id>/calibration` | `quizzes.views.CalibrationView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| POST | `/api/quick-quizzes/<str:quiz_id>/calibration/answer` | `quizzes.views.CalibrationAnswerView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| GET/POST | `/api/quick-quizzes/<str:quiz_id>/attempts` | `quizzes.views.QuizAttemptsView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | POST: ScopedRateThrottle[quiz_create] (get_throttles); GET: none (known) |
| GET | `/api/quick-quizzes/<str:quiz_id>/attempts/<str:attempt_id>` | `quizzes.views.QuizAttemptView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| PUT | `/api/quick-quizzes/<str:quiz_id>/attempts/<str:attempt_id>/answers/<str:question_id>` | `quizzes.views.QuizAttemptAnswerView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| POST | `/api/quick-quizzes/<str:quiz_id>/attempts/<str:attempt_id>/submit` | `quizzes.views.QuizAttemptSubmitView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| POST | `/api/quick-quizzes/<str:quiz_id>/attempts/<str:attempt_id>/regrade` | `quizzes.views.QuizAttemptRegradeView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| POST | `/api/quick-quizzes/<str:quiz_id>/create-lesson` | `quizzes.views.QuizCreateLessonView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | ScopedRateThrottle[lesson_create] (get_throttles) (known) |
| GET | `/api/credits/wallet` | `credits.views.WalletView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| GET | `/api/credits/balance` | `credits.views.BalanceView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | ScopedRateThrottle[credits_balance] (known) |
| GET | `/api/credits/notices` | `credits.views.NoticesView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | ScopedRateThrottle[credits_balance] (known) |
| GET | `/api/credits/retry-quote` | `credits.views.RetryQuoteView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | ScopedRateThrottle[credits_quote] (known) |
| POST | `/api/credits/quote` | `credits.views.QuoteView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | ScopedRateThrottle[credits_quote] (known) |
| GET | `/api/credits/transactions` | `credits.views.TransactionListView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| GET | `/api/credits/plans` | `credits.views.PlansView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| GET | `/api/credits/streak` | `credits.views.StreakView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| POST | `/api/credits/streak/repair` | `credits.views.StreakRepairView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| GET | `/api/payments/gateways` | `payments.views.GatewaysView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | none at view level (known) |
| GET/POST | `/api/payments/orders` | `payments.views.OrdersView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | POST only: ScopedRateThrottle[payment_order]; GET: none (known) |
| GET | `/api/payments/orders/<uuid:order_id>` | `payments.views.OrderView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | ScopedRateThrottle[payment_status] (known) |
| POST | `/api/payments/webhooks/<str:gateway>` | `payments.views.WebhookView` | none (known) | AllowAny (known) | ScopedRateThrottle[payment_webhook] (known) |
| POST | `/api/onboarding/topic-suggestions` | `onboarding.views.TopicSuggestionsView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | IsAuthenticated (known) | ScopedRateThrottle[topic_suggestions] (get_throttles) (known) |
| GET | `/api/public/testimonials` | `marketing.views.PublicTestimonialsView` | none (known) | AllowAny (known) | ScopedRateThrottle[public_pages] (known) |
| GET | `/api/public/pricing` | `marketing.views.PublicPricingView` | none (known) | AllowAny (known) | ScopedRateThrottle[public_pages] (known) |
| GET | `/api/console/overview` | `console.views.overview.OverviewView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| GET | `/api/console/usage` | `console.views.usage.UsageView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| GET | `/api/console/usage/export.csv` | `console.views.usage.UsageExportView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| GET | `/api/console/runs` | `console.views.runs.RunListView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| GET | `/api/console/runs/<str:run_id>` | `console.views.runs.RunDetailView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| POST | `/api/console/runs/<str:run_id>/retry` | `console.views.runs.RunRetryView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| POST | `/api/console/runs/<str:run_id>/cancel` | `console.views.runs.RunCancelView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| GET | `/api/console/providers` | `console.views.registry.ProviderListView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| PATCH | `/api/console/providers/<str:key>` | `console.views.registry.ProviderDetailView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| GET/POST | `/api/console/models` | `console.views.registry.ModelListView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| PATCH/DELETE | `/api/console/models/<str:model_id>` | `console.views.registry.ModelDetailView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| POST | `/api/console/models/<str:model_id>/probe` | `console.views.registry.ModelProbeView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| GET | `/api/console/nodes` | `console.views.routing.NodesView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| PUT | `/api/console/nodes/<str:key>` | `console.views.routing.NodeDetailView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| GET | `/api/console/profiles` | `console.views.routing.ProfilesView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| POST | `/api/console/profiles/<str:name>/preview` | `console.views.routing.ProfilePreviewView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| GET/PATCH | `/api/console/flow-settings` | `console.views.settings.FlowSettingsView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| GET | `/api/console/learners` | `console.views.people.LearnerListView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| GET/PATCH | `/api/console/learners/<uuid:learner_id>/wallet` | `console.views.credits.WalletView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| POST | `/api/console/learners/<uuid:learner_id>/wallet/adjust` | `console.views.credits.WalletAdjustView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| GET/DELETE | `/api/console/learners/<uuid:learner_id>/erasure` | `console.views.erasure.LearnerErasureView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| GET | `/api/console/learners/<uuid:learner_id>/verification` | `console.views.signin.LearnerVerificationView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| POST | `/api/console/learners/<uuid:learner_id>/verification/resend` | `console.views.signin.LearnerVerificationResendView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| POST | `/api/console/learners/<uuid:learner_id>/verification/unlock` | `console.views.signin.LearnerVerificationUnlockView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| POST | `/api/console/learners/<uuid:learner_id>/verification/mark-verified` | `console.views.signin.LearnerMarkVerifiedView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| GET | `/api/console/signups` | `console.views.signin.SignupListView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| POST | `/api/console/signups/<uuid:signup_id>/resend` | `console.views.signin.SignupResendView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| POST | `/api/console/signups/<uuid:signup_id>/unlock` | `console.views.signin.SignupUnlockView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| POST | `/api/console/signups/<uuid:signup_id>/approve` | `console.views.signin.SignupApproveView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| GET | `/api/console/abuse` | `console.views.signin.AbuseView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| GET/PUT | `/api/console/auth-settings` | `console.views.signin.AuthSettingsView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| GET | `/api/console/credits` | `console.views.credits.CreditsView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| PATCH | `/api/console/credits/prices/<str:key>` | `console.views.credits.PriceView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| PATCH | `/api/console/credits/plans/<str:key>` | `console.views.credits.PlanView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| PATCH | `/api/console/credits/settings` | `console.views.credits.CreditSettingsView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| GET | `/api/console/payments` | `console.views.payments.PaymentListView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| GET | `/api/console/payments/shortfalls` | `console.views.payments.ShortfallListView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| POST | `/api/console/payments/<uuid:order_id>/refund` | `console.views.payments.PaymentRefundView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| POST | `/api/console/refunds/<int:attempt_id>/mark-failed` | `console.views.payments.RefundMarkFailedView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| GET | `/api/console/revenue` | `console.views.payments.RevenueView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| GET/POST | `/api/console/testimonials` | `console.views.testimonials.TestimonialListView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| POST | `/api/console/testimonials/reorder` | `console.views.testimonials.TestimonialReorderView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| PATCH/DELETE | `/api/console/testimonials/<int:testimonial_id>` | `console.views.testimonials.TestimonialDetailView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| GET | `/api/console/audit` | `console.views.people.AuditListView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | ConsolePermission: staff only, 404 otherwise (known) | ConsoleRateThrottle (known) |
| GET | `/api/schema` | `drf_spectacular.views.SpectacularAPIView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | AllowAny (known) | none at view level (known) |
| GET | `/api/docs` | `drf_spectacular.views.SpectacularSwaggerView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | AllowAny (known) | none at view level (known) |
| GET | `/api/redoc` | `drf_spectacular.views.SpectacularRedocView` | CookieJWTAuthentication (known: Bearer or lc_access cookie) | AllowAny (known) | none at view level (known) |

## 3. Route list

"Auth required" is what `proxy.ts` / `RouteGuard` enforces from the marker cookies (the API authorises every call regardless). Personas: V visitor, N new learner, L any onboarded learner, P plan holder / buyer, S staff.

| Route | File | Auth required | Personas | Main states |
|---|---|---|---|---|
| `/` | `app/page.tsx` (+ `components/landing/*`, `app/landing.css`) | no | V, L | signed-out vs signed-in header ("Go to my lessons"); sample Quick check (client-side) → result; testimonials or maker's note; pricing from API (null price) ; reduced motion |
| `/auth` | `app/auth/page.tsx`, `auth-form.tsx`, `brand-panel.tsx` | signed-out only (signed-in → `next` or `/lessons`) | V | sign in / create account; provider buttons (only enabled); captcha widget when on; `?error=` codes from OAuth; `403 verification_required` → verify; `429` |
| `/auth/verify` | `app/auth/verify/page.tsx`, `verify-form.tsx` | signed-out | V | signup vs `?purpose=login`; code boxes; resend with clock; invalid code; locked; expired ticket |
| `/auth/forgot` | `app/auth/forgot/*` | signed-out | V | form; "sent" (same for every address); captcha |
| `/auth/reset` | `app/auth/reset/*` | signed-out | V | code + new password checklist; invalid code; weak password |
| `/auth/finish` | `app/auth/finish/*` | signed-out (`lc_finish`) | V (Google) | prefilled email (read-only), name, terms; expired (`400 finish_expired`) |
| `/onboarding` | `app/onboarding/page.tsx`, `onboarding-view.tsx` | signed-in; onboarded visitors sent on (except step 5 with `lc_setting_up`) | N | 5 steps; suggestions loading / catalogue / AI / fallback; refresh on step 5; `?next=` kept |
| `/profile` | `app/profile/page.tsx` | signed-in + onboarded | L | view/edit; time zone locked (`409`) |
| `/lessons` | `app/lessons/page.tsx`, `loading.tsx` | signed-in + onboarded | L | loading; empty; continue card; filter chips; search; cards with status pills; delete dialog |
| `/lessons/new` | `app/lessons/new/page.tsx` | signed-in + onboarded | L | topic (n/200); lesson vs sheets (which); Quick check vs stars; note; cost label (quote / no price / red + Buy credits); `402`; `503 llm_not_configured`; pending topic |
| `/lessons/[id]` | `app/lessons/[id]/page.tsx`, `loading.tsx` | signed-in + onboarded | L | stages: `preparing_diagnostic` (progress, Cancel), `awaiting_diagnostic` (Quick check deck, "I don't know"), `awaiting_prerequisite` (Basics check), `awaiting_choice` (Expert lesson or two sheets), `generating_material` / `generating_lesson` (pipeline, Stop), `ready` (tabs: lesson book with pages, Test, Study sheets; follow-up offer/dialog; sheets-only variant), `failed` (friendly card, Retry with quote); 402 card keeping Quick check answers; not found |
| `/quizzes` | `app/quizzes/page.tsx`, `loading.tsx` | signed-in + onboarded | L | list, filters, empty |
| `/quizzes/new` | `app/quizzes/new/page.tsx` (+ `components/quizzes/*`) | signed-in + onboarded | L | wizard: source (topic / ≤ 10 lessons with pages), count presets, kinds (traits-limited), level mode; cost; `400` field errors; `402` |
| `/quizzes/[id]` | `app/quizzes/[id]/page.tsx` | signed-in + onboarded | L | `preparing`, `awaiting_calibration` (walk), `ready` (attempt in progress / generating / grading / graded with recommendations, retake, create lesson), `failed`; deleted source lesson |
| `/wallet` | `app/wallet/page.tsx` | signed-in + onboarded | L, P | balance, reserved ("being used for lessons being made"), notices, buckets by kind and expiry, exempt ("Free for you") |
| `/wallet/history` | `app/wallet/history/page.tsx` | signed-in + onboarded | L, P | grouped by day; "Show older" (cursor); empty |
| `/streak` | `app/streak/page.tsx` | signed-in + onboarded | L | count, today, best, 28-day grid, next bonus, Repair yesterday (available / nothing to repair / limit / `402`) |
| `/buy` | `app/buy/page.tsx` | signed-in + onboarded | L, P | no gateway ("Buying isn't open yet"); gateway picker (≥ 2); one-time chips and amount; plans with Weekly stepper; running/waiting periods; order errors (`queue_full`, `too_many_pending`, `502`); Razorpay window closed |
| `/buy/return` | `app/buy/return/page.tsx` | signed-in + onboarded | P | confirming → still confirming → fulfilled ("Your credits are here", Carry on) / failed / expired; ignores `?paid=` |
| `/privacy`, `/terms`, `/contact` | `app/privacy/page.tsx`, `app/terms/page.tsx`, `app/contact/page.tsx` (+ `content/legal/*`, `components/legal`, `components/contact`) | no | V, L | static |
| `/console` | `app/console/(shell)/page.tsx`, `layout.tsx`, `loading.tsx`, `error.tsx` | signed-in (guard); staff (API 404 + `not-found-guard`) | S | overview KPIs, health, attention rules, budget |
| `/console/usage` | `…/(shell)/usage/page.tsx` | staff | S | ranges (incl. custom), per model/step, CSV export, revenue card |
| `/console/runs` | `…/runs/page.tsx` | staff | S | list/filters; detail drawer: timeline, calls, rejected outputs; retry/cancel |
| `/console/models` | `…/models/page.tsx` | staff | S | providers (key present ✓/✗), models CRUD, probe (20 s), `model_in_use` |
| `/console/routing` | `…/routing/page.tsx` | staff | S | node chains by phase, edit/save, profile preview, unsaved guard |
| `/console/settings` | `…/settings/page.tsx` | staff | S | `FlowSettings` form, save bar, validation errors |
| `/console/learners` | `…/learners/page.tsx` | staff | S | list, verification filter/counts |
| `/console/learners/[id]` | `…/learners/[id]/page.tsx` | staff | S | wallet panel (give/take with reason, exempt), erasure panel (typed email) |
| `/console/learners/[id]/verification` | `…/learners/[id]/verification/page.tsx` | staff | S | state, resend, unlock, mark verified |
| `/console/signups` | `…/signups/page.tsx` | staff | S | waiting sign-ups: resend, unlock, approve |
| `/console/abuse` | `…/abuse/page.tsx` | staff | S | counters, events, Turnstile switch (refuses without keys) |
| `/console/credits` | `…/credits/page.tsx` | staff | S | prices with history, plans, credit settings |
| `/console/payments` | `…/payments/page.tsx` | staff | S | orders, filters, refunds (token, amount), shortfalls, mark failed |
| `/console/testimonials` | `…/testimonials/page.tsx` | staff | S | list, add/edit, reorder (dnd), publish (consent), delete |
| `/console/audit` | `…/audit/page.tsx` | staff | S | change log |
| (route handlers) `/api/*`, `/api/session` | `app/api/[...path]/route.ts`, `app/api/session/route.ts` | n/a | all | proxy (headers, `X-Forwarded-For` choice, 502); session probe |
| (shared) error / not-found / loading | `app/error.tsx`, `global-error.tsx`, `not-found.tsx`, `loading.tsx`, `layout.tsx` | n/a | all | |

## 4. Slice plan

Budget per slice: ≤ ~40 files **or** ≤ ~6k lines of **source** (tests are listed with each slice and are in scope for B1/B2/F2 test quality; their size is given so an agent can plan a continuation). Money code is kept together and is small enough to be read whole: credits holds/settle with the metering seam in one slice, payments with the console's money screens in another. The `llm_registry` gateway, providers and adapters are one slice of their own. Slice IDs continue finding numbers (`B1a-001`, `B1b-001`, …).

### 4.1 B1 (backend quality) and B2 (backend functionality): the same 10 slices

| Slice | Name | Source paths (`backend/` unless stated) | Source lines | Tests to read |
|---|---|---|---|---|
| **a** | Money I: credits core and the metering seam (holds, settle, idempotency, Retry) | `credits/**` (all 58 files: ledger, gate, planner, reconcile, retry, quotes, pricing/, earning/, plans/, notices, expiry, tick, erasure, views, serializers, admin, forms, signals, tasks, management/); `lessons/metering.py`, `lessons/effects.py`, `lessons/idempotency.py`, `lessons/runner.py`, `lessons/subjects.py`, `lessons/stop_point.py`, `lessons/activity.py` | ≈ 5,700 | `tests/credits/**` (9,514); `tests/lessons/test_metering.py`, `test_action_gate.py`, `test_effects.py`, `test_idempotency.py`, `test_runner.py`, `test_run_subject.py`, `test_activity.py`; `tests/support/{credits_fixtures,clock,gates,pricing_matrix,activity}.py`. **B2 here also owns the flaky `credits.spec.ts` investigation (with X2).** |
| **b** | Money II: payments and the console's money screens | `payments/**` (27 files); `console/services/{payments,revenue,wallets,credit_config,prices,erasure}.py`; `console/views/{payments,credits,erasure}.py`; `console/serializers_credits.py` | ≈ 3,700 | `tests/payments/**` (4,656); `tests/console/test_{payments_board,revenue,wallet_panel,credit_config,credits_access,learner_erasure}.py`; `tests/support/{payments,razorpay}.py` |
| **c** | LLM registry and gateway (providers, profiles, adapters, retry, breaker, costing) | `llm_registry/**` (32 files); `graph/context.py`; `graph/schemas/nullable.py`; reference: `tests/e2e/fake_llm_server.py`, `tests/e2e/fake_failures.py`, `tests/e2e/fake_registry.json` | ≈ 4,000 (+ fake ≈ 1,000) | `tests/llm_registry/**` (4,163); `tests/e2e/test_fake_llm_*.py`; `tests/live/**` (1,254, offline checks only); `tests/support/fakes.py`. **B1 here owns the invalid-JSON repair note (LLM-01).** |
| **d** | Accounts and sign-in | `accounts/**` (66 files; `data/*.txt` are data) | 4,709 | `tests/accounts/**` (6,537); `tests/support/{mail,signup,oidc,oauth,threads}.py` |
| **e** | Core, config, marketing, onboarding | `core/**` (25), `config/**` (6), `marketing/**` (12), `onboarding/**` (16; `catalogue.json` is data) | ≈ 2,960 | `tests/core/**`, `tests/config/**`, `tests/marketing/**`, `tests/onboarding/**` (3,329); `tests/conftest.py` |
| **f** | Console (non-money) | `console/` minus slice b: `access, admin, apps, audit, errors, models, outcomes, pagination, periods, urls, serializers.py, serializers_auth.py, serializers_testimonials.py`, `services/{abuse,attention,flow_settings,health,learners,learner_verification,overview,probing,registry,routing,runs,signups,testimonials,usage}.py`, `views/{base,overview,people,registry,routing,runs,settings,signin,testimonials,usage}.py` | ≈ 4,350 | `tests/console/**` minus slice b's (≈ 4,600) |
| **g** | Lessons app (services, views, attempts, follow-ups, documents, events, erasure) | `lessons/` minus slice a: `models, views, services, serializers, attempts, bank, followups, offers, origins, outcome, first_sets, gradable, events, reports, document, media_urls, erasure, checkpoints, concept_backfill, concept_links, renames, stages, stranded, submissions_cleanup, sheet_requests, signals, tasks, urls, admin, apps, errors`, `management/commands/*` | ≈ 5,500 | `tests/lessons/**` minus slice a's (≈ 9,500: plan a continuation); `tests/support/{fixtures,question_data}.py` |
| **h** | Quick quizzes (app + quiz graph parts) | `quizzes/**` (16); `graph/{quiz_config,quiz_sources,ladder,difficulty_mix,attempt_stores}.py`; `graph/nodes/quiz.py`; `graph/prompts/quiz.py`; `graph/questions/{quiz_blueprint,presets,traits}.py` | ≈ 2,940 | `tests/quizzes/**` (2,587); `tests/graph/test_{quiz_assessment,quiz_config,quiz_graph,quiz_sources,ladder,difficulty_mix,grade_quiz_graph}.py`; `tests/graph/questions/test_{quiz_blueprint,type_offer}.py` |
| **i** | Graph I: flow, Stage A, levels, grading, the questions pipeline, sheets | `graph/{levels,scoring,grading,assessment,shapes,followups,profile,normal,option_repair,concept_index,grounding,sheets,state,builders,builder_base,registry,errors,__init__}.py`; `graph/nodes/{base,branches,diagnose,entry,mastery,sheets,routers,failure,grading,bank,questions}.py`; `graph/questions/` (all but slice h's 3 files); `graph/prompts/{base,diagnose,grading,study,scope,__init__}.py`; `graph/validators/{base,diagnostic,grading,questions,study,__init__}.py`; `graph/schemas/{diagnostic,grading,study,alignment,__init__}.py` | ≈ 5,700 | `tests/graph/` (the files for these modules, incl. `nodes/test_{base,diagnose,entry,mastery,sheets,routers,failure,grading,questions}.py`, `questions/**`, `validators/**`, `test_entry_graph.py`, `test_bank_graph.py`, `test_grade_graph.py`, `test_sheets_graph.py`, `test_builders.py`) ≈ 8,000: plan a continuation |
| **j** | Graph II: authoring, media, build, sandbox, repair | `graph/{alignment,authoring,codegen,rendering,repair,sandbox,sanitizer}.py`; `graph/media/**`; `graph/nodes/{author,author_routers,authoring_media,build,build_routers,media_agent,repair}.py`; `graph/prompts/{author,build,media}.py`; `graph/validators/lesson.py`; `graph/schemas/{lesson,interactive}.py`; `sandbox/scripts/**`, `sandbox/src/**` (+ `sandbox/fixtures/` as data) | ≈ 3,100 Python + 1,127 JS | `tests/graph/test_{author_graph,build_graph,codegen,rendering,repair,repair_graph,sandbox,sanitizer,alignment}.py`, `tests/graph/media/**`, `tests/graph/nodes/test_{author,build,media_agent,repair}.py`, `tests/graph/prompts/**` |

Every backend source file is in exactly one slice (graph's 102 files are split between h, i and j; `lessons/` between a and g; `console/` between b and f). **B1: 10 slices; B2: 10 slices.** B2 slice a also checks that `credits.spec.ts` and the hold settle path agree; B2 overall must also run the backend suite with a minimal CI-like environment (orchestrator note) — give that to slice e (it owns `tests/conftest.py` and `config/`), reporting tests from every app.

### 4.2 B3 (backend security): 7 slices by attack surface

| Slice | Surface | Paths | Lines |
|---|---|---|---|
| **B3a** | Authentication, sessions, sign-in, Google, codes, mail, abuse, proxy/address | `backend/accounts/**`; `backend/config/{settings,urls}.py`; `backend/core/{checks,exceptions,proxy_probe}.py`; `frontend/app/api/[...path]/route.ts`, `frontend/lib/client-address.ts`, `frontend/proxy.ts` | ≈ 5,400 |
| **B3b** | Money I (credits, gate, holds, races, idempotency) | as B1/B2 slice a | ≈ 5,700 |
| **B3c** | Money II (payments, webhooks, refunds, console money) | as B1/B2 slice b | ≈ 3,700 |
| **B3d** | Lessons API: IDOR, answer leaks, forward-only, SSE, signed media, repair, sheets | `backend/lessons/**` (all, metering read for context) | ≈ 6,470 |
| **B3e** | Quizzes, onboarding, marketing, core audit/sync/health | `backend/quizzes/**`, `backend/onboarding/**`, `backend/marketing/**`, `backend/core/{audit/**,sync.py,health.py,views.py,urls.py,management/**}` | ≈ 4,100 |
| **B3f** | Staff console (404 contract, audit, erasure, probe making real calls, CSV export) | `backend/console/**` | 5,508 |
| **B3g** | LLM and untrusted content: prompt injection, secrets in errors, SSRF in media, generated-code sandbox | `backend/llm_registry/**`; `backend/graph/prompts/**`, `graph/media/**`, `graph/{sandbox,sanitizer,codegen,rendering}.py`, `graph/nodes/media_agent.py`; `sandbox/scripts/**`, `sandbox/src/**`; `frontend/components/lessons/lesson-sandbox.tsx`, `frontend/lib/sandbox-bridge.ts` | ≈ 7,000 (may need a continuation) |

**B3: 7 slices.** Each writes the endpoint matrix for its routes (section 2 gives Method, Path, View, Auth, Permission, Throttle).

### 4.3 F2 (frontend code): 6 slices

Tests (`*.test.ts`) beside each file belong to the same slice.

| Slice | Name | Paths (`frontend/`) | Source lines |
|---|---|---|---|
| **F2a** | App shell, routing, auth, API client | `app/**` except `app/console/**`; `proxy.ts`, `next.config.ts`, `package.json`, `eslint.config.mjs`, `tsconfig.json`; `components/{auth-provider,site-header,captcha-widget,code-boxes,confirm-dialog,form-field,provider-buttons,status-card,theme-toggle,markdown}.tsx`, `components/use-*.ts`, `components/brand/**`; `lib/{api,auth-api,auth-errors,auth-form,route-guard,safe-redirect,setup-marker,session-probe,client-address,sign-in-providers,captcha,pending-email,pending-topic,resend-clock,code-entry,browser-timezone,types,utils,format,initials,mailto,clipboard,plain-text}.ts` | ≈ 6,000 |
| **F2b** | Lesson page, viewer, build progress, follow-ups, sheets | `components/lessons/**` except the F2c files; `lib/{lessons-api,lesson-status,lesson-tabs,lesson-book,stage-view,pipeline,run-events,run-follower,stop-control,sandbox-bridge,journey,new-lesson,level-choice,star-scale,starting-point,mastery-options,study-sheets,cheat-groups,followup-links,followup-maker,followup-offer,page-links,plain-notes,action-refused,chips}.ts` | ≈ 4,700 |
| **F2c** | Tests, attempts, Quick check, quick quizzes, code editor | `components/lessons/{attempt-history,attempt-runner,question-input,test-results,test-tab-panel,result-parts,use-attempt-deck,flashcard-deck,quick-check,quick-check-answers,quick-check-done,practice-sheet-view,code-editor,code-editor-loader}.tsx`; `components/quizzes/**`; `lib/{attempt-flow,attempt-history,attempt-words,answers-view,question-inputs,question-solution,question-type-catalog,practice-session,deck-session,deck-motion,calibration-walk,code-languages,quiz-config-form,quiz-list,quiz-messages,quiz-names,quiz-progress,quiz-results,quiz-stage-view,quizzes-api}.ts` | ≈ 4,500 |
| **F2d** | Console I: shell, overview, usage, runs | `app/console/**`; `components/console/*.tsx`/`*.ts` (top level), `components/console/{overview,usage,runs}/**`; `lib/{console-api,console-charts,console-failure,console-filters,console-format,console-gate,console-nav,console-queries,console-url,chart-shapes,run-actions,run-filters,run-text,run-timeline,table-sort,unsaved-guard}.ts` | ≈ 4,700 |
| **F2e** | Console II: models, routing, settings, people, credits, payments, sign-in, testimonials, audit | `components/console/{models,routing,settings,people,credits,payments,signin,testimonials}/**`; `lib/{model-catalog,model-form,probe-queue,routing-draft,routing-profile,routing-save,routing-view,flow-settings-form,flow-bands,console-people,console-people-queries,console-audit}.ts`; `lib/console-credits/**`, `lib/console-signin/**`, `lib/console-testimonials/**` | ≈ 5,600 |
| **F2f** | Money and public pages: credits, payments, landing, legal, profile, onboarding, UI primitives, PDF | `components/{credits,payments,landing,legal,contact,ui,onboarding,profile}/**`; `lib/credits/**`, `lib/payments/**`, `lib/landing/**`, `lib/pdf/**`; `lib/{legal-document,legal-files,landing-content,contrast,onboarding-flow,topic-suggestions}.ts`; `content/legal/**` | ≈ 5,900 |

**F2: 6 slices.** F1 (design/UX/a11y/performance) and F3 (frontend security) are single runs over the whole frontend; F1 takes performance numbers from a production build (`next build` + `next start` into a temp dir, pointed at the mock backend) and labels any dev-server number.

## 5. L1 live-call matrix proposal

### 5.1 What runs

Synthetic topics and answers only; seeded personas; `make audit-up MODE=live` with the `default` profile (the only one whose bindings are seeded for both keys present: `GEMINI_API_KEY`, `GROQ_API_KEY`; OpenAI and Anthropic absent). Sequential, with backoff, inside Groq's free-tier limits.

| # | Topic | Language | Levels (profile `grade_or_year` set on the persona before each run) | Why |
|---|---|---|---|---|
| T1 | Asexual reproduction | en | Class 9–10 (Quick check), Class 6–8 (stars 2 → Foundation) | golden topic; earlier "no picture" (media) |
| T2 | Photosynthesis | en | Class 6–8 (Quick check), college (stars 4.5 → Expert) | golden topic; earlier `NaN` SVG render failure |
| T3 | Fractions and decimals | en | Class 6–8 (Quick check), Class 9–10 (stars 3) | maths with formulas: `quantitative` flag, numerical questions, `answer_expr`, LaTeX |
| T4 | Binary search | en | college (Quick check), Class 9–10 (stars 1 → Beginner, `prerequisites.plan`) | golden topic; programming (code answers in the quiz) |
| T5 | Fundamental Rights in the Indian Constitution | en | Class 9–10 (Quick check), college (stars) | history/civics: non-quantitative test (MCQ/MSQ only), no numerical |
| T6 | जल चक्र (The water cycle) | **hi** (Hindi persona) | Class 6–8 (Quick check), Class 9–10 (stars) | learner language Hindi: content language, validators on Devanagari, token cost |

Runs per topic: **Quick check ×5** (generate, validate, review; stop at the served quiz, then delete the lesson: 3 credits each, no lesson built) spread over the three levels; **full lesson ×2** (one Quick-check path answered with a scripted partial score, one self-rated); **quick quiz ×2** (a topic quiz with calibration and short/long answers where allowed, and a quiz from the topic's lessons with `existing_score`); **marking ×2** (the two quizzes' written answers through `test.grade`, with one prompt-injection answer and one off-topic answer; the lesson Tests are marked deterministically in the request); **retest ×2** (two Test retakes, `question_bank`); **sheets ×2** (both sheets on a ready lesson, grounded; and a sheets-only lesson from the topic by stars). Plus the earlier validator probes the agent file names (Quick check on Asexual reproduction, Photosynthesis, Fractions and decimals and the Hindi topic) — covered by the ×5 Quick checks.

### 5.2 Calls and tokens (estimate)

Basis: `docs/to_be_developed/model-strategy.md` §2.2 (532 live attempts, 20 lessons) and §2.4 "today" shape (≈ 32 successful calls per lesson: diagnostic 1.6, review 1, assess 1, plan 1, pages 4.4, test batches 2, interactive plan 1, media search 9, media verify 2.5, interactives 4, judge 1.3, compile 3, repair 0.5), token means from the same table (output includes thinking). Per run:

| Flow | Successful calls / run | Input tokens / run | Output tokens / run | Main layer in `default` |
|---|---|---|---|---|
| Quick check (generate ×1.6 + review) | 2.6 | 4.4K | 5.9K | Groq gpt-oss-120b (review on 20b); Gemini Flash on fallback |
| Full lesson | 32 | 55K | 30K | Gemini 3.6 Flash for 40K in / 22K out; Groq for 15K in / 7K out |
| Quick quiz (traits + calibration pool + 2 batches) | 4 | 5K | 6.5K | Flash (batches), 120b (pool), 20b (traits) |
| Marking (`test.grade`, incl. a validator retry) | 1.3 | 1.8K | 0.5K | Groq gpt-oss-120b |
| Retest (2 batches) | 2 | 4K | 4K | Flash |
| Sheets (cheat + revision) | 2 | 3K | 2.4K | Flash |

| | Per topic | × 6 topics |
|---|---|---|
| Runs | 15 (5 + 2 + 2 + 2 + 2 + 2) | **90** |
| Successful calls | ≈ 96 | **≈ 575** |
| Attempts incl. retries, repairs and fallbacks (× 1.25–1.5) | ≈ 120–145 | **≈ 720–870** |
| Input tokens | ≈ 160K | **≈ 0.96M** |
| Output tokens (incl. thinking) | ≈ 116K | **≈ 0.70M** |

The Hindi topic is likely to cost 1.5–2× its English equivalent in tokens (Devanagari tokenisation), adding ≈ 0.1–0.15M tokens.

### 5.3 Cost against `LIVE_MAX_COST_USD` (default **$2.00**; not set in `.env`)

Priced with the `ModelPrice` book (`llm_registry/prices.py`, read 2026-11-15; the run date is inside Gemini 3.6 Flash's promo window, which ends 2026-12-31): Gemini 3.6 Flash $0.75 in / $3.75 out per Mtok; Flash-Lite 3.5 $0.30 / $2.50; gpt-oss-120b $0.15 / $0.60; gpt-oss-20b $0.075 / $0.30.

| Flow (× 6 topics) | Notional cost |
|---|---|
| Quick checks (30) | ≈ $0.12 (on Groq; ≈ $0.70 if they spill to Flash) |
| Full lessons (12) at ≈ $0.118 each | ≈ $1.42 |
| Quick quizzes (12) | ≈ $0.23 |
| Marking (12) | ≈ $0.01 |
| Retests (12) | ≈ $0.22 |
| Sheets (12) | ≈ $0.14 |
| **Every call on its first layer** | **≈ $2.12** |
| **Expected** (billed invalid outputs and repair rounds, Groq daily-quota spill to Flash, Hindi tokens) | **≈ $2.3–3.2** |

**The requested matrix does not fit in $2.00.** Important for Checkpoint 3: `manage.py audit_spend` sums `ModelCall.cost_usd`, which is priced at these **paid** rates whatever tier the key is on, so on free-tier keys the spend is notional (the real bill is $0) but the cap still stops the run. Options for the user:

1. **Raise `LIVE_MAX_COST_USD` to $4.00 for L1** and run the full matrix (recommended if the Gemini key is paid; real spend ≈ the figure above).
2. **Reduced matrix that fits $2.00:** full lesson ×1 per topic (6 instead of 12), everything else as requested: ≈ $1.41 at first layer, ≈ $1.6–2.1 expected — still tight; drop the second Quick-check level per topic (×4 instead of ×5) for margin.
3. Run the Groq-heavy parts (Quick checks, marking) in full and the Gemini-heavy parts (lessons) on 3 topics only (T2, T3, T6).

### 5.4 Time under the free-tier limits

- **Groq free tier** (model-strategy §1, `[QR]`: 30 RPM, 1K RPD, **8K TPM**, **200K TPD** per model; the 250K TPM figure on Groq's other page is unresolved): the matrix puts ≈ 340K tokens on gpt-oss-120b (Quick checks, pool, grading, the lessons' diagnostic) and ≈ 300K on gpt-oss-20b (review, assess, interactive plan, media search) — **both over 200K a day**, so either two calendar days, or the overflow falls through to Gemini Flash after the daily-quota 429 (raising cost by ≈ $0.5). At 8K TPM a Quick-check call (≈ 4.6K tokens) runs at most once per ≈ 35 s: the 30 Quick checks alone take ≈ 30–45 min.
- **Gemini**: the default profile sends ≈ 19 calls per lesson to Gemini (pages, test batches, verify, interactives, judge, compile, plan, repair) and ≈ 2 per quiz/retest/sheet run: ≈ **300 Gemini calls** in total. Seeded `rpm_limit` 10 (Flash) / 15 (Flash-Lite) is not the bottleneck. **If the key is free tier**, the ≈ 20 requests/day per model seen in the phase 9.8 runs make this **≈ 7–8 days** with Flash and Flash-Lite together — not viable; **on a paid Tier 1 key** there is no daily cap at this volume.
- **Wall clock on paid keys:** ≈ 10–15 min per full lesson (observed Flash 39–66 s per successful heavy call, Flash-Lite ≈ 6 s; the sixth live run took 24 min for the whole golden suite), ≈ 1–2 min per Quick check, quiz, retest or sheet run: 12 lessons ≈ 2–3 h, 30 Quick checks ≈ 45 min, 48 other runs ≈ 1.5 h → **≈ 4.5–6 h of run time**, spread over **2 days** if Groq's daily token cap is respected.

L1's mock-mode part (failure injection through `/_control/fail`: invalid JSON, rejected output, timeout, 429, 401 on each layer, and the refund on each failure) costs nothing and has no quota.

## 6. Total planned agent runs

| Stage | Runs |
|---|---|
| 0 (this) | 1 |
| B1 | 10 |
| B2 | 10 |
| B3 | 7 |
| B4 | 1 |
| F1 | 1 |
| F2 | 6 |
| F3 | 1 |
| L1 | 1 (+ 1 likely continuation: the live matrix spans ≥ 2 days) |
| X1 | 1 |
| X2 | 1 |
| V | ≈ 3 (batched by report, Critical/High only) |
| D1 | 1 |
| X3 | 1 |
| **Planned** | **45** |
| Expected continuations (B1g/B2g, B1i/B2i test volume, B3g, L1) | ≈ 5 → **≈ 50 runs** |

## 7. Commands run (Stage 0, no secret output)

- `git rev-parse HEAD 'audit-baseline-2026-11-21^{commit}'`, `git diff --stat audit-baseline-2026-11-21`, `git status --short`
- `wc -l` / `find` over `backend/`, `frontend/`, `tests/`, `sandbox/`, `docs/`
- `backend/.venv/bin/python <scratch>/urls_dump.py` (walks `get_resolver()`; prints routes and view classes only), then a scratch script that formats section 2
- `grep` over the code for env reads, throttles, checks, tasks, class names, node names
- `grep -cE '^NAME=.+' .env` for `GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `LIVE_MAX_COST_USD`, `DJANGO_SECRET_KEY` (presence only; `.env` was never printed)
- `df -h /` (27 GB free)
