# B1d — Backend quality: Accounts and sign-in

- **Stage:** B1 (backend quality), slice d "Accounts and sign-in" (`backend/accounts/**`, `tests/accounts/**`, `tests/support/{mail,signup,oidc,oauth,threads}.py`)
- **Agent:** B1 backend-quality reviewer (general-purpose, following the B1 brief) · **Model:** Opus 5.5 · **Effort:** as configured by the orchestrator (this run was resumed once after a usage limit; no draft existed, so the whole report was written in the continuation)
- **Baseline:** tag `audit-baseline-2026-11-21` → commit `c56dc680c3c238d948894a63bb2b21cc09182bcb`. `git diff --stat audit-baseline-2026-11-21 -- backend tests` is empty; the working tree matches the tag.
- **Date:** 2026-11-22 · **Mode:** none (read-only code review: no Docker, no browser, no network) · **Live tokens / spend:** 0 / $0.00
- **Lens:** design and code quality against `docs/architecture/design.md` §1–§3 and §4.1, CLAUDE.md conventions, maintainability and test quality. Behaviour is B2d's and security is B3a's: where a quality finding touches either, it is cross-referenced and not argued.

## Summary

`accounts` is one of the best-built parts of the backend. The sign-in work of phase 11 follows the design closely. It has small single-purpose classes (`CodeIssuer`, `CodeChecker`, `EmailLocks`, `LinkPolicy`, `OAuthSignIn`, `AccountActivation`). Every adapter is behind a port and a registry (`Mailer`/`MailBackends`, `IdentityProvider`/`IdentityProviders`, `CaptchaVerifier`). Collaborators are injected through constructors, and `Clock` is a port. Race rules are held by the database: counted `UPDATE`s, partial unique indexes and advisory locks. The tests are behavioural and strong. They use real threads for the race rules, real RSA-signed ID tokens, `httpx.MockTransport` everywhere and byte-identical reply checks for enumeration. Every file has the header CLAUDE.md asks for. `ruff check` and `ruff format --check` are clean. Radon rates the package A on average (2.45) and A on maintainability for every file; four blocks are rated C.

What will cause trouble:

- **Mail hand-off failures are not contained (B1d-001).** If the broker is down, a committed sign-up, reset or take-over turns into a 500, and `forgot` answers differently for known and unknown addresses.
- **Issuing a session is copied across three places, and `update_last_login` across five (B1d-002).** The planned Microsoft sign-in (11.5) would be a sixth copy.
- **The Google "last step" re-implements the register form by hand (B1d-003).** Its serializer is only decorative.
- **`EmailLock` rows, which hold email addresses, are never purged (B1d-004).**

The rest is Low and Info:

- duplication inside `AccountActivation`;
- the `"fake"` key special-cased in the provider registry;
- stringly-typed sign-in results;
- four sources of "now";
- docstrings broken mid-sentence across about 27 files;
- stale design text;
- a few weak or misnamed tests.

**Counts:** Critical 0 · High 0 · Medium 4 · Low 21 · Info 3 (28 findings).

## Findings

### Errors and Celery

