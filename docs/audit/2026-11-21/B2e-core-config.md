# B2e: backend functionality, slice e (core, config, marketing, onboarding) and the minimal-environment suite

- **Stage:** B2 (backend functionality), slice e, plus the audit-wide run of the whole backend suite in a CI-like environment · **Agent:** backend functionality reviewer · **Model:** Sonnet 5.5, effort high
- **Baseline:** `audit-baseline-2026-11-21` = `c56dc680c3c238d948894a63bb2b21cc09182bcb`. The main working tree matches the tag (only `docs/audit/` and `prompt` are untracked). Every run below was made in a throwaway worktree from the tag (`../socra-proof-B2e`, compose project `socra-b2e`), which has no `.env`.
- **Date:** 2026-11-23 · **Mode:** mock, tests only (no live call, no audit stack, no browser) · **Live tokens / spend:** none
- **Scratch and raw output:** `docs/audit/2026-11-21/B2e/` (see "Commands run")

## Summary

The slice does what the product and its docs promise on almost every path: the 67 defaults I compared with the brief and the specs are all right, the onboarding router, pager, reasons, cache keys and fallback are pinned by tests that fail when mutated (14 of 16 onboarding mutations killed), the testimonial consent rule holds on the public page, and the health, error-shape and deploy-check code behaves as written. Four things are wrong or weak:

- **Non-English onboarding breaks on the pages that overlap an earlier page** (B2e-001, Medium, Confirmed). The translator sends only the topics it has not translated yet, but the real reply schema refuses fewer than four, so the page falls back to English, spends a model call and is never fixed. The tests use a fake model that accepts any count.
- **87 tests read the environment** (B2e-002, Medium, Confirmed). A CI-like run is clean twice (7,567 tests, 0 failed, 5 skipped), and the key-dependent failures behind PR #1's revert are fixed (provider keys present: 0 failures). With a perturbed but harmless `.env` (about 100 variables, all fake), 87 tests fail in six apps, 62 of them through one regex in `tests/support/mail.py`.
- **The numbers in `settings.py` that this slice owns are mostly not pinned** (B2e-003, Medium, Confirmed by mutation, 10 of 14 survived): the browser and server lifetimes of the public pages, the 30-day suggestion cache, the 60 a minute public limit, the idempotency window, the media URL life and even the `DJANGO_DEBUG` default change with no failing test.
- **`core.E001` passes the `.env.example` placeholder and any short key** (B2e-004, Medium, Confirmed), so the deploy check does not catch the documented mistake.

Also confirmed: B1e-001 (the forwarded-header probe passes on a vulnerable site, proof test) and the two known test dependencies (B2c-016 budgets, B2c-021 Redis). The Redis one has a side effect nobody listed: one test leaves a real task in the broker (B2e-005). With Redis down, onboarding and the landing endpoints answer 500 against the docs (B2e-006) and `/api/health` takes 6.1 s (B2e-007). A blank integer variable stops all three processes at import with a message that does not name it (B2e-008). One Low finding lists every outdated doc line the checkpoint asked for (B2e-009).

