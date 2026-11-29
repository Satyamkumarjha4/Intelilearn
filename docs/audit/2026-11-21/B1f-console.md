# B1f — Backend quality: Console (non-money)

- **Stage:** B1 (backend quality), slice f "Console (non-money)" (scope map §4.1 row f)
- **Agent:** audit backend-quality reviewer (general-purpose agent), Opus 5.5, effort as configured by the orchestrator
- **Baseline:** tag `audit-baseline-2026-11-21` = `c56dc680c3c238d948894a63bb2b21cc09182bcb`; `git diff --stat audit-baseline-2026-11-21` empty, `HEAD` = tag commit (only `docs/audit/2026-11-21/` and `prompt` untracked)
- **Date:** 2026-11-22 · **Mode:** none (read-only review; no Docker, no browser, no network, no test run) · **Live tokens / spend:** 0 / $0.00
- **Lens:** design and code quality against `docs/architecture/design.md` (§1 rules, §4.16 console, refactor backlog), CLAUDE.md conventions, maintainability and test quality. Behaviour is B2f's, security B3f's; both are cross-referenced, not duplicated.
- Scratch: [`B1f/raw-outputs.md`](B1f/raw-outputs.md)

## Summary

The console is one of the better-built parts of the backend: thin views on a shared `ConsoleAccess` base, one service per page, a Specification for call outcomes, a Strategy list for attention rules, a validate-then-write template with the audit entry in the same transaction, and tests that derive every number by hand and prove query counts do not grow with data. McCabe complexity is low everywhere (nothing above 6), and ruff is clean under the project config.

The problems are mostly drift between places that solve one problem by hand:
- The usage CSV is built as a stream but Django buffers it whole under the ASGI server Socra runs on (B1f-001).
- The run timeline's phase table depends on module names and has silently fallen behind: 14 non-failure nodes show as "other", and one node name is claimed by two modules (B1f-002, proven).
- A routing binding's fields are mapped by hand in five places, and "validate before writing" lives in a view (B1f-003, B1f-004).
- The two sign-in support services copy their unlock, reason and refusal code (B1f-005).
- A staff Retry records the lesson's stage in the audit entry's `before` after the retry has already moved it (B1f-006).

The rest are Low: consistency (error translation, row locking, audit names, pagination keys), boundaries (`credits` and `payments` import `console.audit`), test seams through module globals, and weak or tautological assertions in a few tests.

| Severity | Count |
|---|---|
| Critical | 0 |
| High | 0 |
| Medium | 6 |
| Low | 17 |
| Info | 2 |

---

## Findings

### Data and transactions

