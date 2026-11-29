# B2f — Backend functionality: Console (non-money)

- **Stage:** B2 (backend functionality), slice f "Console (non-money)" (scope map §4.1 row f)
- **Agent:** audit backend-functionality reviewer, Sonnet 5.5 (effort as configured)
- **Baseline:** tag `audit-baseline-2026-11-21` = `c56dc680c3c238d948894a63bb2b21cc09182bcb`. `git diff --stat audit-baseline-2026-11-21 HEAD` is empty (working tree code equals the tag; only `docs/audit/` and `prompt` are untracked). All runs were made in a throwaway worktree `../socra-proof-B2f` (recreated once after the rate-limit pause), compose project `socra-b2f`, host ports `REDIS_PORT=6391`, `POSTGRES_PORT=5441` (the host's own Redis on 6379 was not touched), `docker compose run --no-deps` with `POSTGRES_HOST=db-test`.
- **Date:** 2026-11-25 (work started 2026-11-23) · **Mode:** mock, tests only (no audit stack, no browser, no network; the probe was exercised with a fake chat factory only) · **Live tokens / spend:** 0 / $0.00. No `LLM_TRACING`, `LANGSMITH_*` or `LANGFUSE_*` was set.
- **Lens:** does the console do what the brief (J16, RT-02, RT-04, LS-07, BD-01) and the design docs promise, including the edges. Design and code quality are B1f's (not repeated); security is B3f's.
- Scratch and raw output: `B2f/` (`test_b2f_proofs.py` = the proof tests; `proofs-run1/2/3.txt` = their output; `console-coverage.txt` = the slice coverage run).

## Summary

The console's behaviour is in good shape where it is tested: the whole `tests/console` suite passes (the coverage run is green), line and branch coverage of `backend/console` is 99% (2,696 statements, 8 missed; 248 branches, 6 partial), the 404 contract, the "every change writes exactly one entry in its transaction" rule and the exhaustive list of mutating endpoints are pinned by tests that would fail if they broke, and `makemigrations --check` is clean. BD-01 holds at the console API (89/90 accepted, 90/90 and 101 refused, 0 and 1 accepted).

The defects are at the edges the tests never visit, and most are about what staff can do or see rather than about what learners are charged:

1. The reason typed to approve a sign-up survives the approved learner's erasure, against the "scrubs change-log free text" promise (B2f-001, proven).
2. Lesson settings accept values the graph cannot use. `media_sources: 5` is saved and then crashes the media tool builder (B2f-002, proven).
3. The model test (probe) bypasses the gateway: not recorded in `ModelCall`, so invisible in Usage and the budget; ignores a switched-off model or provider and the provider's rate limit; up to four or five calls per click (B2f-003, proven with a fake factory only).
4. Switching off the only provider or model of a required step is accepted and flagged nowhere (B2f-004, proven).
5. Staff reads of learner data (names, emails, IP, mail log, rejected model output) are not logged (B2f-005, proven; the F2d-008 finding, now confirmed from the backend).

Lower: a list or null body gives a 500 on five endpoints (B2f-006); the 404 contract leaks a 403 to a signed-in learner (B2f-007); the Retry audit entry records the stage after the retry (B2f-008, B1f-006 confirmed); no-op edits write change-log entries on five routes and not on others (B2f-009); the change log has no server-side filters or action registry, which is the backend side of F2e-007 (B2f-010); a provider's `base_url` can be redirected by staff (B2f-011); erased accounts stay in the learner total (B2f-012); and test gaps (B2f-013).

| Severity | Count |
|---|---|
| Critical | 0 |
| High | 0 |
| Medium | 5 |
| Low | 8 |
| Info | 2 |

---

## Spec-compliance table

Rules from the brief's digest and the docs that touch this slice. Verdict: OK (right, and a test fails when it breaks), WRONG, PARTIAL, UNTESTED, CONFLICT.

| Rule | Verdict | Evidence | Finding |
|---|---|---|---|
| J16: `ConsolePermission` staff only, 404 for everyone else (signed in or not) | PARTIAL | `access.py:ConsolePermission`; `test_access.py` runs every route as anonymous and as a learner. A signed-in learner's unsafe request with no CSRF header gets 403, not 404 (proof P6d); a bad token is a 401 on purpose (`test_a_bad_token_is_a_401...`) | B2f-007 |
| J16: `console` throttle 120/min per staff; refused (404) requests do not use it up | OK | `ConsoleRateThrottle`; `test_access.py:132,151,157`; permission runs before the throttle in DRF's `initial()` | |
| J16: every change audited in the same transaction | PARTIAL | 25 audited actions use one transaction, except Retry (entry written after the run is queued) and Probe (result saved, then entry); no-op edits also write entries on five routes; `test_audit.py:313,325,343,362` is an exhaustive guard for the happy path | B2f-008, B2f-009 |
| Change log: who, what, before and after; never edited | OK (code) / UNTESTED (admin read-only) | `audit.py`, `models.py`; `admin.py` lines 16, 19, 22 (`has_add/change/delete_permission`) are never executed by a test (coverage 79%) | B2f-013 |
| Change log is findable and readable | PARTIAL | `AuditListView` has no filter by action, target or actor; the frontend filters by area client-side over loaded pages; 20 of 29 action names are not described | B2f-010 |
| RT-04: erasure "scrubs change-log free text" | PARTIAL | `AccountTraces.audit()` selects entries by `target_id == user.pk`; `signup.approved` has the pending row as target, so its `after.reason` stays (proof P3) | B2f-001 |
| RT-02 / J16: rejected outputs are staff-only; `GET runs/{id}` shows the last 20 calls with them | OK (access) / PARTIAL (privacy) | `RunCallSerializer.rejected_output`; `test_runs.py` ends with "a learner cannot read either"; reads are not logged | B2f-005 |
| LS-07: the console's model probe is the one exception to "no LLM call in a request"; limited to 20 s | PARTIAL | `ModelProbeService.TIMEOUT_S = 20`, deadline shared by probes, `test_a_test_that_runs_out_of_time_stops_and_says_so`; but it bypasses the gateway: no `ModelCall` row, no rpm limit, ignores disabled model/provider (proof P7) | B2f-003 |
| Probe makes no call without a key; result stored on the model; no secret returned | OK | `test_a_provider_without_its_key_fails_the_test_without_a_call`, `test_no_secret_reaches_the_responses_or_the_log`; probe prompts are fixed synthetic strings (no learner data leaves) | |
| BD-01: Fail `<` 30%, Excellent `>` 90%, both edges Normal; thresholds in `FlowSettings`; Fail line below Excellent | OK (behaviour) / PARTIAL (test) | `FlowSettings.clean`, `FlowSettingsInputSerializer`, `AdminForm`; proof P4c: 89/90 -> 200, 90/90 -> 400, excellent 101 -> 400, 0/1 -> 200; the model rule is pinned in `tests/lessons/test_attempt_models.py:130`, the console path has no boundary test | B2f-013 |
| "Each lesson keeps the settings it started with" | OK | `test_lessons_already_started_keep_the_settings_they_started_with` | |
| Flow settings: values validated like the admin | PARTIAL | the admin form accepts any JSON for `media_sources` / `allowed_media_licenses` and no upper bound on round counts (proof P4, P11, P11b) | B2f-002 |
| Routing PUT: validated as a whole before writing; atomic; cache cleared after commit | OK | `NodeRoutingValidator`, `NodeRoutingWriter.replace`, `transaction.on_commit(RegistryResolver().invalidate)`; `test_routing.py` | |
| Registry edits: model in use cannot be deleted (409 `model_in_use`) | OK | `ModelService.delete`, `test_registry.py:305-313` | |
| Registry edits keep a required step servable | WRONG | disabling the only provider or model of `lesson.plan` returns 200, resolver chain empty, no attention item (proof P9) | B2f-004 |
| Sign-up approve: unusable password, verified by staff, credits once, reason >= 10 chars, no email in the log | OK | `PendingSignups.approve`, `test_signups.py:170-205` | |
| Learner verification actions: refused states, reason for mark-verified, grant once | OK | `LearnerVerification`, `test_learner_verification.py` (100% line and branch) | |
| Staff Retry follows the learner's rules | OK (rules) / UNVERIFIED (credit side) | `RunActions.retry` calls `LessonService.retry`; `test_retry_follows_the_learners_rules`; a retry of a lesson that was charged and now has no credits was not exercised | B2f-014 |
| Run list/detail/timeline, usage and CSV | OK | 99-100% coverage, query-count tests; CSV formula defusing in `UsageCsv._defused` | |
| Overview day ranges | OK, documented as UTC | `Periods` ("midnight (UTC)") | B2f-014 |
| Testimonials: publish needs consent and not a sample | OK | `TestimonialDesk._check` (`full_clean`) + DB constraint; `test_testimonials.py` | |

---

## Findings

### B2f-001 — The reason typed to approve a sign-up is not scrubbed when that learner is erased
- Severity: Medium
- Confidence: Confirmed (proof P3, `B2f/test_b2f_proofs.py`)
- Category: privacy
- Where: `backend/console/services/signups.py:128-137` (`PendingSignups.approve`), `backend/credits/erasure.py:155-157` (`AccountTraces.audit`), `:204-207` (the scrub loop)
- Evidence: `approve` writes `target_type="signup"`, `target_id=<pending row id>` and `after={"learner_id": user.pk, "source": "staff", "reason": reason}`. The erasure selects entries with `AuditEntry.objects.filter(target_id=str(self.user.pk))`, so this entry is never selected. Proof: approve with the reason `"Phoned her mother, Mrs Waiting, on 98765 43210"`, then `AccountErasure().erase(learner)`:
  ```
  P3 after erasure: {'reason': 'Phoned her mother, Mrs Waiting, on 98765 43210', 'source': 'staff', 'learner_id': 'f2a7...'}
  ```
- Impact: RT-04 and `UserDataMap` (`console.AuditEntry (about the learner)`: SCRUBBED, "free-text reasons are removed") say a person's free text is removed on erasure. The reason is exactly the field staff are told to fill with how they confirmed the person (a phone call, a teacher's name), and the entry also keeps the learner's id. Staff-only data, but it is the legal erasure promise, and it stays forever.
- Recommended fix: select the entries about a learner by target or by `after`/`before` `learner_id` (`Q(target_id=pk) | Q(after__learner_id=str(pk)) | Q(before__learner_id=str(pk))`) in `AccountTraces.audit()`, or write the approval's target as the learner. Tests: `tests/console/test_signups.py` approve, erase, and the reason is gone (fail-without: P3 flips). Add "every action that takes a free-text `reason` or names a learner" to `UserDataMap`'s check.
- Fix size: S
- Related: RT-04; B2d (accounts) and B2e erasure rows; F2e-014