| Severity | Count | IDs |
|---|---|---|
| Critical | 0 | |
| High | 0 | (B1e-001, High, is confirmed here as B2e-010 and stays B1e's) |
| Medium | 4 | B2e-001, B2e-002, B2e-003, B2e-004 |
| Low | 5 | B2e-005, B2e-006, B2e-007, B2e-008, B2e-009 |
| Info | 2 | B2e-010, B2e-011 |

## The whole backend suite in a minimal, CI-like environment (orchestrator note 1)

**How.** A worktree from the tag has no `.env`, so `docker-compose.yml`'s `env_file: path ./.env, required: false` supplies nothing, as on the GitHub runner. The shell was empty (`env -i HOME PATH`; the host has none of the key or Django variables anyway). Only the published host ports were moved (`REDIS_PORT`, `POSTGRES_PORT`), because the host runs its own Redis on 6379. Command: `ci.yml`'s, with `-n 4` instead of `-n auto` and `-m 'not live and not payments_live'`, on the in-memory `db-test` Postgres and the compose Redis. Raw output and JUnit XML are in `B2e/`.

| Run | Environment | Result |
|---|---|---|
| 1 | CI-like (no `.env`) | **7,567 tests: 0 failed, 0 errors, 5 skipped** (`graph/test_quiz_sources.py:69`, a documented skip). Per app: accounts 656, config 17, console 555, core 88, credits 1,080, e2e 79, graph 2,521, lessons 1,181, live (offline checks) 48, llm_registry 371, marketing 33, onboarding 181, payments 490, quizzes 267 |
| 4 | the same again | the same: 0 failed (so the suite is stable, run to run, at 4 workers) |
| 2 | **perturbed `.env`**: about 100 variables, every value different from its default, every key fake, plus a network block (proxy variables to a closed local port, so no client could leave the machine). The file was overwritten while I attributed the failures; `B2e/perturbed.env` is the 78 variables that the attribution used (every failure of run 2 is explained by them) | **87 failed**, 7,475 passed, 5 skipped |
| 3 | CI-like, but `REDIS_HOST=127.0.0.1` (nothing listens) | **9 failed** (all `tests/lessons`), 7,553 passed |

**Run 2, attributed.** I re-ran only the 87 failing tests once per variable group, with just that group's values (`B2e/bisect_env.py`, `run2-bisect.json`, full list in `B2e/run2-attribution.txt`). Every failure is explained by one group (6 tests fail with two):

| Group (variables) | Tests | What reads it |
|---|---|---|
| `AUTH_CODE_DIGITS` (7) | 62 | `tests/support/mail.py:26` parses the mailed code with `\b(\d{6})\b`; `accounts` (test_views, test_views_oauth, test_views_reset, test_views_timezone, test_views_verify, verification/test_account_ready, verification/test_concurrency), `console` (test_learner_verification, test_signups) and `credits/test_signup_grant.py` all sign up through it |
| `AUTH_CODE_TTL_MINUTES`, `AUTH_CODE_MAX_ATTEMPTS`, `AUTH_LOCK_STRIKES`, `AUTH_LOCK_MINUTES`, `PENDING_SIGNUP_HOURS`, `SIGNUP_TICKET_MINUTES` | 9 | `accounts/test_views.py::test_register_starts_a_signup...` (cookie life 86,460 s), the five-tries tests in `test_views_verify`/`test_views_reset`, `verification/test_concurrency.py::test_five_simultaneous_wrong_guesses...`, `console/test_signups.py` (2), `console/test_learner_verification.py` (2) |
| `OAUTH_STATE_MINUTES`, `OAUTH_FINISH_MINUTES` | 2 | `accounts/test_views_oauth.py` (cookie lives 660 s, 960 s) |
| `AUTH_CODE_*_RATE` (cooldown, send, check) | 3 | the cooldown tests in `test_views_verify`, `test_views_reset`; `test_the_limits_count_by_the_canonical_email...` |
| other `*_THROTTLE_RATE` | 6 | `console/test_access.py::test_the_limit_is_120_a_minute_unless_the_environment_says_otherwise` (the name says it knows), `onboarding/test_views.py::test_the_default_limit_is_thirty_a_minute`, four in `config/test_credits_settings.py` (`credits_quote`, `payment_order`, `payment_status`, `payment_webhook`) |
| `LLM_REASONING_BUDGET_LOW/MEDIUM/HIGH` | 3 | `llm_registry/test_resolver.py::test_reasoning_precedence_and_translation`, `test_profiles.py::test_translation_per_provider[...]` x2 (= B2c-016, confirmed) |
| `CONTACT_EMAIL` | 1 | `accounts/test_views_oauth.py::test_a_takeover_tells_the_address_the_account_has...` |
| `REJECTED_OUTPUT_RETENTION_DAYS` | 2 | `accounts/test_purge.py` (the "14 days" pair) |
| `CONSOLE_MONTHLY_BUDGET_USD`, `USD_INR_RATE` | 3 | `console/test_overview.py::test_spend_is_zero...` (budget 25), `console/test_usage.py` x2 (rupee cost) |
| `PAYMENT_ALLOW_FAKE_GATEWAY` | 1 | `config/test_credits_settings.py::TestPaymentSettings::test_the_fake_gateway_is_off_by_default` |
| `ACTION_GATE` / `ACTIVITY_SINK` | 1 | `credits/test_switch_on.py::TestTheDefaults::test_the_gate_is_the_credit_gate_and_the_sink_earns_credits` |
| provider keys present (`GEMINI/GROQ/OPENAI/ANTHROPIC/GIPHY`) | **0** | PR #3's autouse fixture works: no test in the suite depends on a key being present or absent |
| `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=true`, `AUTH_COOKIE_SECURE`, `TRUSTED_PROXY_COUNT=2`, JWT lifetimes, `AUTH_PROVIDERS_ENABLED=google`, `AUTH_ALLOW_FAKE_PROVIDER`, ports, media, SSE, lock, idempotency and cache TTLs | **0** | either overridden by the tests or not asserted (see B2e-003 for the second case) |

`LLM_TRACING` was **not** run, as the audit rules forbid setting it, even with a fake value and no network. B2c-016 reports the third `llm_registry` dependency (`management/test_probe_models.py::test_probes_the_given_model_and_runs_a_node`) and its own breach; I take its result as it stands.

**Run 3, Redis unreachable.** The nine are exactly B2c-021's: `lessons/test_views.py::TestDetail::test_keeps_the_quiz_scores_after_a_reload`, `lessons/test_views.py::TestRuns::test_the_event_stream_of_a_finished_run_ends_after_the_snapshot_and_done`, `lessons/test_events.py` (seven: the publisher, the stream and the late-connection cases). Root cause and one side effect in B2e-005.

**Not testable here.** Dependence on the date or the hour of day: the suite has no freezing library (`freezegun`, `time_machine`, `libfaketime` are all absent from the image; installing one was outside the rules), `grep` finds no `datetime.now()`, `date.today()` or `timezone.now().date()` in `tests/`, and the three in `backend/` are in other slices (`accounts/emailrules/snapshot.py:38`, `llm_registry/recorder.py:26`, `console/services/prices.py:23`: a UTC date for a price of the day). Django also pins `TIME_ZONE = "UTC"` for the process, so the host's IST does not leak into a container run. I could not check the 18:30 to 24:00 UTC window, where the IST and UTC dates differ.

## Spec-compliance table

Sources: `00-product-brief.md` §3 digest (rows that touch this slice), §4.4, §5; `docs/reference/onboarding.md`; `docs/reference/api.md`; `docs/architecture/design.md` §4.2, §4.14, §4.27. "Mutation" ids refer to the table at the end of this report. OK means the code is right and a test fails when it breaks.

| Rule | Verdict | Evidence | Finding |
|---|---|---|---|
| RL-01 `public_pages` 60 a minute per client address | OK in code; the default is UNTESTED | default `60/min` (`B2e/settings_vs_spec.py`); `PublicView` uses `ScopedRateThrottle`; the 429 and per-address cases are tested with a patched rate (`test_public_testimonials.py`); K06 (61/min) **survived** | B2e-003 |
| RL-01 `topic_suggestions` 30 a minute per learner | OK, but the test that pins it reads the environment | `TopicSuggestionsView.get_throttles`; O12 (no throttle) and K07 (31/min) killed; `test_the_default_limit_is_thirty_a_minute` fails when the variable is set | B2e-002 |
| RT-03 suggestion cache 30 days | OK in code; the default is UNTESTED | `ONBOARDING_SUGGESTION_TTL_S` 2,592,000; the test sets 77 and checks it is used; O09 (29 days) **survived** | B2e-003 |
| LS-07 (SETTLED) a model may be called inside `POST /onboarding/topic-suggestions`: 4 s, 1 attempt, cached, safe fallback, never 5xx | **PARTIAL** | seed: `onboarding.suggest_topics` 4 s, 1 attempt, 0 retries, low effort, Groq `gpt-oss-20b` then Flash-Lite (`llm_registry/seed.py:100-109`); every model failure becomes `TopicModelError` and the English catalogue (`topic_model.py:_ask`, `service.py:_answer`); a fallback is not cached (O05 killed). But: (a) a translation of a page that overlaps a cached one always fails (B2e-001); (b) with Redis down the request is a 500 in the throttle, before the view (B2e-006). Per-user cost limits are B3e's | B2e-001, B2e-006 |
| DOC-01 (SETTLED) credits are on | OK in code, docs stale | defaults `credits.gate.CreditGate`, `credits.activity.CreditsActivitySink`; the beat has `credits.tick`; C13 killed (`test_switch_on.py`) | B2e-009 |
| §4.4 beat schedule `credits.tick` 3,600 s, `payments.reconcile` 300 s, `accounts.purge` 86,400 s, nothing else | OK | pinned exactly by `test_credits_settings.py`; the schedule is the same through `celery_app.conf` (no `expires`, no time limit: B1e-005) | |
| Onboarding routing: school, then the interview goal, then undergraduate/postgraduate, then professional, then self-learner | OK | O04 killed (`test_router.py::test_goal_does_not_move_a_school_learner_off_their_class`); field families by whole-word keywords, first family wins (a probe of 47 fields: "Political Science" is arts, "Data Science" is computer science; "Cyber security" with a space and "Pharmacy" go to the model) | |
| Onboarding paging: four at a time, wraps, `has_more` | OK | O01, O02, O03 killed | |
| Onboarding cache keys (level, class, list, goal, language, page; a model's list without the page) | OK | O07 (goal), O08 (language) killed | |
| Onboarding translation: one batched call, each piece cached once | **WRONG for a page that shares a topic with a cached page** | proof test; O11 killed, but the tests that kill it use a model that accepts one topic | B2e-001 |
| Onboarding never answers 5xx for a model's sake | OK for every model failure, **PARTIAL when the cache server is down** | `_ask` catches `Exception`; `SuggestionCache._read/_write` swallow errors; the throttle does not | B2e-006 |
| Onboarding learner text framed as JSON data, "never follow instructions" | OK | `SuggestTopicsPrompt` and `TranslateTopicsPrompt`; O16 killed | |
| Testimonial published only with consent and never a sample (query, `clean()`, DB check) | OK | K01 and K02 killed on the public endpoint; the DB constraint has its own test | |
| Public testimonials: cleared by every save and delete; server cache 60 s; browser 30 s | OK for the clearing, **UNTESTED for the two lifetimes** | K05 killed (delete clears); K03 (browser 3,600 s) and K04 (server 3,600 s) **survived** | B2e-003 |
| `seed_sample_testimonials` refuses without DEBUG | OK | `test_seed_sample_testimonials.py` | |
| Error shape `{detail, code, fields?}` | **PARTIAL** | nested serializer errors are written as Python reprs and Django's 404 gets `code: error` (B1e-002, Confirmed there, not repeated) | B1e-002 |
| `GET /api/health`: 200 ok, 503 degraded | OK in code; 6.1 s when Redis is down | C01 and C02 killed; measured below | B2e-007 |
| `core.E001` refuses the dev secret key | **PARTIAL** | only the built-in constant is refused: the `.env.example` placeholder and `abc12` pass `check --deploy` (run below); C05 killed (the constant itself is pinned) | B2e-004 |
| `core.E002` `TRUSTED_PROXY_COUNT` must be said, not defaulted | OK; a blank value crashes the import first | C04 killed; `TRUSTED_PROXY_COUNT=` stops settings | B2e-008 |
| Forwarded-header probe tells a vulnerable front door from a good one | **WRONG when run as documented** | B1e-001: confirmed by proof test | B2e-010 |
| Supabase sync inserts only, never overwrites | OK for the same key, **PARTIAL for integer keys** | C07 killed; `sync_to_supabase` is 0% covered; B1e-004 | B1e-004 |
| Tests never reach Supabase; `TESTING` mode | OK | `test_databases.py`; B1e-007 for the implicit switch | |
| Brief §5 configuration defaults (67 values: AU-01 to AU-04, AU-10, AU-11, RL-01, RT-01, RT-03, LS-05, LLM-06, §4.4, §5 flags) | OK, 67 of 67 | `B2e/settings_vs_spec.py` run in the CI-like container, output in `B2e/misc-checks.txt` | B2e-003 for what is not pinned |
| `makemigrations --check --dry-run`; `spectacular --validate --fail-on-warn` | OK | "No changes detected"; exit 0 | |
| `audit_seed` runs only with DEBUG, no Supabase and a 12-character password; `audit_spend` fails over the cap | OK | `SeedGuard`, `AuditSpend.report` (equal to the cap is within budget); `core/audit/*` is 100% covered; the request bodies the seed sends match the real serializers (read against `LessonCreateSerializer`, `QuizCreateSerializer`) | |

## Findings

### B2e-001: A catalogue page in another language that shares topics with an earlier page cannot be translated, so it falls back to English, costs a model call every time and is never fixed
- Severity: Medium
- Confidence: Confirmed (the real catalogue, router, cache, translator and `GatewayTopicModel`, with the model's reply written by a fake that follows the prompt; the reply is checked by the real schema)
- Category: correctness
- Where: `backend/onboarding/translation.py:17-25` (`TopicTranslator.translate`), `backend/onboarding/schemas.py:17` (`TopicSuggestions.topics`, `min_length=4`), `backend/onboarding/topic_model.py:58-64` (`GatewayTopicModel.translate`), `tests/support/fakes.py:154-164` (`FakeTopicModel.translate`), `tests/onboarding/test_translation.py:59-67`
- Evidence:
  ```python
  missing = [t for t in topics if any(self._cache.get_translation(language, text) is None for text in self._texts(t))]
  ... self._model.translate(language, missing)          # 1 to 3 topics when part of the page is cached
  # schemas.py: the one reply schema of the node, also used for translating
  topics: list[SuggestedTopic] = Field(min_length=4, max_length=8)
  ```
  The catalogue lists have 9 (Classes 6, 7), 10 (Classes 8 to 12), 8, or 6 topics, and a page is four wrapped round the list. `Class 9` in Hindi: page 0 is topics 0 to 3, page 1 is 4 to 7, page 2 is 8, 9, 0, 1. Topics 0 and 1 are cached, so only two are sent.
  Proof (`B2e/test_b2e_proofs.py::test_b2e_001...`, `B2e/proof-run.txt`): Class 9, Hindi, pages 0, 1, 2, through `TopicSuggester` + `GatewayTopicModel` + a fake gateway that answers with as many topics as it was sent and validates the reply with the real schema:
  ```
  topics sent to the model per call: [4, 4, 2]
  onboarding suggestions fell back to the catalogue: ValidationError: 1 validation error for TopicSuggestions
    topics  List should have at least 4 items after validation, not 2 [type=too_short]
  AssertionError: fell back to English: fallback (model calls: [4, 4, 2])
  ```
  `test_fully_cached_topics_are_not_sent_and_a_partly_cached_one_is_sent_whole` pins "only B went out" with `FakeTopicModel`, which accepts any count; the real contract refuses fewer than four.
- Impact: a learner who chooses Hindi, Spanish, French or German (the Hindi persona is one of the product's own test cases) and presses "show other topics" gets English topics, with `source: fallback`, from the page that overlaps a page already translated. It is not a one-off: the two missing topics are never translated (the failure caches nothing), so every later request for that page makes the same failing model call (up to 4 s per layer, two layers, a real token cost, and the learner's 30 a minute), for everyone in the same class, for as long as the translations of the overlapping topics stay cached (30 days). It also depends on the order of requests: whichever page is asked second after an overlap breaks. English learners are not affected. The step never fails (LS-07 holds), which is why nobody has seen it.
- Recommended fix: give `translate` its own reply schema (`TopicTranslations`, `min_length=1`, `max_length=8`) in `onboarding/schemas.py` and use it in `GatewayTopicModel.translate`; keep `TopicSuggestions` at four for `suggest`. Tests: (1) in `tests/onboarding/test_service.py`, a service built on `GatewayTopicModel(FakeGateway.respond(...))` (as in `B2e/test_b2e_proofs.py`) asks Class 9 in `hi` for pages 0, 1, 2 and expects `source == "catalogue"` for all three and a third call of two topics; (2) make `FakeTopicModel.translate` refuse fewer than four, or delete it in favour of the gateway fake, so the service tests cannot accept what production refuses. Fail-without: the proof test fails on the baseline and passes with the new schema.
- Fix size: S
- Related: LS-07; `docs/reference/onboarding.md` "Another language"; B1e-018 (the translation reads)

### B2e-002: 87 tests in six apps depend on the environment, 62 of them through one regex
- Severity: Medium
- Confidence: Confirmed (run 2 and the per-group re-runs)
- Category: test-gap
- Where: `tests/support/mail.py:26`; the test list in the table above and in `B2e/run2-attribution.txt`; `tests/conftest.py` (no pinning of the env-driven settings; the only guard is `tests/llm_registry/conftest.py`'s fixture for provider keys)
- Evidence: see "Run 2, attributed". With `AUTH_CODE_DIGITS=7`, `re.search(r"\b(\d{6})\b", ...)` returns `None` and 62 tests fail with `AttributeError: 'NoneType' object has no attribute 'group'`. With `CONSOLE_THROTTLE_RATE=121/min` the test named `test_the_limit_is_120_a_minute_unless_the_environment_says_otherwise` fails. Provider keys, `DJANGO_DEBUG=true`, `AUTH_COOKIE_SECURE=true`, `TRUSTED_PROXY_COUNT=2` and the JWT lifetimes break nothing.
- Impact: the incident behind this audit note (27 tests failing on `main` because of two keys in a developer's shell, and an automatic revert) was one case of a class that is still open. CI has no `.env`, so CI stays green; a developer who tunes a limit, a retention window, a budget or the code length in `.env`, or an operator who copies production values into a test run, gets red tests with a message that does not mention the environment. `.env.example` (and `docker-compose.e2e.yml`, which raises the throttles for the browser stack) shows that tuning is normal.
- Recommended fix: (1) one autouse fixture in `tests/conftest.py` that sets, on the `settings` object, every env-driven value the tests assume (`AUTH_CODE_*`, `PENDING_SIGNUP_HOURS`, `SIGNUP_TICKET_MINUTES`, `OAUTH_*_MINUTES`, the `DEFAULT_THROTTLE_RATES` dictionary, `LLM_REASONING_BUDGETS`, `CONTACT_EMAIL`, `*_RETENTION_DAYS`, `CONSOLE_MONTHLY_BUDGET_USD`, `USD_INR_RATE`, `PAYMENT_ALLOW_FAKE_GATEWAY`, `ACTION_GATE`, `ACTIVITY_SINK`), the way `tests/llm_registry/conftest.py` does for keys; (2) the tests that exist to pin a *default* (`test_the_default_limit_is_thirty_a_minute`, the four in `test_credits_settings.py`, `test_the_default_retention_of_refused_outputs_is_14_days`, `test_the_fake_gateway_is_off_by_default`, `test_the_gate_is_the_credit_gate...`) should read `settings.py` in a fresh interpreter with an empty environment, as `tests/config/test_password_hashers.py` does, so they pin the default and ignore the environment (this is also the fix for B2e-003); (3) make the code length independent of the digit count in `support/mail.py` (`\b(\d{4,10})\b` over the known digits setting); (4) add a `make test-dirty-env` target (or a CI job) that runs the suite with `B2e/perturbed.env` as `.env` and the proxy block, and expect 0 failures. Fail-without: that run fails on the baseline with the 87 tests above.
- Fix size: M
- Related: B2c-016 (3 of the 87), the PR #3 fix, brief §8 item 8, B1e-007

### B2e-003: The limits, lifetimes and windows owned by `settings.py` are mostly not pinned: mutating them breaks no test
- Severity: Medium
- Confidence: Confirmed (mutation of each default in the throwaway worktree; table at the end)
- Category: test-gap
- Where: `backend/config/settings.py` (`PUBLIC_PAGES_THROTTLE_RATE` 60/min, `ONBOARDING_SUGGESTION_TTL_S` 30 days, `IDEMPOTENCY_TTL_S`, `MEDIA_URL_TTL_S`, `SSE_HEARTBEAT_S`, `FLOW_RUN_LOCK_TTL_S` and the others in the mutation table), `backend/marketing/views.py:BROWSER_CACHE_S`, `backend/marketing/testimonials.py:TTL_S`
- Evidence: of 14 numbers and defaults mutated one at a time, **10 survived** (`B2e/mutation-results.json`, table at the end). Survivors: the browser lifetime of the public pages (30 s to 3,600 s, K03), the server cache of testimonials (60 s to 3,600 s, K04), `PUBLIC_PAGES_THROTTLE_RATE` (60 to 61 a minute, K06), `ONBOARDING_SUGGESTION_TTL_S` (30 to 29 days, O09), `FLOW_RUN_LOCK_TTL_S` (600 to 601, C08), `IDEMPOTENCY_TTL_S` (24 h, C09), `MEDIA_URL_TTL_S` (6 h to 7 h, C10), `SSE_HEARTBEAT_S` (C11), `AUTH_COOKIE_SECURE` (default false to true, C16) and **`DJANGO_DEBUG` (default false to true, C17), run against `tests/accounts`, `tests/payments` and `tests/llm_registry` as well as the slice**. Killed: topic suggestions 30 a minute (K07, by a test that reads the environment), credits on by default (C13), the rupee rate (C14), the fake gateway off by default (C15).
- Impact: the numbers the privacy policy, the API docs and the brief state can change in a one-line edit with no failing test. Two of them matter beyond tidiness: `BROWSER_CACHE_S` (a browser or proxy keeps `/api/public/testimonials` for as long as it says, so a testimonial whose consent was withdrawn keeps showing; the mutation made it an hour) and `ONBOARDING_SUGGESTION_TTL_S` (how long a wrong catalogue entry lives). This is the same finding as B2d-003 for the settings this slice owns.
- Recommended fix: `tests/config/test_settings_defaults.py`, in the style of `test_credits_settings.py` but reading `config/settings.py` in a subprocess with an empty environment (so it also fixes B2e-002): one assertion per number in `B2e/settings_vs_spec.py` (67 values; the script is the table), and one test each for `Cache-Control: public, max-age=30` and the 60-second testimonial cache (`PublicView.BROWSER_CACHE_S`, `PublicTestimonials.TTL_S`: assert the header value and that a second request inside 60 s does not query, a third after `freeze` does). Fail-without: `B2e/mutation_runner.py` must then report no survivor for K03, K04, K06, O09 and the C-series.
- Fix size: S
- Related: B2d-003, RL-01, RT-03, LS-05, RL-03

### B2e-004: `core.E001` refuses only the built-in development key, so the placeholder in `.env.example` and any short key pass `check --deploy`
- Severity: Medium
- Confidence: Confirmed (`manage.py check --deploy` run; output in `B2e/misc-checks.txt`)
- Category: security
- Where: `backend/core/checks.py:20-34` (`DeploySecurityChecks.secret_key`)
- Evidence:
  ```
  DJANGO_SECRET_KEY=change-me-to-a-long-random-string  (the .env.example value)  -> no core.E001
  DJANGO_SECRET_KEY=abc12                                                          -> no core.E001
  (no key at all)                                                                  -> core.E001
  ```
  The key signs the JWTs (`SIMPLE_JWT["SIGNING_KEY"]`) and the media URLs. The only other guard is Django's `security.W009` (a warning, which does not fail `check --deploy`).
- Impact: an operator who copies `.env.example` and forgets the key line deploys with a public, guessable signing key: anyone can mint a session for any user id. `core.E001` exists to stop exactly this and does not. Likelihood is moderate (the template placeholder is the first thing a new `.env` holds); impact is account takeover.
- Recommended fix: in `DeploySecurityChecks.secret_key`, refuse the dev constant, any value starting `change-me`, `django-insecure-` or `dev-`, and any key shorter than 50 characters or with fewer than 20 distinct characters; add them to `tests/core/test_checks.py` (the placeholder, a short key, a long random key passes). Fail-without: delete the new branches and the placeholder test fails. B4 / D1 own the deployment view of the same line (brief early warning 4).
- Fix size: S
- Related: brief §8 item 4; B1e-011 (the unused `errors()`)

### B2e-005: Nine tests need a live Redis, and one of them leaves a real task in the broker
- Severity: Low
- Confidence: Confirmed (run 3; the queue length measured before and after the test)
- Category: test-gap
- Where: `tests/lessons/test_events.py` (7 tests), `tests/lessons/test_views.py::TestRuns::test_the_event_stream_of_a_finished_run_ends_after_the_snapshot_and_done`, `tests/lessons/test_views.py::TestDetail::test_keeps_the_quiz_scores_after_a_reload` (`:458`)
- Evidence: run 3 (`REDIS_HOST=127.0.0.1`): exactly these nine fail (`redis.exceptions.ConnectionError`). Eight use the real pub/sub on purpose (`lessons/events.py:123`). The ninth posts a diagnostic attempt that reaches `lessons/tasks.py:36` (`CeleryTaskQueue.enqueue`) because no queue fake is installed for it:
  ```
  redis-cli LLEN celery   before: 0
  pytest .../test_keeps_the_quiz_scores_after_a_reload
  redis-cli LLEN celery   after:  1      (header task = lessons.resume_flow, args = [<a run id>])
  ```
  After the whole suite the broker holds that one message; the cache databases are empty (the tests use an in-process cache).
- Impact: `make test` runs on `db-test` but on the **same Redis as the dev stack**. With `make up` running, the dev worker consumes the test's `lessons.resume_flow`, finds no such run in the dev database and logs an error (`FlowRunner.execute` does `GraphRun.objects...get(pk=run_id)`). The other eight publish on the dev Redis's `runs` channel. In CI there is no worker, so nothing happens. Also a laptop without Redis gets nine red tests with a connection error.
- Recommended fix: under `TESTING`, set `CELERY_BROKER_URL = "memory://"` and `CELERY_RESULT_BACKEND = "cache+memory://"` in `config/settings.py` (so no test can reach a real broker), and give that test the `RecordingQueue` the other tests use; mark the eight pub/sub tests `@pytest.mark.redis` and skip them with a reason when Redis does not answer (the same convention as `migration`), keeping them in CI. Fail-without: run 3 should then report 0 failures and 8 skips, and the `LLEN` check 0.
- Fix size: S
- Related: B2c-021 (the nine); B1e-007

### B2e-006: With the cache server down the onboarding and landing endpoints answer 500, against the doc's "Redis being down reads as an empty cache"
- Severity: Low
- Confidence: Confirmed (proof test: the exception reaches the client)
- Category: correctness
- Where: `backend/onboarding/views.py:15-18` (`ScopedRateThrottle` in the default cache), `backend/marketing/views.py:17-30` (`PublicView`, same throttle, then `PublicTestimonials.listing` uses `cache.get`), `docs/reference/onboarding.md` "Never in the way"; `settings.py:160-166` (`RedisCache`, no tolerance)
- Evidence: `B2e/test_b2e_proofs.py::test_b2e_004...` signs in, checks the endpoint answers 200, then points `CACHES` at an unreachable Redis. All three requests raise (the test client re-raises what Django turns into a 500), and the traceback of the first goes through `rest_framework/views.py:364 check_throttles -> throttle.allow_request` before the view runs:
  ```
  Internal Server Error: /api/onboarding/topic-suggestions   redis.exceptions.ConnectionError: Error 111 connecting to 127.0.0.1:1
  Internal Server Error: /api/public/testimonials            redis.exceptions.ConnectionError
  Internal Server Error: /api/public/pricing                 redis.exceptions.ConnectionError
  ```
- Impact: `SuggestionCache` is written never to be the reason a learner is not helped, and its tests prove it, but the throttle that runs before the view uses the same cache and raises, so the step the doc says "may not fail" fails, and so do `GET /api/public/testimonials` and `/api/public/pricing` (the landing page's money numbers). With Redis down the app is mostly down anyway (B2d-007 shows every throttled auth endpoint too), so the harm is the false promise and the missed cheap win: the landing page could stay up.
- Recommended fix: wrap the throttle (a `ForgivingScopedRateThrottle` that allows the request when the cache raises, logging once) for the public and onboarding views, or set `IGNORE_EXCEPTIONS` through `django-redis`; and make `PublicTestimonials.listing` fall back to the query when the cache fails. Test: the proof test with `status_code == 200`. Decide on the policy for the paid endpoints separately (fail closed is right for money).
- Fix size: S
- Related: B2d-007, B1e-006

### B2e-007: `/api/health` takes 6.1 s when Redis is down, not the 1 s the code intends
- Severity: Low
- Confidence: Confirmed (timed in the container; connection refused and DNS failure both)
- Category: performance
- Where: `backend/core/health.py:80-90` (`CeleryHealthCheck`, `control.ping(timeout=1.0)`); `backend/core/views.py:15-36`
- Evidence:
  ```
  REDIS_HOST=127.0.0.1       redis ok=False 0.0 s    celery ok=False reported_latency_ms=6064
  REDIS_HOST=redis-down.invalid   redis ok=False 0.0 s    celery ok=False reported_latency_ms=6061
  ```
  The Redis check answers at once (a 2 s connect timeout); the Celery check waits for the broker connection to give up (kombu retries) and then reports `no workers`, not a timeout.
- Impact: a load-balancer or uptime probe with a 5 s timeout sees "no answer" instead of the documented `503 degraded` during a Redis outage, so the outage looks like a network failure and the detail is lost. The endpoint is public and unthrottled (B1e-006), so each probe holds a request thread for 6 s. A black-holed Redis (packets dropped) would take longer; not measured, as it needs an unroutable address.
- Recommended fix: in `CeleryHealthCheck.probe`, open the connection with `app.connection_for_read().ensure_connection(max_retries=0, timeout=1)` before the ping, or run the three checks in a thread pool with an overall 2 s budget and report the slow ones as failed. Test: a `CeleryHealthCheck(app=<app with an unreachable broker>)` returns in under 2 s.
- Fix size: S
- Related: B1e-006, B1e-005

### B2e-008: A blank integer variable stops the web process, the worker and beat at import, with a message that does not name it; `TRUSTED_PROXY_COUNT=` contradicts `core.E002`
- Severity: Low
- Confidence: Confirmed (settings imported in the container with each variable set to the empty string)
- Category: correctness
- Where: `backend/config/settings.py:308` (`env.int("TRUSTED_PROXY_COUNT", default=1)`) against `:312` (`bool(env.str("TRUSTED_PROXY_COUNT", default="").strip())`), and every `env.int(...)` and `Decimal(env(...))` in the file
- Evidence:
  ```
  TRUSTED_PROXY_COUNT=''  -> ValueError: invalid literal for int() with base 10: ''
  JWT_ACCESS_MINUTES='', LLM_REASONING_BUDGET_LOW='', DB_CONN_MAX_AGE='', REDIS_PORT='', POSTGRES_PORT='', FLOW_RUN_LOCK_TTL_S='' -> the same
  USD_INR_RATE=''         -> decimal.InvalidOperation
  DJANGO_ALLOWED_HOSTS='' -> imports, ALLOWED_HOSTS == [] (every request is then a 400 with DEBUG off)
  CONSOLE_MONTHLY_BUDGET_USD='' -> imports; the console overview fails later
  DJANGO_SECRET_KEY=''    -> ImproperlyConfigured (named)
  ```
- Impact: compose's `${X:-default}` treats a blank as the default and the docs say every variable has a working default, so a `.env` with a blank value (a common way to say "unset") works in compose interpolation and then kills Django. The line-312 `TRUSTED_PROXY_COUNT_EXPLICIT` was written to treat a blank as "not said", so `core.E002` can never be reached by a blank value: the process dies first. The error names neither the variable nor the file.
- Recommended fix: one small `Settings` helper class (not a module function, per CLAUDE.md) that reads a variable, treats a blank as absent and names the variable in its error; use it for every `env.int`/`Decimal`; make `ALLOWED_HOSTS` fall back to the default on a blank. Test in `tests/config/` with a subprocess and each blank variable: it either boots with the default or fails naming the variable.
- Fix size: S
- Related: B1e-012, B1e-008

### B2e-009: Outdated docs (the one Low finding the checkpoint asked for)
- Severity: Low
- Confidence: Confirmed (read; each line quoted)
- Category: spec-mismatch (docs)
- Where and what (each is a doc or comment that says the opposite of the code or of a settled decision):
  - **LS-07 (settled: `topic.traits` and `onboarding.suggest_topics` may call a model inside the request).** `docs/architecture/overview.md:47`: "It never calls an LLM inside a learner's request. The one exception is the staff console's model probe". Add the two nodes, with "4 s, 1 attempt, cached, safe fallback, never a 5xx".
  - **LS-08 (the code offers an Expert lesson or both sheets; the practice sheet is retired).** `docs/architecture/overview.md:9`, `README.md:9` ("cheat sheet, revision sheet, or practice sheet"), `docs/architecture/lesson-graph.md:23` (diagram: "mastery -> cheat / revision / practice sheet").
  - **AU-08 (email code and Google; Microsoft optional, Apple not built).** `docs/architecture/credits-system.md:209-214` (the list "Google, Apple, Microsoft, email + OTP"), `:462` ("which of Google, Apple and Microsoft ship first").
  - **RL-02 (`retakes_per_day` retired).** `.env.example:271-272` and `:276-277` ("`retakes_per_day` in the lesson settings caps them per lesson as well").
  - **DOC-01 (credits are on) and early warning 9.** `docs/architecture/data-model.md:354` ("Nothing writes these tables yet (the gate, earning and plans arrive in 10.2 to 10.4)"); `docs/architecture/design.md:2835` ("`ACTION_GATE` is still `OpenGate`, so no learner is charged yet (the switch is phase 10.9)"); `docker-compose.yml:128` ("The schedule is empty until the credits phases add their housekeeping"); `backend/config/settings.py:232` ("nothing reads these before phase 10.6"). For the code comments of the credits app see B1a-010 and B2a-014 (not repeated).
  - **B2d-012: `terms_version`.** `docs/architecture/data-model.md:30` and `docs/reference/frontend.md:254` say "2026-10-25"; `User.TERMS_VERSION` is "2026-11-07" (`backend/accounts/models.py:85`). `00-product-brief.md` AU-13 repeats the old date.
  - **B1h-018: design.md §4.23.** `docs/architecture/design.md:2718` (the `TraitsAnswer` fallback is "numerical on, code off", not `everything()`), and the diagram near `:2654`, `:2703` (names `next`/`answer(quiz, qid, choice)`/`traits(topic)` against `current`/`answer(quiz, question_id, answer)`/`of(topic)`).
  - **MK-06 (settled: the tolerance decides, `decimal_precision` is a hint, a trailing unit is fine).** `docs/architecture/modular-lessons.md:258` ("how many decimal places are accepted (or integer-only)") and `:259` ("The input field accepts a number only"); `docs/reference/api.md:147` and `docs/architecture/lesson-graph.md:289,291` already say it right.
  - **PR-19 / SK-01 (settled: `ActionPrice` `streak.repair` is the price; `repair_window_hours` is unused; recommend removing both settings).** Until they are removed, `docs/architecture/data-model.md:474` ("repair cost 1 within 48 hours"), `docs/architecture/credits-system.md:17` (A2) and `:247` ("within 48 hours") describe the window as a setting; the rule they state ("the previous day only") is what the code does. The two fields are `backend/credits/models.py:404-405`; `credits/earning/repair.py:75` reads `settings.repair_cost`.
  - **From B1e-015 (the slice's own comments).** `backend/marketing/apps.py:9` ("clear the picker's cached ids when a question changes": it clears the testimonial cache); `backend/config/settings.py:168-172` (the visibility-timeout comment describes the lock, not the broker); `backend/core/checks.py:36-39` (a docstring broken mid-sentence); `backend/marketing/views.py:45,63` and `backend/onboarding/views.py:34` (429 text with a rate that the environment can change); `docs/architecture/design.md:320-325` (`CheckResult` is drawn with `status`, the code has `ok`) and `:368` (the `check --deploy` hook "returns `DeploySecurityChecks().errors()`": the two hooks call `.secret_key()` and `.proxy_count()`).
  - **Same theme, reported by other slices and not repeated here:** B1a-010, B2a-014 (credits docstrings), B1b-018, B1c-021 (gateway docs, the LangSmith project name), B1d-019 (design.md §4.1).
- Impact: a reviewer, a new developer or an agent that trusts these lines concludes that credits are off, that a practice sheet exists, that Apple sign-in ships, that a retake cap exists, or that a model is never called in a request.
- Recommended fix: edit each line in one `docs:` commit (comments only, by hand: CLAUDE.md forbids bulk rewrites). Where the settings are removed (PR-19, SK-01), edit the three data-model and spec lines in the same change.
- Fix size: S
- Related: CP2 decisions, brief §8 item 9

### B2e-010: B1e-001 confirmed: the forwarded-header probe passes on a site that counts the address the client chose
- Severity: Info (B1e-001 stays High and is B1e's; this is its evidence)
- Confidence: Confirmed
- Category: security (deploy check)
- Where: `backend/core/proxy_probe.py:65-85`; `Makefile:115-116`
- Evidence: `B2e/test_b2e_proofs.py::test_b1e_001_a_vulnerable_front_door_whose_counters_the_probe_cannot_see_still_passes` builds a site (an `httpx.MockTransport`) that counts the first, client-chosen `X-Forwarded-For` entry into its own cache, and runs `ForwardedHeaderProbe` with a different cache, which is what `make probe-proxy URL=https://<site>` has when it runs in the local compose backend. Result on the baseline: both cases come back `passed=True, counted=None` ("a single forged entry", "a forged entry first, an edge's entry last"), so `report.passed` is true for a site that counts the address the client chose. A second proof (`..._a_wrong_url_that_answers_404_also_passes`) shows the same pass when every request is a 404 from an HTML page. Both assertions (`not report.passed`) fail on the baseline.
- Impact and fix: as B1e-001 (make evidence required: `inconclusive` is not a pass, check the login reply, add `--expect-address`).
- Fix size: M
- Related: B1e-001, B3a

### B2e-011: Confirmed from other slices, and what I could not run
- Severity: Info
- Confidence: Confirmed
- Category: test-gap
- Where and what:
  - B2c-016 (`LLM_REASONING_BUDGET_*`): reproduced, 3 tests (group F). `LLM_TRACING` was not run (rule §1).
  - B2c-021 (9 tests need Redis): reproduced, 9 tests, same names.
  - `vulture` could not be run: the sandbox refused `uvx vulture` twice ("Undermining Oversight"), so I did not retry or work round it. The dead-code inventory below was made with a reference count written for this audit (`B2e/deadcode_refs.py`), then checked by hand; a name used only through a string (a Celery task name, a URL name, a management command) is checked against the Makefile, compose files and docs.
  - Date-of-day sensitivity: not testable (see "Not testable here").
  - The branch coverage run used the `pytest-cov` package that an earlier audit stage had already unpacked in the shared scratchpad; nothing was installed.

## Dead-code inventory

Method: for every class, function and method defined in `core/`, `config/`, `marketing/` and `onboarding/`, count identifier tokens in `backend/` (`B2e/deadcode_refs.py`, output `B2e/deadcode-manual.txt`), list every name used three times or fewer, and read each. For every uppercase name in `settings.py`, count reads in `backend/` (`B2e/settings-unread.txt`).

| Item | Verdict | Recommendation |
|---|---|---|
| `backend/core/tasks.py:ping` (`core.ping`) | dead: no caller, no schedule, 0% covered; the Celery health check uses `control.ping` (roadmap 81 still lists it) | delete the file, or use it in `CeleryHealthCheck` (B1e-011) |
| `DeploySecurityChecks.errors()` (`core/checks.py:18-19`) | dead: the two `@register` hooks call the parts; design §4.2 says the hook calls `errors()` | delete, or register one hook that returns it (B1e-011) |
| `marketing/admin.py:TestimonialAdmin`, `MarketingConfig`, `OnboardingConfig` | used by Django (registered / app config) | none |
| `secret_key_check`, `trusted_proxy_check` | used (`@register`) | none |
| URL `/api/health` | no frontend or compose caller (an operator and uptime probe endpoint); `/api/public/*` and `/api/onboarding/topic-suggestions` are called (`frontend/lib/landing/public-landing.ts:21-22`, `frontend/lib/topic-suggestions.ts:22`) | keep; document who calls it |
| Settings never read | none: every uppercase setting is read in `backend/` except `LOCAL_DATABASE_URL`, which only `settings.py` uses to build `DATABASES` | none |
| Settings read from `os.environ` outside `settings.py` | `AUDIT_PERSONA_PASSWORD` (`core/audit/seeder.py:32`), `LIVE_MAX_COST_USD` (`core/audit/spend.py:43`) | B1e-012 |
| Management commands | all six are used: `bootstrap` (compose), `sync_to_supabase`, `probe_forwarded_header`, `audit_seed`, `audit_spend` (Makefile), `seed_sample_testimonials` (local-setup doc) | none |
| TODO / FIXME / XXX | none in `backend/` (the only hits in `tests/live` are test data that looks for the word) | n/a |
| Feature flags | `SYNC_LOCAL_TO_SUPABASE`, `MAIL_ALLOW_OUTBOX`, `AUTH_ALLOW_FAKE_PROVIDER`, `PAYMENT_ALLOW_FAKE_GATEWAY`, `MEDIA_ALLOW_PRIVATE_HOSTS` are all read | none |
| Migrations | `makemigrations --check --dry-run`: "No changes detected". `marketing/0002_seed_demo_questions.py` (data) is reversible; `0004` drops the model | none |

## Coverage summary

`pytest /tests/core /tests/config /tests/marketing /tests/onboarding -n 4` with `--cov` on the four packages and branch coverage: **319 passed, 97% total** (1,533 statements, 40 missed, 186 branches, 9 partial). Raw: `B2e/coverage-slice.txt`.

| Uncovered | Is it money, marks, auth or erasure code? | Comment |
|---|---|---|
| `core/management/commands/sync_to_supabase.py` (0%), `core/sync.py:43,58-59,66,87,109` | data safety (the Supabase copy) | the empty-source, forward-reference and "nothing to reset" branches and the command itself; B1e-004 |
| `core/tasks.py` (0%), `config/asgi.py` (0%) | no | dead / process entry |
| `core/health.py:74-75` | no | the real Redis probe is patched in the view tests; run 3 and B2e-007 exercised it by hand |
| `core/checks.py:19` (`errors()`), `core/management/commands/audit_spend.py:24` | no | dead / an output branch |
| `onboarding/cache.py:89`, `onboarding/catalogue.py:82,128`, `onboarding/service.py:33`, `marketing/views.py:67` | no | a guard that raises on a malformed cache entry, two catalogue-validation branches, `default()` (the composition root) and the pricing view (covered by `tests/credits/test_public_pricing.py`) |

Nothing in the money, marks, auth or erasure paths of this slice is uncovered. The gaps that matter are behaviours that coverage cannot see: B2e-001 (lines are covered, the real schema is not in the loop) and B2e-003 (numbers).

## What's good

These are things a fix must not break.

- The CI-like suite is deterministic (two runs, 7,567 tests, 0 failures) and does not need a key, a `.env`, a host port or any network; PR #3's autouse fixture works (provider keys present: 0 failures).
- The onboarding module is pinned where it matters: 14 of 16 mutations were killed, including the routing precedence, the page size and wrap, the cache key parts, the no-cache-of-fallback rule, the throttle, the prompt's injection guard and the minimum-four rule. The service never raises for a model's sake.
- The testimonial consent rule: removing `consent_confirmed` or `is_sample` from the public query is caught by a test named for it, and a delete clears the cache (K01, K02, K05).
- The 67 documented defaults (`B2e/settings_vs_spec.py`) are all as the brief and specs say, including the beat schedule, the throttle table, the retention windows and the "off by default" safety flags.
- `test_every_route_needs_sign_in.py` is a strong guard: an allow-list of 24 open routes with reasons, plus a walk that sends an unauthenticated request with every method to every other route. No view overrides `get_permissions` (it would be invisible to the guard).
- `core/audit/*` is 100% covered, refuses to run outside DEBUG or with Supabase, and sends bodies that match the real serializers.

## Coverage ledger

| Unit | Status |
|---|---|
| `backend/config/{settings,databases,urls,celery,asgi,__init__}.py` | reviewed (defaults compared, blank values probed, mutated) |
| `backend/core/{apps,checks,exceptions,health,proxy_probe,sync,tasks,urls,views}.py` | reviewed |
| `backend/core/audit/{errors,world,accounts,api,personas,seeder,spend}.py`, `core/management/commands/*.py` (5) | reviewed |
| `backend/marketing/{admin,apps,models,serializers,signals,testimonials,urls,views}.py`, `management/commands/seed_sample_testimonials.py`, migrations `0001`-`0004` | reviewed |
| `backend/onboarding/{apps,domain,catalogue,router,reasons,pager,cache,prompts,schemas,serializers,service,topic_model,translation,urls,views}.py` | reviewed |
| `backend/onboarding/catalogue.json` | partial: data; list lengths, family keywords and a 47-field routing probe, not every topic title |
| Endpoints `GET /api/health`, `GET /api/public/testimonials`, `GET /api/public/pricing` (view; `PublicPricing` is slice a's), `POST /api/onboarding/topic-suggestions` | reviewed |
| Celery: `core.ping`, the beat schedule and global Celery settings | reviewed |
| Business rules RL-01, RT-03, LS-07, DOC-01, §4.4, the onboarding and marketing rules of the table | reviewed |
| `tests/core`, `tests/config`, `tests/marketing`, `tests/onboarding`, `tests/conftest.py` | reviewed (run, covered, mutated against) |
| The whole backend suite, every app, in a CI-like, a perturbed and a no-Redis environment | run (7,567 tests x 4 runs, 87 + 9 failures attributed) |
| `tests/support/mail.py`, `tests/support/fakes.py` (`FakeTopicModel`, `FakeGateway`) | reviewed (the two behaviours the findings rest on) |
| Date and hour-of-day dependence of the suite | not reviewed: no freezing tool and installs were outside the rules |
| `LLM_TRACING` dependence | not reviewed: the rules forbid setting it (B2c-016 stands) |
| Black-holed Redis (packets dropped) for `/api/health` | not reviewed: needs an unroutable address |
| `vulture` | not run: refused by the sandbox; replaced by `B2e/deadcode_refs.py` |

## Mutation results

One edit in the throwaway worktree, then `/tests/core /tests/config /tests/marketing /tests/onboarding` plus the extra files named in `B2e/mutation_runner.py` (for example `tests/lessons/test_idempotency.py` for C09, `tests/accounts` for C12, C16, C17, `tests/credits/test_switch_on.py` for C13), `-x`, then `git checkout`. **29 killed, 11 survived (O06, O09, K03, K04, K06, C08, C09, C10, C11, C16, C17).** O06 (the page-level cache read) survives because the cache below it (a model's list, each translation) already keeps the model out; it only saves time (see B1e-003, which proposes dropping it).

| Id | Mutation (file) | Rule it breaks | Result | Killed by |
|---|---|---|---|---|
| O01 | `onboarding/pager.py` | a page is four topics | **KILLED** | test_views.py::test_a_valid_request_gets_four_topics |
| O02 | `onboarding/pager.py` | has_more only when the list is longer than four | **KILLED** | test_pager.py::test_has_more_only_when_the_list_is_longer_than_a_page |
| O03 | `onboarding/pager.py` | pages wrap round | **KILLED** | test_pager.py::test_pages_are_four_at_a_time |
| O04 | `onboarding/router.py` | routing precedence: school before the interview goal | **KILLED** | test_router.py::test_goal_does_not_move_a_school_learner_off_their_class |
| O05 | `onboarding/service.py` | a fallback answer is not cached | **KILLED** | test_service.py::test_fallback_answers_are_not_cached_and_the_next_request_tries_again |
| O06 | `onboarding/service.py` | a cached page is served without asking again | **SURVIVED** |  |
| O07 | `onboarding/cache.py` | the goal is part of the cache key | **KILLED** | test_service.py::test_translations_are_cached_per_language_and_text |
| O08 | `onboarding/cache.py` | the language is part of the cache key | **KILLED** | test_service.py::test_translations_are_cached_per_language_and_text |
| O09 | `config/settings.py` | suggestion cache lives 30 days (RT-03) | **SURVIVED** |  |
| O10 | `onboarding/domain.py` | classes 6 to 12 are in the catalogue | **KILLED** | test_domain.py::test_a_school_class_is_read_from_the_usual_spellings[grade 12-12] |
| O11 | `onboarding/translation.py` | a topic with any piece missing is sent whole | **KILLED** | test_service.py::test_translations_are_cached_per_language_and_text |
| O12 | `onboarding/views.py` | topic suggestions are throttled per learner (RL-01) | **KILLED** | test_views.py::test_each_learner_has_their_own_limit |
| O13 | `onboarding/serializers.py` | page is at most 10,000 | **KILLED** | test_views.py::test_an_over_long_text_or_a_bad_page_is_refused[bad4] |
| O14 | `onboarding/topic_model.py` | a learner never waits on a rate limit | **KILLED** | test_topic_model.py::test_the_default_gateway_does_not_wait_out_a_rate_limit |
| O15 | `onboarding/topic_model.py` | fewer than four usable topics is an error | **KILLED** | test_topic_model.py::test_suggest_with_fewer_than_four_usable_topics_is_an_error |
| O16 | `onboarding/prompts.py` | the prompt tells the model never to follow learner text | **KILLED** | test_prompts.py::test_the_system_message_states_the_rules |
| K01 | `marketing/testimonials.py` | no testimonial without consent on the public page | **KILLED** | test_public_testimonials.py::test_a_row_published_without_consent_is_never_returned |
| K02 | `marketing/testimonials.py` | no sample on the public page | **KILLED** | test_public_testimonials.py::test_a_sample_is_never_returned_whatever_debug_is[True] |
| K03 | `marketing/views.py` | browsers keep public pages 30 s | **SURVIVED** |  |
| K04 | `marketing/testimonials.py` | the server keeps testimonials one minute | **SURVIVED** |  |
| K05 | `marketing/signals.py` | a delete clears the testimonial cache | **KILLED** | test_public_testimonials.py::test_a_change_shows_at_once_despite_the_cache |
| K06 | `config/settings.py` | public pages 60/min (RL-01) | **SURVIVED** |  |
| K07 | `config/settings.py` | topic suggestions 30/min (RL-01) | **KILLED** | test_views.py::test_the_default_limit_is_thirty_a_minute |
| C01 | `core/health.py` | health is degraded when any dependency is down | **KILLED** | test_health.py::test_health_degraded_when_redis_down |
| C02 | `core/views.py` | degraded health answers 503 | **KILLED** | test_health.py::test_health_degraded_when_redis_down |
| C03 | `core/exceptions.py` | an exception's extra reaches the client | **KILLED** | test_exceptions.py::test_an_error_with_extra_fields_sends_them_next_to_the_detail_and_code |
| C04 | `core/checks.py` | core.E002 is not raised in DEBUG or when the proxy count is explicit | **KILLED** | test_checks.py::test_a_deployment_that_set_the_proxy_count_passes |
| C05 | `core/checks.py` | core.E001 refuses the dev secret key | **KILLED** | test_checks.py::test_keys_can_be_injected |
| C06 | `core/proxy_probe.py` | the probe fails when the client chose its address | **KILLED** | test_proxy_probe.py::test_a_front_door_that_counts_the_last_entry_passes_the_forged_first_case_and_fails_the_single_one |
| C07 | `core/sync.py` | the sync never overwrites a row that exists | **KILLED** | test_sync.py::test_never_overwrites_existing_target_rows |
| C08 | `config/settings.py` | run lock = broker visibility 600 s | **SURVIVED** |  |
| C09 | `config/settings.py` | idempotency replay window 24 h (RL-03) | **SURVIVED** |  |
| C10 | `config/settings.py` | signed media URLs live 6 h (LS-05) | **SURVIVED** |  |
| C11 | `config/settings.py` | SSE keep-alive 15 s | **SURVIVED** |  |
| C12 | `config/settings.py` | refresh tokens rotate (AU-10) | **KILLED** | test_views.py::test_refresh_rotates_and_blacklists_the_old_token |
| C14 | `config/settings.py` | USD to INR 90 (LLM-06) | **KILLED** | test_usage.py::test_kpis_total_the_calls_and_time_only_the_ones_that_worked |
| C15 | `config/settings.py` | the fake gateway is off by default (PL-14) | **KILLED** | test_credits_settings.py::TestPaymentSettings::test_the_fake_gateway_is_off_by_default |
| C13 | `config/settings.py` | credits are on by default (DOC-01) | **KILLED** | ::TestTheDefaults::test_the_gate_is_the_credit_gate_and_the_sink_earns_credits |
| C16 | `config/settings.py` | cookies Secure only when set (dev default false) | **SURVIVED** |  |
| C17 | `config/settings.py` | DEBUG is off by default | **SURVIVED** |  |

## Commands run

All Docker commands used the compose project `socra-b2e` in the worktree `../socra-proof-B2e` (created with `git worktree add ../socra-proof-B2e audit-baseline-2026-11-21`) with `env -i HOME PATH REDIS_PORT=6390 POSTGRES_PORT=5440`.

```
docker compose -p socra-b2e build backend ; docker compose -p socra-b2e up -d --wait db-test redis
# run 1 and run 4 (CI-like)
docker compose -p socra-b2e run --rm -T -e POSTGRES_HOST=db-test backend pytest -p no:cacheprovider -n 4 --dist worksteal -m 'not live and not payments_live' -q -rfEs --junitxml=/app/b2e-run1.xml
# run 2: the same, with a worktree .env of about 100 fake, non-default variables (B2e/perturbed.env is the attributed part) and the proxy block
# attribution: python3 B2e/bisect_env.py   (one run of the 87 failing tests per variable group)
# run 3: the same as run 1 with  -e REDIS_HOST=127.0.0.1
# broker leak:  redis-cli -n 0 LLEN celery  (before and after the one test, and after a whole run)
# slice coverage
docker compose -p socra-b2e run --rm -T -v <scratchpad>/covpkg:/cov:ro,z -e POSTGRES_HOST=db-test backend sh -c "PYTHONPATH=/cov python -m pytest -c pyproject.toml -p pytest_cov -p no:cacheprovider -n 4 --dist worksteal --cov=core --cov=config --cov=marketing --cov=onboarding --cov-branch --cov-report=term-missing /tests/core /tests/config /tests/marketing /tests/onboarding"
# in the container: manage.py makemigrations --check --dry-run ; check ; check --deploy (no env; placeholder key; 5-character key) ; spectacular --validate --fail-on-warn ; python B2e/settings_vs_spec.py
# blank-variable probe: settings imported with each of 15 variables set to "" (python, no secret printed)
# health timing: RedisHealthCheck and CeleryHealthCheck with REDIS_HOST=127.0.0.1 and redis-down.invalid
# mutation: python3 B2e/mutation_runner.py   (one edit, the slice's tests, git checkout; 40 mutations)
# proofs: B2e/test_b2e_proofs.py copied into the worktree's tests/onboarding/ and run with -c pyproject.toml
python3 B2e/deadcode_refs.py ; python3 (settings reads) ; grep for TODO/FIXME/XXX, frontend callers, doc lines
uvx vulture ...   # REFUSED by the sandbox, not retried
```

No secret value was read, printed or copied (the perturbed `.env` held fake values only and lived in the throwaway worktree; the proxy variables pointed every HTTP client at a closed local port). No live call, no audit stack, no browser, no `LLM_TRACING`, `LANGSMITH_*` or `LANGFUSE_*`. The worktree, its containers, volumes and images were removed at the end (see the last lines of the hand-off).