#### B1f-001: The usage CSV export is not streamed under ASGI; Django loads every row into memory first
- Severity: Medium
- Confidence: Likely (clear from Django's source and the server command; not run against the stack)
- Category: performance
- Where: `backend/console/services/usage.py:168-183` (`UsageCsv.rows`); `backend/console/views/usage.py:53-57` (`UsageExportView.get`); served by `uvicorn config.asgi:application` (`docker-compose.yml:117`, `backend/Dockerfile:34`)
- Evidence: `UsageCsv.rows` is a *synchronous* generator over `.iterator(chunk_size=2000)`, and the docstring promises "a stream (the export can be far bigger than a page)". Under ASGI, Django's `StreamingHttpResponse.__aiter__` (`django/http/response.py:531-545`) handles a sync iterator like this:
  ```
  except TypeError:
      warnings.warn("StreamingHttpResponse must consume synchronous iterators ...")
      for part in await sync_to_async(list)(self.streaming_content):
          yield part
  ```
  The whole CSV is built as a Python list before the first byte is sent. `tests/console/test_usage.py:197-203` checks `response.streaming` with the synchronous test client, so it cannot see this. The lessons SSE view uses an `async` generator (`lessons/events.py:119`), which is the right pattern.
- Impact:
  - A custom range of up to 366 days exports every `ModelCall` row, error text included. That memory is held in one uvicorn worker, and the client sees nothing until the last row is built, so the Next proxy and the browser can time out.
  - The design claim ("`UsageCsv` streams rows", design.md §4.16) is false in production.
  - Staff only, so the reach is limited, but the export grows with usage.
- Recommended fix:
  1. Give `UsageCsv` an async producer. For example, `async def stream(filters)` pulls keyset pages (`id > last`, `LIMIT 2000`) through `sync_to_async` and yields the CSV lines of each page.
  2. `UsageExportView` returns `StreamingHttpResponse(UsageCsv().stream(filters))`. Keep `rows()` for tests, or have the tests iterate the async stream with `async_to_sync`.
  3. Add a test in `tests/console/test_usage.py` that the response's `streaming_content` is an async iterator (`response.is_async is True`), and that a 5,000-row export yields more than one chunk.
  4. Fail-without proof: on the baseline, `is_async` is False.
- Fix size: M
- Related: design.md §4.16 "Adapter … `UsageCsv` streams rows"; B2f (export behaviour); B3f (CSV export)

#### B1f-006: A staff Retry's audit entry records the lesson's stage after the retry, not before it
- Severity: Medium
- Confidence: Likely (read from code; DB tests not run in this stage)
- Category: correctness
- Where: `backend/console/services/runs.py:221-232` (`RunActions.retry`); `backend/lessons/services.py:251-255` (`LessonService.retry` → `lesson.advance_to(stage)`)
- Evidence:
  ```python
  new = self._lessons.retry(run.subject)          # advance_to() mutates run.subject in place
  self._trail.record("run.retry", "run", run.id,
      before={"status": run.status, "lesson_stage": run.subject.stage}, ...)
  ```
  `cancel` (lines 234-240) takes its `before` first; `retry` reads it afterwards. After a Stop or Cancel, `StopPoint.of` returns the stage to go back to, and `advance_to` → `record()` sets `stage` on the same instance. The entry then says the lesson was already in, say, `generating_lesson`, not `failed`. Staff Cancel followed by staff Retry is the console's own normal flow, so this path is common. `tests/console/test_runs.py:463-476` asserts only `after["new_run_id"]`.
- Impact: The change log, which is the record of who changed what, shows a wrong "before" for staff retries after a cancel. That misleads anyone reconstructing an incident.
- Recommended fix:
  1. In `RunActions.retry`, build `before = {"status": run.status, "lesson_stage": run.subject.stage}` before calling `self._lessons.retry(...)`, as `cancel` does.
  2. Add `test_a_retry_after_a_cancel_logs_the_failed_stage_as_before` in `tests/console/test_runs.py`: cancel a running run through the console, retry it, and assert `entry.before["lesson_stage"] == "failed"`.
  3. Fail-without proof: on the baseline the assertion sees the resumed stage.
- Fix size: S
- Related: B3f (audit integrity); design.md §4.16 "Template of every write"

### Architecture

#### B1f-002: The run timeline's phase table is keyed on module names; 14 non-failure nodes show as "other", and a name collision decides `persist_attempt` by import order
- Severity: Medium
- Confidence: Confirmed (table computed from the code, see scratch)
- Category: design
- Where: `backend/console/services/runs.py:72-107` (`NodePhases.MODULES`, `_table`); test `tests/console/test_runs.py:387-398`
- Evidence:
  - `MODULES` maps 10 of the 19 `graph/nodes/*.py` modules. `entry.py`, `sheets.py`, `bank.py` and `questions.py` were added later and are not in it.
  - Computing the table gives `other` for `assess_from_source, plan_prerequisites, validate_prerequisites, entry_router, intent_router, level_gate, plan_sheets, generate_sheet, sheets_join, plan_batches, generate_questions, load_bank, questions_join, fail_attempt` (besides the intended `mark_failed`, `await_retry`).
  - `persist_attempt` is defined in both `graph/nodes/bank.py:116` (the question-bank graph, a Test retake) and `graph/nodes/quiz.py:251`. The dict comprehension keeps whichever subclass is iterated last, so a Test retake's step is labelled "quiz".
  - The docstring says a node "is placed by where it is written, with nothing to keep in step". That is not true for a new module, and the test checks a hand-picked sample.
- Impact:
  - Staff reading a lesson's timeline see the prerequisite, test-generation and sheet steps under "other".
  - Every new node module silently joins "other".
  - The label for a duplicated name depends on import order.
- Recommended fix:
  1. Make the phase a property of the node class: `Node.phase: ClassVar[TimelinePhase]`, set on each module's base or on each class. `NodePhases.of` then reads it from a `{name: phase}` table built from `Node` subclasses.
  2. Key the table on `(graph, node)` where names repeat, or rename the bank's `persist_attempt`.
  3. Add a guard test in `tests/console/test_runs.py`: every concrete `Node` subclass with a `name` has a phase other than OTHER (except an explicit failure list), and no two classes in different phases share a name.
  4. Fail-without proof: on the baseline the guard lists the 14 nodes and the collision.
- Fix size: M
- Related: B2f (timeline behaviour); design.md §4.16 "`NodePhases` places a node in a phase by the module that defines it"

#### B1f-004: "Validate, then write" is enforced by a view, not by the routing writer
- Severity: Medium
- Confidence: Likely
- Category: design
- Where: `backend/console/views/routing.py:66-104` (`NodeDetailView.put`, `_proposed`); `backend/console/services/routing.py:219-255` (`NodeRoutingWriter.replace`)
- Evidence: The view looks up models (`LLMModel.objects…in_bulk`, line 80), builds the domain `ProposedNode`, calls `NodeRoutingValidator().problems`, raises, and only then calls `NodeRoutingWriter(...).replace`. `replace` writes whatever it is given. Design §4.16 says "`NodeRoutingWriter` runs only after it passes", but nothing in the writer makes that so.
- Impact:
  - The roadmap's open item "console apply-profile-in-one-request" (product brief §7) will be a second caller of the writer. It must remember to repeat the lookup and the validation, or it can save a chain with no key, a disabled model or a model that cannot serve the step.
  - The view also holds a DB query and domain construction, against "views parse and format; services decide".
- Recommended fix:
  1. Move `_proposed` to `ProposedNode.from_input(data, models)` (or a `ProposedNodeFactory` in `services/routing.py`).
  2. Give `NodeRoutingWriter` the validator (constructor-injected) and make `replace` raise `ValidationError(problems)` before the transaction.
  3. The view becomes parse → `NodeRoutingService(trail).save(key, data)` → present.
  4. Tests: in `tests/console/test_routing.py`, `NodeRoutingWriter(trail).replace(node, bad_proposal)` raises and writes nothing (today it writes). The existing endpoint tests stay green unchanged.
- Fix size: S
- Related: B1f-003; design.md §4.16 "Validate, then write"; product brief §7 open work

#### B1f-007: `credits` and `payments` import `console.audit` and `console.models`, against the stated one-way dependency
- Severity: Low
- Confidence: Confirmed
- Category: design
- Where: `backend/credits/erasure.py:40-41`, `backend/credits/admin.py:18`, `backend/payments/refunds.py:19`; rule in design.md §4.16 ("`console` imports the others, none of them imports `console`")
- Evidence: `from console.audit import AuditTrail` in three money modules; `from console.models import AuditEntry` in `credits/erasure.py`.
- Impact:
  - The change log is now cross-app infrastructure that lives in the staff-UI app, so money code depends on it.
  - There is no cycle today (`console/audit.py` imports only `console.models`), but any import from `credits` or `payments` into `console.audit` or `console.models` would create one.
  - The doc misleads reviewers.
- Recommended fix: Either (a) state in design.md §4.16 that `console.audit` (`AuditTrail`, `AuditEntry`) is a shared port other apps may use, and add an import-linter-style test (`tests/console/test_audit.py`) that `console.audit` and `console.models` import nothing from other project apps; or (b) move the trail behind a small `AuditRecorder` Protocol in `core` that `console` implements. (a) is the S option.
- Fix size: S
- Related: B1a, B1b (the importing modules)

#### B1f-013: Console services return loose dicts and decorate ORM instances, against design §1.3 "value objects cross boundaries"
- Severity: Low
- Confidence: Confirmed
- Category: design
- Where:
  - `backend/console/serializers.py:1` ("Services return plain dicts");
  - every report: `OverviewReport.build`, `UsageReport.build`, `LearnerVerification.panel`, `PendingSignups.resend/unlock/approve`, `AbuseBoard.report`, `NodeRoutingPresenter.present`, `ProfilePreview.preview`, `FlowSettingsService.current/update`;
  - `RunDetail.of` (`services/runs.py:175-182`) sets `timeline`, `recent_calls`, `can_retry` and `can_cancel` as attributes on a `GraphRun`;
  - `ModelSerializer.get_price/get_next_price/get_warnings/get_last_probe` (`serializers.py:458-472`) call services from a serializer.
- Evidence: See above. `Attention` (frozen dataclass) and `ProbeOutcome` are the only value objects.
- Impact:
  - Each shape is spelled twice (dict keys in the service, fields in the serializer) with nothing checking that they match, except the tests that compare whole dicts.
  - A dropped key becomes a `KeyError` 500 at serialisation.
  - The design rule is broken across one whole app without being recorded.
- Recommended fix: Record the console's convention in design.md §4.16 ("reports are dicts shaped by their serializer; tests compare whole bodies"), or introduce frozen dataclasses for the three largest reports (overview, usage, verification panel). In both cases, replace the attribute decoration in `RunDetail` with a `RunDetailView` dataclass (`run`, `timeline`, `recent_calls`, `can_retry`, `can_cancel`) that the serializer reads.
- Fix size: S (doc) / M (dataclasses)
- Related: design.md §1.3

### SOLID

#### B1f-008: `RunActions.can_retry` repeats `LessonService.retry`'s preconditions by hand and has already missed the credit gate
- Severity: Low
- Confidence: Likely
- Category: design
- Where: `backend/console/services/runs.py:215-219` (`can_retry`); `backend/lessons/services.py:244-263` (`retry` → `metering.ask_again`); `backend/console/views/runs.py:85-89` (responses list only 409s)
- Evidence: `can_retry` = flow graph ∧ stage FAILED ∧ no active run. `LessonService.retry` also calls `self.metering.ask_again(lesson)`, which can refuse (`ActionRefused`, `lessons/metering.py:170`, 403 `action_refused`) when the learner lacks the credits for the resume. The console shows `can_retry: true`, then the POST answers a code its schema does not list.
- Impact: The staff screen offers a Retry that fails. The rule has two owners, so the next change to retry (credits, quizzes) will drift again. Open question for B2f and B1a: is a *staff* Retry meant to place a hold on the learner's credits? Today it does, through `lesson.owner`.
- Recommended fix:
  1. Give `LessonService` a `can_retry(lesson) -> bool` (or `retry_refusal(lesson) -> str | None`) that checks stage, active run and `metering.quote/peek` without holding.
  2. Have `RunActions.can_retry` call it.
  3. Add the 403 `action_refused` to `RunRetryView`'s `extend_schema` responses.
  4. Test in `tests/console/test_runs.py`: a failed lesson whose owner has 0 credits under `CreditGate` shows `can_retry: false`, and the POST is refused with nothing logged.
- Fix size: S
- Related: B2f; B1a (metering); product brief §6 "Retry is a resume, may be refused"

#### B1f-014: Test seams run through module and class globals instead of constructor injection
- Severity: Low
- Confidence: Confirmed
- Category: design
- Where:
  - `backend/console/services/probing.py:34` (`factory = self._chat_factory or providers.CHAT_MODEL_FACTORY`, read at call time);
  - `backend/console/views/registry.py:157-160` (`ModelProbeService()` built with no seam);
  - `backend/console/views/overview.py:11-12` (`OverviewView.health = None`, a class attribute);
  - tests that patch them: `tests/console/test_audit.py:162`, `tests/console/test_registry.py:347-360`, `tests/console/test_access.py:158`, `tests/console/test_overview.py:468-472`.
- Evidence: `monkeypatch.setattr("llm_registry.providers.CHAT_MODEL_FACTORY", ...)`, and the comment "Looked up now … so a test (or the shell) can swap `providers.CHAT_MODEL_FACTORY`".
- Impact:
  - A mutable module global is a hidden global (design §1.3). CLAUDE.md asks for injected fakes over patching.
  - A test that forgets to patch builds the real LangChain client. In `test_registry.py:415` that works only because the key is deleted; with a key in the shell it would call the provider (product brief early warning 8).
- Recommended fix: Give the probe and overview views a class-level factory hook that is a *constructor default*. For example, `ModelProbeView.probe_service = ModelProbeService` and `OverviewView.report = OverviewReport`, and tests set them with `monkeypatch.setattr(View, "probe_service", lambda: ModelProbeService(chat_factory=fake))`. Better, let tests use `override_settings` on a dotted-path setting, as `ACTION_GATE` does. Remove the module-global lookup from `ModelProbeService`: default to `providers.LangChainChatModelFactory()` in `__init__`.
- Fix size: S
- Related: design.md §1.3 "No hidden globals"; CLAUDE.md "Use injected fakes … over `mock.patch`"

### Duplication

#### B1f-003: A routing binding's eleven fields are mapped by hand in five places
- Severity: Medium
- Confidence: Confirmed
- Category: code-quality
- Where:
  - `backend/console/services/routing.py:52-78` (`ProposedNode.of`: DB → value);
  - `:312-341` (`ProfilePreview._proposed`: seed dict → value);
  - `:224-250` (`NodeRoutingWriter.replace`: value → DB);
  - `:204-216` (`NodeRoutingPresenter._binding`: value → API);
  - `backend/console/views/routing.py:79-104` (input → value);
  - plus `serializers.py:514-552` (two serializers);
  - and the validator's trial binding (`routing.py:115-121`) copies only 3 of the fields.
- Evidence: The four per-layer fields added in phase M (`max_output_tokens`, `timeout_s`, `structured_mode`, `fall_through_on`) had to be added at every site. The `max_retries` default `2` is written in `ProposedBinding`, `ProfilePreview._proposed` (`entry.get("max_retries", 2)`), `BindingInputSerializer` and the model.
- Impact:
  - The next per-layer setting needs about seven edits. Missing one silently drops the setting on save, because PUT replaces the chain (`test_model_strategy.py:206-220` documents that a field left out is reset), or silently skips it in validation.
  - This is the "wiped by the next save" risk the strategy tests were written for.
- Recommended fix:
  1. Make `ProposedBinding` own its conversions: `ProposedBinding.from_row(binding)`, `.from_seed(entry, models)`, `.from_input(data, models)`, `.row_fields() -> dict` (used by `objects.create(node=…, priority=…, **b.row_fields())`) and `.api() -> dict`. Do the same for `ProposedNode`.
  2. Pass `structured_mode` and `fall_through_on` to the trial binding too, so validation sees what will be saved.
  3. Add a test in `tests/console/test_routing.py` that walks `dataclasses.fields(ProposedBinding)` and proves a round trip row → value → row and input → value → api keeps every field (a new field fails it until each conversion carries it).
- Fix size: M
- Related: B1f-004; `tests/console/test_model_strategy.py::TestRoutingLayers`

#### B1f-005: The two sign-in support services copy their unlock, reason check and refusal exception; "a live code" is defined inline in five places
- Severity: Medium
- Confidence: Confirmed
- Category: code-quality
- Where:
  - `backend/console/services/learner_verification.py:22-33, 99-118, 122-124`;
  - `backend/console/services/signups.py:28-40, 102-120, 124-126`;
  - the live-code filter also in `signups.py:68-70`, `accounts/verification/issuer.py:55` and `accounts/verification/checker.py:41-63`.
- Evidence:
  - `LearnerVerification.unlock` and `PendingSignups.unlock` are the same 15 lines (is locked → live codes → refuse → clear → invalidate → audit), differing only in the refusal code (`nothing_to_unlock` vs `not_locked`, for the same condition).
  - `REASON_MIN_LENGTH = 10` and the "Say why, in at least …" check are written twice.
  - `VerificationRefused` and `SignupRefused` are the same class.
  - The live-code filter is `consumed_at__isnull=True, invalidated_at__isnull=True` (no expiry) in the console, while the panel's `_code` and `checker.py:41` also require `expires_at > now`. So an expired, never-cancelled code counts as "live" for unlock (no `nothing_to_unlock` refusal) but shows as "expired" on the panel.
- Impact:
  - Two codes for one refusal confuse the frontend copy.
  - A fix to the unlock rule (for example, also clearing expired codes, or striking the lock row the same way) has to be made twice.
  - "Live" already means different things in the service and on the screen.
- Recommended fix:
  1. Add `VerificationCode.objects.live(now)` (a QuerySet method, the Repository pattern design §3 already uses) and use it in `checker`, `issuer`, `PendingSignups.queryset` and both unlocks.
  2. Extract `EmailUnlock(locks, clock).unlock(canonical) -> UnlockResult(locked, had_live)` into `accounts/verification/locks.py`.
  3. Extract `StaffReason.of(text)` (a value object raising the `ValidationError`) and one `ConsoleRefused(code, detail)` into `console/errors.py`.
  4. Keep both response codes if the frontend depends on them, but derive them from one table.
  5. Tests: `tests/accounts/verification/test_locks.py` for `EmailUnlock`; a test that an expired, uncancelled code is not live; the existing console tests stay green.
- Fix size: M
- Related: B2f (which code the screen shows); B1d (accounts)

#### B1f-020: The learners summary repeats the "profile complete" rule instead of using `Profile.REQUIRED_FOR_ONBOARDING`
- Severity: Low
- Confidence: Confirmed
- Category: code-quality
- Where: `backend/console/services/learners.py:79` vs `backend/accounts/models.py:191, 218-219`; the row uses `profile.is_complete` (`serializers.py:711-713`)
- Evidence: `incomplete = Q(education_level="") | Q(learning_preference="") | Q(goal="")`
- Impact: If onboarding gains a required field, the row and the summary on the same page disagree.
- Recommended fix: Build the Q from the constant: `reduce(or_, (Q(**{f: ""}) for f in Profile.REQUIRED_FOR_ONBOARDING))`, ideally as `Profile.objects.complete()` next to `is_complete`. Test: monkeypatch the constant with one more field and see both counts follow.
- Fix size: S
- Related: —

### Errors

#### B1f-011: Django validation errors are turned into API errors four different ways, and unknown input fields are refused on some endpoints and ignored on others
- Severity: Low
- Confidence: Confirmed
- Category: code-quality
- Where:
  - `services/registry.py:23-35` (`ModelValidation` with `API_NAMES`, maps `__all__` → `non_field_errors`);
  - `services/routing.py:133-136` (inline `is_enabled` → `enabled`, no `__all__` mapping);
  - `services/flow_settings.py:32-34` (form errors as they are);
  - `services/testimonials.py:87-91` (raw `message_dict`);
  - `RejectUnknownFields` used by provider, model, node and flow-settings inputs (`serializers.py:345-354`) but not by `TestimonialInputSerializer`, `AuthSettingsInputSerializer` or `ReasonInputSerializer`.
- Evidence: `core/exceptions.py:18-28` turns `non_field_errors` into `detail` but leaves `__all__` as a field named `__all__`, with the generic "Please correct the highlighted fields." So the same model-level refusal reads differently by endpoint. `test_testimonials.py:103-106` pins that `is_sample` is silently ignored, where the provider endpoint answers 400 "This cannot be set here."
- Impact: Latent today: `FlowSettings.clean` and `Testimonial.clean` raise field-keyed errors. But the next non-field rule on either model shows a useless message, and API clients cannot rely on one rule for unknown fields.
- Recommended fix: Use one `ModelValidation` (move it to `console/errors.py` or `core`) for `full_clean` and form errors alike, with the name map passed in. Apply `RejectUnknownFields` to every console input serializer, or record why testimonials differ. Test: in `tests/console/test_testimonials.py` and `test_flow_settings.py`, a model-level `ValidationError("x")` raised from `clean()` (monkeypatched) reaches the client as `detail == "x"`.
- Fix size: S
- Related: design.md §4.16 "reject fields that cannot be set (`RejectUnknownFields`)"

#### B1f-019: Attention rules couple to an exception's text and compute "today" differently from `Periods`
- Severity: Low
- Confidence: Confirmed
- Category: code-quality
- Where: `backend/console/services/attention.py:118-120` (`RateLimitWaitRule`); `:99-111` (`_usual_problems` relies on `order_by("n")` and dict overwrite)
- Evidence:
  - `Q(error__contains="RateLimitWaitExceeded")` matches the `repr` of an `llm_registry` exception stored as text. Renaming the class silently drops those calls.
  - `context.now.replace(hour=0, …)` skips the `timezone.localtime` that `Periods.of` uses (same result only while `TIME_ZONE` is UTC).
  - Ties between failure statuses are broken by row order.
- Impact: A silent miss in the overview after an unrelated rename or a time-zone change.
- Recommended fix: Have the recorder store a machine-readable reason (for example, `rate_limit_wait_ms` set to the cap, or a `fallthrough_reason` column) and filter on it. Take midnight from `Periods().of("today", now).start`. Order by `("n", "status")`. Test: a rule test that renames nothing but asserts the condition is built from the exception class's `__name__` (or the new column).
- Fix size: S
- Related: B1c (gateway recorder)

### Data and transactions (continued)

#### B1f-009: Settings and registry edits read, modify and write without a row lock, unlike the support actions
- Severity: Low
- Confidence: Likely
- Category: correctness
- Where:
  - `services/flow_settings.py:29-38` (`FlowSettings.load()` then `AdminForm({**before, **changes})`);
  - `services/registry.py:63-73, 96-104` (provider and model update);
  - `services/routing.py:224-255` (`NodeRoutingWriter.replace`).
  - Compare `learner_verification.py`, `signups.py`, `testimonials.py` and `abuse.py`, which all `select_for_update`.
- Evidence:
  - Two staff PATCHing different flow settings at once: B's form is built from B's unlocked `before`, so B's save writes back A's old value, and B's audit `before` does not show what B overwrote.
  - Two PUTs on the same step: both delete and re-insert bindings, and the second insert hits `unique_priority_per_node` (`llm_registry/models.py:352`), which is a 500.
- Impact: Rare (few staff), but the result is a lost setting with an audit trail that hides it.
- Recommended fix: Read the row with `select_for_update()` inside the transaction and take `before` there, in all four services. That is `FlowSettings.objects.select_for_update().get_or_create(pk=1)`, the `Provider`/`LLMModel` row, and the `NodeConfig` row (which serialises chain replacement). Test with the real-thread pattern the ledger tests use (`tests/credits/…`): two threads PATCH different fields, and both changes survive.
- Fix size: S
- Related: design.md §4.16 "Template of every write"

#### B1f-010: A model probe's result and its audit entry are written outside one transaction
- Severity: Low
- Confidence: Confirmed
- Category: code-quality
- Where: `backend/console/services/registry.py:117-128` (`ModelService.record_probe`)
- Evidence: `LLMModel.objects.filter(pk=…).update(...)`, then `refresh_from_db()`, then `self._trail.record(...)`, with no `transaction.atomic()`. Every other write in the app wraps both (design §4.16 "Template of every write").
- Impact: If the audit insert fails, the probe result is stored with no entry, so the "every change has an entry" rule has a gap.
- Recommended fix: Wrap the update and the record in `transaction.atomic()`. Test: an exploding trail (as in `test_routing.py:336-348`) leaves `last_probe_at` unchanged.
- Fix size: S
- Related: B1f-009

#### B1f-012: Previewing a routing profile queries prices once per proposed binding
- Severity: Low
- Confidence: Likely
- Category: performance
- Where: `backend/console/services/routing.py:286` (`LLMModel.objects.select_related("provider")`, no `prefetch_related("prices")`), used by `NodeRoutingPresenter.present` → `ModelPrices().current(b.model)` (`:181`) → `model.prices.all()` (`services/prices.py:82`)
- Evidence: The current chains come prefetched (`NodeRoutingReader`), the proposed models do not. Every other list has a "query count does not grow" test; `ProfilePreview` has none (`tests/console/test_routing.py:397-468`).
- Impact: About 40-55 extra small queries per preview of a full profile. Cheap today, unguarded tomorrow.
- Recommended fix: Add `.prefetch_related("prices")` at line 286. Add `test_a_preview_costs_the_same_queries_for_a_small_and_a_full_registry` in `tests/console/test_routing.py`, using the `count_queries` fixture.
- Fix size: S
- Related: —

#### B1f-018: Cursor pagination is ordered by non-unique timestamps on three lists
- Severity: Low
- Confidence: Confirmed
- Category: correctness
- Where: `views/runs.py:23-24` (`-created_at`), `views/people.py:14-15` (`-date_joined`), `views/signin.py:97-98` (`-created_at`); compare `views/people.py:60` (`-id`, "unlike a timestamp it never ties")
- Evidence: DRF's `CursorPagination` needs a unique, unchanging ordering. Timestamps that tie (bulk imports, `sync_to_supabase` copies, `audit_seed`) can repeat or skip a row across pages. `ConsoleCursorPagination`'s own docstring warns about this.
- Impact: Rare duplicates or gaps in staff lists.
- Recommended fix: Order by `("-created_at", "-id")` (a tuple is supported) on the three lists, or by `-pk` where pk order matches creation. Test: 25 runs with the same `created_at`, paged by 10, gives 25 distinct ids.
- Fix size: S
- Related: —

### Complexity

No function in the slice exceeds McCabe 6 (`ruff --select C901`, threshold 5: one hit, `services/prices.py:59`, which is slice b). Files over about 400 lines: `serializers.py` (764), covered by B1f-015. `routing.py` (341) is the densest service; B1f-003 and B1f-004 reduce it.

#### B1f-015: `console/serializers.py` is a 764-line module for eight screens, and repeats choice lists the models own
- Severity: Low
- Confidence: Confirmed
- Category: code-quality
- Where:
  - `backend/console/serializers.py` (overview, usage, runs, providers/models, routing, flow settings, learners, audit);
  - its siblings `serializers_auth.py`, `serializers_credits.py` and `serializers_testimonials.py` are already split;
  - `serializers_auth.py:7` `SOURCES = ["code", "google", "microsoft", …]` vs `User.VerificationSource`;
  - `serializers.py:112-115` attention kinds vs the rules' literals.
- Evidence: See above.
- Impact: Every console change touches one big file, and a new verification source or attention kind must be added to the model or rule and to a hand-written list.
- Recommended fix: Split into a `console/serializers/` package (one module per screen, re-exported from `__init__`). Derive `SOURCES` from `[*User.VerificationSource.values, ""]` and the attention kinds from a `kind` class attribute on each `AttentionRule`. No behaviour change; the schema test (`test_access.py:302-319`) and `spectacular --validate` stay green.
- Fix size: S
- Related: —

### Celery

Nothing in this slice defines or calls Celery tasks. The overview's health card pings the workers (B1f-017).

#### B1f-017: Each overview request waits the full Celery ping timeout
- Severity: Low
- Confidence: Likely
- Category: performance
- Where: `backend/console/services/health.py:22-30` → `core/health.py:84-86` (`self._app.control.ping(timeout=1.0)`)
- Evidence: A broadcast `ping` without `limit=` collects replies until the timeout, so every `GET /api/console/overview` costs at least 1 s of a server thread, and the page polls.
- Impact: Slow dashboard, and one thread is held per poll per staff member.
- Recommended fix: Cache the worker count for about 15 s (Django cache), or pass `limit=` the expected worker count. Test with the existing `FakeCelery`: two reports within the TTL ping once.
- Fix size: S
- Related: B1e (core health)

### LLM layer

The slice touches the LLM layer only through probes (`ModelProbeService`), which run `ModelProber`'s capability probes and not `Gateway().invoke`. Design §4.5 and §4.16 accept that. The seam issue is B1f-014.

#### B1f-025: A model probe runs up to 20 seconds inside the HTTP request
- Severity: Info
- Confidence: Confirmed
- Category: performance
- Where: `backend/console/views/registry.py:157-169`; `services/probing.py:26-51`
- Evidence: Synchronous provider calls under one 20 s deadline (documented).
- Impact: One server thread per probe; acceptable for staff use at today's scale.
- Recommended fix: None now. If probes are ever batched ("test all"), run them as a Celery task with the result polled.
- Fix size: —
- Related: design.md §4.16 "Adapter … one 20-second deadline"

### Tests

#### B1f-021: A few tests cannot fail for the reason they name
- Severity: Low
- Confidence: Confirmed
- Category: test-gap
- Where:
  - `tests/console/test_flow_settings.py:162-170`: the lesson's `settings_snapshot` is a JSON copy written by the test, so PATCHing `FlowSettings` cannot change it. Tautological. The real rule (a new lesson snapshots at creation) lives in `lessons/test_services.py`.
  - `tests/console/test_access.py:211-212`: requests `learner_client` but asserts only the staff `is_staff is True`, never the learner's `False`.
  - `tests/console/test_registry.py:379`: `entry.before is None or entry.before["ok"] is None`. The code always gives `None`; the `or` hides a change.
  - `tests/console/test_signups.py:122`: `"same browser" in note or "browser that made" in note`.
  - `tests/console/test_abuse_board.py:165`: asserts no staff user exists, which is unrelated to the use case.
  - `tests/console/test_runs.py:387-398`: phases checked on a hand-picked sample, so the gaps in B1f-002 pass.
  - `tests/console/test_routing.py:420-437`: the "proposed has the shape of a PUT body" claim is tested by copying 4 of the binding's keys (and none of the step's descriptive keys, which `RejectUnknownFields` would refuse). The round trip of `max_output_tokens`, `timeout_s`, `structured_mode` and `fall_through_on` is never shown.