### B2f-002 — Lesson settings accept values the graph cannot use; an integer in `media_sources` crashes the media tool builder
- Severity: Medium
- Confidence: Confirmed for the acceptance and the crash (proofs P4, P11, P11b); Suspected for how far one crashed media step spreads (the lesson graph's handling was not run)
- Category: correctness
- Where: `backend/console/services/flow_settings.py:25-38` (`FlowSettingsService.update`); `backend/lessons/models.py:517-520` (`media_sources`, `allowed_media_licenses` have no validator), `:514-516` (no upper bound on `alignment_max_rounds`, `render_check_max_rounds`, `max_auto_runtime_repairs`, `max_interactives_per_page`, `prereq_trigger_max_correct`); consumers `backend/graph/nodes/media_agent.py:43`, `backend/graph/media/library.py:57` (`key in enabled`)
- Evidence (HTTP 200 for every one of these):
  ```
  PATCH /api/console/flow-settings {"media_sources": 5}            -> 200
  PATCH ... {"media_sources": {"a": 1}}                            -> 200
  PATCH ... {"media_sources": ["bogus"]}                           -> 200  (no media source is ever searched)
  PATCH ... {"allowed_media_licenses": [7]}                        -> 200
  PATCH ... {"alignment_max_rounds": 32767, "prereq_trigger_max_correct": 32767} -> 200
  ```
  P11b: with `media_sources=5` saved, `MediaLibrary.default().tools(object(), sources_of({"settings": {"media_sources": 5}}))` raises `TypeError: argument of type 'int' is not iterable`.
- Impact: the form is the only guard, and a typo (a number, a source name that does not exist) changes every lesson started afterwards: media is silently never found, or the media step crashes. A round count of 32767 is a loop that spends model calls per lesson. `prereq_trigger_max_correct` above the number of quick-check questions sends everyone to the Basics check. Staff only, and the next edit fixes it, but nothing says it is wrong.
- Recommended fix: validators on the model (so the admin gets them too): `media_sources` a list of known source keys (`wikimedia`, `openverse`, `giphy`), `allowed_media_licenses` a list of strings from the known licence ids, `MaxValueValidator` on each round count (for example 5), and a `clean()` check that `prereq_trigger_max_correct` is below the diagnostic question count. Tests in `tests/console/test_flow_settings.py` `BAD` list (fail-without: the five bodies above).
- Fix size: S
- Related: F2e-005; B2f-013 (BD-01 boundaries)

### B2f-003 — The model test (probe) makes up to four or five provider calls a click outside the gateway: unmetered, unbudgeted, ignoring "switched off" and the rate limit
- Severity: Medium
- Confidence: Confirmed with a fake factory (proof P7). Real calls were not made.
- Category: design (spend and rate-limit control)
- Where: `backend/console/services/probing.py:25-50` (`ModelProbeService.probe`), `backend/llm_registry/probes.py:158-200` (`ModelProber`), `backend/console/views/registry.py:150-165` (`ModelProbeView.post`)
- Evidence: P7 sets the provider to `is_enabled=False, rpm_limit=1`, the model to `is_enabled=False`, installs a fake `llm_registry.providers.CHAT_MODEL_FACTORY`, and clicks Test three times:
  ```
  P7 fake calls 12  ModelCall rows 0     (3 clicks, 4 capability calls each, all accepted, 200)
  ```
- Impact: LS-07 allows the probe as an exception to "no LLM call in a request", but CLAUDE.md says every call goes through `Gateway`, and here it does not. So: (a) the calls cost money and are in no usage figure, KPI, CSV or the monthly budget line; (b) a disabled model or provider is called anyway, and a provider's `rpm_limit` is not honoured, so a burst of clicks can use up the free-tier requests per minute that learners' lessons need; (c) the only cap is the console throttle, 120 requests/min per staff member, i.e. several hundred provider calls a minute; (d) two clicks on one model run two sets of calls (the screen's duplicates are F2e-008). The result is stored on the model, so there is some trace, but not in `ModelCall`.
- Recommended fix: run the probe through `Gateway` with a probe node spec (`NodeSpec` such as `console.probe`, snapshot built from the model under test) so each call is a `ModelCall` row with cost, honours the rpm window and the enabled flags (or refuses a disabled model with a clear 409, since testing a model before switching it on is a real use: then say so explicitly), and add a per-model cooldown (for example one test per model per 30 s, returning the last result). Tests: a probe writes `ModelCall` rows with `node_key="console.probe"`; a second click within the cooldown makes no call (fake factory counter); a provider over its rpm limit waits or refuses.
- Fix size: M
- Related: LS-07; F2e-008 (screen side); B1f-025; B2c (gateway)

### B2f-004 — Switching off the only provider or model of a required step is accepted, and the overview does not mention it
- Severity: Medium
- Confidence: Confirmed (proof P9)
- Category: correctness
- Where: `backend/console/services/registry.py:59-72` (`ProviderService.update`), `:98-104` (`ModelService.update`); `backend/console/services/attention.py:158-173` (`MissingKeyRule` is the only routing rule); `backend/llm_registry/resolver.py:125` (skips disabled bindings)
- Evidence: bind `lesson.plan` to one model, then `PATCH /api/console/models/{id} {"enabled": false}` and `PATCH /api/console/providers/gemini {"enabled": false}` both answer 200. Then:
  ```
  P9 200 200  chain []  attention kinds []
  ```
  (the resolver's chain for `lesson.plan` is empty; `GET /api/console/overview` lists no attention item).
- Impact: the routing PUT refuses exactly this state ("an enabled step has no enabled model"), but the two other doors into the same state (model edit, provider edit) do not. Every lesson then fails at start or at that step, and the overview, which exists to say "what needs attention", is silent. The learner sees an error; staff see a green console.
- Recommended fix: (1) `ModelService.update` and `ProviderService.update` refuse (409 with the step keys, like `model_in_use`) turning off a model or provider that is the last enabled one of an enabled required step, or at least return the steps in a `warnings` list; (2) add an `AttentionRule` ("no usable model for step X": an enabled step whose resolved chain is empty) to `AttentionRules.DEFAULT`. Tests: both endpoints, plus the rule (fail-without: P9).
- Fix size: S
- Related: B1f-009 (registry edits without row lock)

### B2f-005 — Staff reads of learner data are not logged (backend side of F2d-008, confirmed)
- Severity: Medium
- Confidence: Confirmed (proof P10)
- Category: privacy
- Where: `backend/console/views/runs.py` (list search by learner name, email and topic; detail with `rejected_output`, `error`), `views/people.py` (`LearnerListView`), `views/signin.py` (`LearnerVerificationView`: IP, mail log, codes' states), `services/runs.py:RunDetail._call`
- Evidence: P10 does `GET /api/console/runs?q=ada@example.com`, `GET .../runs/{id}`, `GET .../learners`, `GET .../learners/{id}/verification` and reads `AuditEntry.objects.count()`: `0`. `RunCallSerializer.rejected_output` returns up to 20,000 characters of what a model wrote about the learner's topic for 14 days.
- Impact: any staff member can read every learner's name, email, topic, sign-up IP and rejected model output, and nothing records who looked. The change log says "every change", so this is not a breach of J16, but the Privacy page and F2d-008 are the place that sets the expectation. Only the verification panel (IP, mail rows) is sensitive enough that I would log it without a second thought.
- Recommended fix: write an `AuditEntry` (`run.view`, `learner.view`, `learner.verification_view`) for the three detail reads (not the lists), once per staff member, target and hour (so a dashboard refresh is not 3,000 entries); mention staff access in the Privacy page (F2d-008). Tests: a read writes one entry, a second read within the hour writes none.
- Fix size: S
- Related: F2d-008, F2e-014, RT-02

### B2f-006 — A JSON list or object-in-a-list as the body is a 500 on five endpoints
- Severity: Low
- Confidence: Confirmed (proof P5; `TypeError: unhashable type: 'dict'` and `'list'` at `console/serializers.py:351`)
- Category: correctness
- Where: `backend/console/serializers.py:343-354` (`RejectUnknownFields.to_internal_value`), used by `ProviderUpdateSerializer`, `ModelCreateSerializer`, `ModelUpdateSerializer`, `NodeRoutingInputSerializer`, `FlowSettingsInputSerializer`
- Evidence: `refused = {key: [...] for key in data if key not in settable}` builds a dict keyed by the items of the body; for a body `[{}]` or `[[1]]` the item is unhashable. Result: `PATCH /api/console/flow-settings`, `PATCH /api/console/providers/gemini`, `PATCH /api/console/models/{id}`, `PUT /api/console/nodes/lesson.plan` and `POST /api/console/models` with body `[{}]` all answer 500 and log a traceback. (`[]` and `null` are fine: 400/200.)
- Impact: staff-only and no data changes, but it breaks the "400 with fields" contract, floods the error log and an alert on 5xx fires from one malformed request.
- Recommended fix: in `to_internal_value`, `if not isinstance(data, Mapping): return super().to_internal_value(data)` (DRF then answers 400 "Invalid data. Expected a dictionary"). Test in `test_flow_settings.py`/`test_registry.py`/`test_routing.py` (parametrised over the five routes).
- Fix size: S
- Related: B1f-011

### B2f-007 — The "404 for everyone else" contract leaks a 403 to a signed-in learner, and a 401 to anyone with a bad token
- Severity: Low
- Confidence: Confirmed (proofs P6, P6d)
- Category: security (information disclosure; B3f owns the exposure)
- Where: `backend/accounts/authentication.py:20-39` (`CookieJWTAuthentication.authenticate` raises `PermissionDenied("CSRF Failed")` before any permission class runs), `backend/console/access.py` (`ConsolePermission`)
- Evidence:
  ```
  P6  anon console 404 | junk-bearer console 401 | junk-bearer bogus path 404 | learner console 404
  P6d signed-in learner, POST /api/console/runs/<id>/cancel without X-CSRFToken -> 403 ; with the token -> 404 ; POST /api/nothing/here -> 404
  ```
- Impact: the brief says the console "does not announce itself". A signed-in learner who forgets the CSRF header, or anyone who sends a junk token, can tell `/api/console/*` exists from the status code. The 401 for a bad token is deliberate (`test_a_bad_token_is_a_401_so_the_browser_can_refresh_and_retry`), the 403 is not. The path is also in the public frontend bundle, so the real impact is small.
- Recommended fix: for the 403 case, make `ConsolePermission` the first thing that runs (an authentication class wrapper for console views that does the CSRF check after the staff check, or an early `initial()` override that raises `NotFound` for a path under the console when the user is not staff before CSRF). Record the 401 as an accepted exception in `docs/reference/api.md`. Test: P6d turned into a test (fail-without).
- Fix size: S
- Related: F2d-001 (the same 401 path in the UI)

### B2f-008 — A staff Retry's audit entry records the lesson stage after the retry, and is written outside the retry's transaction
- Severity: Low
- Confidence: Confirmed (proof P1b; B1f-006 reported it from the code)
- Category: correctness
- Where: `backend/console/services/runs.py:218-232` (`RunActions.retry`)
- Evidence: a lesson stopped in `preparing_diagnostic` (cancelled, so `failed`), then Retry on the cancelled run:
  ```
  P1b stopped_in preparing_diagnostic  retry 202  audit before {'status': 'cancelled', 'lesson_stage': 'preparing_diagnostic'}
  ```
  The lesson was `failed` before the retry; `LessonService.retry` moves it back to its stopped stage (`lesson.advance_to(stage)`) on the same object, and the entry is built after. (A plain failure with no Stop records the right `failed`: P1.) `retry` also queues the run first and writes the entry afterwards, with a comment saying why (the worker has to find the run), so if the entry cannot be written, the request is a 500 and the run still runs. J16 says "in the same transaction".
- Impact: the log gives a wrong "before" for the most common staff action after a Stop, and an entry can be missing for a retry that happened.
- Recommended fix: capture `before` first (`stage = run.subject.stage`), write the entry inside the same `transaction.atomic()` that creates the run (`LessonService.retry` queues on commit), or keep the order and write the entry in a `try` that logs a failure loudly. Test: stop, retry, assert `before.lesson_stage == "failed"` (fail-without: P1b).
- Fix size: S
- Related: B1f-006, B1f-008

### B2f-009 — A no-op edit writes a change-log entry on five routes, and none on others
- Severity: Low
- Confidence: Confirmed (proofs P4b, P12)
- Category: correctness (consistency)
- Where: `console/services/flow_settings.py:update`, `registry.py:ProviderService.update`, `ModelService.update`, `routing.py:NodeRoutingWriter.replace` (always re-creates every binding row), versus `testimonials.py:update` ("Nothing is written when nothing changes"), `abuse.py:ChallengeSwitch.set` ("No change, no entry")
- Evidence: `PATCH /api/console/flow-settings {}`, `PATCH /api/console/providers/gemini {}`, `PATCH /api/console/models/{id} {}` each add an entry whose `before == after` (`P4b True`, `P12 entries ['model.update', 'provider.update']`). The existing test `test_an_empty_change_is_accepted_and_changes_nothing` checks the data, not the log.
- Impact: noise in a log that people read to find what changed, and a Save click with no edit looks like a change by that person. A routing Save of an unchanged step deletes and re-creates its bindings (new ids).
- Recommended fix: one rule in the shared validate-then-write path (B1f-004): `if before == after: return` before writing the entry (and the bindings). Tests per route.
- Fix size: S
- Related: B1f-004, B1f-016

### B2f-010 — The change log cannot be searched on the server, and the backend has no registry of action names (backend side of F2e-007)
- Severity: Low
- Confidence: Likely (from code and the client)
- Category: design
- Where: `backend/console/views/people.py:50-76` (`AuditListView`: no filter), `backend/console/models.py` (a free `action` string; an index on `(target_type, target_id)` that nothing queries), `frontend/lib/console-audit.ts:7,39-40` (`AREA_OF` has 5 target types; the filter is `entries.filter(...)` over the pages already loaded)
- Evidence: 29 distinct action strings are written across `console`, `credits` and `payments` (counted from the `record(` calls); the client describes 9. The list endpoint takes only `cursor`/`page_size`.
- Impact: to find "who changed this price" or "everything done to this learner" staff page through the whole log by hand; an area filter shows only the matches on pages already fetched and looks empty when the match is on page 5. This is the backend half of F2e-007 (20 of 29 actions are shown without words).
- Recommended fix: an `AuditActions` registry (enum with `action`, `target_type`, `area`, a one-line template) used by every `record(` call (B1f-016) and returned as `area` and `summary` in the row; query parameters `action`, `target_type`, `target_id`, `actor`, `area` on `GET /api/console/audit` that use the existing index. Tests: each filter; a guard test that every `record()` action is in the registry.
- Fix size: M
- Related: F2e-007, B1f-016

### B2f-011 — A provider's `base_url` can be pointed at any URL from the console, and the next call sends the provider's key there
- Severity: Low
- Confidence: Likely (clear from code; no such provider exists in the seed, so it applies when an Ollama or OpenAI-compatible provider is added)
- Category: security
- Where: `backend/console/serializers.py:ProviderUpdateSerializer.base_url` (`URLField`), `backend/llm_registry/models.py:84-89` (`Provider.clean`: only the kind decides), `backend/llm_registry/providers.py:38-39` (`kwargs["base_url"] = model.base_url`)
- Evidence: `PATCH /api/console/providers/<key> {"base_url": "https://example.test"}` is accepted for an OpenAI-compatible provider; the probe and the gateway then build the client with that URL and the provider's key variable. Not run (no such provider in the test registry; no real call is made by this audit).
- Impact: a staff member who cannot read the server environment could read a provider's API key by pointing it at their own server and pressing Test (the console promises "a key's value is never returned"). Also a request to an internal address from the server. Only staff, only when such a provider exists.
- Recommended fix: restrict to `https`, refuse private and link-local addresses (the repo already has `UrlGuard` for media), and make `base_url` read-only in the console (change it in the admin, which is the operator's tool). Test with a guard fake.
- Fix size: S
- Related: B3f

### B2f-012 — Erased accounts are listed and counted as learners
- Severity: Low
- Confidence: Confirmed (proof P13)
- Category: correctness
- Where: `backend/console/services/learners.py:LearnerQuery.queryset`, `LearnerSummary.of_everyone` (`User.objects.count()`)
- Evidence: after `AccountErasure().erase(other_user)`: the list shows `('', 'deleted-fe8d...@erased.invalid', False)` and `summary.total == 3` (staff, one learner, one erased). `staff`, `profile_complete` and `active_7d` also count them.
- Impact: the "Learners" total is overstated by every erasure, and the list carries rows nobody can act on. The verification counts already exclude them (`VerificationFilters.OPEN`), which is inconsistent within the same `summary`.
- Recommended fix: `deleted_at__isnull=True` in `LearnerQuery.queryset` and in `of_everyone` (or a "closed/erased" filter if staff need them), with a test of the totals.
- Fix size: S

### B2f-013 — Test gaps in audit and boundary code
- Severity: Low
- Confidence: Confirmed (coverage run, `B2f/console-coverage.txt`)
- Category: test-gap
- Where / what:
  - `backend/console/admin.py:16,19,22` (79%): `AuditEntryAdmin.has_add_permission`, `has_change_permission`, `has_delete_permission` are never executed. The claim "an entry that could be edited would prove nothing" has no test (a test that they return False for a superuser request).
  - `backend/console/serializers.py:763` (`changed_fields` returns `[]` when `before`/`after` is not a dict) and `backend/console/services/routing.py:315` (a profile with no entry for a node keeps the current routing): not executed.
  - BD-01 through the console: the model rule is pinned in `tests/lessons/test_attempt_models.py`, but `tests/console/test_flow_settings.py` has no case for `band_fail_below >= band_excellent_above` or `> 100` (its `BAD` list stops at the other fields). Proof P4c passes today; a refactor of `FlowSettingsService` that drops the model `clean()` would not be noticed.
  - No test asserts that a model probe writes no `ModelCall` or that a disabled model is probed (B2f-003); no test of a list body (B2f-006), a no-op edit's log (B2f-009), or erasure of an approved sign-up (B2f-001).
  - Probe tests install the fake factory per test; one test that forgets it would make a real call whenever the developer's environment holds a key (the `registry` fixture sets fake key variables, which does not stop it). An autouse fixture in `tests/console/conftest.py` that replaces `llm_registry.providers.CHAT_MODEL_FACTORY` with a factory that raises would make "no real call from a console test" a rule rather than a habit.
- Impact: Low; the rest of the slice is at 99% line and branch coverage.
- Recommended fix: the tests named above, and the autouse guard.
- Fix size: S
- Related: B2e-002

### B2f-014 — Not verified, and decisions worth stating (Info)
- Severity: Info
- Confidence: n/a
- What I could not verify:
  1. **Staff Retry and credits.** Proof P2/P2b used a lesson that was never charged, so `ask_again` held nothing and a retry of a lesson of a learner with 0 credits returned 202. Whether a retry of a lesson that was charged and then failed holds the learner's credits when staff press it (the learner did not ask), or answers 402 on a console route (the 404 contract's only other non-404 error), needs a charged lesson and is B2a's metering; B1f-008 already says `can_retry` misses the credit gate.
  2. **Cancel of a non-lesson run.** A staff Cancel of a running `grade_test` run on a READY lesson answered 202 and left the lesson `ready` (P8b); of a quick-quiz run, 202 (P8). What happens to the learner's test submission that was being graded was not checked.
  3. **Signup resend while the email is locked** (`PendingSignups.resend` does not check `EmailLocks`): not exercised.
- Decisions: the console's ranges are UTC midnight (`periods.py`, the overview's description says so); staff in India see "today" start at 05:30. Documented and consistent with `TruncDate`, but worth a line in the console help.

---

## What's good

- 404 for every non-staff caller on all 44 console routes, before the throttle, with `Cache-Control: no-store`; `test_access.py` runs every route as anonymous and as a learner, and checks the schema lists them all.
- Audit: one entry per change inside the change's transaction, never written when a request is refused, exhaustive list of mutating endpoints with a guard test (`test_audit.py:313-362`); the model probe's result is redacted before it is stored; no secret reaches responses or the log (`test_no_secret_reaches_the_responses_or_the_log`).
- Sign-in support actions: refused states with codes, reason of at least 10 characters, grant keyed on the learner so pressing twice grants once, no email stored in a sign-up's entry, `learner.verification_*` entries scrubbed on erasure.
- Routing: validated as a whole, written atomically, cache cleared after commit; profile preview writes nothing.
- Usage CSV defuses spreadsheet formulas; `PercentileCont` casts the fraction; the overview's numbers are derived by hand in the tests, and query counts are proved flat.
- The probe sends only fixed synthetic strings (no learner data reaches a provider), with a 20 s deadline shared by all its calls.

## Coverage ledger

Coverage of `backend/console` (`--cov=console --cov-branch`, whole `tests/console`, 4 workers, all tests passed): 2,696 statements, 8 missed (99%); 248 branches, 6 partial. Missed lines: `admin.py` 16, 19, 22; `models.py` 28 (`__str__`); `serializers.py` 763; `services/prices.py` 89->86, 106 (slice b); `services/routing.py` 315; `views/credits.py` 131 and `views/payments.py` 48->50 (slice b).

| Unit | Status |
|---|---|
| `access.py`, `errors.py`, `pagination.py`, `periods.py`, `outcomes.py`, `audit.py`, `models.py`, `admin.py`, `apps.py`, `urls.py` | reviewed (B2f-007, -010, -013) |
| `serializers.py`, `serializers_auth.py`, `serializers_testimonials.py` | reviewed (B2f-006, -010) |
| `services/flow_settings.py` + `views/settings.py` | reviewed, probed (B2f-002, -009) |
| `services/registry.py` + `views/registry.py` | reviewed, probed (B2f-003, -004, -009, -011) |
| `services/probing.py` (+ `llm_registry/probes.py`) | reviewed, probed with a fake factory (B2f-003) |
| `services/routing.py` + `views/routing.py` | reviewed (B2f-009; validation and atomic write OK) |
| `services/runs.py` + `views/runs.py` | reviewed, probed (B2f-005, -008; B2f-014) |
| `services/overview.py`, `attention.py`, `health.py` + `views/overview.py` | reviewed (B2f-004 gap in attention; boundaries OK; UTC days B2f-014) |
| `services/usage.py` + `views/usage.py` | reviewed (streaming under ASGI is B1f-001; CSV formulas OK) |
| `services/learners.py` + `views/people.py` | reviewed, probed (B2f-005, -010, -012) |
| `services/learner_verification.py`, `signups.py`, `abuse.py` + `views/signin.py` | reviewed (B2f-001, -005; resend while locked B2f-014) |
| `services/testimonials.py` + `views/testimonials.py` | reviewed (OK; concurrent create can give two equal positions if the table has no unique constraint: not checked) |
| Slice b files (`credits`, `payments`, `erasure`, `wallets`, `credit_config`, `prices`, `revenue`, `serializers_credits.py`) | not reviewed: slice b |
| `tests/console/**` (slice f part) | reviewed for the rules above; run in full (all passed) |
| Migration state | `makemigrations --check --dry-run`: No changes detected |
| Dead code | `uvx vulture` was refused by the sandbox classifier and not retried or worked around. A reference count over `backend/` (`B2f` method: names declared in `console/` that appear once in `backend/`) lists only framework hooks (`AuditEntryAdmin`, `ConsoleConfig`, DRF `get_*` and `validate_*` methods): no dead code in the slice. All 44 routes of the slice are called by `frontend/lib/console-api.ts`. No TODO, FIXME or XXX in `backend/console`. |

## Commands run

```
git worktree add ../socra-proof-B2f audit-baseline-2026-11-21     # twice (once after the rate-limit pause); removed at the end
env -i HOME PATH REDIS_PORT=6391 POSTGRES_PORT=5441 docker compose -p socra-b2f build backend
docker compose -p socra-b2f up -d --wait db-test redis
docker compose -p socra-b2f run --rm --no-deps -T -v <covpkg>:/cov:ro,z -e POSTGRES_HOST=db-test backend sh -c "PYTHONPATH=/cov python -m pytest -c pyproject.toml -p pytest_cov -p no:cacheprovider -n 4 --dist worksteal --cov=console --cov-branch --cov-report=term-missing -q /tests/console"
docker compose -p socra-b2f run --rm --no-deps -T -e POSTGRES_HOST=db-test -e REDIS_HOST=redis backend python -m pytest -c pyproject.toml -p no:cacheprovider -n 0 -s -q /tests/console/test_b2f_proofs.py   # proofs (fake chat factory only)
docker compose -p socra-b2f run --rm --no-deps -T -e POSTGRES_HOST=db-test backend python manage.py makemigrations --check --dry-run
python3 <reference count over backend/console>; grep for TODO/FIXME/XXX and the frontend client routes
uvx vulture ...   # REFUSED by the sandbox, not retried
```

No secret value was read, printed or copied. The probe proofs used a fake chat factory; no provider was called, no network was used, no `LLM_TRACING`, `LANGSMITH_*` or `LANGFUSE_*` was set, and no real learner data was used. The worktree, containers, volumes, network and image of project `socra-b2f` were removed at the end.
