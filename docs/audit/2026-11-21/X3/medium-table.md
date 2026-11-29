| ID | Merged in | Title | Where | Size | Note |
|---|---|---|---|---|---|
| B1a-001 |  | Plan periods write ledger rows through the ledger's private `_Books`, in a two-way coupling between `Ledger` and `Perio… | backend/credits/ledger.py:35,95,283-299, Ledger.__init__ | M |  |
| B1a-002 |  | The price of a Retry is decided twice (quote and charge), and three places re-query "the last flow run" | backend/credits/retry.py:23-29, RetryQuote.of | S |  |
| B1a-003 |  | "Staff gives or takes credits" is implemented twice (Django admin action and the console), and the audited "before" bal… | backend/credits/admin.py:77-115, adjust_credits | M |  |
| B1a-004 |  | The wallet view re-derives the balance and spend order, and the credits views build their response dicts by hand | backend/credits/views.py:58-77, WalletView.get | M |  |
| B1a-005 |  | The hourly reserve reconciler finds each reserve's run with an unindexed JSON lookup, and the hourly audit scans the wh… | backend/credits/reconcile.py:47,56, HoldReconciler.run | M |  |
| B1a-006 |  | `credits.tick` has no time limit and no single-flight guard, and under `acks_late` it is redelivered after 10 minutes | backend/credits/tasks.py:6-9, backend/config/settings.py:143,152-153,… | S |  |
| B1a-007 |  | Account erasure lives in `credits` and makes an app-level import cycle with `console` | backend/credits/erasure.py:1-299, UserDataMap | M |  |
| B1a-008 | B3d-006, B1c-008, B3e-010 | The runner's failure message sends model-registry internals and raw exception text to the learner | backend/lessons/runner.py:31-48, FailureMessage.of | S |  |
| B1b-002 |  | The clawback ends queued plan periods without the wallet lock that `PeriodActivator` uses to start them | backend/payments/clawback.py:37-44, ClawbackService.on_refund | S |  |
| B1b-003 |  | The console's credit-settings and plan PATCH skip `Model.clean()`, which contradicts "accepted exactly when the model's… | backend/console/services/credit_config.py:96-105, CreditConfig._update | S |  |
| B1b-007 |  | The five-minute reconciler has no per-order isolation: one bad order stops every later order and the refund sweep, ever… | backend/payments/reconcile.py:74-93, OrderReconciler.run | S |  |
| B1c-004 |  | `OllamaProfile.reasoning_kwargs` narrows the base signature (Liskov), so any Ollama binding crashes the resolver for ev… | backend/llm_registry/profiles.py:283-287, :131 | S |  |
| B1c-005 |  | Binding resolution and "is this binding usable" are re-implemented in five places, and the copies have already drifted | resolver.py:148-182, RegistryResolver._resolve_binding | M |  |
| B1c-007 |  | Error classification is duck-typed on attribute names; the Gemini client drops the status, so a spent daily quota is re… | backend/llm_registry/retry.py:34-73, is_retryable | M |  |
| B1c-014 |  | LLM-01: the in-place repair runs only when the client *returns* its parse failure; on the paths that raise (OpenAI-comp… | backend/llm_registry/gateway.py:176-201, _try_model | M |  |
| B1c-015 | B2c-003 | A reply cut off at the output cap is accepted as valid on Groq and Gemini (partial-JSON parsing, `finish_reason` never… | backend/llm_registry/outputs.py:68-73, StructuredOutputAdapter.interp… | S |  |
| B1c-018 |  | The gateway's failure tests use fakes that cannot express the real clients' failure contracts, and the one real-client… | tests/llm_registry/conftest.py:107-133, FakeChat | M |  |
| B1d-001 | B2d-013 | Handing a mail to Celery is not isolated: a broker outage turns a committed sign-up, reset or take-over into a 500 and… | backend/accounts/mail/tasks.py:37-57, CeleryDispatch.__call__ | S |  |
| B1d-002 |  | Issuing a session is written out in three places and `update_last_login` is called by hand in five | backend/accounts/views.py:74-81, _PublicAuthView.signed_in_response | S |  |
| B1d-003 |  | The Google "last step" re-implements the register form's validation by hand, and its serializer is only decorative | backend/accounts/views.py:477-492, OAuthFinishView.post | S |  |
| B1d-004 |  | `EmailLock` rows (canonical email addresses, with or without an account) are never purged | backend/accounts/purge.py:34-55, AccountsPurge.run | S |  |
| B1e-001 | B2e-010 | The forwarded-header probe takes "nothing found" as a pass, so the launch check cannot fail when run as documented | backend/core/proxy_probe.py:65-85, ForwardedHeaderProbe.run | M | V: High -> Medium |
| B1e-002 |  | The API error formatter writes nested-serializer errors as Python reprs and gives Django's 404/403 the code "error" | backend/core/exceptions.py:18-35, ApiErrorFormatter._validation_error | S |  |
| B1e-003 |  | Catalogue suggestion pages are cached for 30 days, so editing `catalogue.json` (the documented extension path) has no e… | backend/onboarding/service.py:35-42, TopicSuggester.suggest | S |  |
| B1e-004 |  | The Supabase sync matches rows by primary key only, which is unsafe for the 26 integer-pk models, and re-reads every ta… | backend/core/sync.py:70-91, DatabaseSyncer._copy | M |  |
| B1e-005 |  | No task time limits, beat entries that never expire, and nothing watching that beat is alive | backend/config/settings.py:143-156, CELERY_TASK_ACKS_LATE | M |  |
| B1f-001 |  | The usage CSV export is not streamed under ASGI; Django loads every row into memory first | backend/console/services/usage.py:168-183, UsageCsv.rows | M |  |
| B1f-002 |  | The run timeline's phase table is keyed on module names; 14 non-failure nodes show as "other", and a name collision dec… | backend/console/services/runs.py:72-107, NodePhases.MODULES | M |  |
| B1f-003 |  | A routing binding's eleven fields are mapped by hand in five places | backend/console/services/routing.py:52-78, ProposedNode.of | M |  |
| B1f-004 |  | "Validate, then write" is enforced by a view, not by the routing writer | backend/console/views/routing.py:66-104, NodeDetailView.put | S |  |
| B1f-005 |  | The two sign-in support services copy their unlock, reason check and refusal exception; "a live code" is defined inline… | backend/console/services/learner_verification.py:22-33, 99-118, 122-1… | M |  |
| B1f-006 | B2f-008 | A staff Retry's audit entry records the lesson's stage after the retry, not before it | backend/console/services/runs.py:221-232, RunActions.retry | S |  |
| B1g-002 |  | Deleting a lesson while a run is in flight does not stop the worker, and the erase can be undone by it | backend/lessons/services.py:276-288, LessonService.delete | M |  |
| B1g-004 |  | Deleting a lesson (or its owner) in the Django admin skips `LessonErasure` and the run clean-up | backend/lessons/admin.py:29-42, LessonAdmin | S |  |
| B1g-005 |  | The lesson detail loads every attempt six times; the list loads every sheet's content to count it | backend/lessons/serializers.py:191-241, LessonSummarySerializer._atte… | M |  |
| B1g-006 |  | The "ask the gate, create lesson and run, dispatch" pipeline is copied nine times in this slice (thirteen in the repo),… | GraphRun.objects.create(, services.py:179,256,342,458,496,590 | L |  |
| B1g-007 |  | Only the follow-up service has a real-thread concurrency test; the other lesson-lock critical sections are tested one c… | tests/lessons/test_followups.py:264-295, AttemptService.start | M |  |
| B1h-001 |  | The lenient quiz join (QZ-07) is untested, while a test header claims it | backend/graph/nodes/questions.py:107-142, QuestionRound.__init__(stri… | S |  |
| B1h-002 |  | List, detail and recommendation reads load large JSON columns they do not need, and read attempts up to three times | backend/quizzes/views.py:94, get_queryset | S-M |  |
| B1h-003 |  | `topic.traits` runs inside learner requests with a per-layer budget, no overall cap, and no negative cache | backend/quizzes/traits.py:58-84, GatewayTopicTraits.judge | M |  |
| B1i-002 |  | The stored numerical answer is rounded, the tolerance is chosen by the model and tied to nothing: the exact value can b… | backend/graph/questions/finisher.py:47, done["answer"] = round(value,… | S |  |
| B1i-003 |  | `FlowState` (75 keys, seven graphs), `SHARED_KEYS` and `Branch` are three hand-kept copies that already disagree, and L… | backend/graph/state.py:43-151, FlowState | S |  |
| B1j-003 | B3g-009 | The media SSRF guard resolves, then lets `httpx` resolve again, and it is a blacklist with gaps | backend/graph/media/downloader.py:37-54, UrlGuard.check | M |  |
| B1j-004 |  | A search result whose host does not resolve crashes the whole lesson build | backend/graph/media/downloader.py:43-55, UrlGuard.check | S |  |
| B1j-006 |  | The media agent and the code-fix loop are checkpointed into Postgres, although the docs and a test say they are not | backend/graph/builder_base.py:16-20, build(self, checkpointer=None) | S |  |
| B1j-007 |  | A review fix that rewrites a test question with the same wording keeps the old question and answer key in the database | backend/graph/nodes/author.py:396-403, FixItemNode.replaced | S |  |
| B1j-008 |  | A Markdown image or link in the lesson text breaks the build or the viewer, and a CSP violation can never be repaired o… | sandbox/src/scope/markdown.tsx:138-145, a | M |  |
| B1j-009 |  | Media attribution is incomplete and `source_url` is never shown, against the data-model spec | sandbox/src/scope/figure.tsx:16-24, backend/graph/media/licenses.py:1… | M |  |
| B2a-001 |  | A plan edited to 0 credits or 0 days is accepted; a 0-credit period then breaks every movement of the buyer's wallet | backend/credits/plans/activator.py:62-73, PeriodActivator._start | S |  |
| B2a-003 | B1a-011 | PR-19: the `streak.repair` price can be edited and changes nothing; repair cost comes from `CreditSettings.repair_cost` | backend/credits/earning/repair.py:69-76, StreakRepairService.outlook | S |  |
| B2a-004 |  | SK-01: `CreditSettings.repair_window_hours` is editable and read by no code | backend/credits/models.py:405, CreditSettingsAdmin | S |  |
| B2a-006 |  | `credits.spec.ts` flake: the null body came from a non-JSON `GET /lessons/{id}`, not from a credits refusal; the harnes… | e2e/tests/credits.spec.ts:138-147, e2e/support/api.ts:20-27 | S |  |
| B2a-007 |  | Persistent DB connections (`CONN_MAX_AGE=60`) under the ASGI server: Django runs each request in its own thread, so con… | backend/config/databases.py:18,35-36, DB_CONN_MAX_AGE | S |  |
| B2a-008 |  | Test gaps in money branches: lost settlements, a failing gate, a key reused across movement types, and the learner's re… | credits/reconcile.py:71, self.gate.settle(...) | M |  |
| B2b-002 |  | An abandoned checkout is never released: three of them lock a learner out of buying for about a day | backend/payments/checkout.py:79-87, CheckoutService._open | M |  |
| B2c-001 |  | A provider key added after the registry was first resolved is never picked up | backend/llm_registry/resolver.py:110-115, _resolved_dicts | S |  |
| B2c-005 | L1a-006 | A binding's own output cap is never checked against the node's minimum or the model's maximum | backend/llm_registry/models.py:357-379, NodeModelBinding.problems | S |  |
| B2c-009 |  | The resolver cache is cleared before the transaction commits, so another worker can re-cache the old registry for good | backend/llm_registry/signals.py:13-19, post_save | S |  |
| B2d-003 |  | No test pins the defaults of the code, lock, sign-up, rate-limit, JWT and retention numbers | backend/config/settings.py:269-303,332-339,360-377, AUTH_* | S |  |
| B2e-001 |  | A catalogue page in another language that shares topics with an earlier page cannot be translated, so it falls back to… | backend/onboarding/translation.py:17-25, TopicTranslator.translate | S |  |
| B2e-002 | B2c-016 | 87 tests in six apps depend on the environment, 62 of them through one regex | tests/support/mail.py:26, B2e/run2-attribution.txt | M |  |
| B2e-003 |  | The limits, lifetimes and windows owned by `settings.py` are mostly not pinned: mutating them breaks no test | backend/config/settings.py, PUBLIC_PAGES_THROTTLE_RATE | S |  |
| B2f-001 |  | The reason typed to approve a sign-up is not scrubbed when that learner is erased | backend/console/services/signups.py:128-137, PendingSignups.approve | S |  |
| B2f-002 |  | Lesson settings accept values the graph cannot use; an integer in `media_sources` crashes the media tool builder | backend/console/services/flow_settings.py:25-38, FlowSettingsService.… | S |  |
| B2f-003 | B1c-003, F2e-008 | The model test (probe) makes up to four or five provider calls a click outside the gateway: unmetered, unbudgeted, igno… | backend/console/services/probing.py:25-50, ModelProbeService.probe | M |  |
| B2f-004 |  | Switching off the only provider or model of a required step is accepted, and the overview does not mention it | backend/console/services/registry.py:59-72, ProviderService.update | S |  |
| B2f-005 | F2d-008 | Staff reads of learner data are not logged (backend side of F2d-008, confirmed) | backend/console/views/runs.py, rejected_output | S |  |
| B2g-001 |  | An answer stored while the queue is down can never be resumed: Retry feeds the thread `True`, and the lesson stays fail… | backend/lessons/services.py:79-87, RunDispatcher.dispatch | S |  |
| B3a-002 | B2e-004 | The template `DJANGO_SECRET_KEY` mints a staff session with no password (B2e-004 deepened: the auth view raises it to H… | .env.example:21, DJANGO_SECRET_KEY=change-me-to-a-long-random-string | S | V: High -> Medium |
| B3a-003 |  | A 6-digit code can be guessed at about 15 tries per hour per account for ever, and for an unverified account a login co… | backend/accounts/verification/login.py:42-61, LoginVerification.resend | M |  |
| B3a-004 |  | `POST /auth/password/forgot` is measurably slower for an address that has an account (timing enumeration) | backend/accounts/views.py:252-261, ForgotPasswordView.post | S |  |
| B3a-005 |  | The backend's `RedirectPolicy` lets `/%2e%2e//evil.com` through, and after a real Google sign-in the browser lands on e… | backend/accounts/redirect.py:20-33, RedirectPolicy.safe_next | S |  |
| B3a-006 |  | A stranger can stop one person from signing up, verifying or resetting, for an hour at a time, indefinitely | backend/accounts/views.py:187-192, VerifyView | M |  |
| B3a-007 | B2d-016 | The Django admin login has no rate limit at all (B2d-016 confirmed; staff password is the only factor) | backend/config/urls.py:10, path("admin/", admin.site.urls) | S |  |
| B3c-001 |  | A refund that arrives while part of the purchase is reserved forfeits the reserve as well: the learner loses credits th… | backend/credits/ledger.py:251-279, Ledger.claw_back | M |  |
| B3d-003 |  | Stop and Delete refund in full whatever work was done, and nothing limits concurrent builds or Stops: a learner can mak… | backend/lessons/services.py:265-288, cancel | M |  |
| B3d-005 |  | Only 3 of the 27 routes are throttled; the ones that cost model, browser or database work without credits are open | backend/config/settings.py:263-305, DEFAULT_THROTTLE_CLASSES | S |  |
| B3e-001 |  | The two request-time model calls are bounded per user only: unique input defeats the cache, they share the provider's r… | backend/quizzes/traits.py:72-84, GatewayTopicTraits.judge | M |  |
| B3e-004 |  | A learner's free text in an onboarding "reason" line forces a model call on every request and overwrites the translatio… | backend/onboarding/translation.py:15-27, TopicTranslator.translate | M |  |
| B3e-005 | B1e-006 | The public `/api/health` leaks versions and driver error text, is unthrottled, and costs a database connection, a Redis… | backend/core/views.py:15-36, HealthView | S |  |
| B3e-006 |  | Testimonials are published under a real name with no link to the account, no consent record, and no mention in the Priv… | backend/marketing/models.py:8-58, Testimonial | S-M |  |
| B3e-007 |  | The Supabase sync copies a developer's whole database, including staff accounts, password hashes and refresh tokens, in… | backend/core/sync.py:56-91, DatabaseSyncer | M |  |
| B3f-001 |  | One staff session reads every learner's data and can erase learners irreversibly, with no brake, no step-up, no undo an… | backend/console/views/erasure.py, services/erasure.py:69-88 | M | V: High -> Medium |
| B3f-002 |  | Erasure leaves a person's words in three places: the append-only ledger, the change log, and the published landing-page… | backend/console/services/wallets.py:66, self.ledger.adjust(user, amou… | M |  |
| B3f-003 | B2f-011, B3g-010 | A provider's `base_url` sends the provider's key to any URL and fetches any IP address, and the model test shows the re… | console/serializers.py:ProviderUpdateSerializer.base_url, URLField | S |  |
| B3g-002 | B1j-001 | The scan accepts 13 more ways to the global object, to a string `eval`, to navigation and to the DOM (on top of B1j-001… | sandbox/scripts/check.mjs:128-149, StringLiteral | M |  |
| B3g-003 |  | The repair endpoint hands the learner's own text to the code-writing model, uncharged, and the result runs on the server | backend/lessons/serializers.py:491-493, message | M |  |
| B3g-004 |  | Learner text is interpolated into 16 prompt classes with no delimiter and no "this is data" rule; the assessed level is… | backend/graph/prompts/base.py:44-60, learner_text | M |  |
| B3g-005 | B1j-005 | The GIPHY key is written to the process log on every search, and the redactor does not reach the places that matter | backend/graph/media/sources.py:133, self.get({"api_key": self.api_key… | S |  |
| B3g-006 |  | There is no content-safety layer for a product used by school students, and the one image gate fails open | backend/graph/prompts/*, grep -rniE "safe\|child\|minor\|inappropriat… | M |  |
| B3g-008 | F2f-002 | The "AI request logs are deleted after 90 days" promise is false, and "technical details only" is also not true | frontend/content/legal/privacy.md:100-101, backend/accounts/purge.py:… | S |  |
| B4-002 |  | `check --deploy` passes the template key, a 5-character key, `DJANGO_DEBUG=true` and insecure cookies; most "required"… | backend/core/checks.py:20-34, DeploySecurityChecks.secret_key | S | V: High -> Medium |
| B4-003 |  | The deploy checks run only when someone runs `check --deploy`; no container runs them at start, and the worker and beat… | core/checks.py:60-67, accounts/mail/checks.py:101 | S |  |
| B4-004 |  | One uvicorn process runs every sync view one at a time; no worker count, no request time limit, no Redis socket timeout | docker-compose.yml:115-117, uvicorn … --reload --lifespan off | M | V: High -> Medium |
| B4-006 |  | One Celery queue and four slots for everything: a lesson build waits as long as minutes, the sign-in mail, payment reco… | docker-compose.yml:121-124, --concurrency 4 | M | V: High -> Medium |
| B4-008 |  | Nothing bounds or alerts on model spend; credits do not cap it and the console budget only displays | config/settings.py, CONSOLE_MONTHLY_BUDGET_USD | S | V: High -> Medium |
| B4-009 |  | Redis is one server for the queue, locks, throttles, pub/sub and a pickle cache, with no password, memory limit or TLS… | docker-compose.yml:96-110, config/settings.py:136-166 | M |  |
| B4-010 | B3b-005 | The app's database role owns the append-only ledger, so its trigger can be dropped; one role also does everything | credits/migrations/0002_ledger_append_only.py, credits_transaction_ap… | M |  |
| B4-011 |  | Supabase as the database: the sync defaults to on and needs a `local` host that production does not have, and RLS is no… | config/settings.py:103-107, core/management/commands/bootstrap.py:12-… | M | V: High -> Medium |
| B4-012 |  | Migrations run from `bootstrap` in every backend container start: two containers race, the worker has no ordering, and… | docker-compose.yml:115-118, core/management/commands/bootstrap.py | M |  |
| B4-013 |  | Beat: interval schedules on an ephemeral file mean the daily purge may never run, exactly one beat is not enforced, and… | config/settings.py:148-158, CELERY_BEAT_SCHEDULE | S |  |
| B4-014 |  | Health, logging and error reporting are not production grade: one health route, 6 s with Redis down, no container probe… | core/health.py, core/views.py | M |  |
| B4-015 | B2d-002 | Tables that are never purged grow without limit: model calls, checkpoints, refresh tokens, sessions, runs; the privacy… | accounts/purge.py:41-62, config/settings.py:148-158 | M |  |
| B4-016 | B1g-033 | Lesson media files are written to local disk by the worker and read by the web process: they need a shared volume or ob… | lessons/models.py:225, MediaAsset.file | M |  |
| B4-017 | B3a-008 | Dependencies: Django is behind a fixed security release, versions are floors, base images float, no advisory scan runs… | backend/uv.lock, django 5.2.17 | S |  |
| B4-019 |  | The first-deploy steps are not written down for a production host, and the registry seed is not part of `bootstrap` | docs/getting-started/local-setup.md, core/management/commands/bootstr… | S |  |
| D1-002 |  | [BLOCKER] Staff surfaces need an edge gate before launch, and HTTP Basic auth in front of the console silently signs st… | backend/accounts/authentication.py:20-32, CookieJWTAuthentication.aut… | S | V: High -> Medium |
| D1-003 |  | Containers can reach everything: Docker's published ports bypass ufw, and every container has egress to the internet, t… | docker-compose.yml, ports: | M |  |
| D1-004 |  | Logs are never rotated or expired, and they hold OAuth codes, signed media URLs and the GIPHY key; the Privacy page pro… | docker-compose.yml, logging: | S |  |
| D1-005 |  | No release pipeline: CI builds only the development image for tests, so no versioned production image exists to deploy,… | .github/workflows/ci.yml, lint | M |  |
| D1-008 |  | On Render the worker and the web service cannot share a disk, so every lesson image would be a 404 there without object… | backend/lessons/models.py:225, MediaAsset.file | M |  |
| D1-010 |  | On Vercel the `/api` proxy is a function: the build's event stream and long requests are cut at the function's maximum… | frontend/app/api/[...path]/route.ts, export const dynamic = "force-dy… | S |  |
| D1-011 |  | The lesson harness cannot get a real CSP header from the edge: it is a `srcdoc` document whose policy lists the app's o… | frontend/components/lessons/lesson-sandbox.tsx:36,51,99-100, HarnessB… | M |  |
| F1-001 |  | Credit history shows every spend twice, as "Reserved N credits" and then "Used N credits … 0" | /wallet/history, backend/credits/words.py:92-97 | S |  |
| F1-002 |  | Every signed-in page scrolls sideways at 360 px once the balance has three digits | components/site-header.tsx:47-75, SiteHeader | S |  |
| F1-003 |  | The Buy page reads like a subscription and does not say what a plan's credits do at the end of the period | /buy, components/payments/plan-card.tsx | S |  |
| F1-004 |  | A spend that is still running shows up on the Study sheets tab as "Writing more study sheets" | components/lessons/study-material-view.tsx:40,134, const writing = le… | S |  |
| F1-005 |  | After a failed Test the result page leads with paid offers: a pop-up over the score, then ten "Make a lesson on this" b… | components/lessons/followup-dialog.tsx, components/lessons/test-resul… | M |  |
| F1-006 |  | Inputs and the default button are 32 px tall: most tap targets in the app are under 44 px | components/ui/input.tsx:11, h-8 | M |  |
| F1-023 |  | When the API fails, eight learner pages show only "Request failed (500)": no words for a student, no Try again | lib/api.ts:139, detail ??  | M |  |
| F1-025 |  | Mobile performance: the landing's hero takes 4.2 s to paint and the dashboard and lesson pages shift as they load | app/page.tsx, components/landing/hero.tsx | M |  |
| F2a-001 | B2d-001, F3-001 | Open redirect: `RedirectPolicy.safeNext("/.//evil.example")` returns `//evil.example`, and the route guard redirects to… | frontend/lib/safe-redirect.ts:368-377, RedirectPolicy.safeNext | S | V: High -> Medium |
| F2a-002 |  | "Send a new code" on the reset-password screen never works when the sign-up check (Turnstile) is on | frontend/app/auth/reset/reset-form.tsx:80-93, resend | S |  |
| F2a-004 |  | A session that ends while the app is open is never handled: the UI keeps showing the learner as signed in and each scre… | frontend/lib/api.ts:68-80, components/auth-provider.tsx | S |  |
| F2a-005 |  | `PlainText.of` damages LaTeX: `\frac{1}{2}` becomes "12", `$5 and $10` loses its dollars | frontend/lib/plain-text.ts:314-336, lib/pdf/lesson-pdf.tsx:19 | S |  |
| F2a-007 |  | Typed API responses are hand-written and unchecked | frontend/lib/types.ts, lib/api.ts:77 | L |  |
| F2b-001 |  | Follow-up and quiz-result lessons are treated as lessons that had a quick check | lib/pipeline.ts:175-178, PipelinePaths.of | S-M |  |
| F2b-002 |  | The sandbox bridge does not bound numbers that generated code sends (`pages.count`, `height`) | lib/sandbox-bridge.ts:27, count | S |  |
| F2b-003 |  | Arrow keys turn the lesson page even while a tab, radio, option or tree item has focus | lib/lesson-book.ts:157-166, BookKeys.direction | S |  |
| F2b-004 |  | Quick check review shows raw `$...$` LaTeX and backticks as plain text | components/lessons/quiz-review.tsx:165,170,175,178, components/lesson… | S-M |  |
| F2b-005 |  | Any error event from the iframe starts an automatic LLM repair, without the learner doing anything | sandbox/src/runtime.tsx:21-22, error | S |  |
| F2b-006 |  | "Fixing a glitch on this page" overlay has no timeout and no way out except the menu | components/lessons/lesson-viewer.tsx:112-129, follow | S-M |  |
| F2c-002 |  | After the last warm-up answer the quiz page refetches the quiz in a tight loop until the worker advances the stage | components/quizzes/calibration-runner.tsx:34-36, app/quizzes/[id]/pag… | S |  |
| F2c-003 |  | Leaving the Test tab or quiz page while the questions are being written shows a false "We couldn't get your questions r… | lib/attempt-flow.ts:72-84, AttemptPreparation.run | S |  |
| F2c-004 |  | The number box sends exactly what was typed: decimal commas, thousands separators and the Unicode minus reach the backe… | components/lessons/question-input.tsx:90-105, NumberBox | S-M |  |
| F2c-005 |  | `inputMode="numeric"` and `"decimal"` give iOS (and some Android) learners a keypad with no minus sign, so negative ans… | lib/question-inputs.ts:102-105, NumberInput.inputMode | S |  |
| F2c-006 |  | Every quick quiz that has not been taken yet reads "Being marked" in the list | lib/quiz-list.ts:21-35, QuizList.status | S |  |
| F2c-007 |  | A kind of question hidden after the topic changes stays in the request, and the server then refuses it where the learne… | components/quizzes/quiz-wizard.tsx:58-72, setJudged | S |  |
| F2c-008 |  | A new question card is never announced to a screen reader, and focus is dropped when Continue disables itself | components/lessons/flashcard-deck.tsx:83-128, components/quizzes/cali… | S-M |  |
| F2c-009 |  | Question stems go through Markdown, but options, correct answers, criteria and feedback are plain text; the test prompt… | components/lessons/attempt-runner.tsx:191, components/lessons/result-… | M |  |
| F2c-010 |  | If a code-editor language pack fails to load, the answer box never appears and the card cannot be answered | components/lessons/code-editor.tsx:46-76, void (pack ? pack() : Promi… | S |  |
| F2d-001 |  | Two console requests that meet the expired-session 404 together: the second gives the 404 back and the whole console tu… | lib/console-api.ts:333-348, send | S-M |  |
| F2d-002 |  | A failed background refresh is invisible: Overview and Usage keep drawing the last good numbers, health pills included | components/console/overview/overview-view.tsx:49, if (error && !data) | S |  |
| F2e-001 |  | A refund is asked from the provider in one click, with no confirmation of the amount, and a blank box means "all that r… | components/console/payments/payments-view.tsx:260-305, RefundBox | S |  |
| F2e-002 |  | Give/take credits, and the "work costs nothing" switch, need no confirmation, have no cap, and the switch needs no reas… | components/console/people/wallet-view.tsx:83-110, adjust | S-M |  |
| F2e-003 |  | The Plans section says a purchase keeps what it cost and gives, but a plan edit changes in-flight and past purchases (B… | components/console/credits/credits-view.tsx:182, :22-28 | S |  |
| F2e-004 |  | Prices, plans and credit rules save immediately with no review step, and the boxes accept 0 and up to 999,999,999 | components/console/credits/credits-view.tsx:131-167, save | M |  |
| F2e-005 |  | "Credit rules" lists every setting generically: two boxes do nothing (CP2) and none has help text | components/console/credits/credits-view.tsx:205-212, Object.keys(sett… | S-M |  |
| F2e-006 |  | The model form's two price boxes edit the legacy price, which the server ignores once the model has a dated price row | components/console/models/model-dialog.tsx:80-84,172-173, price | S |  |
| F2e-007 |  | The change log cannot describe 20 of the 29 actions it receives, including every money, people and sign-in action | lib/console-audit.ts:7, AREA_OF | M |  |
| F2f-003 |  | The policy and Terms rely on parental consent for under-18s; the product has no way to give or check it | frontend/content/legal/privacy.md:103-112, terms.md:11-13 | S |  |
| F2f-004 |  | PDF export prints Hindi as garbage, drops common maths symbols and flattens fractions | frontend/lib/pdf/lesson-pdf.tsx:8-16, lib/pdf/study-pdf.tsx:9-15 | M |  |
| F2f-005 |  | Error text uses `text-destructive` (3.3 to 3.8:1) instead of `destructive-text`, in every destructive alert | components/ui/alert.tsx:12, text-destructive | S |  |
| F2f-006 | X2-003 | Onboarding "Start my quick check" spends 3 credits and shows no price | app/onboarding/onboarding-view.tsx:141-152,225-227, start5 | S |  |
| F2f-007 |  | A learner who abandons a checkout has no way to clear it, and the message blames "payments being confirmed" for up to a… | components/payments/use-buy.ts:19-34, useRef | M |  |
| F3-002 | F2a-006 | No Content-Security-Policy, no clickjacking protection and no other security header on the app | frontend/next.config.ts, headers() | M |  |
| F3-003 | F2a-016 | Model-written Markdown can load remote images and link anywhere (tracking and exfiltration channel) | frontend/components/markdown.tsx:11-26, Markdown | S |  |
| F3-004 |  | The lesson sandbox is weaker than the docs and the Privacy page claim ("cannot reach the internet") | sandbox/src/harness.html, frontend/public/sandbox/harness.html:7 | M |  |
| F3-005 |  | Next.js 16.3.6 is behind a long list of advisories (none reachable by this app's features), and the CLI `shadcn` sits i… | frontend/package.json, "next": "16.3.6" | S |  |
| F3-006 |  | The `/api` proxy buffers whole request bodies in memory, with no size limit, for anyone | frontend/app/api/[...path]/route.ts:44-52, body: hasBody ? await requ… | S |  |
| L1a-001 |  | Hindi text loses every vowel sign in the shared normaliser: concept checks always pass, distinct words collide, and ret… | backend/graph/normal.py:27-29, Normal.text | S |  |
| L1a-002 |  | Nothing checks or randomises where the right answer sits; only the prompt asks for variety | backend/graph/prompts/diagnose.py:53-55, graph/validators/diagnostic.… | S | V: High -> Medium |
| L1a-004 |  | The quick-quiz and lesson-Test question writers never see the learner's class or year | backend/graph/prompts/quiz.py:42-56, WriteQuizQuestionsPrompt.user | S |  |
| L1a-005 |  | The grading prompt puts the learner's own quiz topic in front of the grader unframed, so a hostile topic can talk the g… | backend/graph/prompts/grading.py:38, return f'Topic: "{subject["topic… | S | V: High -> Medium |
| L1a-010 |  | The Quick-check prompt hands the model the learner's profile but never says what to do with it, and Class 7 learners ge… | backend/graph/prompts/diagnose.py:65-71, BAND_MEANINGS["hard"] | S |  |
| L1a-017 | B1i-014 | The "reveals another answer" rule spends Hindi Quick-check attempts on the topic's own core term | backend/graph/validators/diagnostic.py:48-62, _independence | S |  |
| X1-002 |  | Stopping a run works on the server but the browser reports failure, because the reply is an empty 202 and the client al… | backend/lessons/views.py:775-780, RunCancelView.post | S |  |
| X1-003 | F2a-003 | The seven creation endpoints that accept an `Idempotency-Key` never get one, and a repeated call makes a second lesson… | POST /lessons, POST /lessons/{id}/followups | S |  |
| X1-004 |  | There is no timeout on either side of the seam, so a stalled Redis hangs every throttled call, and the work still happe… | backend/config/settings.py:160-166, CACHES | M |  |
| X1-005 |  | Whatever the server writes in `detail` is shown to students: framework sentences, a wait in seconds, and the proxy's "T… | lib/api.ts:139, detail ?? "Request failed (N)" | M |  |
| X1-006 |  | A frontend origin outside `DJANGO_CSRF_TRUSTED_ORIGINS` turns every unsafe call, sign-in included, into a raw 403 | backend/config/settings.py:30-36, http://localhost:{FRONTEND_PORT} | S |  |
| X1-007 |  | The OpenAPI schema fails its own live data, so it cannot be a contract gate or a type source | backend/lessons/serializers.py, LessonSummary | M |  |
| X1-012 |  | The event stream through the Next proxy is read, not run: compression, serverless time limits, and a session that canno… | frontend/app/api/[...path]/route.ts:46-62, upstream.body | S |  |
| X2-001 |  | On a slow connection, text typed in the topic box before the scripts load is shown but ignored | /lessons/new, /quizzes/new | S |  |