- Evidence: See above.
- Impact: Regressions in these areas would pass.
- Recommended fix: Delete or rewrite the snapshot test as a reference to the lessons test. Assert `learner_client.get("/api/auth/me").json()["is_staff"] is False`. Assert `entry.before is None`. Pin the note text. Drop the stray assertion. Replace the phase sample with the guard from B1f-002. In the preview test, send `proposed["bindings"]` whole (minus `model_label`, `price`, `problems`) and assert the four layer fields survive; or correct the docstring at `views/routing.py:125`.
- Fix size: S
- Related: B1f-002, B1f-003; `docs/process/test-audit.md` (not covered there)

#### B1f-022: `test_model_strategy.py` is named after a document, not a module, and is the only test of `ModelPrices`
- Severity: Low
- Confidence: Confirmed
- Category: test-gap
- Where: `tests/console/test_model_strategy.py` (units: `console.services.prices.ModelPrices`, the models list, routing layers and usage figures)
- Evidence: CLAUDE.md: tests mirror `backend/` (`backend/console/services/prices.py` → `tests/console/test_prices.py`). Nothing exists at that path.
- Impact: Someone looking for `ModelPrices` tests won't find them, and the header's use-case list mixes four units.
- Recommended fix: Move `TestPrices` to `tests/console/test_prices.py`, `TestRoutingLayers` into `test_routing.py`, and `TestUsageFigures` and the rupee test into `test_usage.py`, with headers updated. A pure move, so the tests stay unchanged.
- Fix size: S
- Related: B1b (owns `services/prices.py`)

