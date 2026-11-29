# B2d — Backend functionality: Accounts and sign-in

- **Stage:** B2 (backend functionality), slice d "Accounts and sign-in" (`backend/accounts/**` as listed in the scope map §4.1; tests `tests/accounts/**`, `tests/support/{mail,signup,oidc,oauth,threads}.py`). I also read the parts of `credits/erasure.py` and `credits/earning/signup.py` that act on accounts (erasure against `UserDataMap`, the grant on `account_ready`), and `frontend/lib/{safe-redirect,route-guard,client-address,api,auth-form}.ts`, `frontend/proxy.ts` where a backend finding depends on them.
- **Agent:** B2 backend-functionality reviewer (general-purpose), model Sonnet 5.5, effort as set by the orchestrator. A previous attempt of this slice was cut off with no output; this is a fresh run.
- **Baseline:** tag `audit-baseline-2026-11-21` = `c56dc680c3c238d948894a63bb2b21cc09182bcb`. `git diff --stat audit-baseline-2026-11-21 -- backend tests frontend` is empty (the working tree differs from the tag only in `docs/audit/**` and `docs/audit/AUDIT-RULES.md`).
- **Date:** 2026-11-23 · **Mode:** mock, tests only. Only the throwaway `db-test` Postgres container was started (tmpfs, no ports); no app stack, no browser, no live call. No `LLM_TRACING`, `LANGSMITH_*` or `LANGFUSE_*` is set anywhere (checked by name: 0 lines in `.env`); the accounts tests make no network call (`httpx.MockTransport`, fake mailer, fake provider). The coverage and vulture tools were fetched with `uv run --with` (not added to the project).
- **Live tokens / spend:** 0 / $0.00.
- **B1d (read, not duplicated):** B1d-001 (mail hand-off not isolated) is **reproduced** here as B2d-013 with the numbers B1 could not take; B1d-004 (`EmailLock` never purged), B1d-006 (limits spent when a later one refuses), B1d-011/015/017, B1d-021/022/023 (test quality) are not repeated.

## Summary

The accounts code does what the product promises on every business rule I could trace: codes (6 digits, 10 min, five tries, one live code per purpose and email, keyed hash), locks, the signup ticket that binds a pending sign-up to the browser that registered, the identical replies for known and unknown addresses, the eight `LinkPolicy` branches, the take-over of unproved accounts, the reset that revokes every refresh token, the one-time `account_ready`, and erasure against `UserDataMap`. `tests/accounts` is 647 tests, all passing, with 97% line-and-branch coverage of `backend/accounts`. I attacked the tests with **38 mutations of the code** and **27 mutations of the settings defaults** in a throwaway worktree: the behaviour tests are strong (34 of 38 code mutations are caught; 3 survive, M02, M04 and M31, and one is an equivalent mutant), but **the numbers that live in `settings.py` are mostly not pinned** (B2d-003).

What needs fixing:

- **B2d-001 (Medium, Confirmed):** `RedirectPolicy` accepts `next=/.//evil.com`. The backend returns `//evil.com` as a "same-site path", and the frontend's twin does the same; `frontend/proxy.ts` then redirects a signed-in visitor of `/auth?next=/.//evil.com` straight to `https://evil.com/` (shown by running the real `RouteGuard.redirectFor` and `new URL`).
- **B2d-002 (Medium, Confirmed):** the simplejwt token tables are never flushed. Every silent refresh adds two rows and nothing deletes them; there is no beat entry.
- **B2d-003 (Medium, Confirmed by mutation):** no test pins the defaults of the code lifetime, lock, pending sign-up life, the send/check limits, the JWT lifetimes or the 30/30/30/7-day privacy windows; changing them breaks no test.
- Low: a garbage `X-Forwarded-For` makes register, resend, forgot and unverified login answer 500 (B2d-004); three dead codes spread over 100 minutes lock an email, against "within an hour" (B2d-005); `POST /auth/login` with a JSON list answers 500 (B2d-006); with the cache server down every throttled auth endpoint answers 500 (B2d-007); two tabs refreshing at once can sign the learner out (B2d-008); time zone validation edge cases (B2d-009); untested boundaries and branches (B2d-010); an unauthenticated login-code resend can cancel a learner's live code (B2d-011); outdated docs (B2d-012).

**Counts:** Critical 0 · High 0 · Medium 3 · Low 9 · Info 5 (17 findings).

## Spec-compliance table

Sources: rule IDs of `00-product-brief.md` §3.13/§3.3/§3.15, the sign-in plan decisions (`docs/archive/signin-implementation-plan.md`, "SP"), `docs/reference/api.md` "Auth and profile", `docs/architecture/data-model.md`. Verdicts: **OK** = code right and a test fails if it breaks; **UNTESTED** = code right, no test fails if it breaks (auth-critical, so a finding); **PARTIAL** = code differs from the rule in a part; **WRONG** = code breaks the rule. "Mutation" columns refer to the appendix tables below (M = code, S = settings).

