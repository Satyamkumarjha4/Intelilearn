# B1e: backend quality, slice e (core, config, marketing, onboarding)

- **Stage:** B1 (backend quality), slice e · **Agent:** backend-quality reviewer · **Model:** Opus 5.5 (effort as set by the orchestrator)
- **Baseline:** `audit-baseline-2026-11-21` = `c56dc680c3c238d948894a63bb2b21cc09182bcb`. HEAD matches. The working tree differs only by the untracked `docs/audit/2026-11-21/` and `prompt`.
- **Date:** 2026-11-22 · **Mode:** none (read-only review, no Docker, no browser, no network) · **Live tokens / spend:** none
- **Scratch:** `docs/audit/2026-11-21/B1e/` (`exc_probe.py`, `quiz_probe.py`, `db_url_probe.py`, `probe-output.txt`)

## Summary

This slice is small (≈ 2,960 source lines, ≈ 3,330 test lines) and mostly well built. The onboarding package is a clean Facade, Chain of Responsibility and port design. The testimonial rule is enforced three times. The audit tooling follows design §4.27. No function has a McCabe complexity above 7, and the project's ruff config passes cleanly. The serious problems sit in the cross-cutting pieces every request and every deploy depends on:

- **High:** the deploy-time forwarded-header probe (`probe_forwarded_header`, which the launch checklist relies on) takes "no counter found" as a pass. Run the way the Makefile and roadmap say to, against the public URL from the local compose backend, it reads the wrong Redis and passes every time (B1e-001).
- **Medium:**
  - the shared DRF error formatter turns nested-serializer errors into Python reprs (`ErrorDetail(string=...)`) that the quiz wizard would show to a learner, and gives Django's `Http404` the code `error` (B1e-002);
  - onboarding caches whole catalogue pages for 30 days, so the documented "edit `catalogue.json`" extension path has no effect for any answer already cached (B1e-003);
  - the Supabase sync's insert-by-pk design is unsafe for the 26 integer-pk models and re-serialises every table on every start (B1e-004);
  - Celery has no time limits, beat entries never expire, and nothing watches that beat is alive (B1e-005);
  - the public health endpoint returns raw exception text and costs a 1 s broadcast per call, with no throttle (B1e-006, security side with B3e).
- **Low** findings are hygiene: test assertions too weak to fail, stringly-typed profile values, dead code, stale comments, a DB URL quoting bug.

| Severity | Count |
|---|---|
| Critical | 0 |
| High | 1 |
| Medium | 5 |
| Low | 9 |
| Info | 3 |

Index by severity (the findings below are grouped by the B1 headings):

| Severity | Findings |
|---|---|
| High | B1e-001 (proxy probe false pass) |
| Medium | B1e-002 (error shape) · B1e-003 (onboarding page cache) · B1e-004 (Supabase sync) · B1e-005 (Celery limits and beat) · B1e-006 (health endpoint) |
| Low | B1e-007 · B1e-008 · B1e-009 · B1e-010 · B1e-011 · B1e-012 · B1e-013 · B1e-014 · B1e-015 |
| Info | B1e-016 · B1e-017 · B1e-018 |

---

## Findings

### Architecture

(B1e-003 and B1e-004 are filed under Data and transactions. B1e-007 and B1e-009 are below.)

### SOLID

(Nothing at Medium or higher. See B1e-009 and B1e-013 for small open/closed and typing points.)

### Duplication

(See B1e-009 and B1e-013.)

### Complexity

Nothing found. The highest McCabe complexity in the slice is 7 (`AuditSeeder.seed`, `Testimonial.clean`), then 6 (`DatabaseSyncer._copy`). No function would rate C or worse. The only file over 400 lines is `config/settings.py` (427), which is declarative. See B1e-016.

### Errors

### B1e-001: The forwarded-header probe takes "nothing found" as a pass, so the launch check cannot fail when run as documented
- Severity: High
- Confidence: Likely (clear from code and from the Makefile target; no live run)
- Category: design
- Where: `backend/core/proxy_probe.py:65-85` (`ForwardedHeaderProbe.run`, `_finding`), `:91-97` (`_login`); `Makefile:115-116` (`probe-proxy`); `docs/process/roadmap.md:21` (launch checklist)
- Evidence:
  ```python
  counted = next((a for a in (forged, edge) if self.cache.get(self._key(a)) is not None), None)
  ...
  passed = counted != forged          # None (nothing found) is a pass
  ...
  self.client.post(f"{base}{LOGIN_PATH}", json=..., headers=...)   # reply never checked
  ```
  ```make
  probe-proxy: ## ... make probe-proxy URL=https://your.site
  	$(COMPOSE) exec backend python manage.py probe_forwarded_header $(if $(URL),--url $(URL))
  ```
  The roadmap launch checklist says: "run `make probe-proxy URL=https://<the public site>` ... both cases must pass".
- Impact:
  - The probe tells the cases apart only by finding the throttle counter in `caches["default"]`. The documented call runs `manage.py` in the local compose backend, whose cache is the developer's Redis, not production's. Against the public URL no counter is ever found, so `counted` is `None` in both cases, both pass, and the command prints "The forged address was not counted."
  - The same false pass happens when:
    - the URL is wrong (404, or an HTML page);
    - CSRF fails (403 before the throttle runs);
    - the login route moved.
    In every one of these, nothing is counted, and the probe calls that a success.
  - The test suite cannot catch this. In `test_a_front_door_that_overwrites_the_header_passes_both_cases` the "edge" writes a key the probe never reads, so a front door that overwrites the header and a probe reading the wrong cache give the same result.
  - Consequence: an operator following the launch checklist ships with per-address limits on sign-up, login and code sends that a client can dodge by sending one `X-Forwarded-For` header. That is the documented residual risk this check exists to catch.