### Hygiene

#### B1f-016: Audit action and target names are free string literals in three apps, inconsistent in form, and the model's help text lists 5 of 14 target types
- Severity: Low
- Confidence: Confirmed
- Category: code-quality
- Where:
  - 27 `AuditTrail.record("<action>", "<target_type>", …)` literals across `console/services/*`, `credits/*` and `payments/*`;
  - `backend/console/models.py:16` and `migrations/0001_initial.py:228` ("provider, model, node, flow_settings or run").
- Evidence: The forms differ: `signup.approved` is past tense, `signup.resend` and `signup.unlock` are verbs, `learner.verification_resent` and `model.update` mix the two. Target types now include `wallet`, `action_price`, `payment_order`, `refund_attempt`, `learner`, `signup`, `auth_settings` and `testimonial`.
- Impact: The frontend change log (`lib/console-audit.ts`) has to know every string. A typo in a new action ships silently, though the `test_audit.py` guard catches a missing entry, not a misnamed one.
- Recommended fix: Add an `AuditAction` `StrEnum` (value plus target type) in `console/audit.py`, have `record` accept it, and update the help text (a migration that changes only `help_text`, safe on a live table). Test: every `AuditAction` appears in `changes` in `test_audit.py`.
- Fix size: S
- Related: B1f-007; F2e (`console-audit.ts`)