| Rule ID | Verdict | Evidence | Finding |
|---|---|---|---|
| AU-01 code: 6 digits | OK (the default is caught, if only by a side effect) | `CodeIssuer.issue` `secrets.randbelow(10**digits)` zero-padded; `test_locks_issuer_checker.py::test_issuing_makes_a_live_code...` pins the length through an explicit `VerificationSettings()`. Settings default `AUTH_CODE_DIGITS=6`: S18 (4 digits) is caught, but only by an unrelated test (`test_views.py::test_the_consent_is_not_part_of_what_the_api_says_about_a_person`) | – |
| AU-01 code: valid 10 min | OK in code; boundary and default UNTESTED | `checker.py` `expires_at__gt=now`. M02 (valid at the expiry instant) **survived**; `test_a_code_works_right_up_to_its_last_minute` only tests 9:59. `AUTH_CODE_TTL_MINUTES` default: S01 **survived** | B2d-010, B2d-003 |
| AU-01 five wrong tries kill the code (the fifth right one still works) | OK | counted by `UPDATE ... WHERE attempts < max` before the compare; M01 caught by `test_the_try_is_counted_before_the_code_is_compared`; `test_the_right_code_on_the_fifth_try_still_works`; thread test `verification/test_concurrency.py` | – |
| AU-01 a new code cancels the old; one live code per (purpose, canonical email); only a keyed hash stored | OK | `CodeIssuer.issue` under `DbLock`; partial unique index `one_live_code_per_purpose_and_email`; M20 caught; `test_issuing_makes_a_live_code_stored_only_as_a_hash` | – |
| AU-02 three dead codes in an hour lock the email for 60 min (with or without an account) | **PARTIAL** | `EmailLocks.strike` measures the window from the *last* strike (`lock.updated_at < now - window`), so strikes at 0, 50 and 100 minutes lock. Proof `test_three_dead_codes_over_100_minutes_...` fails on baseline. Threshold `>=` (M03) and window (M05) are caught; the lock-end instant (M04) **survived**; settings `AUTH_LOCK_STRIKES`/`AUTH_LOCK_MINUTES` S03/S04 **survived** | B2d-005, B2d-010, B2d-003 |
| AU-03 send limits per email (cooldown 1/min, 5/h), per address 20/h; check limits 15/h per email, 60/h per address; `429` + `Retry-After` | OK in code; most defaults UNTESTED | `CodeLimits`; behaviour pinned by `test_views_verify.py`, `test_views_reset.py` with patched rates; cooldown S09 caught; send-per-email (S07), send-per-address (S08) **survived**; check per email/address S10, S11 survived | B2d-003 |
| AU-04 pending sign-up lives 24 h; ticket 1,440 min; a second register deletes the first row (old ticket dead); the code must be entered by the browser that registered | OK in code; pending life default UNTESTED | `SignupVerification.start/confirm/_live_pending`, `SignupTicket`; M06 (ticket not matched to the row) caught by `test_an_attacker_who_re_registers_the_victims_address_cannot_plant_their_password`; ticket life S06 caught; pending life S05 **survived** | B2d-003 |
| AU-05 same reply for known and unknown addresses; every code failure `400 invalid_code`; a weak password spends no try | OK with one proven exception; one pin missing | status/body/cookie byte-identical tests in `test_views_verify.py`, `test_views_reset.py`. **During a broker outage `forgot` answers 500 for a known address and 202 for an unknown one** (B2d-013 / B1d-001). Weak password spends no *try*: M25 caught; spends no *limit* (the API doc's "spent only by a request that passed validation"): M31 (order swapped) **survived** | B2d-013, B2d-010 |
| AU-06 one account per canonical email (lowercase, `+tag` dropped everywhere, Gmail dots) | OK | `EmailCanonicalizer`, `User.email_canonical` unique; M24 caught | – |
| AU-07 disposable domains refused (+ allow-list) | OK for the email sign-up; **not applied to Google sign-up** | `RegisterSerializer.validate_email` → `EmailPolicy`; no policy call in `OAuthSignIn`/`AccountActivation.create_from_identity`. The plan lists the policy only for email sign-up and code send (SP 5.2) | B2d-015 (Info) |
| AU-08 methods: email code + Google | OK (SETTLED) | providers `google`, `fake`; Microsoft not built | – |
| AU-09 Google: link by subject, refuse `email_verified` ≠ true, link to an owner-proved account, take over an unproved one, new person → last step, staff never linked | OK (all eight `LinkPolicy` branches) | `linking.py`; M07, M08, M09, M10, M11, M33 all caught; take-over revokes sessions (M18 caught); exact-`true` rule (M27 caught); nonce (M19), state (M23) caught. Difference to the plan: `REFUSE_CLOSED` is answered `account_closed`, the plan says "the same plain error" | B2d-012 |
| AU-10 JWT access 30 min, refresh 7 days, rotated with the old blacklisted; httpOnly Lax cookies; `Secure` by setting | OK in code; lifetimes UNTESTED; token tables never flushed | `SIMPLE_JWT`, `AuthCookies`; M22 (httpOnly off) caught; S16 (access 300 min) and S17 (refresh 70 days) **survived**; rotation proven by `test_every_older_refresh_token_is_refused...`; two tabs: B2d-008 | B2d-002, B2d-003, B2d-008 |
| AU-11 login 20/min per address, 10/min per email; refresh 60/min; OAuth 30/min | OK in code; defaults UNTESTED | `AuthRateThrottle`, `LoginAccountThrottle`; tests patch the rates; S12 to S15 (login per address, per email, refresh, OAuth) all **survived**. `POST /auth/login` with a JSON list answers **500** | B2d-006, B2d-003 |
| AU-12 Turnstile only while the console switch is on; fails closed; same answer for every address | OK | `CaptchaGate`, `TurnstileVerifier`; 100% of the verdict logic covered except the "no secret" and "body not an object" refusals (lines 74, 96-97) | B2d-010 |
| AU-13 `accept_terms` required; `terms_accepted_at`; `terms_version` | OK (value is `2026-11-07`, the brief's "2026-10-25" is stale) | `RegisterSerializer.validate_accept_terms` (M15 caught), `OAuthSignIn.finish` (M26 caught); `data-model.md` and `frontend.md` still say `2026-10-25` | B2d-012 |
| GR-01 (accounts side) `account_ready` sent only by `AccountActivation`, after commit, once | OK | `grep account_ready backend`: one sender; M32 (sent twice) caught; receiver failures logged, never undo the account (`test_a_receiver_that_makes_the_database_fail...`) | – |
| GR-04 time zone: IANA, default Asia/Kolkata, first value free, a change at most once per 30 days (`409 timezone_locked`) | OK in code (one gap against "never an error") | `ProfileTimezone`, `TimeZoneNames`; M12 (lock end instant), M13 (29 days), M34 (zone ignored at sign-up) caught. The first value *and the first change* are free by design (data-model.md). Over-long `timezone` on register is a 400 though the help text says "never an error"; `localtime` and `Factory` are accepted | B2d-009 |
| RT-01 daily purge: mail 30 d, pending at expiry, spent codes 7 d, signup records 30 d, auth events 30 d | OK in code; windows UNTESTED | `AccountsPurge`; M28 caught; every purge test sets the retention itself (`settings.MAIL_LOG_RETENTION_DAYS = 30`), so the defaults 30/30/30/7 are not pinned: S19 to S22 all **survived** | B2d-003 |
| RT-01 (gap) refresh and blacklist tokens, `EmailLock` | WRONG (never purged) | no `flushexpiredtokens`, no beat entry (`CELERY_BEAT_SCHEDULE` has three tasks); `EmailLock` is B1d-004 | B2d-002 |
| RT-04 erasure anonymises the user and erases accounts' traces per `UserDataMap` | OK | `AccountTraces.forget` deletes tokens, sessions, admin log rows, mail log rows, codes, pending sign-up, signup records, lock, identities; M35 (lock), M36 (identities), M37 (mail log), M38 (pending) all caught by `test_account_erasure*.py`; `UserDataMap` is checked against the models by `test_account_erasure_traces.py` (passes) | – |
| SP D4 nothing exists before the code | OK | `PendingSignup` only; `test_register_starts_a_signup_and_makes_no_account_session_or_credits` | – |
| SP D5/D10 mail is a Celery task, a known and an unknown email take the same time | PARTIAL under failure only | `MailQueue.send` uses `on_commit` without `robust=True`; broker down → 500 | B2d-013 |
| SP D6 take-over of unproved accounts: password unusable, sessions revoked, notice mailed | OK | `AccountActivation.take_over`; `test_a_takeover_tells_the_address_the_account_has_and_only_a_takeover_does` | – |
| SP D9 legacy accounts, `require_reverification` | OK | migration 0006 (reversible: `RunPython.noop` reverse + dropped columns), command tested in `test_commands.py` | – |
| SP D11 reset: same code and limits; unknown/pending-only/closed get nothing; revokes all refresh tokens; first password for a staff-approved account | OK | `PasswordReset`; M16, M17, M25 caught | – |
| SP D12 last step before account and grant | OK | `OAuthSignIn.finish`; `test_the_last_step_makes_the_account_with_exactly_30_credits` | – |
| SP D17/T20 email never changes; `User.save()` clears proof if it does | OK | `User.save`; `test_models.py`, `test_user_verification.py` | – |
| API contract (`api.md` Auth and profile): statuses 202/200/201/400/401/403/409/429 | OK | read against `views.py`, all as documented | – |

## Findings

### B2d-001 — `RedirectPolicy` lets `next=/.//evil.com` through as a "same-site path", and the signed-in route guard then redirects to `evil.com`
- Severity: Medium
- Confidence: Confirmed (both halves run)
- Category: security (open redirect)
- Where: `backend/accounts/redirect.py:20-33` (`RedirectPolicy.safe_next`); `frontend/lib/safe-redirect.ts:13-22` (`RedirectPolicy.safeNext`); consumed by `frontend/lib/route-guard.ts:18-20,42-44` and `frontend/proxy.ts:14` (`NextResponse.redirect(new URL(target, request.url))`), `frontend/app/auth/page.tsx:17`, `frontend/lib/auth-form.ts:167-170` (`AuthRules.destination` returns `next` raw)
- Evidence: both functions resolve `value` against a placeholder host, check the host is unchanged, and then return the *resolved path*. Dot-segments resolve to a path that starts with `//`:
  ```
  # backend (container, python)
  safe_next("/.//evil.com")      -> '//evil.com'
  safe_next("/a/..//evil.com")   -> '//evil.com'
  # frontend (bun, the real classes)
  RouteGuard.redirectFor("/auth", "?next=/.//evil.com", {signedIn:true, onboarded:true}) -> "//evil.com"
  new URL("//evil.com", "https://socra.example/auth?next=...").href                      -> "https://evil.com/"
  ```
  Proof test (fails on baseline): `docs/audit/2026-11-21/B2d/proof-tests.py::test_next_that_resolves_to_a_protocol_relative_path_is_refused` (3 cases). The check that should have caught it, the post-resolution host comparison (`redirect.py:30`), is never reached by any test (coverage lines 27-28, 30 missing).
- Impact: a link `https://<site>/auth?next=/.//evil.com` sends a visitor who is already signed in (the `lc_session` cookie is present) straight to `evil.com` from the server (proxy), with no click on the sign-in form. A signed-out visitor who signs in (password or code) is handed `//evil.com` by `AuthRules.destination` and `router.push(next)` (Likely: the router resolves it against the page address and leaves the site; I did not run a browser). It is a phishing amplifier on the product's own domain. The backend half alone is not exploitable today: the Google flow carries `next` only in `/auth?next=` and the frontend then refuses a plain `//evil.com`; but the backend function claims to return a safe path and does not.
- Recommended fix: in both functions refuse (return the fallback for) any resolved path that starts with `//`, or collapse leading slashes (`"/" + path.lstrip("/")`); then the host check is no longer the only line. Add the cases `/.//evil.com`, `/a/..//evil.com`, `/..//evil.com` (the frontend resolves it to `//evil.com`), `/././/evil.com` to `tests/accounts/identity/test_state_and_redirect.py` and `frontend/lib/safe-redirect.test.ts`, plus one `RouteGuard.redirectFor` case in `route-guard.test.ts`. Fail-without: revert the check and the new cases fail.
- Fix size: S
- Related: B3a/F3 (same flaw from the security side: dedupe); SP 5.2/api.md `RedirectPolicy`

### B2d-002 — Refresh-token tables grow for ever: no flush of expired or blacklisted tokens
- Severity: Medium
- Confidence: Confirmed (no schedule, rotation on every refresh); growth rate is an estimate
- Category: performance / privacy (retention)
- Where: `backend/config/settings.py:152-156` (`CELERY_BEAT_SCHEDULE`: `credits.tick`, `payments.reconcile`, `accounts.purge`); `backend/accounts/purge.py:AccountsPurge.run`; `ROTATE_REFRESH_TOKENS`/`BLACKLIST_AFTER_ROTATION` at `settings.py:376-377`; `grep -rn flushexpired` over `backend docs Makefile docker-compose*.yml` finds nothing
- Evidence: every `POST /auth/refresh` blacklists the old refresh token and makes a new one: one `OutstandingToken` row (holding the full signed token text) and one `BlacklistedToken` row per refresh. The frontend refreshes whenever a request returns 401, i.e. about every 30 minutes of use (`frontend/lib/api.ts:75,103`). Nothing deletes them: the purge covers mail, pending sign-ups, codes, signup records, auth events and refused outputs only. Proof test (fails on baseline): `proof-tests.py::test_refresh_tokens_are_flushed_when_expired`.
- Impact: roughly 8 refreshes a day for an active learner is about 2,900 `OutstandingToken` + 2,900 `BlacklistedToken` rows a year, a few hundred bytes a pair with indexes: 1,000 active learners add on the order of a gigabyte a year (an estimate, not measured; Supabase's free database is 500 MB, and Supabase is the planned database). The table also keeps the bearer text of every refresh token until someone deletes it (expired ones are harmless, but a database read in the first 7 days yields valid tokens; that is simplejwt's design). Erasure deletes a person's tokens, so privacy of erased accounts is fine; living accounts' history is kept for ever.
- Recommended fix: add the flush to `AccountsPurge.run` (`OutstandingToken.objects.filter(expires_at__lt=now).delete()`; the blacklist rows go with their tokens) with a `tokens` count in `PurgeReport`, test it in `tests/accounts/test_purge.py` (an expired token goes, a live one stays, a blacklisted-but-unexpired one stays), and mention the retention in the Privacy page and `data-model.md`. No new beat entry is needed (the daily `accounts.purge` runs it), so `test_credits_settings.py`'s exact beat check stays valid.
- Fix size: S
- Related: B1d-004 (`EmailLock` never purged, the same kind of gap); RT-01

### B2d-003 — No test pins the defaults of the code, lock, sign-up, rate-limit, JWT and retention numbers
- Severity: Medium
- Confidence: Confirmed (mutation of each default in a throwaway worktree)
- Category: test-gap (auth and privacy critical)
- Where: `backend/config/settings.py:269-303,332-339,360-377` (the `AUTH_*`, `PENDING_SIGNUP_HOURS`, `SIGNUP_TICKET_MINUTES`, `JWT_*`, `*_RETENTION_DAYS` defaults) and `backend/accounts/verification/config.py:19-29` (`VerificationSettings.from_settings`)
- Evidence: the tests build `VerificationSettings()` (the dataclass defaults) or patch the rates and retention themselves (`settings.MAIL_LOG_RETENTION_DAYS = 30` in `test_purge.py`), and no test under `tests/` mentions `AUTH_CODE_TTL_MINUTES`, `AUTH_LOCK_*`, `PENDING_SIGNUP_HOURS`, `JWT_ACCESS_MINUTES` or `JWT_REFRESH_DAYS`. I changed each default (one at a time, `tests/accounts` + `tests/config` run): **21 of the 27 settings mutations survived** (full table in Appendix A, Table A2): the code lifetime (S01), lock strikes and window (S03, S04), the pending sign-up life (S05), send per email and per address (S07, S08), check per email and per address (S10, S11), login per address and per email (S12, S13), the refresh and OAuth rates (S14, S15), the access and refresh token lifetimes (S16, S17), the four retention windows (S19 to S22), the `from_settings` mapping of the lock window (S23), and two of the four password validators (S26 minimum length, S27 common passwords). The product's numbers (10 minutes, five tries, 3 dead codes, 60-minute lock, 5 mails an hour, 30-minute access token, 30-day privacy windows) can therefore change with no failing test.
- Impact: a typo or an "experiment" in `settings.py` or `.env.example` silently changes what protects sign-in (a code that lives an hour, 50 tries, no mail limit) or how long personal data is kept (the Privacy Policy states the windows). A code review is the only guard.
- Recommended fix: add `tests/config/test_auth_settings.py` in the style of `tests/config/test_credits_settings.py`: assert the defaults of every `AUTH_*`/`JWT_*`/`PENDING_SIGNUP_HOURS`/`SIGNUP_TICKET_MINUTES`/retention setting and of `DEFAULT_THROTTLE_RATES` for the nine sign-in scopes, one test per password validator with a password only that validator refuses (S26, S27), and one test that `VerificationSettings.from_settings()` maps each setting to the right field (swap detection: S23). Fail-without: re-run `docs/audit/2026-11-21/B2d/mutation-runner-settings.py`, which must then report 0 survivors.
- Fix size: S
- Related: AU-01 to AU-04, AU-10, AU-11, RT-01; B2d-010

### B2d-004 — A malformed `X-Forwarded-For` makes register, resend, forgot, unverified login and sign-up confirmation answer 500
- Severity: Low
- Confidence: Confirmed
- Category: correctness (error handling)
- Where: `backend/accounts/views.py:69-72` (`_PublicAuthView.client_address`) passing the value to `CodeIssuer.issue(... ip=)` (`verification/issuer.py:69`, `requested_ip`) and `SignupRecords.record` (`abuse/records.py`, `ip`), both `GenericIPAddressField`
- Evidence: `POST /api/auth/register` with `X-Forwarded-For: not-an-ip` (and `TRUSTED_PROXY_COUNT=1`) ends in `ValueError: 'not-an-ip' does not appear to be an IPv4 or IPv6 address` → HTTP 500; the same for `POST /auth/login` of an unverified account (403 expected) and for the first call that writes a `VerificationCode`. `verify` with a wrong code still answers 400 because `AuthEvents.record` swallows its own failures; with the right code it reaches `SignupRecords.record(... ip)` and fails the same way (read from the code, not run). Scratch probe: `docs/audit/2026-11-21/B2d/probe-xff.py` (output: `XFF register 500`, `XFF login unverified 500`, `XFF verify 400`). `frontend/lib/client-address.ts` forwards the entry unchecked, and the product's own documented limitation is that with nothing in front of Next a client chooses its address.
- Impact: any client can make its own requests 500, and a scanner sending junk headers fills the error log (and any 5xx alert) with noise. It does not let anyone else's request fail. Behind an edge that overwrites the header it cannot happen.
- Recommended fix: make `client_address` return `None` unless `ipaddress.ip_address(value)` parses (and use the same check where the throttles take the ident); test: register with a garbage header answers 202 and stores no IP.
- Fix size: S
- Related: `core.E002`, api.md "client address"; B3a

### B2d-005 — Three dead codes spread over more than an hour still lock the email: the strike window slides
- Severity: Low
- Confidence: Confirmed
- Category: spec-mismatch
- Where: `backend/accounts/verification/locks.py:26-39` (`EmailLocks.strike`)
- Evidence:
  ```python
  if lock.updated_at < now - config.lock_window:   # forget the old strikes
      lock.strikes = 0
  lock.strikes += 1
  lock.updated_at = now                            # ...and move the window to now
  ```
  The window is measured from the *previous strike*, not the first. Strikes at 0, 50 and 100 minutes give three strikes, so the email locks. Rule (AU-02, data-model.md): "three dead codes within an hour". Proof (fails on baseline): `proof-tests.py::test_three_dead_codes_over_100_minutes_do_not_lock_within_an_hour_rule`.
- Impact: a person who fails a code now and then (three dead codes over two hours) is locked out for an hour. Small; the stricter side of the rule.
- Recommended fix: add a `window_started_at` (or keep the first strike's time in `updated_at` and a separate `last_strike_at`) so strikes older than the window from the *first* of them are forgotten; migration plus a test with strikes at 0/50/100 minutes (no lock) and 0/20/40 (lock). Or change the documented rule to "three dead codes, each within an hour of the last", which is what the code does.
- Fix size: S
- Related: AU-02; M05 and M04 in the appendix

### B2d-006 — `POST /auth/login` with a JSON body that is not an object answers 500
- Severity: Low
- Confidence: Confirmed
- Category: correctness (error handling)
- Where: `backend/accounts/throttling.py:19-26` (`LoginAccountThrottle.get_cache_key`)
- Evidence: `request.data.get("email")` is called when the body parses to a list, string or number: `AttributeError: 'list' object has no attribute 'get'` → 500 (bodies `[]`, `["a"]`, `"x"`, `5`). The other five code endpoints answer 400 for the same bodies (probe output in `B2d/probe-bodies.py`). Proof (fails on baseline): `proof-tests.py::test_login_with_a_non_object_json_body_is_a_400_not_a_500`. The roadmap's known test gap "`accounts/throttling.py` login with no usable email" is this branch.
- Impact: unauthenticated 500s and log noise; no data effect.
- Recommended fix: `email = request.data.get("email") if isinstance(request.data, Mapping) else None`; test the four bodies.
- Fix size: S
- Related: roadmap "Test gaps left" (throttling)

### B2d-007 — With the cache server down every throttled auth endpoint answers 500 (no degrade)
- Severity: Low
- Confidence: Confirmed (a cache that raises `ConnectionError`, as `RedisCache` does)
- Category: design (failure path)
- Where: DRF's `SimpleRateThrottle.allow_request` (`self.cache.get`) used by `AuthRateThrottle`, `LoginAccountThrottle` and the five `Code*Throttle`s; `config/settings.py:160-166` (Redis cache in production)
- Evidence: with `CACHES` pointing at a cache whose methods raise `ConnectionError`, `POST /api/auth/login` answers 500 (`proof-tests.py::test_login_still_answers_when_the_cache_server_is_down`). Register, verify, resend, forgot, reset, refresh and the three OAuth views have the same throttles. `GET /auth/me`, `/profile` and `/auth/csrf` (no throttle) still work.
- Impact: a Redis restart (which also stops Celery and so mail) turns sign-in into an error page instead of a clear "try again soon". Already-signed-in learners are unaffected for the life of their access token. Acceptable for a one-box deployment; worth a decision.
- Recommended fix: either accept it and have the handler answer `503 {code: "service_unavailable"}` for cache errors on the auth views (so the screen can say "we are fixing something, try again in a minute"), or fail open for the per-address throttles only. Test with the `DeadCache` of the proof.
- Fix size: M
- Related: B1d-001 (same outage, mail side); `GET /api/health`

### B2d-008 — Two tabs refreshing at the same moment can sign the learner out everywhere
- Severity: Low
- Confidence: Likely (the failing response and its cookie clearing are proven; the race window is small)
- Category: correctness (concurrency)
- Where: `backend/accounts/views.py:522-560` (`RefreshView`); `frontend/lib/api.ts:49,103-116` (one in-tab promise, no cross-tab lock)
- Evidence: a second refresh with the already-rotated token answers `401 session_expired` and `AuthCookies().clear(response)` deletes `lc_access`, `lc_refresh`, `lc_session` and `lc_onboarded` (`proof-tests.py::test_a_second_tab_refreshing_with_the_old_token_does_not_clear_the_new_cookies` prints `SECOND 401 {'lc_access': ('', 0), 'lc_session': ('', 0), 'lc_onboarded': ('', 0), 'lc_refresh': ('', 0)}`). The browser shares one cookie jar, so if the failing response lands after the winning one it deletes the new cookies.
- Impact: with two tabs open and both requests in flight at the 30-minute expiry, the learner lands on the sign-in page. Rare per expiry; real with many tabs.
- Recommended fix: either give the old refresh token a short grace (accept a just-rotated token for ~10 seconds, returning the same new pair), or use `navigator.locks.request("socra-refresh", ...)` in `ApiClient.refreshSession` and re-read the cookies; and do not clear the cookies on a 401 caused by a *blacklisted-just-now* token. Test: two concurrent refreshes with one cookie both end signed in.
- Fix size: M
- Related: AU-10

### B2d-009 — Time zone validation: an over-long value is a 400 on register, and system-only names such as `localtime` are accepted
- Severity: Low
- Confidence: Confirmed
- Category: spec-mismatch / correctness
- Where: `backend/accounts/serializers.py:37-46` (`RegisterSerializer.timezone`, `max_length=64`); `backend/accounts/timezones.py:38-44` (`TimeZoneNames.is_valid`)
- Evidence: the field's help text and api.md say "a blank or unknown name is ignored (never an error)". A value of 80 characters, or `null`, is `400 fields.timezone` (`proof-tests.py::test_register_with_an_over_long_timezone_is_not_an_error`). `is_valid` is `name in zoneinfo.available_timezones()` of the host: it accepts `localtime`, `Factory`, `EST5EDT`; `localtime` is the *server's* local zone, so a learner who sets it gets a day boundary that depends on the machine the backend runs on (UTC in the container).
- Impact: a client that sends a bad value cannot register (the browser sends `Intl` names, so real use is unaffected). The `localtime` case is a self-inflicted wrong day for one learner and a trap on a host whose `/etc/localtime` is not UTC.
- Recommended fix: make `timezone` `required=False, allow_blank=True, allow_null=True` with no `max_length`, and truncate or ignore in `signup_request`; in `is_valid` reject the two names (`localtime`, `Factory`) explicitly. Tests for both.
- Fix size: S
- Related: GR-04

### B2d-010 — Boundaries and branches no test reaches: code expiry instant, lock end instant, the weak-password limit, and eight branches in auth code
- Severity: Low
- Confidence: Confirmed (mutations M02, M04, M31 survive; coverage lines)
- Category: test-gap
- Where: `verification/checker.py:42` (`expires_at__gt=now`); `verification/locks.py:24` (`until > now`); `views.py` `ResetPasswordView` (weak password before the limit); uncovered branches below
- Evidence: M02 (`__gte`) and M04 (`>=`) survive the whole `tests/accounts` run; `test_a_code_works_right_up_to_its_last_minute` stops at 9:59. M31 (limits enforced before the password check) survives, also against the whole `tests/accounts` suite: nothing asserts that a weak password spends no check-limit, which api.md states ("spent only by a request that passed validation"). Uncovered branches in auth code (coverage `term-missing`): `verification/signup.py:124-125` (an account took the address after the code was consumed: returns `None`, the code is spent, the pending row stays), `identity/signin.py:141-142,163-164` (malformed provider email; a lost race on the unique rules), `views.py:494` (the last step answered `sign_in_failed`), `views.py:570-571` (sign-out with a dead refresh token), `mail/tasks.py:41,106` (the real Celery hand-off and the retry), `identity/google.py:141,145-147` (the production client and shared key set), `abuse/captcha.py:74,96-97` (no secret; body not an object), `redirect.py:27-28,30` (see B2d-001), `throttling.py:25,37-38,53`.
- Impact: these are exactly the places where an off-by-one or a lost race would sit; none would be noticed.
- Recommended fix: add the three boundary tests (a code at exactly `expires_at` fails; a lock at exactly `locked_until` is open; a weak reset password leaves the check budget untouched) and one test for each uncovered branch above. B1d-012, B1d-021, B1d-027 already ask for the Google production path, the Celery retry and a public `_resolve`.
- Fix size: M
- Related: B1d-021, B1d-027; B2d-001, B2d-003

### B2d-011 — A login-code resend needs no proof, so anyone can cancel an unverified learner's live code and trigger a mail
- Severity: Low
- Confidence: Likely (read from the code; documented behaviour)
- Category: design (decision to revisit)
- Where: `backend/accounts/views.py:221-232` (`VerifyResendView` with `purpose: "login"`), `verification/login.py:42-49` (`LoginVerification.resend`)
- Evidence: `signup` resends need the `lc_signup` ticket "so a stranger cannot cancel someone's live code" (T19); a `login` resend needs only the email and, for an active unverified account, issues a new code, which cancels the old one. api.md says so ("a `login` resend sends only to an active unverified account").
- Impact: after `manage.py require_reverification` (a launch step) every legacy learner is an "unverified account". Anyone who knows an email can, once a minute (20 an hour per address), mail that learner a code and kill the one they were about to type. Annoyance only; no takeover (the code goes to the owner's inbox).
- Recommended fix: either bind the login resend to the browser that tried the password (a short-lived signed `lc_login` ticket set with the `403 verification_required`, the way `lc_signup` works), or accept it and say so in api.md. If kept, add a test that pins it.
- Fix size: M
- Related: SP D4/T19; launch checklist (`require_reverification`)

### B2d-012 — Outdated docs about accounts (fold into the one "outdated docs" finding)
- Severity: Low
- Confidence: Confirmed
- Category: spec-mismatch (docs)
- Where and what:
  - `docs/architecture/data-model.md:30` and `docs/reference/frontend.md:254` say `terms_version` is "2026-10-25"; the code is `User.TERMS_VERSION = "2026-11-07"` (`backend/accounts/models.py:85`), which matches the legal pages ("Last updated: 7 November 2026"). The brief's AU-13 row repeats the old date.
  - `docs/archive/signin-implementation-plan.md` §5.5 table says a closed or erased account gets "the same plain error as a wrong password"; the code answers `?error=account_closed` (`identity/signin.py:60`), and api.md documents `account_closed`. The behaviour is deliberate; the plan text is old.
  - The plan's D8 says disposable domains are "checked at sign-up and at code send"; the code checks at register only (see B2d-015).
- Impact: a reviewer or the lawyer reading the data model gets the wrong terms version.
- Recommended fix: update the three lines. Fix size: S
- Related: SETTLED AU-08/DOC-01 list; B2e owns the combined finding

### B2d-013 — B1d-001 reproduced: a broker outage turns register into a 500 with the sign-up half committed, and `forgot` tells known from unknown addresses
- Severity: Info (the finding stays B1d-001, Medium; this is its evidence)
- Confidence: Confirmed
- Category: correctness / security
- Where: `backend/accounts/mail/tasks.py:37-57` (`CeleryDispatch.__call__`, `MailQueue.send`)
- Evidence: with `MAIL_DISPATCH` set to a dispatch that raises kombu's `OperationalError` and a real commit (`@pytest.mark.django_db(transaction=True)`), `proof-tests.py` prints `STATUS 500 pending 1 mail rows ['queued']` for `POST /auth/register` (the `PendingSignup` is committed, the `OutboundMail` row stays `queued`) and `KNOWN 500 UNKNOWN 202` for `POST /auth/password/forgot` with a known and an unknown address.
- Impact: as B1d-001: a 500 for a sign-up that half happened, and an enumeration oracle during any broker outage. Reproduced, not new.
- Recommended fix: as B1d-001 (`robust=True`, mark the row `failed`); add the two assertions above as the fail-without test.
- Fix size: S
- Related: B1d-001

### B2d-014 — Dead code in `accounts` (inventory)
- Severity: Info
- Confidence: Confirmed (vulture at 60%, every hit checked by hand against `backend/`, `tests/`)
- Category: dead-code
- Where: see "Dead-code inventory" below: `SignupRecords.of`, `StaticJwks`, `FinishSerializer` (schema only), `ProfileOptionsSerializer`/`ChoiceSerializer` (schema only), the `create_approved` method is live (used by the console).
- Recommended fix: remove `SignupRecords.of` and `StaticJwks` (or use `SignupRecords.of` in `console/services/learner_verification.py:197`, which re-implements it); keep the rest. Fix size: S

### B2d-015 — The disposable-domain list is not applied to Google sign-up (decision to revisit)
- Severity: Info
- Confidence: Confirmed
- Category: design
- Where: `backend/accounts/identity/signin.py` (`_resolve`, `finish`), `verification/activation.py:create_from_identity`; the policy is only in `serializers.py:RegisterSerializer.validate_email`
- Evidence: a Google identity whose email domain is on the blocklist is accepted and gets the 30 credits. SP D8 and 5.2 name the policy for the email sign-up and for code sends, not for Google, so this follows the plan.
- Impact: free-credit farming through Google identities on a throwaway domain is not stopped by the list. Google's own account creation is the main barrier (I did not check how hard it is with a throwaway inbox); the per-address limit (`auth_oauth` 30/min) and the abuse board's counters are the other guards.
- Recommended fix: decide; if wanted, call `EmailPolicy().check()` in `OAuthSignIn._resolve` for `NEEDS_FINISH` only (an existing account is not affected), answering `sign_in_failed`, and count it as `disposable_refused`.
- Fix size: S
- Related: SP D8, D14

### B2d-016 — The Django admin login (`/admin/login/`) has no rate limit (pointer for B3a)
- Severity: Info
- Confidence: Likely (by construction: only the API views carry throttles; no lockout package is installed)
- Category: security
- Where: `backend/config/urls.py:10` (`path("admin/", admin.site.urls)`); `AuthRateThrottle`/`LoginAccountThrottle` apply to `/api/auth/login` only
- Impact: staff passwords can be guessed at the admin login without the 10-per-minute per-email limit. Staff are the only accounts with real power; staff two-factor is a known open item. The admin is reachable only where port 8000 is reachable.
- Recommended fix: B3a to decide (put `/admin/` behind the edge's allow-list, or add the per-email throttle to the admin login view). Fix size: S
- Related: roadmap "staff two-factor"

### B2d-017 — Environment independence of the accounts tests
- Severity: Info
- Confidence: Confirmed
- Category: test-gap (early warning 8)
- Where: `tests/accounts/**` run three ways
- Evidence: three runs of the whole `tests/accounts` (647 tests, 4 workers): (1) with the machine's `.env` loaded as `make test` does, which has a real Google client id and secret, `AUTH_PROVIDERS_ENABLED`, `MAIL_BACKEND` and `DJANGO_DEBUG` set (names checked, values never printed): 647 passed; (2) in a worktree whose `.env` holds only the database and Redis credentials, so every accounts variable is at its code default: 647 passed in 21.95 s; (3) the same with fake provider keys present and a production-like environment (`MAIL_BACKEND=brevo`, `BREVO_API_KEY`, `GOOGLE_OAUTH_CLIENT_ID/SECRET`, `AUTH_PROVIDERS_ENABLED=google`, `TURNSTILE_*`, `DJANGO_DEBUG=false`, `AUTH_COOKIE_SECURE=true`, `TRUSTED_PROXY_COUNT=2`; all fake values, no network): 647 passed in 19.55 s. Removing `.env` altogether stops the run only because the `db-test` container was created with the `.env` database credentials (not an accounts problem). `pytest` loads the `langsmith` plugin (installed with langchain); it sends nothing unless `LANGSMITH_*` is set, and none was.
- Impact: the accounts tests do not depend on which provider, mail backend or debug flag the machine has; the PR #3 class of failure (27 tests that passed only with real keys) is not present in this slice.
- Recommended fix: none. Add run (3) to CI as a cheap guard if wanted.
- Fix size: –

## What's good

Keep these when fixing:

- Every code try is counted with `UPDATE ... WHERE attempts < max` before the comparison; the thread tests prove five simultaneous guesses spend five tries.
- The `lc_signup` ticket binding (the victim's code with a dead ticket, the attacker's ticket without the code) is pinned by tests that fail when the ticket check is removed (M06) and the check also covers the "no ticket" case.
- `LinkPolicy` is a pure class with a table test for each of its eight outcomes; the "only code/google/microsoft count as proved" set is itself pinned (M14).
- `AccountActivation` is the only sender of `account_ready`; it announces after commit and logs a failing receiver instead of undoing the account.
- Erasure is checked against the models: `UserDataMap` fails a test when a relation to `User` is not listed.
- Mail never carries a link and the code is never in the subject; `OutboundMail` stores no body outside the throwaway outbox.
- Every endpoint's reply is the same for known and unknown addresses, byte for byte, including the cookie.
- The behaviour tests catch 34 of 38 mutations of the code (3 survivors, see B2d-010, and 1 equivalent mutant) and every mutation of an authorisation rule (linking, staff, closed, nonce, state, CSRF, httpOnly, session revocation).

## Dead-code inventory

`uvx`-style `vulture backend/accounts --min-confidence 80` (run through `uv run --with vulture`) lists 5 hits, all framework false positives (the unused parameters `req` in `authentication.py:35`, `app_configs` in `identity/checks.py:84` and `mail/checks.py:97,102`, `auto_schema` in `schema.py:13`). At 60% there are 239 lines, almost all framework attributes (the `throttle_*`, `permission_classes`, `Meta`, signal receivers and registry decorators); the confirmed-dead ones are:

| Item | Where | Evidence | Recommendation |
|---|---|---|---|
| `SignupRecords.of` | `abuse/records.py:22` | referenced only in `tests/accounts/abuse/test_counters_and_events.py:158-159`; the console panel reads `SignupRecord.objects.filter(user=user).first()` itself (`console/services/learner_verification.py:197`) | use it there, or delete it and its test |
| `StaticJwks` | `identity/tokens.py:31-40` | used only by tests (`tests/accounts/identity/test_tokens.py`, `support/oidc.py`) | move to `tests/support/` |
| `FinishSerializer` | `serializers.py:111-119` | used only for the OpenAPI schema; the view validates by hand (B1d-003) | keep until B1d-003 is fixed, then use it for real |
| `ProfileOptionsSerializer`, `ChoiceSerializer` | `serializers.py:202-213` | schema documentation only ("the view builds the payload itself") | keep (documented) |
| `AccountActivation.create_approved` | `verification/activation.py:47` | vulture says unused; **live**: `console/services/signups.py:132` | keep (covered by `tests/console/test_signups.py`, which passes) |

Other groups checked and **clean**: URL routes (all 18 `accounts` routes are called by `frontend/lib` or the e2e support code except the dev outbox, which only e2e calls, by design); settings and flags (every `AUTH_*`, `MAIL_*`, `OAUTH_*`, `*_RETENTION_DAYS`, `CAPTCHA_VERIFIER`, `TURNSTILE_*` setting is read); Celery tasks (`accounts.send_mail` is queued by `MailQueue`, `accounts.purge` is on beat); management commands (`refresh_disposable_domains`, `require_reverification` are on the launch checklist and tested); models (every model of the app has readers: `AuthSettings` by the console and `CaptchaGate`, `ExternalIdentity` by linking and erasure). `grep -rn "TODO\|FIXME\|XXX\|HACK" backend/accounts tests/accounts` finds none. `manage.py makemigrations --check --dry-run`: "No changes detected". Migration 0006 is reversible (its data function reverses as a no-op and the columns drop); 0002's trimming of notes over 2,000 characters cannot be reversed (acceptable, the limit is now enforced).

## Coverage summary

`pytest /tests/accounts -n 4 --cov=accounts --cov-branch` (4 workers, `db-test`): **647 passed in 20.6 s**; `accounts` total **97%** (2,655 statements, 69 missed, 346 branches, 13 partial). Raw output: `docs/audit/2026-11-21/B2d/pytest-accounts-cov.txt`. The uncovered lines in money/auth/erasure code are listed in B2d-010; the rest are `__str__` methods, the stand-in provider's error paths (`identity/fake.py:58-59,69-70`), the `create_approved` branch (covered by the console tests, which I ran: `tests/console/test_signups.py`, `test_learner_verification.py`, `test_abuse_board.py` and `tests/credits/test_signup_grant.py`, `test_account_erasure*.py`, `tests/console/test_learner_erasure.py` all pass), and migration helpers. The whole backend suite and the minimal-environment run are slice e's.

## Appendix A — mutation results (what would break a test)

Method: a throwaway worktree of the baseline (`../socra-proof-b2d`, removed afterwards), one mutation at a time, the tests of the unit run, the file restored. Runners and raw outputs in `docs/audit/2026-11-21/B2d/`: `mutation-runner-code.py`, `mutation-runner-settings.py`, `mutation-code-part1.out` (M01 to M09, the first runner, killed and restarted to speed up), `mutation-code-and-settings.out` (M10 to M38, then S01 to S27). M31 was re-run against the whole `tests/accounts` suite and survives there too.

**Table A1: mutations of the code (38 run; M01-M09 against all of `tests/accounts`, M10-M38 against the tests of the unit)**

| Mutation | Result | First failing test |
|---|---|---|
| M01 sixth try allowed (attempts lte) | CAUGHT | verification/test_locks_issuer_checker.py::test_the_try_is_counted_before_the_code_is_compared |
| M02 code valid at its expiry instant | SURVIVED |  |
| M03 lock needs a 4th strike | CAUGHT | verification/test_locks_issuer_checker.py::test_three_dead_codes_lock_the_email_and_the_lock_ends |
| M04 lock lasts to its expiry instant | SURVIVED |  |
| M05 strike window doubled | CAUGHT | verification/test_locks_issuer_checker.py::test_two_dead_codes_do_not_lock_and_old_strikes_are_forgotten |
| M06 signup ticket not matched to the row | CAUGHT | test_views_verify.py::test_an_attacker_who_re_registers_the_victims_address_cannot_plant_their_password |
| M07 legacy counts as proved | CAUGHT | test_views_oauth.py::test_an_account_nobody_proved_is_taken_over_its_old_password_and_old_sessions_fail[legacy |
| M08 staff may be linked | CAUGHT | test_views_oauth.py::test_no_takeover_notice_for_a_new_person_a_link_or_a_refusal |
| M09 closed account may sign in | CAUGHT | test_views_oauth.py::test_a_closed_account_is_refused - AssertionError... |
| M10 other-identity refusal off | CAUGHT | ::test_an_address_already_linked_to_a_different_google_person_is_not_merged |
| M11 unverified provider email accepted | CAUGHT | ::test_an_unverified_google_email_is_refused_and_changes_nothing - Ass... |
| M12 tz change allowed at the lock end instant | CAUGHT | ::TestProfileTimezone::test_a_change_after_the_30_days_works_and_locks_again |
| M13 tz lock is 29 days | CAUGHT | ::TestProfileTimezone::test_a_second_value_right_after_the_first_is_allowed_and_starts_the_lock |
| M14 legacy in PROVED_BY_OWNER | CAUGHT | ::test_only_code_google_and_microsoft_count_as_proved_by_the_owner - a... |
| M15 accept_terms not required (register) | CAUGHT | ::test_register_needs_the_terms_confirmed_and_keeps_nothing_without_it[consent1] |
| M16 revoke_all revokes nothing | CAUGHT | ::test_every_older_refresh_token_is_refused_after_a_reset_and_the_new_session_renews |
| M17 reset does not revoke sessions | CAUGHT | ::test_every_older_refresh_token_is_refused_after_a_reset_and_the_new_session_renews |
| M18 take-over does not revoke sessions | CAUGHT | ::test_an_account_nobody_proved_is_taken_over_its_old_password_and_old_sessions_fail[] |
| M19 id-token nonce not checked | CAUGHT | ::test_a_wrong_nonce_is_refused - Failed: DID NOT RAISE InvalidIdToken |
| M20 new code does not cancel the old | CAUGHT | test_locks_issuer_checker.py::test_a_new_code_cancels_the_old_one_for_the_same_purpose_and_email_only |
| M21 csrf not enforced on auth endpoints | CAUGHT | ::test_auth_endpoints_require_csrf_token - assert 200 == 403 |
| M22 cookies not httpOnly | CAUGHT | ::test_register_starts_a_signup_and_makes_no_account_session_or_credits |
| M23 oauth state not compared | CAUGHT | ::test_a_wrong_missing_or_replayed_state_is_state_mismatch_and_the_cookie_is_cleared |
| M24 plus-tag kept for non-gmail | CAUGHT | ::test_an_alias_of_an_existing_account_is_the_known_case - assert (202... |
| M25 reset skips password rules | CAUGHT | ::test_a_weak_password_is_refused_with_field_errors_and_spends_no_try |
| M26 finish does not need terms | CAUGHT | ::test_the_last_step_needs_the_terms_and_a_name_and_creates_nothing_without_them |
| M27 google 'True' string accepted | CAUGHT | ::test_anything_else_is_not_google_calling_the_email_verified[string True] |
| M28 purge keeps expired pending | CAUGHT | ::test_a_sign_up_that_never_got_its_code_goes_with_its_codes_and_a_live_one_stays |
| M29 oauth next not sanitised | CAUGHT | ::test_an_off_site_next_is_dropped_at_the_start_so_no_redirect_leaves_the_site[//evil.com] |
| M30 verify needs no signup ticket | SURVIVED (equivalent mutant: `_live_pending` filters `pk=None` to nothing) |  |
| M31 weak-password spends no try (order swapped: check limits first) | SURVIVED |  |
| M32 account_ready sent twice | CAUGHT | ERROR    django.dispatch:dispatcher.py:264 Error calling test_a_receiver_that_makes_the_database_fail_inside_t |
| M33 refused staff linked on subject path (REFUSE_STAFF only after) | CAUGHT | test_linking.py::test_a_link_to_a_closed_erased_or_staff_account_is_refused[flags0-LinkDecision.REFUSE_CLOSED] |
| M34 signed-up timezone ignored | CAUGHT | ::TestRegistrationZone::test_the_browsers_zone_is_stored_without_starting_the_lock |
| M35 erasure leaves email locks | CAUGHT | ::TestWhatIsErased::test_the_sign_in_records_of_the_account_are_deleted_and_other_peoples_stay |
| M36 erasure leaves identities | CAUGHT | ::TestWhatIsErased::test_the_sign_in_records_of_the_account_are_deleted_and_other_peoples_stay |
| M37 erasure leaves mail log | CAUGHT | ::TestWhatIsErased::test_the_mail_sent_to_the_learner_is_deleted_and_other_mail_stays |
| M38 erasure leaves pending sign-up | CAUGHT | ::TestWhatIsErased::test_the_sign_in_records_of_the_account_are_deleted_and_other_peoples_stay |

**Table A2: mutations of the settings defaults (27 run, against `tests/accounts` and `tests/config`)**

| Mutation | Result | First failing test |
|---|---|---|
| S01 code lives 60 min | SURVIVED |  |
| S02 50 tries per code | CAUGHT | test_views_reset.py::test_five_wrong_tries_kill_the_code_even_for_the_right_one |
| S03 lock after 30 dead codes | SURVIVED |  |
| S04 lock window 600 min | SURVIVED |  |
| S05 pending sign-up lives 240 h | SURVIVED |  |
| S06 ticket lives 240 h | CAUGHT | test_views.py::test_register_starts_a_signup_and_makes_no_account_session_or_credits |
| S07 send per email 500/h | SURVIVED |  |
| S08 send per address 2000/h | SURVIVED |  |
| S09 cooldown 100/min | CAUGHT | test_views_reset.py::test_the_cooldown_refuses_a_second_forgot_within_a_minute_with_retry_after |
| S10 check per email 1500/h | SURVIVED |  |
| S11 check per address 6000/h | SURVIVED |  |
| S12 auth per address 2000/min | SURVIVED |  |
| S13 login per email 1000/min | SURVIVED |  |
| S14 refresh 6000/min | SURVIVED |  |
| S15 oauth 3000/min | SURVIVED |  |
| S16 access token 300 min | SURVIVED |  |
| S17 refresh token 70 days | SURVIVED |  |
| S18 code has 4 digits | CAUGHT | test_views.py::test_the_consent_is_not_part_of_what_the_api_says_about_a_person |
| S19 mail log kept 300 days | SURVIVED |  |
| S20 signup records kept 300 days | SURVIVED |  |
| S21 auth events kept 300 days | SURVIVED |  |
| S22 spent codes kept 70 days | SURVIVED |  |
| S23 lock window mapped from code ttl | SURVIVED |  |
| S24 ticket ttl mapped from pending hours | CAUGHT | test_views.py::test_register_starts_a_signup_and_makes_no_account_session_or_credits |
| S25 oauth state 100 min | CAUGHT | test_views_oauth.py::test_start_redirects_with_the_signed_httponly_cookie_scoped_to_the_sign_in_path |
| S26 min password length validator dropped | SURVIVED |  |
| S27 common password validator dropped | SURVIVED |  |

## Coverage ledger

| Unit | Status |
|---|---|
| `accounts/models.py` (User, UserManager, Profile, AuthSettings, OutboundMail, PendingSignup, VerificationCode, EmailLock, SignupRecord, ExternalIdentity, AuthEvent) | reviewed |
| `accounts/views.py` (all 18 view classes, 18 routes), `urls.py`, `serializers.py`, `throttling.py`, `authentication.py`, `cookies.py`, `tokens.py`, `redirect.py`, `options.py`, `schema.py`, `signals.py`, `apps.py`, `timezones.py`, `clock.py`, `dblock.py`, `tasks.py`, `purge.py`, `admin.py` | reviewed |
| `accounts/verification/*` (issuer, checker, locks, hasher, ticket, config, signup, login, reset, activation) | reviewed |
| `accounts/identity/*` (provider, registry, google, fake, state, tokens, linking, links, signin, checks) | reviewed |
| `accounts/mail/*` (mailer, registry, tasks, templates, brevo, console, outbox, checks) | reviewed |
| `accounts/abuse/*` (captcha, counters, events, records) | reviewed |
| `accounts/emailrules/*` (canonical, policy, disposable, providers, snapshot) | reviewed |
| `accounts/management/commands/*` (`refresh_disposable_domains`, `require_reverification`) | reviewed |
| `accounts/migrations/0001`–`0010` | reviewed (0006 and 0002 in detail; the rest by reading) |
| `accounts/data/*.txt` | not reviewed (data; `school_allowlist.txt` 10 lines, blocklist 10,186 lines are covered by `test_disposable.py`/`test_snapshot.py`) |
| `credits/erasure.py` (`UserDataMap`, `AccountTraces`, `AccountErasure`), `credits/earning/signup.py`, `credits/signals.py` | reviewed for the account side (the ledger side is B2a) |
| `tests/accounts/**` (43 files), `tests/support/{mail,signup,oauth,oidc,threads}.py` | reviewed (all files listed by name; behaviour attacked by mutation) |
| Business rules AU-01 to AU-13, GR-01 (account side), GR-04, RT-01, RT-04, SP D4/D5/D6/D9/D10/D11/D12/D15/D17, T19, T20 | reviewed, see the table |
| Frontend files read only for B2d-001/008 (`safe-redirect.ts`, `route-guard.ts`, `proxy.ts`, `client-address.ts`, `api.ts`, `auth-form.ts`) | partial (read for the finding, not reviewed; F2/F3 own them) |
| The stack, a browser, live Google/Brevo/Turnstile | not reviewed (mock mode, tests only; e2e `signin.spec.ts` not run) |

## Commands run

All through the project's compose file, on `db-test` (no secret printed):

- `docker compose up -d --wait db-test`
- `docker compose run --rm --no-deps -e POSTGRES_HOST=db-test backend sh -c "uv run --no-sync --with pytest-cov pytest -c pyproject.toml /tests/accounts -n 4 --dist worksteal --cov=accounts --cov-branch --cov-report=term-missing -p no:cacheprovider"`
- `python manage.py makemigrations --check --dry-run`; `uv run --no-sync --with vulture vulture accounts --min-confidence 80` and `60`
- `pytest` of `tests/credits/test_account_erasure*.py`, `tests/console/test_learner_erasure.py`, `test_signups.py`, `test_learner_verification.py`, `test_abuse_board.py`, `tests/credits/test_signup_grant.py` (a separate database name so as not to clash with the mutation runs)
- `git worktree add ../socra-proof-b2d audit-baseline-2026-11-21`; proof tests and the two mutation runners inside it (`python /scratch/mutate.py`, `python /scratch/mutate_settings.py`, `--reuse-db`); the worktree was removed afterwards (`git worktree remove --force`)
- the proof tests (14, all fail on the baseline as intended; output in `B2d/proof-run.txt`; sources `B2d/proof-tests.py`, `B2d/proof-support-b2d_probe.py`); the scratch probes `B2d/probe-xff.py`, `B2d/probe-bodies.py`, `B2d/probe-admin-add.py` (the admin add-user form works; the probe was only a check)
- three environment runs of `tests/accounts` (see B2d-017), with a worktree `.env` cut to the database credentials and with fake provider keys passed by `-e`
- read-only probes: `RedirectPolicy.safe_next` over a list of inputs (container python), `RouteGuard.redirectFor` + `new URL` (bun, in `frontend/`, no files written), `zoneinfo.available_timezones()` checks, grep of the repo for dead code, schedules and settings names
- `grep -c` on `.env` for the *names* of tracing variables only (0); no value was printed