- Recommended fix:
  1. In `ForwardedHeaderProbe`, make evidence required. Add a third outcome, `inconclusive`, that is neither pass nor fail. `ProbeReport.passed` is true only when every finding passed on positive evidence.
  2. Check every `_login` reply. It must be the app's own refusal (401 with a JSON body whose `code` the login view returns). Anything else is `inconclusive`, with the status shown.
  3. Add a control: an `--expect-address` option, the operator's own public address as the edge will see it.
     - In the "overwrites" case, pass only when the counter for `expect-address` (or the edge's appended entry) is found.
     - When no counter at all is found, the result is "inconclusive: this process cannot see the app's throttle cache (run it on the host whose Redis the site uses)".
  4. In `probe_forwarded_header`, exit non-zero on `inconclusive`. Fix the Makefile help and roadmap line 21 to say where the command must run.
  5. Tests in `tests/core/test_proxy_probe.py`:
     - a front door that writes nothing to the probe's cache (`pick=lambda sent: "10.9.9.9"` written to a different cache object) gives `inconclusive` and `not report.passed`;
     - a 404, and a 403 from CSRF, are `inconclusive`;
     - `--expect-address` passes only when that key is found.
  6. Fail-without proof: drop the reply check in a worktree and the 404 test fails.
- Fix size: M
- Related: B3a (owns the forwarded-header security surface: cross-reference, not a duplicate); product brief §6 "Forwarded header"; `docs/reference/api.md:32`

### B1e-002: The API error formatter writes nested-serializer errors as Python reprs and gives Django's 404/403 the code "error"
- Severity: Medium
- Confidence: Confirmed (run against the real formatter and `QuizCreateSerializer`; `B1e/probe-output.txt`)
- Category: correctness
- Where: `backend/core/exceptions.py:18-35` (`ApiErrorFormatter._validation_error`, `_error`); `tests/core/test_exceptions.py:44` (weak assertion)
- Evidence:
  ```
  POST /api/quick-quizzes  {"source": {"type": "topic", "topic": "a"}, ...}
  -> {'detail': 'Please correct the highlighted fields.', 'code': 'invalid',
      'fields': {'source': ["{'topic': [ErrorDetail(string='Ensure this field has at least 2 characters.', code='min_length')]}"]}}
  Http404("No Lesson matches the given query.")  -> {'detail': 'No Lesson matches the given query.', 'code': 'error'}
  django PermissionDenied()                       -> {..., 'code': 'error'}
  ```
  - `_validation_error` does `str(message)` on each value. A nested serializer's value is a dict, and a `many=True` value is a dict of dicts.
  - `_error` gets the original `exc`. DRF's `exception_handler` converts `Http404` to `NotFound` only in its own local variable, so `exc.get_codes()` is never reached.
- Impact:
  - `frontend/lib/quiz-messages.ts:16` shows `Object.values(error.fields)[0]?.[0]` to the learner. Any nested error on `source` or `level` (`QuizSourceSerializer`, `QuizLevelSerializer`) is shown as a Python repr. The same happens to staff for `bindings` in `NodeRoutingInputSerializer`.
  - Reach is limited because the wizard checks the topic length on the client first. But any server-only rule on a nested field (for example the "does not go with a quiz about lessons" refusal) will show the repr.
  - 14 call sites use `get_object_or_404` or `raise Http404` (accounts, console services, credits, payments views). Their 404s carry `code: "error"` while DRF's own `NotFound` carries `not_found`, so a client cannot branch on `code`.
  - Unhandled exceptions return `None` and become Django's HTML 500, a fourth shape the client must guess at.
  - `test_other_api_errors_keep_their_detail_and_code` checks only `handle(Http404())[0] == 404`, so the wrong code passes.
- Recommended fix:
  1. In `ApiErrorFormatter._validation_error`, flatten nested details into dotted keys: `{"source.topic": ["..."]}`, `{"bindings.0.model": ["..."]}`. Use a small recursive `_flatten(prefix, detail)` that handles a dict, a list of strings, and a list of dicts (index in the key). It should be a private method, per CLAUDE.md's no-module-functions rule. Keep `non_field_errors` and the nested `non_field_errors` as `"source"` messages.
  2. In `_error`, take the code from the `NotFound` / `PermissionDenied` equivalents when `exc` is a Django `Http404` or `PermissionDenied` (`not_found`, `permission_denied`).
  3. Optional: set `handler500` in `config/urls.py` to a view that returns `{"detail": "Something went wrong.", "code": "server_error"}` for `/api/` paths.
  4. Tests in `tests/core/test_exceptions.py`:
     - a nested serializer's errors become dotted fields with plain strings, never containing `ErrorDetail`;
     - a `many=True` error carries its index;
     - `Http404` gives `code == "not_found"` and Django's `PermissionDenied` gives `permission_denied`;
     - change the existing weak assertion to check the whole body.
  5. Add one view-level test in `tests/quizzes/test_views.py` that a nested refusal arrives as `fields["source.topic"]`.
  6. Update `frontend/lib/quiz-messages.ts` only if the key format matters to it (it reads the first value, so it does not).
- Fix size: S
- Related: design.md §4.2 (the `{detail, code, fields?}` contract); F2c (quiz wizard copy)

### B1e-010: Onboarding catches everything and then logs the full exception text it took care not to log
- Severity: Low
- Confidence: Likely
- Category: code-quality
- Where: `backend/onboarding/topic_model.py:73-75` (`GatewayTopicModel._ask`); `backend/onboarding/service.py:47-49` (`TopicSuggester._answer`)
- Evidence: `_ask` logs only `type(exc).__name__`, then raises `TopicModelError(f"{type(exc).__name__}: {exc}")`. The service then logs `"... fell back to the catalogue: %s", exc`, which is the full original message (an `AllModelsFailed` text lists every model's error). The broad `except Exception` also turns programming errors (a schema or prompt bug, a `TypeError`) into a silent, permanent fallback at `warning` level.
- Impact:
  - Two log lines for each failure, with inconsistent detail. Provider error text can reach the log.
  - A real bug in this path would show only as "fallback" in the console, never as an error.
  - The never-5xx contract is right (LS-07 settled). The problem is how the failure is seen.
- Recommended fix:
  - `_ask`: catch the gateway's own failures (`AllModelsFailed`, `KeyError` for a missing node, `pydantic.ValidationError`, timeouts) as `TopicModelError`. For anything else, still raise `TopicModelError` but log it with `logger.exception` at `error` level, so a bug is visible while the learner still gets the catalogue.
  - Keep one log line: in the service, log `type(exc.__cause__).__name__` only.
  - Test in `tests/onboarding/test_topic_model.py`, with `caplog`: an unexpected `TypeError` is logged at ERROR and still becomes `TopicModelError`, and the service's log line holds no exception message.
- Fix size: S
- Related: LS-07 (SETTLED 2026-11-21); B2e

### Data and transactions

### B1e-003: Catalogue suggestion pages are cached for 30 days, so editing `catalogue.json` (the documented extension path) has no effect for answers already cached
- Severity: Medium
- Confidence: Likely (clear from code)
- Category: design
- Where: `backend/onboarding/service.py:35-42` (`TopicSuggester.suggest`), `backend/onboarding/cache.py:22,49-61` (`VERSION`, `_context`, `_response_key`); `docs/reference/onboarding.md` "Extending"; `docs/architecture/design.md:3701`
- Evidence:
  ```python
  if (cached := self._cache.get_response(request, route)) is not None:
      return cached
  suggestions = self._answer(request, route)
  if suggestions.source is not Source.FALLBACK:  # catalogue AND ai pages are kept 30 days
      self._cache.put_response(request, route, suggestions)
  ```
  The key is `onboarding:v1:response:<level>:<grade-slug>:<route.key>:<goal>:<lang>:<page>`. It holds nothing about the catalogue's content, the reason rules or the prompt.
- Impact:
  - `ONBOARDING_SUGGESTION_TTL_S` is 30 days. Every education level, class, goal, language and page combination that one learner has asked is pinned to the catalogue, reasons and translations as they were then.
  - A curator who removes a wrong or unsuitable topic, fixes a title, or changes a `ReasonRule`'s wording sees the change only for combinations nobody has asked yet, for up to 30 days, unless someone bumps `VERSION` by hand or flushes Redis. Neither step is documented in the "Extending" table.
  - A translated page that read part of its text from cache, where an entry had expired so that piece fell back to English (`TopicTranslator._from_cache`), is also stored for 30 days as `source: catalogue`.
  - The English catalogue page is built in memory in microseconds. Caching it saves nothing and costs freshness.
- Recommended fix:
  1. Do not cache pages whose source is `CATALOGUE` in English: return them directly. Keep caching the model's topic list (`put_topics`) and the per-piece translations, which are the paid parts.
  2. For translated catalogue pages, cache nothing at page level either: the per-piece translation cache already makes them free.
  3. If page caching is kept for AI pages, add a content fingerprint to `_context`: `Catalogue.fingerprint` (a sha256 of the file bytes, computed once in `Catalogue.default()`) plus a `PROMPT_VERSION` constant on `SuggestTopicsPrompt`.
  4. Tests in `tests/onboarding/test_service.py`:
     - after a catalogue change (a `Catalogue(data)` built with one title renamed, sharing the same `SuggestionCache`), the next English request shows the new title;
     - a translated page reflects a changed reason without a model call for the unchanged pieces.
  5. Update `docs/reference/onboarding.md` (cache table and "Extending").
- Fix size: S
- Related: B2e (behaviour); `docs/reference/onboarding.md:50-56`

### B1e-004: The Supabase sync matches rows by primary key only, which is unsafe for the 26 integer-pk models, and re-reads every table on every start
- Severity: Medium
- Confidence: Likely (code plus a model inventory run in-process; no Supabase involved)
- Category: design
- Where: `backend/core/sync.py:70-91` (`DatabaseSyncer._copy`), `:93-100`; `backend/core/management/commands/bootstrap.py:12-14`; `backend/config/settings.py:107` (`SYNC_LOCAL_TO_SUPABASE` default true)
- Evidence:
  ```python
  existing = set(model._default_manager.using(self.target).values_list("pk", flat=True))
  payload = serializers.serialize("json", source_qs, use_natural_foreign_keys=True)   # whole table, in memory
  for item in serializers.deserialize(...):
      if item.object.pk in existing:
          result.skipped += 1          # same pk: assumed to be the same row
  ```
  In-process inventory: **26 models have integer pks**, among them:
  - `credits.CreditTransaction` (the ledger), `credits.Plan`, `credits.ActionPrice`, `credits.StreakDay`;
  - `llm_registry.LLMModel`, `NodeConfig`, `NodeModelBinding`, `ModelPrice`, `ModelCall`;
  - `payments.PaymentEventLog`, `RefundAttempt`;
  - `console.AuditEntry`.

  FKs into integer-pk models include `credits.PlanPurchase.plan`, `llm_registry.NodeModelBinding.model`, `.node`, `LLMModel.provider` and `ModelPrice.model`.
- Impact:
  - The sync runs unattended on every backend start whenever `SUPABASE_DATABASE_URL` is set. If the two databases ever diverge (a developer works locally while unset, then sets it again), it does three bad things:
    - **silently drops** local rows whose integer pk is already used by a *different* row on Supabase (counted as "already present", not as a conflict);
    - **re-points** copied children at the wrong parent (a local `PlanPurchase.plan_id=3` lands on whatever plan is id 3 on Supabase, and a `NodeModelBinding.model_id` binds a different model);
    - inserts ledger rows (insert is the one operation the ledger trigger allows) without the bucket moves that go with them, so `LedgerAudit` reports a mismatch on the shared database.
  - Separately, `_copy` serialises the whole source table into one JSON string and loads every target pk into a set. It does this for every model on every start, with one transaction round trip per inserted row to a remote host. Start time and memory grow with `ModelCall`, `AuthEvent` and the ledger.
  - `tests/core/test_sync.py` covers same-pk-same-row and email clashes, but not same-pk-different-row or child re-pointing. `sync_to_supabase` itself is untested (known gap, roadmap "Test speed").
- Recommended fix:
  1. Make the copy one-shot. Write a marker row (for example a `core.SyncMarker` model, or a `django_migrations`-style table) on the target after the first successful sync, and skip it afterwards unless `sync_to_supabase --force` is run. Set `SYNC_LOCAL_TO_SUPABASE` to default to false, or keep true only until the marker exists.
  2. In `_copy`, for integer-pk models, compare a content hash of the fields on a pk match. When they differ, count a `conflict` (logged with label and pk) instead of `skipped`.
  3. Stream the work: compute `missing = source_pks - target_pks` first, then serialise `source_qs.filter(pk__in=chunk)` in chunks of 500. Nothing is serialised when nothing is missing.
  4. Tests in `tests/core/test_sync.py`:
     - an integer-pk model (`Group` or `Plan`) with the same pk and different content on both sides is reported as a conflict, not skipped;
     - a second start after the marker copies nothing and issues no serialisation (`CaptureQueriesContext` on `local`);
     - a child row whose parent pk was a conflict is not inserted.
  5. Add `tests/core/management/commands/test_sync_to_supabase.py`, which closes the known 0% gap: it refuses without Supabase and prints conflicts.
- Fix size: M
- Related: B2e (sync behaviour), B3e (core/sync); roadmap "Test gaps left: `sync_to_supabase` untested"; `docs/architecture/design.md` §4.2

### B1e-006: `/api/health` is public and unthrottled, returns raw exception text and server versions, and each call blocks for up to 1 s on a Celery broadcast
- Severity: Medium
- Confidence: Likely
- Category: design
- Where: `backend/core/health.py:41-47` (`HealthCheck.run`), `:61-64`, `:73-75` (`RedisHealthCheck.probe`), `:86` (`control.ping(timeout=1.0)`); `backend/core/views.py:15-36` (`HealthView`: `AllowAny`, `authentication_classes = []`, no throttle)
- Evidence:
  ```python
  except Exception as exc:  # health checks report failures instead of raising
      return CheckResult(False, self._ms(started), str(exc))
  ...
  client = redis.Redis.from_url(self._url or settings.REDIS_URL, socket_connect_timeout=self._timeout_s)
  return f"redis {client.info('server')['redis_version']}"
  ```
- Impact:
  - Anyone can read the Postgres and Redis versions. When a dependency is down, they also get the driver's exception text: psycopg errors name the host, its IP, the port and the database user, and Redis errors name host and port.
  - Each anonymous call opens a new Redis connection pool and blocks a request thread for up to 1 s on `control.ping`. That is a cheap way to hold API threads, and the route has no throttle at all (`public_pages` is not applied).
  - `RedisHealthCheck` sets only a connect timeout, so a Redis that accepts connections and then hangs blocks `info()` with no limit.
  - The console overview reuses `CeleryHealthCheck.worker_count`, and that reuse is fine.
- Recommended fix:
  1. Split the public answer from the detailed one. `HealthView` (public) returns `{"status": "ok"|"degraded"}` plus per-component `ok` only, with the `public_pages` throttle (`ScopedRateThrottle`). The detail (versions, exception text) stays in the staff console's `ConsoleHealthSerializer`, which already exists.
  2. In `HealthCheck.run`, store `type(exc).__name__` as the public detail and keep `str(exc)` only for the console and logs.
  3. Build the Redis client once per check instance, with `socket_timeout=self._timeout_s` as well. Cache the Celery worker count for 10 s, so concurrent probes share one broadcast.
  4. Give `HealthView` a `service_factory` seam (like `TopicSuggestionsView.suggester_factory`) so tests stop patching `probe` (see B1e-014).
  5. Tests in `tests/core/test_health.py`:
     - the public body has no `detail` and no version string;
     - a failing check's message (for example `'password authentication failed for user "x"'`) is not in the public body;
     - the route answers 429 past the `public_pages` rate;
     - the console overview still shows the detail.
- Fix size: S
- Related: B3e (owns the exposure: cross-reference, not a duplicate); test-audit.md G3 (the open-route allow-list lists `api/health`)

### Celery

### B1e-005: No task time limits, beat entries that never expire, and nothing watching that beat is alive
- Severity: Medium
- Confidence: Likely
- Category: design
- Where: `backend/config/settings.py:143-156` (`CELERY_TASK_ACKS_LATE`, `CELERY_BEAT_SCHEDULE`), `:168-172` (`FLOW_RUN_LOCK_TTL_S`, `visibility_timeout`); `backend/config/celery.py`; `backend/core/health.py` (no beat check); `tests/config/test_credits_settings.py:67-75`
- Evidence:
  ```python
  CELERY_TASK_ACKS_LATE = True
  CELERY_BEAT_SCHEDULE: dict = {
      "credits.tick": {"task": "credits.tick", "schedule": 3600.0},
      "payments.reconcile": {"task": "payments.reconcile", "schedule": 300.0},
      "accounts.purge": {"task": "accounts.purge", "schedule": 86400.0},
  }
  # ... Must exceed the longest single step of a graph ...
  CELERY_BROKER_TRANSPORT_OPTIONS = {"visibility_timeout": FLOW_RUN_LOCK_TTL_S}
  ```
  `grep time_limit backend` finds nothing.
- Impact:
  - **No `task_time_limit` / `task_soft_time_limit`** globally or on any task. A hung call holds one of the worker's 4 slots for ever (2 on the audit stack): a provider socket without a read timeout, or a sandbox subprocess outside its own timeout.
  - **Beat entries have no `expires`.** While workers are down or busy, beat keeps queueing `payments.reconcile` every 5 min and `credits.tick` every hour. On recovery the backlog runs back to back (twelve reconciles for an hour's outage).
  - **Global `acks_late`** with a 600 s Redis `visibility_timeout` means any task still running after 10 minutes is redelivered to a second worker. Flow tasks are protected by `RunLock` (refreshed per stream chunk, `lessons/runner.py:197`). The beat tasks rely on "each part harmless to repeat". The settings comment ("must exceed the longest single step") describes the lock, not the broker: redelivery is per task, not per step.
  - **No beat liveness signal.** `HealthService` checks DB, Redis and workers. If the single beat dies, expiry, the hold reconciler and the payment sweep all stop with no visible symptom. The console's attention rules have no "last tick" check either.
  - Results are stored in Redis db 1 for every task although no caller reads one. This is minor.
- Recommended fix:
  1. In `config/settings.py`:
     - set `CELERY_TASK_SOFT_TIME_LIMIT` and `CELERY_TASK_TIME_LIMIT` (for example 540 / 590 s, below `visibility_timeout`), with per-task overrides where a task legitimately needs longer (flow tasks: their own limits, or rely on the lock and document why);
     - set `CELERY_TASK_IGNORE_RESULT = True`;
     - add `"options": {"expires": <schedule>}` to each beat entry;
     - reword the visibility comment.
  2. Add a `BeatHealthCheck(HealthCheck)` in `core/health.py`, the documented "new health dependency" path (design §5). Each beat task writes `beat:last:<task>` (a timestamp) to the cache as its last step, through a small `BeatHeartbeat` class used by the three task hooks. The check fails when `credits.tick` is older than 2 h. Show it on the console overview as an `AttentionRule`.
  3. Tests:
     - `tests/config/test_credits_settings.py`: every beat entry has `expires <= schedule`; `CELERY_TASK_TIME_LIMIT < CELERY_BROKER_TRANSPORT_OPTIONS["visibility_timeout"]`; every registered task (`celery_app.tasks`, excluding `celery.*`) has an effective time limit;
     - `tests/core/test_health.py`: a stale heartbeat degrades the report;
     - `tests/console/test_attention.py`: the rule fires and stays quiet.
- Fix size: M
- Related: product brief §4.4; B2a (`credits.tick`), B1b (`payments.reconcile`)

### LLM layer

Only `onboarding/topic_model.py` is in this slice. Prompt building (`prompts.py`), the model call (`GatewayTopicModel._ask`), parsing and validation (`schemas.py` with `_clean`) and the fallback (`TopicSuggester._answer`) are cleanly separated and each is tested with `FakeGateway`. See B1e-010 for error visibility, and B1e-017 for the open backlog item.

### Tests

### B1e-014: Several tests are too weak to fail or test the wiring rather than the behaviour
- Severity: Low
- Confidence: Confirmed (read)
- Category: test-gap
- Where / Evidence:
  - `tests/core/test_exceptions.py:44`: `assert handle(Http404())[0] == 404` checks only the status, and the body's `code` is wrong (B1e-002).
  - `tests/marketing/test_seed_sample_testimonials.py:191` (`"0" in again`) and `:214` (`"3" in run()`): any digit anywhere in the output passes.
  - `tests/core/test_health.py:37-62` patches `RedisHealthCheck.probe` and `CeleryHealthCheck.probe` with `mock.patch.object`, because `HealthView` builds `HealthService()` itself. CLAUDE.md prefers injected fakes, and the view has no seam (B1e-006 adds one).
  - `tests/core/audit/test_api.py:171-196` (`Script`): the scripted `Calls` accepts any request body. Drift between `ApiLearnerHistory`'s bodies and the real serializers (`entry`/`self_rating`, `source`/`level`/`types`) would only show when `audit_seed` runs against a stack. The fake lesson stage `"building"` is not a real `Stage` value.
  - `tests/core/audit/test_seeder.py:261` and `tests/core/management/commands/test_audit_seed.py:150` monkeypatch `django.db.transaction.on_commit` globally. `django_capture_on_commit_callbacks(execute=True)` (used in `test_accounts.py`) does the same without replacing a Django function.
  - `tests/core/test_proxy_probe.py`: no case for "the probe sees no counter at all" (B1e-001).
  - `tests/core/test_sync.py`: no same-pk-different-row case (B1e-004).
- Impact: a regression in an error code, a command's output or the seed's request shape passes the suite.
- Recommended fix:
  - Assert whole bodies or exact lines: `"Made 0 sample testimonial(s)" in again`, `"Made 3 sample" in out`.
  - Give `Script.call` a `validate` hook that runs the real request serializer (`LessonCreateSerializer`, `QuizCreateSerializer`) on each POST body, and use real `Stage` values.
  - Swap the `on_commit` monkeypatch for `django_capture_on_commit_callbacks(execute=True)` around `seed()`.
  - Add the cases named in B1e-001, -002, -004 and -006.
- Fix size: S
- Related: `docs/process/testing.md`; test-audit.md (nothing here repeats its decisions)

### Hygiene

### B1e-007: `TESTING` is inferred from `"pytest" in sys.modules`, which silently changes the hasher, the cache and the databases
- Severity: Low
- Confidence: Likely
- Category: design
- Where: `backend/config/settings.py:18`, `:104-105`, `:114-115`, `:160-166`
- Evidence: `TESTING = "pytest" in sys.modules`. When it is true:
  - passwords use `MD5PasswordHasher`;
  - the cache is `LocMemCache`, so throttles, `RunLock` and idempotency are per process;
  - Supabase is ignored and `USING_SUPABASE` is false.
- Impact:
  - Today nothing imports pytest before settings in a server or worker, and `tests/config/test_password_hashers.py` proves the settings-import path in a fresh interpreter.
  - But the switch is implicit. A dependency or a debugging aid that imports `pytest` before Django reads settings would turn a real process into "test mode": MD5 passwords, per-process locks (two workers could run one flow) and the wrong database. Nothing would announce it.
  - It also means the tests never exercise the Redis cache semantics (`touch`, `add`) the run lock relies on (Info).
- Recommended fix:
  - Make it explicit: `TESTING = env.bool("DJANGO_TESTING", default=False)`, with `DJANGO_TESTING=1` set by pytest (a `[tool.pytest.ini_options]` env via `pytest-env`, or `tests/conftest.py`'s `pytest_configure` setting `os.environ` before `django.setup()`; pytest-django imports settings lazily). Alternatively keep the `sys.modules` check and also require the variable.
  - Add `.env.example` documentation. Add a system check `core.E003` that errors under `--deploy` when `TESTING` is true.
  - Extend `test_password_hashers.py` with "importing pytest without `DJANGO_TESTING` does not switch test mode on".
- Fix size: S
- Related: product brief §8 item 8 (environment-dependent tests)

### B1e-008: A Postgres password containing "/" stops the app at import (the Redis URL quotes it, the database URL does not)
- Severity: Low
- Confidence: Confirmed (`B1e/db_url_probe.py`; output in `B1e/probe-output.txt`)
- Category: correctness
- Where: `backend/config/databases.py:21-22` (`DatabaseConfig.local_url`); compare `backend/config/settings.py:138` (`quote(_redis_password, safe='')`)
- Evidence:
  ```
  'a/b'     ERROR ValueError Port could not be cast to integer value as 'a'
  'pa/ss@w' ERROR ValueError Port could not be cast to integer value as 'pa'
  ```
  `quote(password)` keeps `/`, which `quote`'s default `safe` allows.
- Impact: generated passwords (base64) often contain `/`. Settings import then fails with a misleading port error, before any log line names the cause. The workaround is to pick another password.
- Recommended fix: `quote(user, safe="")`, `quote(password, safe="")`, `quote(name, safe="")`. Add `"a/b?c#d"` to `tests/config/test_databases.py::test_special_characters_in_password_survive` (parametrised).
- Fix size: S
- Related: B4/D1 (deploy)

### B1e-009: Onboarding repeats the profile's choice values as bare strings in four modules, with no guard that every choice is handled
- Severity: Low
- Confidence: Likely
- Category: code-quality
- Where:
  - `backend/onboarding/router.py:28,36,42,54`;
  - `backend/onboarding/reasons.py:18,26,34,42,50`;
  - `backend/onboarding/catalogue.py:16` (`LEVELS`);
  - `backend/onboarding/domain.py:60,64` (`"en"`, `"school"`).
- Evidence: the routing and reason rules test `request.education_level == "school"`, `"undergraduate"`, `"postgraduate"`, `"professional"`, `"self_learner"` and `request.goal == "exam_prep"` / `"interview_prep"`, while the serializer validates against `accounts.models.Profile.EducationLevel` and `Profile.Goal`.
- Impact: renaming or adding a profile choice routes those learners silently to the self-learner list and the default reason. `test_an_unknown_education_level_falls_to_the_self_learner_list` treats that as correct, so no test would fail.
- Recommended fix: use `Profile.EducationLevel.SCHOOL` and the other members (they are `TextChoices`, so comparisons still work), and `catalogue.LEVELS = (Profile.EducationLevel.UNDERGRADUATE, ...)`. Add `tests/onboarding/test_router.py::test_every_profile_education_level_has_its_own_rule`: for each `Profile.EducationLevel`, the route key is not `self_learner` unless the level is `SELF_LEARNER`. Add the same check for goals in `test_reasons.py`.
- Fix size: S
- Related: design.md §4.14

### B1e-011: Dead code: the `core.ping` task and `DeploySecurityChecks.errors()`
- Severity: Low
- Confidence: Confirmed (grep)
- Category: dead-code
- Where: `backend/core/tasks.py:4-7` (`ping`); `backend/core/checks.py:18-19` (`errors`)
- Evidence:
  - Nothing in `backend/`, `tests/`, the Makefile or compose calls `core.ping`. `CeleryHealthCheck` uses `control.ping`.
  - The two `@register` hooks call `.secret_key()` and `.proxy_count()`. `errors()` has no caller and no test, yet design §4.2 says "the `check --deploy` hook returns `DeploySecurityChecks().errors()`".
- Impact: readers look for a round-trip task the health check does not use, and the design doc describes a hook that does not exist.
- Recommended fix: delete `core/tasks.py` (or make `CeleryHealthCheck` use it, with `apply_async(...).get(timeout)`, if a real round trip is wanted). Either delete `errors()`, or register one hook that returns `DeploySecurityChecks().errors()` and fix design §4.2 to match.
- Fix size: S

### B1e-012: Configuration sprawl: a money setting kept as a string, two settings read straight from `os.environ`, a bare logging config
- Severity: Low
- Confidence: Confirmed (read)
- Category: code-quality
- Where:
  - `backend/config/settings.py:230` (`CONSOLE_MONTHLY_BUDGET_USD = env(...)`, a string), read as `Decimal(str(...))` in `console/services/overview.py:72`. `USD_INR_RATE` is already a `Decimal` at `:260` but is re-wrapped as `Decimal(str(...))` in `llm_registry/costing.py:141` and `console/services/revenue.py:27`.
  - `backend/core/audit/seeder.py:32` and `backend/core/audit/spend.py:43` read `AUDIT_PERSONA_PASSWORD` and `LIVE_MAX_COST_USD` from `os.environ`.
  - `:422-427` `LOGGING`: one handler, no formatter (no time, logger name or level in the line), no `django.request` or `celery` levels.
- Impact:
  - A malformed `CONSOLE_MONTHLY_BUDGET_USD` fails on the console request, not at boot.
  - Two styles of reading configuration.
  - Production logs without a logger name or time are hard to correlate across backend, worker and beat.
- Recommended fix:
  - `CONSOLE_MONTHLY_BUDGET_USD = Decimal(env("CONSOLE_MONTHLY_BUDGET_USD", default="25"))`, and drop the `Decimal(str(...))` wrappers.
  - Add `AUDIT_PERSONA_PASSWORD` and `LIVE_MAX_COST_USD` to settings via `env(...)` (empty default, and `"2.00"`), plus `.env.example` (the brief notes several `AUDIT_*` names are missing there). `SeedGuard` and `AuditSpend` then read settings, and the tests use the `settings` fixture instead of `monkeypatch.setenv`.
  - Add a formatter `"%(asctime)s %(levelname)s %(name)s %(message)s"`.
  - Test in `tests/config/`: the budget is a `Decimal`.
- Fix size: S

### B1e-013: Small design slips in the audit tooling
- Severity: Low
- Confidence: Confirmed (read)
- Category: code-quality
- Where: `backend/core/audit/personas.py:60-107` (`LeaveCredits`, `TopUpTo`), `:29-37` (`SeedWorld`), `:74,99,120,139,166,171` (imports inside methods); `backend/core/audit/accounts.py:85`
- Evidence:
  - `LeaveCredits.run` and `TopUpTo.run` hold the same `ledger.adjust(...)` call with the same key format, reason and actor.
  - `SeedWorld.ledger`, `.days` and `.today` are typed `object`, while `purchases` and `history` have Protocols.
  - `from uuid import uuid4` is imported inside two methods (a stdlib module, no cycle to avoid).
  - `GoogleAccounts.create` hard-codes the time zone `"Asia/Kolkata"`, while the persona has a `language` but no time zone.
- Impact: the two credit steps will drift (a key or reason change made in one only). Weak types hide the contract that test fakes must honour.
- Recommended fix:
  - A `_CreditTarget(PersonaStep)` base with `adjust_to(user, world, amount)`, used by both steps.
  - `LedgerPort` / `StreakDaysPort` Protocols (`balance`, `adjust`; `dates`, `add_active`, `refresh`, `snapshot`) and `today: Callable[[User], date]` on `SeedWorld`.
  - A module-level `uuid4` import.
  - A `Persona.time_zone = "Asia/Kolkata"` field used by both account kinds.
  - The existing persona tests stay green.
- Fix size: S
- Related: design.md §4.27

### B1e-015: Stale comments and doc drift in the slice
- Severity: Low
- Confidence: Confirmed (read)
- Category: code-quality
- Where:
  - `backend/marketing/apps.py:9`: "clear the picker's cached ids when a question changes". The demo question was dropped in `0004`; the signal now clears the testimonial cache.
  - `backend/config/settings.py:232`: "nothing reads these before phase 10.6". Payments are live.
  - `backend/config/settings.py:168-172`: the visibility-timeout comment (B1e-005).
  - `backend/core/checks.py:36-39`: a docstring broken mid-sentence ("per-address limits\n limits").
  - `backend/config/settings.py:274-304`: trailing throttle comments wrapped by the formatter onto `)` lines.
  - `backend/marketing/views.py:45,63` ("60 a minute") and `backend/onboarding/views.py:34` ("30 requests a minute"): OpenAPI 429 text hard-codes rates that are env-configurable.
  - design.md §4.2: `CheckResult` is drawn with `status`, but the code has `ok`. `ApiErrorFormatter`, `DeploySecurityChecks` and `ForwardedHeaderProbe` are not in the diagram. The hook described does not exist (B1e-011).
- Impact: misleading reading. Swagger states limits that differ from a configured deployment.
- Recommended fix: fix each comment. Build the 429 descriptions from the setting, or say "per the `public_pages` rate (60 a minute by default)". Update design §4.2's diagram. Fold this into the run's single "outdated docs" Low finding (Checkpoint 2 instruction) if the orchestrator merges them.
- Fix size: S
- Related: product brief §8 item 9; Checkpoint 2 note (one Low "outdated docs" finding)

### B1e-016: Linters and complexity: clean under the project's config; counts under a stricter set
- Severity: Info
- Confidence: Confirmed
- Category: code-quality
- Where: `backend/{core,config,marketing,onboarding}`, `tests/{core,config,marketing,onboarding}`, `tests/conftest.py`
- Evidence:
  - `uv run ruff check <slice>` (project rules `E,F,I,UP,B,DJ`): **All checks passed**.
  - `ruff format --check`: 59 files already formatted.
  - Stricter, informational (`--select S,BLE,ANN001,ANN201,PL,C90,SIM,RET,TRY`) on source only: 154 hits:

    | Rule | Hits |
    |---|---|
    | ANN001 (missing argument types) | 74 |
    | ANN201 (missing return types) | 36 |
    | TRY003 | 24 |
    | PLC0415 (imports inside functions) | 9 |
    | BLE001 (blind except: the health check and the two onboarding cache wrappers, all deliberate) | 3 |
    | PLR2004 | 3 |
    | S105 (the dev secret-key constant, the fake gateway default; expected) | 2 |
    | S324 (sha1 for cache keys; not security) | 2 |
    | TRY300 | 1 |

  - McCabe via ruff (`C901`, threshold 5): `AuditSeeder.seed` 7, `Testimonial.clean` 7, `DatabaseSyncer._copy` 6. Nothing reaches radon's C band (11+).
  - `mypy` is not configured for the project. A `uvx mypy` / `uvx radon` run was refused by the sandbox (it would download packages), so radon's MI was not measured.
- Impact: the untyped public signatures are mostly framework hooks and DRF overrides. The ones that matter are `ApiErrorFormatter.format(exc, response)`, `DatabaseConfig(env)`, `ForwardedHeaderProbe(cache=None)` and the audit `user` parameters.
- Recommended fix: none needed now. Type those four when the files are next touched.
- Fix size: S

### B1e-017: The refactor-backlog item `onboarding/prompts.py:language_name` is still open
- Severity: Info
- Confidence: Confirmed
- Category: design
- Where: `backend/onboarding/prompts.py:10-11`; design.md refactor backlog row (line 3745)
- Evidence: `def language_name(code)` is a module-level function holding logic, already listed as ☐ Open in the backlog. Onboarding also imports `LANGUAGE_NAMES` and `Prompt` from `graph.prompts.base`, so the onboarding app depends on the graph package for a generic prompt base.
- Impact: none new. It is tracked.
- Recommended fix: when closed, make it `LanguageNames.of(code)` (or a `Prompt.language_name` method) in `graph/prompts/base.py`, and use it from both. Consider moving `Prompt` and `LanguageNames` to a neutral module (`llm_registry/prompting.py` or `core/prompts.py`) so onboarding and quizzes stop importing `graph`.
- Fix size: S

### B1e-018: A translated catalogue page makes up to 24 sequential cache reads
- Severity: Info
- Confidence: Likely
- Category: performance
- Where: `backend/onboarding/translation.py:17-28` (`TopicTranslator.translate`, `_from_cache`)
- Evidence: three `get_translation` calls per topic to find what is missing, then three more per topic to read it back, for four topics: 24 Redis round trips per non-English request, before B1e-003's page cache.
- Impact: tens of milliseconds per request on a remote Redis. It is not a problem at today's volume.
- Recommended fix: one `cache.get_many(keys)` in a `SuggestionCache.get_translations(language, texts)` method, used for both the check and the read (which also removes the check/read race that `Forgetful` tests).
- Fix size: S

---

## What's good

These are things a fix must not break:

- **One error shape** (`ApiErrorFormatter`) behind a thin DRF hook, with `extra` for machine-readable context (B1e-002 widens it; it does not replace it).
- **Health as Strategy** (`HealthCheck` + `HealthService`, an injectable app for `CeleryHealthCheck`). "A new dependency is a new class" is real here.
- **`DatabaseConfig`**: tests can never reach Supabase, a separate `local` test database exists for the sync, and `CONN_HEALTH_CHECKS` is on.
- **The settings discipline**: every value comes from `env(...)` with a working default; `TRUSTED_PROXY_COUNT_EXPLICIT` distinguishes "set" from "defaulted"; the deploy checks are injectable and tested both ways.
- **Onboarding**:
  - a textbook Facade plus Chain of Responsibility (`RouteRule`, `ReasonRule`), a port (`TopicModel`) that raises one error type, and a composition root (`TopicSuggester.default`) with a view seam (`suggester_factory`);
  - learner text framed as JSON data with an explicit "never follow instructions" rule;
  - the catalogue validated at load with messages that name the problem;
  - a cache that can never fail a request;
  - `FakeTopicModel` honours the port (Liskov).
- **Testimonials**: the publish rule lives in the query, in `clean()` and in a DB check constraint. The test that drops the constraint to prove the query alone holds is excellent.
- **`PublicView` as Template Method**: no auth, a scoped throttle, `Cache-Control` only on a 200.
- **Audit tooling**: idempotent `PersonaStep`s (Template Method); accounts made through the real `AccountActivation`; plans bought through the real order endpoint and the fake gateway's signed callback; `SeedGuard` refuses outside DEBUG or with Supabase; `AuditSpend` counts unpriced calls apart instead of treating them as zero.
- **Test headers** follow the contract everywhere in the slice (unit, why, use cases). `test_every_route_needs_sign_in.py` (the allow-list guard) and `test_password_hashers.py` (a subprocess proving the fast hasher never leaves pytest) are high-value guards.

## Coverage ledger

| Unit | Status |
|---|---|
| `backend/config/settings.py` | reviewed |
| `backend/config/databases.py`, `urls.py`, `celery.py`, `asgi.py`, `__init__.py` | reviewed |
| `backend/core/apps.py`, `checks.py`, `exceptions.py`, `health.py`, `proxy_probe.py`, `sync.py`, `tasks.py`, `urls.py`, `views.py` | reviewed |
| `backend/core/audit/{errors,world,accounts,api,personas,seeder,spend}.py` | reviewed |
| `backend/core/management/commands/{audit_seed,audit_spend,bootstrap,probe_forwarded_header,sync_to_supabase}.py` | reviewed |
| `backend/marketing/{admin,apps,models,serializers,signals,testimonials,urls,views}.py`, `management/commands/seed_sample_testimonials.py` | reviewed |
| `backend/marketing/migrations/0001`–`0004` | reviewed (0002 header and data shape only: a historical seed, dropped in 0004) |
| `backend/onboarding/{apps,domain,catalogue,router,reasons,pager,cache,prompts,schemas,serializers,service,topic_model,translation,urls,views}.py` | reviewed |
| `backend/onboarding/catalogue.json` | not reviewed: data (its shape is validated by `Catalogue` and `test_catalogue.py`) |
| Endpoints `GET /api/health`, `GET /api/public/testimonials`, `GET /api/public/pricing` (view only; `PublicPricing` is in `credits`, slice a), `POST /api/onboarding/topic-suggestions` | reviewed |
| Celery: `core.ping`; beat schedule and global Celery settings | reviewed |
| `tests/conftest.py` | reviewed |
| `tests/core/test_{checks,every_route_needs_sign_in,exceptions,health,proxy_probe,sync}.py` | reviewed |
| `tests/core/audit/test_{accounts,api,personas,seeder,spend}.py` | reviewed |
| `tests/core/management/commands/test_{audit_seed,bootstrap,probe_forwarded_header}.py` | reviewed |
| `tests/config/test_{branding,credits_settings,databases,password_hashers}.py` | reviewed |
| `tests/marketing/test_{public_testimonials,seed_sample_testimonials,testimonial_model}.py` | reviewed |
| `tests/onboarding/test_{cache,catalogue,domain,pager,prompts,reasons,router,schemas,service,topic_model,translation,views}.py` | reviewed |
| `tests/support/fakes.py` (`FakeTopicModel` only) | partial: only the class this slice uses |
| `tests/e2e/fake_failures.py`, `tests/e2e/fake_llm_server.py` | not reviewed: reference only per the slice brief; owned by B1c |
| design.md §4.2, §4.14, §4.15, §4.27, §5, refactor backlog; `docs/reference/onboarding.md` (behaviour, cache, extending) | reviewed (as the oracle for this slice) |
| `lessons/runner.py:100-204`, `lessons/tasks.py` | partial: read only to judge the Celery settings (owned by slices a/g) |

## Commands run

```
git rev-parse HEAD audit-baseline-2026-11-21 ; git status --short
find backend/{core,config,marketing,onboarding} tests/{core,config,marketing,onboarding} -name '*.py' | xargs wc -l
grep -rn "time_limit|acks_late|max_retries" backend ; grep -rn "os.environ|os.getenv" backend
grep -rn "CONSOLE_MONTHLY_BUDGET_USD|USD_INR_RATE" backend ; grep -rn "core.ping|DeploySecurityChecks()" backend tests
grep -rn "get_object_or_404|raise Http404" backend ; grep -n "fields" frontend/lib/quiz-messages.ts
cd backend && PYTHONPATH=. uv run python ../docs/audit/2026-11-21/B1e/exc_probe.py      # formatter: Http404, nested errors
cd backend && PYTHONPATH=. uv run python ../docs/audit/2026-11-21/B1e/quiz_probe.py     # QuizCreateSerializer nested error
cd backend && PYTHONPATH=. uv run python ../docs/audit/2026-11-21/B1e/db_url_probe.py   # "/" in the DB password
cd backend && PYTHONPATH=. uv run python - (model inventory: integer-pk models and FKs to them; no DB access)
cd backend && uv run ruff check <slice + tests>            # All checks passed
cd backend && uv run ruff format --check <slice>           # 59 files already formatted
cd backend && uv run ruff check <slice> --select S,BLE,ANN001,ANN201,PL,C90,SIM,RET,TRY --statistics
cd backend && uv run ruff check <slice> --select C901 --config "lint.mccabe.max-complexity=5"
uvx mypy / uvx radon                                       # refused by the sandbox (package download); not run
```

The probes run Django settings in-process (`pytest` stubbed into `sys.modules`, so the test-mode cache applies and no Supabase or Redis is touched). They printed no environment value. No database, Docker or network was used.