#### B1f-023: Lint and typing summary
- Severity: Low
- Confidence: Confirmed
- Category: code-quality
- Where: slice-wide
- Evidence:
  - Project config: `ruff check` and `ruff format --check` on `backend/console` and `tests/console` are clean.
  - Extended rules (isolated run, informational), over the slice's non-view modules:
    - 65 missing annotations (ANN001/ANN201). For example `AuditTrail.__init__(actor)` and `record(target_id)`, `ModelProbeService.__init__(chat_factory)` and `probe(llm_model)`, the `learner_id`/`pending_id` parameters of the support services, and the `PendingSignups.queryset` return type.
    - 2 imports inside functions: `services/runs.py:93` is deliberate (the heavy graph import); `services/learner_verification.py:167` imports `Q` locally for no reason.
    - 1 broad `except Exception` (`services/health.py:27`, intended and commented).
  - No type checker is configured (no mypy or pyright in `pyproject.toml`, Makefile or CI).
  - `ChallengeSwitch.state` (`services/abuse.py:58`) works out the provider label from `settings.TURNSTILE_*` instead of asking the verifier.
- Impact: Small. The public service API of the console is partly untyped.
- Recommended fix: Annotate the public service methods (`AuditTrail`, `ModelProbeService`, the two support services). Move the `Q` import to the top. Give `CaptchaVerifier` a `label`. Consider `ruff` `ANN` for `backend/console/services` only.
- Fix size: S
- Related: —