### B1d-001 — Handing a mail to Celery is not isolated: a broker outage turns a committed sign-up, reset or take-over into a 500 and leaves the mail-log row queued forever
- Severity: Medium
- Confidence: Likely (from Django's `on_commit` semantics and the code; not reproduced, because no stack was allowed)
- Category: code-quality (error handling)
- Where: `backend/accounts/mail/tasks.py:37-57` (`CeleryDispatch.__call__`, `MailQueue.send`). Callers: `verification/signup.py:82-84, 102, 141`, `verification/login.py:40`, `verification/reset.py:67, 71`, `identity/signin.py:181`
- Evidence:
  ```python
  # mail/tasks.py
  def __call__(self, row_id: int, payload: dict) -> object:
      return send_mail.delay(row_id, payload)
  ...
  row = OutboundMail.objects.create(kind=..., to_email=message.to, ...)
  payload = message.as_payload()
  transaction.on_commit(lambda: self._dispatch(row.pk, payload))   # not robust=True
  ```
  With Django 5.2 (`pyproject.toml`: `django>=5.2,<5.3`), an `on_commit` callback that raises after the commit propagates to the caller unless it is registered with `robust=True`. Outside a transaction the callback runs at once, inside `send`. `send_mail.delay` raises kombu's `OperationalError` once Celery's publish retries are used up. None of the callers catch it.
- Impact:
  - (a) `SignupVerification.start` has already committed the pending row and the code when the view gets the exception, so the learner sees a server error for a sign-up that half happened.
  - (b) `OAuthSignIn._resolve` catches only `IntegrityError`, so a take-over that committed (password made unusable, sessions revoked) answers 500 instead of signing the person in.
  - (c) `PasswordReset.start` mails only known addresses. While the broker is down, `POST /auth/password/forgot` answers 202 for an unknown address and 500 for a known one. This is an enumeration oracle during an outage; B3a owns the security rating.
  - (d) The `OutboundMail` row stays `queued` and is never re-dispatched. The payload (which holds the code) is kept nowhere, so nothing could resend it. The console's "did the email go out?" shows `queued` forever, until the 30-day purge.
  
  Likelihood: low in steady state, but certain during any Redis restart.
- Recommended fix:
  - In `MailQueue.send`, register with `transaction.on_commit(..., robust=True)` so a dispatch failure is logged and never reaches the request.
  - Make `CeleryDispatch.__call__` catch `kombu.exceptions.OperationalError` (and `celery.exceptions.CeleryError`). It should mark the row `failed` with the reason `"not queued: broker unavailable"`, through a small `OutboundMail` update and never with the payload.
  - Tests (`tests/accounts/mail/test_delivery.py`):
    - a `MailQueue` with a dispatch that raises still returns the row, and the commit does not raise;
    - with `CeleryDispatch` patched to fail, the row is `failed` with the reason.
  - Tests (`tests/accounts/test_views_reset.py`): a test that makes the dispatch raise and checks that `forgot` answers 202 with identical bodies for a known and an unknown address.
  - Fail-without proof: remove `robust=True`, and the view test fails with the raised error.
- Fix size: S
- Related: B3a (enumeration under outage); design.md §4.1 Mail ("`MailQueue` … after the transaction commits, queues the Celery task"); B1d-021

### Duplication

### B1d-002 — Issuing a session is written out in three places and `update_last_login` is called by hand in five
- Severity: Medium
- Confidence: Confirmed (read from the code)
- Category: design (duplication, single responsibility)
- Where: `backend/accounts/views.py:74-81` (`_PublicAuthView.signed_in_response`), `views.py:394-399` (`_OAuthView.sign_in`), `views.py:553-559` (`RefreshView.post`). `update_last_login` is called at `views.py:201, 295, 326, 395, 496`.
- Evidence:
  ```python
  # views.py:74 (verify, reset, login, finish)          # views.py:394 (OAuth callback)
  refresh = RefreshToken.for_user(user)                  update_last_login(None, user)
  response = Response({"user": UserSerializer(...)})     refresh = RefreshToken.for_user(user)
  AuthCookies().set_session(response, access=str(        AuthCookies().set_session(response, access=str(
      refresh.access_token), refresh=str(refresh),           refresh.access_token), refresh=str(refresh),
      onboarded=user.profile.is_complete)                     onboarded=user.profile.is_complete)
  ```
  Each caller of `signed_in_response` must remember `update_last_login` first: VerifyView:201, ResetPasswordView:295, LoginView:326 and OAuthFinishView:496 all do. `_OAuthView.sign_in` does it inside the method.
- Impact: there are five ways into a session (password, signup code, login code, reset, Google callback/finish), and Microsoft is planned (roadmap 11.5). Some rules must hold on every path: last login stamped, the onboarded marker, cookie flags, and later an "erased accounts never get a session" guard or a session audit. Any such rule has to be added in three places and remembered in five. A missed `update_last_login` is silent, and the console's learner list and activity read it. The view layer also issues tokens itself (`RefreshToken.for_user`). Under the design's "views parse and format, services decide", that work belongs to a service.
- Recommended fix:
  - Add `accounts/sessions.py` with `class SessionIssuer` (constructor-injected `cookies: AuthCookies`; token factory defaulting to `RefreshToken.for_user`). It gets two methods:
    - `sign_in(response, user) -> None`, which does `update_last_login`, the token pair and `set_session` with `onboarded`;
    - `renew(response, user, access, refresh)`, for `RefreshView`.
  - `_PublicAuthView.signed_in_response` and `_OAuthView.sign_in` become one-line calls. Remove the four bare `update_last_login` calls.
  - Add `SessionIssuer` to design.md §4.1 (class diagram and bullets).
  - Tests: `tests/accounts/test_sessions.py` (stamps `last_login`, sets the cookies, onboarded marker on and off, works with an injected fake token factory). The existing view tests stay green and unchanged, as a behaviour-neutral refactor (CLAUDE.md "refactor keeps the existing tests green and unchanged").
- Fix size: S
- Related: design.md §1.2 (S), §4.1; refactor backlog row `accounts/cookies.py` (done; this is the next step)

### B1d-003 — The Google "last step" re-implements the register form's validation by hand, and its serializer is only decorative
- Severity: Medium
- Confidence: Confirmed
- Category: design (duplication of validators)
- Where:
  - `backend/accounts/views.py:477-492` (`OAuthFinishView.post`);
  - `identity/signin.py:64, 115-127` (`OAuthSignIn.CONSENT_MESSAGE`, `finish`);
  - `serializers.py:14, 26-72, 111-119` (`CONSENT_MESSAGE`, `RegisterSerializer`, `FinishSerializer`);
  - `verification/activation.py:69-90`.
- Evidence:
  ```python
  # views.py:478
  serializer = FinishSerializer(data=request.data)
  serializer.is_valid(raise_exception=False)                    # result ignored
  data = serializer.initial_data if isinstance(serializer.initial_data, dict) else {}
  result = OAuthSignIn().finish(..., str(data.get("name") or ""), data.get("accept_terms"),
                                str(data.get("timezone") or "")[:64], ...)
  # signin.py:121
  if accept_terms is not True: problems["accept_terms"] = [self.CONSENT_MESSAGE]
  if not name.strip(): problems["name"] = ["Tell us your name."]
  return self._resolve(..., create=(name.strip()[:150], zone, ip))
  ```
- Impact: two forms collect the same three fields (name, terms, time zone) and have already drifted:
  - **name:** register refuses over 150 characters with a field error (`CharField(max_length=150)`); finish truncates silently to 150. Register keeps surrounding spaces through DRF's trim; finish strips them.
  - **terms:** register uses DRF `BooleanField` (which accepts `"true"`, `1` and `"on"`, then insists on `True`); finish accepts only the JSON `true`.
  - **time zone:** register drops an unknown zone in the serializer; finish truncates it to a magic 64 in the view and drops it in `AccountActivation`.
  - **consent message:** the string exists twice (`serializers.CONSENT_MESSAGE`, `OAuthSignIn.CONSENT_MESSAGE`).
  
  `FinishSerializer` documents rules it does not enforce, so the Swagger schema says `name` has `max_length` 150 while the endpoint accepts and truncates. Each future change to the terms (for example a new `terms_version` rule or an age field) has to be made in both forms.
- Recommended fix:
  - Make the serializer the one place the "last step" fields are validated. Extract the shared `ConsentFields` mixin (name, `accept_terms` with `validate_accept_terms`, `timezone` with "drop unknown"). Both `RegisterSerializer` and `FinishSerializer` use it.
  - `OAuthFinishView.post` then calls `serializer.is_valid()`. Field errors become the usual `400` with `fields` (the shape stays the same: `{"detail","code":"invalid","fields"}`). The view passes `serializer.validated_data` to `OAuthSignIn.finish`, which keeps only the ticket check (`finish_expired`).
  - Delete `OAuthSignIn.CONSENT_MESSAGE` and the `[:64]` and `[:150]` truncations.
  - Tests:
    - in `tests/accounts/test_views_oauth.py`, a parametrised test that the same bad bodies (over-long name, `accept_terms` `"false"`/missing, unknown zone) get the same answers from `POST /auth/register` and `POST /auth/oauth/finish`;
    - keep `test_the_last_step_needs_the_terms_and_a_name_and_creates_nothing_without_them` green (it asserts the current messages).
  - Decide in the same change whether an over-long name is a field error on both (recommended), and note it in `docs/reference/api.md`.
- Fix size: S
- Related: B2d (the name and terms behaviour), AU-13; design.md §4.1 (`OAuthSignIn` "finish … the name and the terms")

### Data and transactions

### B1d-004 — `EmailLock` rows (canonical email addresses, with or without an account) are never purged
- Severity: Medium
- Confidence: Confirmed (no delete path except `EmailLocks.clear`, the console's unlock and account erasure)
- Category: privacy (retention)
- Where: `backend/accounts/purge.py:34-55` (`AccountsPurge.run`); `verification/locks.py:26-42`; model `models.py:339-350`
- Evidence: `AccountsPurge.run` deletes mail-log rows, pending sign-ups, spent codes, signup records, auth events and refused outputs, but not `EmailLock`. `grep -rn EmailLock backend` finds only `locks.py` (`strike`, `clear`), the counters, the console services and `credits/erasure.py:119` (erases a lock only for an account being erased). `strike` creates a row on the first dead code, with `strikes=1` and no lock, and the row stays forever.
- Impact: every address that ever had one code die keeps its canonical email in the database indefinitely. That includes addresses typed by strangers and addresses that never became an account. The privacy policy update on the launch checklist names 30-day retention for sign-up records. This table holds the same kind of data with no limit and is not in the retention list (brief RT-01). The table also grows without bound under a guessing attack.
- Recommended fix:
  - In `AccountsPurge.run`, add `locks=self._delete(EmailLock.objects.filter(updated_at__lt=now - lock_window).filter(Q(locked_until__isnull=True) | Q(locked_until__lt=now)))`, using `VerificationSettings.from_settings().lock_window` (or a `LOCK_RETENTION_DAYS` setting with an `.env.example` entry if a longer audit trail is wanted).
  - Add `locks` to `PurgeReport`.
  - Tests in `tests/accounts/test_purge.py`: an ended lock and a stale strike row go; a live lock and a recent strike stay; the report counts them; the task's dict includes `locks`.
  - Update `docs/architecture/data-model.md` (EmailLock retention) and the privacy text item on the launch checklist.
- Fix size: S
- Related: B2d, B3a; RT-01

### B1d-005 — `AccountActivation` writes the account-making sequence out three times, and the time-zone rule it calls ignores the injected clock
- Severity: Low
- Confidence: Confirmed
- Category: design (duplication; dependency inversion)
- Where: `backend/accounts/verification/activation.py:27-45, 47-67, 69-90` (`create_from_signup`, `create_approved`, `create_from_identity`)
- Evidence: each method builds a `User`, saves it, then repeats the same three lines:
  ```python
  if TimeZoneNames.is_valid(zone):
      ProfileTimezone().apply(user.profile, zone)        # ProfileTimezone's own timezone.now, not self.clock
      user.profile.save(update_fields=["timezone", "timezone_changed_at", "updated_at"])
  SignupRecords(self.clock).record(user, ip, <method>)
  ```
  Each then deletes the pending row (two by `pending.delete()`, one by a filter). `create_from_identity` passes `identity.source` (a `VerificationSource` value) as a `SignupRecord.Method`. That works only because both enums happen to spell `google` the same way.
- Impact: a fourth way in (Microsoft) is a fourth copy. A fix to one copy, such as the zone rule or the record method, can miss the others. `ProfileTimezone` is not given the activation's clock, so a test that moves the clock cannot see the zone lock.
- Recommended fix: a private `_make(user, zone, ip, method, pending_email_canonical)` that does save → zone → record → delete pending, with `ProfileTimezone(now=self.clock.now)` and an explicit `SignupRecord.Method` mapping from the identity source (a dict on the class). Tests stay green; add one test that `create_from_identity` with the fake clock stamps the signup record and leaves `timezone_changed_at` empty.
- Fix size: S
- Related: B1d-010, B1d-025

### B1d-024 — Tests: the migration helpers are copied into four test files
- Severity: Low
- Confidence: Confirmed
- Category: code-quality (test duplication)
- Where: `tests/accounts/test_migrations.py:24-35`, `test_email_verification_migration.py:24-33`, `test_deleted_at_migration.py:13-22`, `test_timezone_migration.py:13-22` (`latest()`, `migrate()`)
- Evidence: the same two functions appear in each file, word for word.
- Impact: a change in how migration tests reset the database, such as the `migration` marker work in test-audit.md, has to be made four times here and again in the other apps.
- Recommended fix: `tests/support/migrations.py` with a `MigrationSteps` class (`latest(app)`, `migrate(targets)`), used by all four files. This is behaviour-neutral.
- Fix size: S
- Related: docs/process/test-audit.md (migration marker: already decided, not repeated)

### B1d-025 — `User.PROVED_BY_OWNER` and `SignupRecord.Method` restate `VerificationSource` values as string literals
- Severity: Low
- Confidence: Confirmed
- Category: code-quality (duplication)
- Where: `backend/accounts/models.py:82` (`PROVED_BY_OWNER = frozenset({"code", "google", "microsoft"})`), `models.py:357-361` (`SignupRecord.Method`), `verification/activation.py:88`
- Evidence: `PROVED_BY_OWNER` repeats the `VerificationSource` values as bare strings instead of `{VerificationSource.CODE, …}`. `SignupRecord.Method` is a second enum with overlapping values, and `create_from_identity` passes one as the other.
- Impact: renaming a source, or adding Microsoft, needs edits in three places that nothing ties together. `tests/accounts/identity/test_linking.py:test_the_sources_are_exactly_the_three_that_link…` guards the set, which helps.
- Recommended fix: build `PROVED_BY_OWNER` from enum members, and add a `SignupRecord.Method.for_source(source)` mapping (a class dict) used by `AccountActivation`.
- Fix size: S
- Related: B1d-005

### Architecture and SOLID

### B1d-006 — `CodeLimits` passes the email to its throttles by setting an attribute on the view, and throttles that passed stay spent when a later one refuses
- Severity: Low
- Confidence: Confirmed (from DRF's `SimpleRateThrottle.allow_request`, which records the hit on success)
- Category: design (hidden coupling)
- Where: `backend/accounts/throttling.py:41-47, 82-94` (`_CodeThrottle.allow_request`, `CodeLimits.enforce`)
- Evidence:
  ```python
  def enforce(self, request, view, email: str, group) -> None:
      view.throttle_email = email                       # state handed over on the view
      for throttle_class in group:
          throttle = throttle_class()
          if not throttle.allow_request(request, view):  # an earlier one has already recorded its hit
              raise Throttled(wait=throttle.wait())
  ```
- Impact:
  - The per-email throttles read `view.throttle_email`, which is set by a different object. A view that calls a `_PerEmail` throttle without `CodeLimits`, or a reused view instance, keys on a stale or missing value. `get_cache_key` returns `None`, which DRF reads as "no limit", so the failure is silent.
  - Within `SEND`, a request refused by the per-address limit has already spent the cooldown and the per-email budget of the address it named. The order is cooldown, then email, then address. B3a can judge whether that matters, since an attacker could spend those budgets anyway.
- Recommended fix:
  - Give the code throttles their key through the constructor: `_PerEmail(email)`. `CodeLimits.enforce(request, email, group)` builds them and no longer touches the view.
  - Check every throttle with a read-only `would_allow` (a `history` read) before recording any hit (`throttle_success` for each) only when all pass.
  - Tests in `tests/accounts/test_throttling.py`: a refused per-address send does not spend the email's cooldown; a `_PerEmail` throttle without an email still limits (keys on the empty input or raises).
- Fix size: S
- Related: B3a; AU-03

### B1d-007 — The provider registry and its checks special-case the `"fake"` key, and that switch cannot be injected
- Severity: Low
- Confidence: Confirmed
- Category: design (open/closed, dependency inversion)
- Where: `backend/accounts/identity/registry.py:27-30` (`enabled_keys`), `identity/checks.py:50`
- Evidence:
  ```python
  return [key for key in keys if key in self.classes and (key != "fake" or settings.AUTH_ALLOW_FAKE_PROVIDER)]
  ```
  `IdentityProviders(classes=…, enabled=…)` can be handed its classes and list, but not the switch. So a test cannot pin it (see B1d-022).
- Impact: a second stand-in, such as a fake Microsoft, needs a new `if key ==` in two modules. That is the smell design.md §1.2 (O) refuses.
- Recommended fix: a class attribute on the port, `IdentityProvider.requires_test_switch: ClassVar[bool] = False`, set `True` on `FakeProvider`. Then `enabled_keys` filters with `not cls.requires_test_switch or self.allow_test_providers`, where `allow_test_providers` is a constructor parameter defaulting to `settings.AUTH_ALLOW_FAKE_PROVIDER`. `ProviderSafety` reads the same attribute. Update `test_checks_and_registry.py` (B1d-022).
- Fix size: S
- Related: B1d-022; design.md §4.1 Identity

### B1d-009 — Two views hand-build error bodies, and two more hold flow decisions that belong to a service
- Severity: Low
- Confidence: Confirmed
- Category: design (consistency of the error shape; thin views)
- Where:
  - `backend/accounts/views.py:546-551` (`RefreshView`, `session_expired`);
  - `views.py:493-494` (`OAuthFinishView`, `sign_in_failed`);
  - `views.py:280-290` (`ResetPasswordView`, which picks between a field error and `invalid_code` by looking into `serializer.errors`);
  - `views.py:193-197, 228-231` (`if purpose == "signup" … else …` in `VerifyView` and `VerifyResendView`).
- Evidence: every other failure in the module is an `APIException` subclass (`InvalidCode`, `VerificationRequired`, `FinishExpired`, `CaptchaFailed`, `TimezoneLocked`) formatted by `core.exceptions.ApiErrorFormatter`. These two are `Response({"detail": …, "code": …}, status=…)` literals. Today they match the shape, but only by hand.
- Impact: a change to the error shape (an `extra`, a request id) silently misses these two. Choosing the purpose by `if` in two views means a third purpose touches both views.
- Recommended fix:
  - Add `SessionExpired(APIException)` (401) and `SignInFailed(APIException)` (400). For the refresh case, clearing the cookies needs a response. Raise from a helper and clear in `handle_exception`, or keep the response but build it with `ApiErrorFormatter`.
  - Add a small `CodePurposes` registry mapping `"signup"` and `"login"` to an object with `confirm(email, code, request)` and `resend(email, request)`, used by both views.
  - Tests: the existing `refresh` and `finish` tests already pin the bodies and stay green.
- Fix size: S
- Related: design.md §1.2 (S, O)

### B1d-011 — `AuthEvents.record` swallows a database error without a savepoint, and it is called from a serializer's validation
- Severity: Low
- Confidence: Likely
- Category: code-quality (error handling)
- Where: `backend/accounts/abuse/events.py:19-24`; caller `serializers.py:53-64` (`RegisterSerializer.validate_email`)
- Evidence:
  ```python
  try:
      AuthEvent.objects.create(kind=kind, ip=ip or None, email_domain=domain[:255], created_at=self.clock.now())
  except Exception:  # a counter must never take down the request it counts
      logger.exception("could not record an auth event")
  ```
- Impact: today every caller runs outside a transaction (no `ATOMIC_REQUESTS`), so this works. A caller inside `transaction.atomic()`, such as a future one in a service, would catch the error. It would then find its outer transaction broken ("current transaction is aborted"), which defeats "a counter must never take down the request". Separately, a serializer that writes to the database during `is_valid()` is surprising: a second `is_valid()`, or schema generation that runs validation, would double count.
- Recommended fix: wrap the create in `with transaction.atomic():` (a savepoint) inside the `try`. Move the disposable-refusal record out of `validate_email` into `RegisterView.post` (catch the serializer's error code, or have the policy raise and the view record). Test: `record` inside an outer `atomic()` with `create` raising leaves the outer transaction usable.
- Fix size: S
- Related: design.md §4.16 "Counting never blocks"

### B1d-015 — `DbLock.acquire` silently does nothing outside a transaction
- Severity: Low
- Confidence: Confirmed (Postgres releases `pg_advisory_xact_lock` at the end of the implicit single-statement transaction under autocommit)
- Category: code-quality (defensive contract)
- Where: `backend/accounts/dblock.py:10-15`
- Evidence: the docstring says "Must be called inside `transaction.atomic()`", but nothing checks it. All four callers do, today (`issuer.py:53`, `signup.py:88`, `signin.py:146-147`).
- Impact: a future caller outside `atomic()` takes and releases the lock in the same statement. The race it means to prevent comes back, and no test that runs single-threaded will notice.
- Recommended fix: `if not connection.in_atomic_block: raise RuntimeError("DbLock needs a transaction")`. Test in a new `tests/accounts/test_dblock.py`.
- Fix size: S

### B1d-016 — `AuthEvent` has no index that leads with `created_at`, which is what the purge and the counters filter on
- Severity: Low
- Confidence: Likely (index list read from the model; query plans not run)
- Category: performance
- Where: `backend/accounts/models.py:414-416`; queries in `purge.py:49-51`, `abuse/counters.py:67-72, 93-111`
- Evidence: the indexes are `(kind, -created_at)` and `(ip, -created_at)`. `AccountsPurge` filters `created_at__lt`, and `AbuseCounters.daily`, `top_addresses` and `top_domains` filter `created_at__gte` with no `kind` or `ip`. `SignupRecord` has a `-created_at` index; `AuthEvent` does not.
- Impact: these queries are cheap at today's size. The table is written once per failed check, failed challenge or refused disposable address. So it grows fastest exactly during an attack, which is when staff open the abuse board.
- Recommended fix: add `models.Index(fields=["-created_at"])` to `AuthEvent` (a new migration; `AddIndex` with `concurrently` is not needed at this size, but use `AddIndexConcurrently` if the table is large at deploy time).
- Fix size: S

### B1d-017 — `ProviderError` checks its own `code` with `assert`
- Severity: Low
- Confidence: Confirmed
- Category: code-quality (error handling)
- Where: `backend/accounts/identity/provider.py:38-41`
- Evidence: `assert code in self.CODES, code`
- Impact: under `python -O` the check disappears, and an unknown code reaches `/auth?error=<code>`, where the frontend has no copy for it. Otherwise it is an `AssertionError`, which turns a sign-in into a 500 instead of `sign_in_failed`.
- Recommended fix: `if code not in self.CODES: raise ValueError(...)`, or make the codes a `StrEnum` (see B1d-008). Test: an unknown code raises `ValueError`.
- Fix size: S
- Related: B1d-008

### B1d-012 — `GoogleProvider._shared` ignores its parameter and keeps a process-global client, and that production path is untested
- Severity: Low
- Confidence: Confirmed
- Category: design (hidden global; dead parameter)
- Where: `backend/accounts/identity/google.py:43, 94, 143-147`
- Evidence:
  ```python
  def _shared(self, http: httpx.Client) -> JwksSource:      # `http` is never used
      if GoogleProvider._shared_jwks is None:
          GoogleProvider._shared_jwks = HttpJwks(httpx.Client(timeout=self.TIMEOUT_S), self.JWKS_URL)
      return GoogleProvider._shared_jwks
  ```
  Every test injects `jwks=` (`tests/accounts/identity/test_google_provider.py:provider()`), so the line that real sign-ins take is never run by a test.
- Impact:
  - design.md §1.3 says "anything holding a client or state is injected". The cache is defensible, since keys must survive across requests. But it is a mutable class attribute that tests cannot reset, and the unused parameter misleads.
  - A regression on the only path production uses (for example a wrong `JWKS_URL` or a constructor change) would pass the suite.
  - `TIMEOUT_S = 10` is hard-coded, while mail's timeout is a setting.
- Recommended fix:
  - Drop the parameter.
  - Move the cache to a small `GoogleKeys` holder with `shared()` and `reset()` (for tests), or inject a `JwksSource` from `from_settings`.
  - Add a test that `from_settings()` → `complete()` with an `httpx.MockTransport` serving both the token endpoint and the certs URL works without `jwks=`.
- Fix size: S
- Related: B3a (JWKS fetch behaviour)

### B1d-013 — `BrevoMailer` builds a new `httpx.Client` for every delivery and never closes it
- Severity: Low
- Confidence: Confirmed
- Category: performance / code-quality
- Where: `backend/accounts/mail/brevo.py:31-35`; `mail/registry.py:32-38` (`current()` calls `from_settings()` per delivery); `mail/tasks.py:77`
- Evidence: `self._client = client or httpx.Client()`. `MailDelivery.deliver` calls `self.backends.current()` on every message, so each email opens a new connection pool. Nothing calls `close()`. `MailSafety.errors()` also builds one at start-up just to ask `missing_config()`.
- Impact: there is no TLS connection reuse to Brevo, and each send leaves an unclosed client (ResourceWarnings, sockets freed only by GC). This is harmless at today's volume but wasteful for a worker that sends every sign-up code.
- Recommended fix: either build the client per send in a `with` block (as `TurnstileVerifier` does), or cache the mailer instance in `MailBackends` per process. Keep the injection seam for tests.
- Fix size: S

### B1d-010 — "Now" comes from four places in sign-in code, despite the rule that `Clock` is the one source
- Severity: Low
- Confidence: Confirmed
- Category: code-quality (consistency of time handling)
- Where: `backend/accounts/serializers.py:84` (`terms_accepted_at=timezone.now()`), `timezones.py:55` (`ProfileTimezone(now=timezone.now)`), `models.py:21` (`UserManager._create_user`), `verification/activation.py:40-41, 62-63, 84-85` (`ProfileTimezone()` without the injected clock)
- Evidence: design.md §4.1 says "`Clock` / `SystemClock` (`clock.py`) is the one source of 'now' for sign-in code". `ProfileTimezone` takes a callable instead of a `Clock`, and `RegisterSerializer` stamps the consent time itself.
- Impact: tests that move a `FakeClock` cannot control the consent stamp or the zone lock set during activation. Two shapes of time port (`Clock.now()` and `Callable[[], datetime]`) must both be known.
- Recommended fix: `ProfileTimezone(clock: Clock | None = None)` (keep `now=` only if other apps pass it). Have `SignupVerification.start` stamp `terms_accepted_at` from its clock instead of the serializer. Pass the activation's clock to `ProfileTimezone`.
- Fix size: S
- Related: B1d-005

### Hygiene and typing

### B1d-008 — Sign-in results are stringly typed
- Severity: Low
- Confidence: Confirmed
- Category: code-quality (typing)
- Where: `backend/accounts/identity/signin.py:38-46` (`SignInResult.kind: str`), `signin.py:49-54` (`FinishRefused.code: str`), `signin.py:135` (`create: tuple | None`), `signin.py:169` (`_act` with no parameter types); compared in `views.py:439-446, 490, 493`
- Evidence: `if result.kind == "signed_in": … elif result.kind == "finish": … else:` in the view. `create=(name.strip()[:150], zone, ip)` is unpacked positionally in `_act`. `LinkDecision`, by contrast, is an `Enum`.
- Impact: a typo in a kind is a silent branch to the `else` (an error redirect), and the tuple's order is a hidden contract.
- Recommended fix: `class SignInOutcome(StrEnum): SIGNED_IN, FINISH, ERROR`; a frozen `NewAccount(name, zone, ip)` dataclass for `create`; type hints on `_act`. Behaviour-neutral, with the tests green.
- Fix size: S

### B1d-014 — Mail system check `accounts.E004` is used for two different problems
- Severity: Low
- Confidence: Confirmed
- Category: code-quality
- Where: `backend/accounts/mail/checks.py:75-92`
- Evidence: an unknown backend name and a known backend with missing settings both raise `id="accounts.E004"`. The identity checks split the same pair into `E007` and `E008`.
- Impact: an operator silencing or grepping by id cannot tell them apart. The two sibling check modules are inconsistent.
- Recommended fix: give the missing-settings case its own id (`accounts.E009`). Update `tests/accounts/mail/test_checks.py` and the check list in design.md and the brief.
- Fix size: S

### B1d-018 — Docstrings and comments broken mid-sentence across about 14 source files and 13 test headers
- Severity: Low
- Confidence: Confirmed
- Category: code-quality (readability)
- Where (source):
  - `models.py:61-63, 115-116, 120-123, 151-153, 244-250, 18-20` (`if (\n verified\n):  # …`);
  - `clock.py:3-5`;
  - `identity/state.py:5-7`;
  - `identity/linking.py:40-42`;
  - `verification/signup.py:82-84`;
  - `mail/__init__.py:1-3`, `mail/mailer.py:3-5`, `mail/registry.py:13-15`, `mail/console.py:3-5`, `mail/tasks.py:3-9`, `mail/templates.py:3-6`, `mail/checks.py:1-10`, `mail/brevo.py:5-7`;
  - `admin.py:40-42`.
  
  Where (tests):
  - headers of `test_purge.py`, `test_user_verification.py`, `test_views_profile.py`, `test_admin.py`, `test_clock.py`;
  - `mail/test_{delivery,brevo,registry,checks,templates}.py`;
  - `emailrules/test_canonical.py`, `test_email_verification_migration.py`, `test_deleted_at_migration.py`;
  - also `test_commands.py:38-39` (`legacy()` collapsed onto one line under `fmt: skip`) and `abuse/test_counters_and_events.py:80-83` (a tuple expression statement).
- Evidence (models.py:61-63):
  ```python
  # Set when the account was erased (`credits.erasure.AccountErasure`): the row stays, anonymised, because the
  # credit ledger
  # is append-only and refers to it; everything personal is gone.
  ```
- Impact: these read as the residue of a past bulk re-wrap at a shorter width, which CLAUDE.md forbids. Use-case lists in test headers are part of the testing contract, and broken bullets there are harder to keep in step with the tests.
- Recommended fix: re-flow each by hand to 120 columns (no script, per CLAUDE.md). It is comment-only, so a `refactor:`/`docs:` commit with the tests green.
- Fix size: S

### B1d-019 — design.md §4.1 and a code comment describe accounts as it was before phase 11
- Severity: Low
- Confidence: Confirmed
- Category: code-quality (docs that contradict the code)
- Where:
  - `docs/architecture/design.md` §4.1 class diagram (`RegisterView ..> account_ready : sends`, `RegisterView ..> ProfileTimezone`). The code sends `account_ready` only from `AccountActivation`, and `RegisterView` no longer touches `ProfileTimezone`. The diagram also lacks `SignupVerification`, `OAuthSignIn`, `AccountActivation` and every port.
  - §4.1 bullets: "phase 11.0 (prepared, nothing visible yet)"; "`MailTemplates` builds the five emails" (there are six: `tests/accounts/mail/test_templates.py:test_the_kinds_are_the_six…`); "`AccountsPurge` … deletes mail log rows" (it purges six kinds).
  - `backend/accounts/signals.py:6-8`: "Sent … at registration today, and when their email is confirmed once sign-in is built".
- Impact: design.md is "the binding object model"; a contributor following the diagram would put the grant on the register view.
- Recommended fix: redraw the §4.1 diagram for the current classes (ports, registries, `AccountActivation` as the one sender), fix the three bullets, and rewrite the `signals.py` comment.
- Fix size: S
- Related: B2e "outdated docs" (that finding owns the CP2-settled items; this one is design.md/accounts only)

### B1d-020 — `require_reverification --keep-staff` does nothing, and the command holds its own query logic
- Severity: Low
- Confidence: Confirmed
- Category: code-quality (dead parameter)
- Where: `backend/accounts/management/commands/require_reverification.py:16-33`
- Evidence: `--keep-staff` is parsed but never read (the default already keeps staff). `--keep-staff --include-staff` together silently includes staff. The selection and update live in `handle`.
- Impact: the launch checklist tells the operator to run `require_reverification --keep-staff`. The flag works only because it is the default, and a contradictory pair is not refused.
- Recommended fix: make the two flags a mutually exclusive group. Move the query into a small `LegacyReverification(include_staff).run(dry_run) -> int` in `accounts/verification/`, and have the command call it. `tests/accounts/test_commands.py` already covers the behaviour; add the mutually exclusive case.
- Fix size: S

### Tests

### B1d-021 — The Celery retry path of `accounts.send_mail` is not tested
- Severity: Low
- Confidence: Confirmed
- Category: test-gap
- Where: `backend/accounts/mail/tasks.py:101-107`; tests `tests/accounts/mail/test_delivery.py:test_the_celery_task_runs_a_delivery` (success only)
- Evidence: `raise self.retry(countdown=min(30 * 2**self.request.retries, 900))` and the relation between `max_retries=MailDelivery.MAX_ATTEMPTS` (Celery's count) and the row's own `attempts` count are never exercised. `MailDelivery` is unit-tested for `Outcome.RETRY`, but the task's reaction is not.
- Impact: the two counters could drift (for example someone changes `max_retries` and Celery raises `MaxRetriesExceededError` before the row is marked `failed`), leaving rows `queued` with no further try. The backoff is also untested; at 30+60+120+240 s, the last try delivers a code that is nearly expired (10 min). B2d can judge that.
- Recommended fix: in `test_delivery.py`, run `send_mail.apply` with a scripted backend that raises `TransientMailError` every time, under `CELERY_TASK_ALWAYS_EAGER`. Assert that the row ends `failed` after exactly `MAX_ATTEMPTS` sends, and that the countdowns asked for are 30, 60, 120, 240. Name the countdown constants (`RETRY_BASE_S`, `RETRY_CAP_S`) on `MailDelivery`.
- Fix size: S
- Related: B1d-001

### B1d-022 — Tests: one registry test cannot fail
- Severity: Low
- Confidence: Confirmed
- Category: test-gap (assertion too weak to fail)
- Where: `tests/accounts/identity/test_checks_and_registry.py:test_a_registry_can_be_handed_its_own_classes_and_list`
- Evidence:
  ```python
  registry = IdentityProviders(classes={"fake": FakeProvider}, enabled=["fake", "google"])
  assert registry.enabled_keys == ["fake"] or registry.enabled_keys == []  # `fake` also needs the settings switch
  ```
- Impact: the `or` accepts both outcomes the code can produce, so the use case "a registry can be handed its own classes and list" is not really tested. The workaround exists because the switch is not injectable (B1d-007).
- Recommended fix: after B1d-007, construct with `allow_test_providers=True` and assert `== ["fake"]`, and with `False` assert `== []`.
- Fix size: S
- Related: B1d-007

### B1d-023 — Tests: two tests do not set up what their names say
- Severity: Low
- Confidence: Confirmed
- Category: test-gap
- Where:
  - `tests/accounts/test_views_timezone.py:TestAccountReady.test_signing_in_or_saving_the_profile_does_not_send_it`: the `signed_in_client` fixture signs in before the `received` receiver is connected, so only the profile save is tested, not "signing in".
  - `tests/accounts/test_views_captcha.py:test_a_wrong_reset_code_is_counted_too`: it starts with `User.objects.filter(pk=user.pk).update(is_active=True)`, which is a no-op on an already-active user and suggests a setup that is not there.
- Impact: a regression in which a login sends `account_ready` (and so a second grant attempt) would pass.
- Recommended fix: in the first test, connect the receiver, then `POST /api/auth/login` with an `APIClient`, then patch the profile, and assert `received == []`. Delete the no-op line in the second test.
- Fix size: S

### Info

### B1d-026 — Complexity and linters: clean; four C-rated blocks reviewed and acceptable
- Severity: Info
- Confidence: Confirmed
- Category: code-quality
- Where: `uvx radon cc -s -n C accounts -e "accounts/migrations/*"`:
  - `redirect.py` `RedirectPolicy` C (14) / `safe_next` C (13);
  - `identity/google.py` `GoogleProvider.complete` C (12);
  - `abuse/captcha.py` `TurnstileVerifier.passes` C (13).
- Evidence: all four are flat sequences of guard clauses that each refuse one bad input, which is the right shape for security checks, and each is fully table-tested. `complete` could lose two points by extracting `_verified_email(claims)`, which is optional. The average complexity is A (2.45) over 478 blocks, and every file is A on `radon mi`. `ruff check` over `backend/accounts`, `tests/accounts` and `tests/support` reports nothing, and `ruff format --check` says 109 files are already formatted. No `mypy` is configured (`backend/pyproject.toml` has no `[tool.mypy]`).
- Impact: none.
- Recommended fix: none needed.
- Fix size: —

### B1d-027 — Identity concurrency tests drive the private `OAuthSignIn._resolve`
- Severity: Info
- Confidence: Confirmed
- Category: test quality
- Where: `tests/accounts/identity/test_concurrency.py` (three tests call `sign_in._resolve(who, "/lessons")`)
- Evidence: the public `callback` needs a provider round trip, so the tests go one level down.
- Impact: renaming or splitting `_resolve` breaks these tests although no behaviour changed. This is acceptable for race tests, but worth a public seam (`OAuthSignIn.resolve_identity`) if B1d-008 touches it.
- Recommended fix: optional.
- Fix size: —

### B1d-028 — Migration 0006 imports live application code
- Severity: Info
- Confidence: Confirmed
- Category: code-quality
- Where: `backend/accounts/migrations/0006_user_email_verification.py:11` (`from accounts.emailrules.canonical import EmailCanonicalizer`)
- Evidence: the data migration computes canonical emails with the current class.
- Impact: if the canonical rule ever changes, re-running 0006 on a fresh database (CI, a new deployment) uses the new rule against historic intent. It is applied everywhere today, and `test_email_verification_migration.py` pins the outputs.
- Recommended fix: none now. When `EmailCanonicalizer` changes, freeze a copy inside the migration.
- Fix size: —

## What's good (keep these)

- **The race rules live in the database:**
  - the try is counted with a conditional `UPDATE` before the compare (`CodeChecker`);
  - partial unique `one_live_code_per_purpose_and_email`;
  - `pg_advisory_xact_lock` so that two sends wait for each other instead of failing (`DbLock`);
  - `select_for_update` on the pending row;
  - the same lock name (`signup:<canonical>`) shared by the code path and the Google path.
  
  Each rule has a real-thread test (`tests/support/threads.py`, `transaction=True`).
- **`AccountActivation` is the one sender of `account_ready`,** through `on_commit` and `send_robust`. Tests prove a failing receiver never undoes the account and a rolled-back caller grants nothing (`verification/test_account_ready.py`).
- **Ports and registries, injected with production defaults:**
  - `Mailer`/`MailBackends`;
  - `IdentityProvider`/`IdentityProviders`;
  - `CaptchaVerifier` with a `NoCaptcha` null object;
  - `JwksSource` (`HttpJwks`/`StaticJwks`);
  - `EmailRule` chain;
  - `Clock`.
  
  Tests use fakes and `httpx.MockTransport`, never `mock.patch` of internals, and nothing touches the network.
- **One-answer discipline is tested byte for byte:** `len({r.content for r in replies}) == 1` across known, unknown, closed and alias addresses, and identical `invalid_code` bodies for every failure.
- **`LinkPolicy` is a pure decision table,** with a parametrised test over every `VerificationSource`, so a new source fails until it is placed deliberately.
- **`IdTokenValidator` is tested against real RSA signatures** (`support/oidc.py`). That covers `alg: none`, HS256 with the public key, stripped signatures, nonce always required and both Google issuers.
- **Secrets stay out of errors and logs by construction:**
  - Brevo's `_reason` keeps only a short code;
  - `ProviderError.detail` never holds tokens;
  - `MailDelivery` stores the class name of an unexpected error;
  - tests assert the key, secret, code and verifier are absent.
- **System checks guard every development backend:** `accounts.E001`–`E008` cover the console and outbox mailers and the fake provider.
- **Test files follow the header contract:** each states the unit, the why and the use-case list.

## Coverage ledger

**Source (`backend/accounts/`)**

| Unit | Status |
|---|---|
| `views.py`, `models.py`, `serializers.py`, `urls.py`, `admin.py`, `apps.py`, `signals.py`, `tasks.py`, `schema.py`, `options.py`, `redirect.py`, `timezones.py`, `cookies.py`, `authentication.py`, `tokens.py`, `throttling.py`, `purge.py`, `clock.py`, `dblock.py`, `__init__.py` | reviewed |
| `verification/` (`__init__`, `config`, `hasher`, `ticket`, `locks`, `issuer`, `checker`, `signup`, `login`, `reset`, `activation`) | reviewed |
| `identity/` (`__init__`, `provider`, `registry`, `links`, `linking`, `signin`, `state`, `tokens`, `google`, `fake`, `checks`) | reviewed |
| `emailrules/` (`__init__`, `canonical`, `providers`, `disposable`, `policy`, `snapshot`) | reviewed |
| `mail/` (`__init__`, `mailer`, `registry`, `console`, `outbox`, `brevo`, `tasks`, `templates`, `checks`) | reviewed |
| `abuse/` (`__init__`, `events`, `records`, `counters`, `captcha`) | reviewed |
| `management/commands/refresh_disposable_domains.py`, `require_reverification.py` (+ package `__init__`s) | reviewed |
| `migrations/0006_user_email_verification.py` | reviewed |
| `migrations/0001`–`0005`, `0007`–`0010` | partial: operations listed by grep (AddField, AlterField, constraints, indexes, RunPython); no data migration besides 0006 found; not read line by line |
| `data/disposable_email_domains.txt`, `data/school_allowlist.txt` | not reviewed: data (scope map says so); checked only through `test_disposable.py` |
| Endpoints (18 routes in `urls.py`) | reviewed for quality (thin views, schema, error shape). The B3a endpoint matrix is not repeated |
| Celery tasks `accounts.purge`, `accounts.send_mail` | reviewed (idempotency, retries, `acks_late` global, no time limit needed: Brevo 10 s timeout) |

**Tests**

| Unit | Status |
|---|---|
| `tests/accounts/test_views.py`, `test_views_verify.py`, `test_views_oauth.py`, `test_views_reset.py`, `test_views_captcha.py`, `test_views_timezone.py`, `test_views_profile.py`, `test_throttling.py`, `test_cookies.py`, `test_purge.py`, `test_commands.py`, `test_user_verification.py`, `test_tokens_and_links.py`, `test_models.py`, `test_admin.py`, `test_timezones.py`, `test_clock.py`, `test_profile_options.py` | reviewed (fully) |
| `tests/accounts/test_migrations.py`, `test_email_verification_migration.py`, `test_deleted_at_migration.py`, `test_timezone_migration.py` | reviewed |
| `tests/accounts/verification/test_locks_issuer_checker.py`, `test_concurrency.py`, `test_account_ready.py`, `test_hasher_and_ticket.py` | reviewed |
| `tests/accounts/identity/test_linking.py`, `test_concurrency.py`, `test_checks_and_registry.py`, `test_state_and_redirect.py`, `test_tokens.py`, `test_google_provider.py` | reviewed |
| `tests/accounts/mail/test_delivery.py`, `test_brevo.py`, `test_registry.py`, `test_checks.py`, `test_templates.py` | reviewed |
| `tests/accounts/abuse/test_captcha.py`, `test_counters_and_events.py` | reviewed |
| `tests/accounts/emailrules/test_policy.py`, `test_canonical.py`, `test_disposable.py`, `test_snapshot.py` | reviewed |
| `tests/support/mail.py`, `signup.py`, `oauth.py`, `threads.py`, `oidc.py` | reviewed |
| `tests/support/captcha.py`, `tests/support/clock.py`, `tests/conftest.py` fixtures (`mailbox`, `signup`, `oauth`, `fake_google`, `captcha_on`) | partial: outside the slice list; read only where a test depended on them (`conftest.py` fixture names and the mail override) |

**Business rules touched (quality lens only; behaviour is B2d's):** AU-01 to AU-13, RT-01. Each was read in the code and its tests. No behaviour verdicts are given here.

Nothing in scope is left unread. **No continuation is needed.**

## Commands run

- `git rev-parse audit-baseline-2026-11-21^{commit}` and `git diff --stat audit-baseline-2026-11-21 -- backend tests` (empty)
- `find backend/accounts -name "*.py" -not -path "*/migrations/*" | xargs wc -l`; `find tests/accounts -name "*.py" | xargs wc -l`; `wc -l tests/support/{mail,signup,oidc,oauth,threads}.py`
- `cat -n` / `grep -v '^\s*$'` over every file in the slice (read-only)
- `grep` for settings names (`ATOMIC_REQUESTS`, `CELERY_*`, `AUTH_*`, `MAIL_*`, `TIME_ZONE`), `EmailLock`, `create_approved`, `timezone.now`, `"fake"`, `CONSENT_MESSAGE`, `except Exception`, `httpx.Client(`, `robust`, and the Django pin in `backend/pyproject.toml`
- `cd backend && uv run ruff check accounts ../tests/accounts ../tests/support --statistics` (no findings)
- `cd backend && uv run ruff format --check accounts ../tests/accounts` (109 files already formatted)
- `cd backend && uvx radon cc -s -n C accounts -e "accounts/migrations/*"`; `uvx radon cc -s -a …` (A, 2.45, 478 blocks); `uvx radon mi -s …` (all A)
- One combined command (radon plus ruff, writing raw output to `docs/audit/2026-11-21/B1d/tools.txt` with `tee`) was refused by the permission classifier. The same tools were then run one at a time with output to the terminal only, so the `B1d/` scratch folder holds no raw output.
- No Docker, no browser, no network, no test-suite run, no `.env` read.