#### B1f-024: Refactor-backlog helpers are still open and spreading
- Severity: Info
- Confidence: Confirmed
- Category: code-quality
- Where:
  - `backend/console/services/overview.py:26-27` (`money`), now also imported by `services/usage.py:22`;
  - `services/attention.py:42-43` (`plural`);
  - `lessons.services.has_active_run`, imported by `services/runs.py:24`.
- Evidence: design.md refactor backlog, row "module-level helper functions that hold logic" (☐ Open).
- Impact: Already tracked. Noted because `money` gained a second caller, and money rounding is also written as `MONEY` in `serializers.py:20` and `CENTS` in slice b's `revenue.py`.
- Recommended fix: When the backlog item is done, make it a `Usd` value object (quantize to 6 places, `str`) shared by overview, usage and runs.
- Fix size: —
- Related: design.md refactor backlog

---

## What's good (keep these)

- **`ConsoleAccess` / `ConsoleView` / `ConsoleListView`** (`views/base.py`). One place gives staff-only 404, the per-user throttle, `Cache-Control: no-store` and the audit trail. Every view inherits it, and the throttle runs after the permission, so a refused request does not use up the limit (tested).
- **The audit guard** (`tests/console/test_audit.py:362-373`) walks the URLconf and fails when a writing endpoint has no audit test. The CSRF tests (`test_access.py:332-348`, `test_testimonials.py:311-322`) prove the cookie alone cannot act as staff.
- **`CallOutcomes` (Specification)** with SQL `Q`s and a Python `name_of`, plus a parametrised test that the two agree for every status and attempt (`test_outcomes.py:157-164`).
- **`AttentionRules` (Strategy list), `OverviewReport` (Facade with injected collaborators) and `ConsoleHealth`** (one ping gives both result and count).
- **The validate-then-write split in routing** (`NodeRoutingValidator` collects every problem by field; `ProfilePreview` reuses it so the preview says what a save would refuse). The atomic replace has a rollback test with an exploding trail (`test_routing.py:336-348`).
- **`RejectUnknownFields`** on the registry and settings inputs: a client that tries to send an API key is told no.
- **Support actions** (`LearnerVerification`, `PendingSignups`, `ChallengeSwitch`): lock, check, change, audit in one transaction, announce after commit. Approve never copies the typed password hash.
- **Tests that derive every number by hand on a frozen clock** (`conftest.py:now`, `make_call`), and **query-count invariance tests** on every list (overview, usage plus CSV, runs, run detail, models, nodes, learners, signups, audit, testimonials).
- **CSV formula defusing** with a parametrised test over every dangerous leading character.
- **`FlowSettingsService` reuses the admin's model form**, with a test pair proving "refused by the admin ⇔ refused here".

## Coverage ledger

| Unit | Status |
|---|---|
| `console/access.py`, `admin.py`, `apps.py`, `audit.py`, `errors.py`, `models.py`, `outcomes.py`, `pagination.py`, `periods.py`, `urls.py` | reviewed |
| `console/migrations/0001_initial.py` | reviewed (one table, one index; no live-table risk) |
| `console/serializers.py`, `serializers_auth.py`, `serializers_testimonials.py` | reviewed |
| `console/services/abuse.py`, `attention.py`, `flow_settings.py`, `health.py`, `learners.py`, `learner_verification.py`, `overview.py`, `probing.py`, `registry.py`, `routing.py`, `runs.py`, `signups.py`, `testimonials.py`, `usage.py` | reviewed |
| `console/views/base.py`, `overview.py`, `people.py`, `registry.py`, `routing.py`, `runs.py`, `settings.py`, `signin.py`, `testimonials.py`, `usage.py` | reviewed |
| `console/services/prices.py` (slice b) | partial: read for the N+1 and the `ModelPrices` test placement only |
| Endpoints `/api/console/{overview, usage, usage/export.csv, runs, runs/{id}, runs/{id}/retry, runs/{id}/cancel, providers, providers/{key}, models, models/{id}, models/{id}/probe, nodes, nodes/{key}, profiles, profiles/{name}/preview, flow-settings, learners, learners/{id}/verification(+resend, unlock, mark-verified), signups, signups/{id}/(resend, unlock, approve), abuse, auth-settings, testimonials, testimonials/reorder, testimonials/{id}, audit}` | reviewed (design and code; behaviour is B2f's) |
| Celery tasks | n/a (none in the slice) |
| `tests/console/conftest.py`, `test_access.py`, `test_audit.py`, `test_overview.py`, `test_usage.py`, `test_runs.py`, `test_registry.py`, `test_routing.py`, `test_model_strategy.py`, `test_flow_settings.py`, `test_learners.py`, `test_learner_verification.py`, `test_signups.py`, `test_abuse_board.py`, `test_periods.py`, `test_outcomes.py` | reviewed (fully read) |
| `tests/console/test_testimonials.py` | reviewed (header, every test name and every assertion; fixtures and three classes read in full) |
| Cross-reads for context: `core/exceptions.py`, `core/health.py` (Celery check), `lessons/services.py` (`retry`, `cancel`, `has_active_run`), `lessons/metering.py` (`ask_again`, `ActionRefused`), `lessons/stop_point.py:of`, `lessons/models.py` (`advance_to`, `GraphRun.subject`, `FlowSettings.clean`), `llm_registry/models.py` (`NodeModelBinding.problems/clean`, `ModelCall` indexes), `accounts/models.py` (`VerificationSource`, `Profile.is_complete`), `marketing/models.py:Testimonial.clean`, Django `StreamingHttpResponse.__aiter__` | partial: the parts named |
| Tests not run | not reviewed by execution: Docker and the test database are off limits for this stage, so findings are from reading (B1f-002 was proven by computing the table without a database) |

## Commands run

- `git rev-parse HEAD "audit-baseline-2026-11-21^{commit}"`, `git diff --stat audit-baseline-2026-11-21`, `git status --short`
- `find backend/console -name "*.py" … | xargs wc -l`; `wc -l tests/console/*.py`
- `cat -n` / `sed -n` / `grep -n` over the slice's source and tests and the cross-read files listed above
- `uvx radon cc -s -n C console`: refused by the sandbox (it would have fetched a package); replaced by:
- `cd backend && .venv/bin/ruff check console --select C901 --config "lint.mccabe.max-complexity = 5" --no-cache`
- `cd backend && .venv/bin/ruff check console ../tests/console --no-cache` and `ruff format --check …` (project config)
- `cd backend && .venv/bin/ruff check console … --isolated --select BLE,ARG,PLR,SIM,RET,PIE,TRY,ANN001,ANN201,PLC0415 --statistics` (informational)
- `cd backend && DJANGO_SETTINGS_MODULE=config.settings .venv/bin/python -c "… NodePhases()._table() …"` (no database; output in `B1f/raw-outputs.md`)
- `grep -rln "from console" backend/{accounts,core,config,credits,graph,lessons,llm_registry,marketing,onboarding,payments,quizzes}`
