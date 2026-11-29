# B3a — Backend security: authentication, sessions, sign-in, Google, codes, mail, abuse, proxy/address

## 1. Header

- **Stage:** B3 (backend security), slice a (`00-scope-map.md` §4.2 row B3a)
- **Agent:** B3 backend-security reviewer (general-purpose agent), model claude-opus-5-5
- **Baseline:** tag `audit-baseline-2026-11-21` = `c56dc680c3c238d948894a63bb2b21cc09182bcb`. `git diff --stat audit-baseline-2026-11-21 HEAD` and `git diff --stat audit-baseline-2026-11-21 -- backend frontend tests` are both empty.
- **Date:** 2026-11-25 · **Mode:** mock. I owned the stack: `make audit-up MODE=mock AUDIT_RUN=2026-11-21` (project `socra-audit`, its own containers, volumes and ports, Redis and Postgres not published, so no clash with the host's Redis on 6379), stopped and removed at the end with `make audit-down`.
- **Live tokens / spend:** 0 / $0.00. No `LLM_TRACING`, `LANGSMITH_*` or `LANGFUSE_*` is set in `.env` (counted by name: 0) or by the audit compose files; the stack's model keys are blanked by `docker-compose.audit-mock.yml`; no request left 127.0.0.1 except the web searches for advisories (package names only).
- **Probes:** `docs/audit/2026-11-21/B3a/` (`probe_lib.py`, `p1`–`p13` scripts, and a `.out` file per probe). Every probe talks to `127.0.0.1:7200` (Next, what a browser reaches) or `127.0.0.1:7210` (Django directly). Only synthetic `audit-*@example.test` addresses and the seeded personas were used; the persona password is read from `personas.local` into memory and never printed; cookie values are redacted in every output. Four synthetic unverified accounts were made in the audit database with random passwords nobody saw (`audit-b3a-unverified`, `-legacy`, `-takeover@example.test`); everything went with `make audit-down -v`.

## 2. Summary

The sign-in code is careful where it was designed to be: every code try is counted in the database before the compare (20 parallel guesses spend exactly 5), the sign-up ticket binds a code to the browser that registered, replies and cookies are byte-identical for known and unknown addresses, the ID-token check is complete (alg allow-list, `iss`, `aud`, `exp`, nonce, PKCE S256), state uses `compare_digest`, cookies are httpOnly/Lax with refresh scoped to `/api/auth`, CSRF is enforced on every cookie-authenticated and public auth POST, refresh tokens rotate with blacklist, and mail carries no user text (no injection). What fails is everything that counts **across** requests:

- **Credit farming (B3a-001, High, Confirmed):** 25 verified accounts × 30 credits in one run from one machine, by rotating IPv6 addresses through the real proxy. Per-address limits key on the exact address string, the canonical email does not group a catch-all domain, Turnstile is off at launch.
- **The template `SECRET_KEY` (B3a-002, High, Confirmed):** B2e-004 deepened. With the `.env.example` value a forged HS256 token is a staff session (`/api/console/overview` 200); `lc_finish` can be forged the same way for any learner.
- **Code guessing (B3a-003, Medium):** about 15 guesses an hour per account for ever, no daily cap; for unverified accounts a login code alone is a session and can be requested without the password; staff are included.
- **Enumeration (B3a-004, Medium):** `forgot` is 37 ms for a known address and 17 ms for an unknown one; 36 of 40 single samples classified right.
- **Open redirect, backend side (B3a-005, Medium):** `/%2e%2e//evil.com` passes the backend's `safe_next` and the full Google sign-in chain ends on evil.com; the fix proposed in B2d-001/F3-001 would not catch it in the backend.
- Targeted lock-out of a named person (B3a-006), the unthrottled admin login (B3a-007), Django one security release behind (B3a-008), and smaller session issues (B3a-009 to -012).

**Counts:** Critical 0 · High 2 · Medium 6 · Low 4 · Info 6 (18 findings). **Critical/High IDs:** B3a-001, B3a-002.

## 3. Endpoint matrix

All routes of `backend/accounts/urls.py` and `backend/config/urls.py` (the admin login and the schema views). "Public CSRF" = `_PublicAuthView.initial` runs `CookieJWTAuthentication.enforce_csrf` even with no session (verified live: login without `X-CSRFToken` → `403`). "Ownership" = how the object is scoped. Throttle rates are the defaults in `settings.py` (unchanged on the audit stack). Probe results are in `B3a/p*.out`.

| Method | Path | View | Auth | Permission | Throttle | CSRF | Ownership / binding | Input limits | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| GET | `/api/auth/csrf` | `CsrfView` | none | AllowAny | none | n/a (sets `csrftoken`) | — | — | OK |
| POST | `/api/auth/register` | `RegisterView` | none | AllowAny | `auth` 20/min/addr; `CodeLimits.SEND` (1/min, 5/h per canonical email; 20/h per addr); Turnstile when on | public CSRF | pending row by canonical email; `lc_signup` ticket = signed row id | `EmailField`, disposable list, name 150, Django password validators, tz 64 | **B3a-001**, B3a-012; replies identical (p2) |
| POST | `/api/auth/verify` | `VerifyView` | none | AllowAny | `auth`; `CodeLimits.CHECK` (15/h/email, 60/h/addr) | public CSRF | signup: ticket must name the live pending row of that email; login: any unverified active account by email | code ≤ 32, email | **B3a-003**, **B3a-006** |
| POST | `/api/auth/verify/resend` | `VerifyResendView` | none | AllowAny | `auth`; `SEND`; Turnstile when on | public CSRF | signup: ticket; **login: none (email only)** | email, purpose choice | **B3a-003** (B2d-011), B3a-006 |
| POST | `/api/auth/password/forgot` | `ForgotPasswordView` | none | AllowAny | `auth`; `SEND`; Turnstile when on | public CSRF | active account by canonical email | email | **B3a-004**, B3a-006 |
| POST | `/api/auth/password/reset` | `ResetPasswordView` | none | AllowAny | `auth`; `CHECK` | public CSRF | active account by canonical email, any role incl. staff | code ≤ 32, validators before the limit | **B3a-003**, B3a-017; old refresh tokens revoked (p8) |
| POST | `/api/auth/login` | `LoginView` | none | AllowAny | `auth` 20/min/addr + `auth_account` 10/min/canonical email; `SEND` only when a code is mailed | public CSRF | `authenticate` (canonical lookup, dummy hash for unknown) | email, password unbounded (PBKDF2 pre-hashes long keys) | OK: timing equal (p2), limit held under 40 parallel (p3); B2d-006 (list body 500) |
| GET | `/api/auth/providers` | `ProvidersView` | none | AllowAny | `public_pages` 60/min | n/a | — | — | OK |
| GET | `/api/auth/captcha` | `CaptchaConfigView` | none | AllowAny | `public_pages` | n/a | — | — | OK (site key only) |
| GET | `/api/auth/oauth/finish` | `OAuthFinishView.get` | none | AllowAny | `auth_oauth` 30/min/addr | safe method | `lc_finish` signed, 15 min | — | OK |
| POST | `/api/auth/oauth/finish` | `OAuthFinishView.post` | none | AllowAny | `auth_oauth` | public CSRF | `lc_finish` signed, **not single use** | name 150 (truncated), tz 64, `accept_terms is True` | **B3a-011** |
| GET | `/api/auth/oauth/<provider>/start` | `OAuthStartView` | none | AllowAny | `auth_oauth` | navigation (no CSRF by design) | issues `lc_oauth` (state, nonce, PKCE verifier, next) | `next` through `RedirectPolicy` | **B3a-005** |
| GET | `/api/auth/oauth/<provider>/callback` | `OAuthCallbackView` | none | AllowAny | `auth_oauth` | `state` vs signed `lc_oauth` (`compare_digest`); forged and cross-browser state refused (p7) | `LinkPolicy` (subject, then canonical email) | provider error ≤ 40 chars to the log | **B3a-005**, **B3a-010**, B3a-013; staff refused, `email_verified` false refused (p7) |
| POST | `/api/auth/refresh` | `RefreshView` | `lc_refresh` cookie (path `/api/auth`) | AllowAny | `auth_refresh` 60/min/addr | public CSRF | token's `user_id`, active users only | — | OK: rotation, replay `401` (p1); B2d-008 |
| POST | `/api/auth/logout` | `LogoutView` | refresh cookie | AllowAny | **none** | public CSRF (so no logout CSRF) | own refresh token blacklisted | — | **B3a-009** (access token lives on) |
| GET | `/api/auth/me` | `MeView` | `CookieJWTAuthentication` (Bearer or `lc_access`) | IsAuthenticated | none | cookie path enforces CSRF (safe method) | `request.user` | — | OK |
| GET | `/api/dev/outbox` | `DevOutboxView` | none | AllowAny | none | n/a | **none: any address's codes**, but `404` unless `DEBUG` + `MAIL_ALLOW_OUTBOX` + `MAIL_BACKEND=outbox` | email | OK by gating; B3a-016 |
| GET/PUT/PATCH | `/api/profile` | `ProfileView` | CookieJWT | IsAuthenticated | none (cheap) | enforced on the cookie path (p1: no header `403`, with header `200`; Bearer needs none) | `request.user.profile`; fields whitelisted (no `is_staff`, `email` read-only, no credit/plan field) | name 150, grade 100, field 150, notes 2000, tz 64 + IANA list, 30-day zone lock | OK (no mass assignment); text reaches prompts (B3g) |
| GET | `/api/profile/options` | `ProfileOptionsView` | none | AllowAny | none | n/a | — | — | OK (cached, public) |
| GET/POST | `/admin/login/` (and `/admin/*`) | Django admin | session | `is_staff` (+ model perms) | **none** | Django CSRF | — | — | **B3a-007**; not proxied by Next (`308`) |
| GET | `/api/schema`, `/api/docs`, `/api/redoc` | drf-spectacular | CookieJWT (optional) | AllowAny | none | n/a | — | — | B3a-014 (public map of 116 paths) |

## 4. Findings

### B3a-001 — One person on one machine can make unlimited verified accounts (30 credits each) from a catch-all domain: the per-address limit is the only brake and an IPv6 /64 or a forged `X-Forwarded-For` removes it
- Severity: High
- Confidence: Confirmed (local stack)
- Category: security (credit farming, owner's model spend)
- Where: `backend/accounts/throttling.py:57-58` (`_PerAddress.get_cache_key` keys on the exact address), DRF `BaseThrottle.get_ident`; `backend/accounts/emailrules/canonical.py` (canonical form only folds `+tag` and Gmail dots); `frontend/lib/client-address.ts` (the client's own `X-Forwarded-For` is kept when nothing is in front); `docs/archive/signin-implementation-plan.md:700,841` (R1)
- Attack narrative: the attacker owns a cheap domain with a catch-all mailbox (every `anything@their-domain` lands in one inbox; free at most mail hosts and DNS providers). A script registers `a1@`, `a2@`, … and reads each code from the one inbox. Each address is a distinct canonical email, is not disposable (the list only knows public throwaway services), and passes the per-email limits trivially. The only limit across addresses is per client address (20 code mails per hour, 20 registers per minute), and that limit counts the exact address string: from an IPv6 /64 (what every home and cloud connection gets) each request can come from its own /128, and with no edge proxy in front of Next a header the client writes is the address. Turnstile is off at launch (launch checklist) and the abuse board only shows counts.
- Evidence: `B3a/p4_farm.py` through the Next proxy, 25 sign-ups each from its own address in `2001:db8:b3a::/64`, codes read as a catch-all owner would:
  ```
  {'register 202': 25, 'verify 200': 25}
  accounts made: 25 credits each: Counter({'30': 25})
  control, one address (198.51.100.200), 22 registers: 20 x 202 then 429 (first run); 22 x 429 (second run)
  ```
  The same holds for the login limit (`B3a/p3_xff_and_race.out`): 25 logins with one `X-Forwarded-For` → `{401: 20, 429: 5}`; with a new one each → `{401: 25}`.
- Impact: 30 credits are 3 Quick-check lessons or 10 credits of self-rated lesson each: real model spend on the owner's keys (brief: about Rs 9 of model cost per lesson). One script on one connection makes hundreds of accounts an hour; nothing in the app ties them together. R1 in the sign-in plan accepted "a person with many real Gmail accounts" as a speed bump; a catch-all domain is not that (no per-account effort at all), and its listed mitigations (per-address limits, counters) do not hold for IPv6 or without an edge. The `X-Forwarded-For` half is the documented limitation (brief §6, `core.E002`); the IPv6 half is not documented anywhere and survives a correct edge.
- Recommended fix (in this order): (1) key every per-address throttle and `SignupRecord`/`AuthEvent` aggregation on the /64 for IPv6 (`ipaddress.ip_network(f"{ip}/64", strict=False)`) and the address for IPv4, in one `ClientAddress` class used by `_PerAddress`, `AuthRateThrottle` and `_PublicAuthView.client_address`; (2) a per-domain sign-up limit for domains that are not major providers or the school allow-list (for example 20 new accounts per domain per day, then `429` or staff approval through the existing sign-ups queue); (3) decide on R1 again with this case in it: either Turnstile on at launch, or the signup grant on the first completed lesson (the plan's own fallback). Tests: two IPv6 addresses in one /64 share a bucket; the 21st sign-up of a non-major domain in a day is refused. Fail-without: both fail on the baseline.
- Fix size: M
- Related: B3a-012 (XFF parsing), B2d-015 (Google sign-ups skip the disposable list), SP R1, D7, D8, D14; brief §6 "Forwarded header"

### B3a-002 — The template `DJANGO_SECRET_KEY` mints a staff session with no password (B2e-004 deepened: the auth view raises it to High)
- Severity: High (B2e-004 rated the check Medium; this is the consequence for auth, proven)
- Confidence: Confirmed (in-process against the audit database)
- Category: security / deploy
- Where: `.env.example:21` (`DJANGO_SECRET_KEY=change-me-to-a-long-random-string`), `backend/config/settings.py:27,378` (`SIMPLE_JWT["SIGNING_KEY"] = SECRET_KEY`), `backend/core/checks.py:20-34` (`core.E001` refuses only the built-in dev key); the same key signs `lc_oauth`, `lc_finish`, `lc_signup` (`django.core.signing`) and the media URLs
- Attack narrative: an operator copies `.env.example` to the server (the documented first step) and replaces the keys they know about. `DJANGO_SECRET_KEY` keeps the template value, which passes `check --deploy`; `.env.example` also sets `TRUSTED_PROXY_COUNT=1` explicitly, so `core.E002` passes too. Anyone who has read the repository signs `{"token_type":"access","user_id":<staff uuid>,"exp":...}` with HS256 and that key. The staff id is not even needed for learners: a forged `lc_finish` cookie (same key, salt in the source) holding `VerifiedIdentity(email=<victim>, email_verified=True)` signs in as any learner whose email was proved (`LINK_AND_SIGN_IN`).
- Evidence (`B3a` run, command in "Commands run"; the app process was started with the template key, the running stack's own key was never read):
  ```
  in-process app whose key is the .env.example placeholder; forged token, no password: 200 audit-staff@example.test is_staff True
  GET /api/console/overview with it: 200
  ```
- Impact: complete takeover of every account including staff (console: wallet adjust creates credits, erasure, every learner's data). Likelihood: moderate (the template line is the first thing in a new `.env`, and nothing at start-up refuses it: `core.E001` is a deploy check that only runs on `check --deploy`).
- Recommended fix: as B2e-004 (refuse any key starting `change-me`, `dev-`, `django-insecure-`, shorter than 50 characters or with few distinct characters) **and** make it a start-up error, not only a deploy check, whenever `DEBUG` is off (register it without `deploy=True`, so `manage.py bootstrap`, which runs the checks before uvicorn starts, refuses to start); put no usable value in `.env.example` (leave it empty so the dev default applies and E001 fires). Optionally give simplejwt its own `JWT_SIGNING_KEY` so the session key can be rotated without breaking signed media URLs. Tests in `tests/core/test_checks.py`: the template value and a 20-character key are errors with `DEBUG=False`. Fail-without: the placeholder test fails on the baseline.
- Fix size: S
- Related: B2e-004, brief early warning 4, For B4/D1

### B3a-003 — A 6-digit code can be guessed at about 15 tries per hour per account for ever, and for an unverified account a login code alone is a session (no password needed to ask for one)
- Severity: Medium
- Confidence: Confirmed (local stack; probability computed from the measured budget)
- Category: security (account takeover by online guessing)
- Where: `backend/accounts/verification/login.py:42-61` (`LoginVerification.resend`, `.confirm`), `views.py:207-232` (`VerifyResendView`, purpose `login`), `views.py:172-204` (`VerifyView`); the same budget for every account through `views.py:235-296` (`ForgotPasswordView` → `ResetPasswordView`); `verification/locks.py:26-39`; `throttling.py` (`CodeCheckEmailThrottle` 15/hour)
- Attack narrative: the attacker knows a learner's email. (a) Any account: `POST /auth/password/forgot` mints a reset code (5 per hour per email), `POST /auth/password/reset {email, code, new_password}` with a guess sets the password and signs in. (b) An unverified account (every legacy account after the launch step `require_reverification`): `POST /auth/verify/resend {purpose: login}` mints a login code **without the password** and `POST /auth/verify {purpose: login}` with the code alone returns a full session. The `login.py` docstring says "the code only exists because the password was right"; that is not true of the resend path. Each guess comes from a new address (IPv6 /64), so only the per-email rules apply.
- Evidence:
  - Code alone signs in, no password (`B3a/p5_login_code_without_password.out`, synthetic unverified account whose random password was never printed):
    ```
    resend purpose=login with no password, no ticket: 202 {'status': 'sent'}
    verify purpose=login with the code only: 200 ['email', 'id', 'is_staff', 'name', 'profile_complete']
    GET /auth/me: 200 audit-b3a-unverified@example.test
    ```
  - Budget (`B3a/p6_guess_budget.out`, `p6b_throttle_race.out`): 20 parallel wrong guesses on one code spend exactly 5 tries (the `UPDATE ... WHERE attempts < max` holds: DB shows `attempts 5 dead`); after that every check of that email is `429` until the hour passes: the binding limit is `auth_code_check_email` 15/hour, not the lock (3 dead codes = the same 15 guesses). That limit is itself soft under a burst: 40 parallel checks of one fresh address gave `{400: 20, 429: 20}` against a limit of 15 (DRF's throttle reads and writes its history without a lock).
  - Nothing caps the total: the hour slides, the lock forgets its strikes after an hour (`locks.py:31`), there is no daily cap and no escalation. 15 guesses an hour is 360 a day, 10,800 a month: **about 1.1 % chance per targeted account per month**, 12 % per year, and the same budget for every account at once. An attacker running against 1,000 learner addresses expects about 11 take-overs a month.
- Impact: account takeover of a learner (their lessons, results, profile, purchased credits) by an unauthenticated attacker with patience. **Staff accounts are not excluded**: `PasswordReset._account` resets any active account, so the staff address (probably the public contact address) has the same 1 % a month, and a staff session is the console (credits from nothing, every learner's data, erasure). It is noisy (the owner gets about three code mails an hour) and slow per account, which is why it is not High; but the learners are minors who will not read or act on those mails, and the attack needs no skill.
- Recommended fix: (1) a long-window cap per email on code checks (for example 30 a day) and an escalating lock (60 min, then 24 h after a second lock within a day) in `EmailLocks.strike`, counted from the first strike (fixes B2d-005 too); (2) bind the login code to the password: `LoginView` sets a short-lived signed `lc_login` ticket with the `403 verification_required`, and `VerifyResendView`/`VerifyView` for `purpose=login` require it (the `lc_signup` pattern, T19), so a code cannot be minted or used without the password; (3) make the per-email check limit atomic (a Redis `INCR` with expiry instead of `SimpleRateThrottle`'s list). Tests: a resend `purpose=login` without the ticket queues nothing; the 31st check of an email in a day is refused; 40 parallel checks pass at most 15. Fail-without: all three fail on the baseline.
- Fix size: M
- Related: B2d-011 (same resend path, rated as annoyance: it is also a password-free credential), B2d-005 (sliding window), AU-01 to AU-03, SP T19

### B3a-004 — `POST /auth/password/forgot` is measurably slower for an address that has an account (timing enumeration)
- Severity: Medium
- Confidence: Confirmed (local stack)
- Category: security (account enumeration)
- Where: `backend/accounts/views.py:252-261` (`ForgotPasswordView.post`), `backend/accounts/verification/reset.py:282-294` (`PasswordReset.start`)
- Evidence: `B3a/p2b_forgot_timing.out` (20 known personas, 20 fresh addresses, interleaved, Django direct):
  ```
  known    n=20 min=26.4 p25=28.9 median=37.4 p75=45.1 max=51.0 ms
  unknown  n=20 min=12.2 p25=14.3 median=17.1 p75=19.0 max=31.7 ms
  one-sample classifier at 27.2 ms: 36/40 right
  ```
  For a known address the request takes an advisory lock, invalidates and inserts a `VerificationCode` and inserts an `OutboundMail` row inside the request; for an unknown one it does one `SELECT` and returns. Status, body and cookies are identical (`p2_enumeration.out`), so only time tells. Register (`make_password` always runs) and login (Django's dummy hash) are equal within 2 ms.
- Impact: anyone can tell whether an email has a Socra account, which the sign-in plan (D5, D10) and api.md promise is impossible ("a known and an unknown email take the same time"). The learners are school students; "is this child on Socra" is the kind of fact the identical replies exist to hide. Over the internet jitter needs a few samples per address, and each sample mails the owner a reset code and spends one of the 5 sends per hour, so it is noisy, but a targeted check of one address is cheap.
- Recommended fix: make the reply independent of the lookup: in `ForgotPasswordView.post` (and `VerifyResendView` for `purpose=login`, which has the same shape for unverified accounts) queue one Celery task `accounts.forgot(email, ip)` for every address that passed validation and the limits, and move `PasswordReset.start` into it. Test: the view does the same queries for a known and an unknown address (`django_assert_num_queries`), and the task does the work. Fail-without: the query-count test fails on the baseline.
- Fix size: S
- Related: SP D5/D10; B2d-013 (the same oracle during a broker outage, via a 500)

### B3a-005 — The backend's `RedirectPolicy` lets `/%2e%2e//evil.com` through, and after a real Google sign-in the browser lands on evil.com (backend side of B2d-001 / F3-001)
- Severity: Medium (same as F3-001; this sets the backend-side severity asked for)
- Confidence: Confirmed (end to end on the audit stack with the stand-in provider)
- Category: security (open redirect)
- Where: `backend/accounts/redirect.py:20-33` (`RedirectPolicy.safe_next`), `identity/state.py:41` (`OAuthState.issue`), `views.py:439-446` (`OAuthCallbackView.get` puts `next` in `/auth?next=`), then `frontend/lib/safe-redirect.ts` and `frontend/proxy.ts`
- Is the backend's `safe_next` reachable from a server redirect? **Yes.** The backend never redirects to `next` itself (its `Location` is always `/auth?next=…` or `/auth/finish?next=…`), but it hands its "safe" value to the frontend's guard, which redirects. Python's `urljoin` does not treat `%2e%2e` as a dot segment, the browser's URL parser (WHATWG, used by Next) does, so the two policies disagree:
  ```
  (B3a/p7b_redirect_chain.out; an onboarded persona, signed in through /api/auth/oauth/fake/start?next=...)
  next='/.//evil.com':        callback -> /auth?next=%2F%2Fevil.com                       then Next -> 307 /lessons
  next='/%2e%2e//evil.com':   callback -> /auth?next=%2F%252e%252e%2F%2Fevil.com         then Next -> 307 http://evil.com/
  next='/a/%2e%2e//evil.com': callback -> /auth?next=%2Fa%2F%252e%252e%2F%2Fevil.com     then Next -> 307 http://evil.com/
  ```
  The `/.//evil.com` family of B2d-001 is turned into `//evil.com` by the backend and then refused by the frontend; the percent-encoded family passes both.
- Attack narrative: a link to `https://<site>/api/auth/oauth/google/start?next=/%2e%2e//evil.com` ("Continue with Google" on a fake study-group page). The learner sees the real Google account chooser and the real Socra domain, signs in, and is delivered to the attacker's page with a fresh "you are signed in" context, which makes a "re-enter your password / pay here" page convincing. No cookie is stolen (httpOnly), hence Medium.
- Recommended fix: the fix proposed in B2d-001/F3-001 ("refuse a resolved path that starts with `//`") is **not enough for the backend**, because Python's resolved path here is `/%2e%2e//evil.com`. In `RedirectPolicy.safe_next`: refuse any value containing `%2e`/`%2E` or `%2f`/`%5c` (case-insensitive) before resolving, and refuse a resolved path containing `//` anywhere; or resolve with a WHATWG-compatible parser. Do the same in `frontend/lib/safe-redirect.ts` (its own `new URL` already decodes `%2e`, so its check on the resolved path catches this one once added). Tests: `/%2e%2e//evil.com`, `/a/%2E%2E//evil.com`, `/%2e//evil.com`, `/.//evil.com` all return the fallback in `tests/accounts/identity/test_state_and_redirect.py`; an end-to-end case through the fake provider whose final `Location` stays on the site. Fail-without: the `%2e` cases fail on the baseline.
- Fix size: S
- Related: B2d-001, F2a-001, F3-001 (same root; dedupe into one fix with both halves)

### B3a-006 — A stranger can stop one person from signing up, verifying or resetting, for an hour at a time, indefinitely
- Severity: Medium
- Confidence: Confirmed (local stack)
- Category: security (targeted denial of service)
- Where: `backend/accounts/views.py:187-192` (`VerifyView`: `CodeLimits.CHECK` is spent before the ticket is looked at), `views.py:252-259`, `221-227` (send limits spent by anyone), `throttling.py` (`_PerEmail` keys on the email only)
- Evidence (`B3a/p13_lockout.out`):
  ```
  victim registers: 202
  stranger's 15 verify requests (no ticket): {400: 15}
  victim enters the right code with the right ticket: 429 throttled Retry-After: 3600
  ```
  The design says "no try is spent: a stranger without the ticket cannot burn the owner's tries" (`signup.py:181`), and that is true of the code's five tries, but the per-email check budget (15/hour) is spent first, by anyone. The same holds for the send budget (5 mails/hour, `forgot`/`resend`) and for the lock (three dead reset codes, which a stranger can produce with `forgot` and 15 wrong guesses, lock the email for an hour).
- Impact: 15 requests an hour, from rotating addresses, keep a named student from finishing sign-up, from entering a login code and from resetting their password, for as long as the attacker keeps going. Harassment between students is the realistic case. An account with a password and a verified email can still sign in with the password.
- Recommended fix: for `purpose=signup`, read the ticket first and spend the per-email check budget only when it names a live pending row of that email (a stranger then spends nothing); for `login` and `reset`, key the per-email budget on (email, client /64) with a second, higher per-email ceiling, so one source cannot exhaust the owner's budget; same for the send budget. Tests: 15 ticketless verifies leave the owner's check working; 15 checks from one /64 do not block a check from another. Fail-without: the first fails on the baseline.
- Fix size: M
- Related: B3a-003 (same limits, other direction), B1d-006, B2d-011

### B3a-007 — The Django admin login has no rate limit at all (B2d-016 confirmed; staff password is the only factor)
- Severity: Medium
- Confidence: Confirmed (local stack)
- Category: security
- Where: `backend/config/urls.py:10` (`path("admin/", admin.site.urls)`); `LoginAccountThrottle`/`AuthRateThrottle` cover `/api/auth/login` only; no lockout package
- Evidence (`B3a/p9_admin.out`): `30 wrong admin logins for the staff address, one client: {200: 30} in 4.8s (no 429, no lock)`, about 6 guesses a second from one client on one worker. The API login for the same address stops at 10 a minute. The Next proxy does not forward `/admin` (`308`), so the admin is reachable only where Django's port or the edge routes it; `NEXT_PUBLIC_DJANGO_ADMIN_URL` (F3 §5) advertises it.
- Impact: online guessing of the staff password at hundreds of thousands of tries a day wherever `/admin/` is reachable. Staff = every learner's data, wallet adjustments (credits from nothing), refunds, erasure. Staff two-factor is an open roadmap item ("before a second staff account exists"); until then the password is the only factor, and the staff address is likely the public contact address.
- Recommended fix: wrap the admin login with the same per-email throttle (a `LoginView` subclass in `accounts/admin.py` with `AdminSite.login` overridden to apply `LoginAccountThrottle` and an address throttle, answering the login form with an error on `429`), and keep `/admin/` off the public edge (allow-list) in D1. Test: the 11th admin login for one email in a minute is refused. Fail-without: fails on the baseline.
- Fix size: S
- Related: B2d-016, staff two-factor (roadmap; see "Staff two-factor" below), For B4/D1

### B3a-008 — Django 5.2.17 is one security release behind (5.2.18, 6 Oct 2026: an unauthenticated header-parsing DoS among four CVEs)
- Severity: Medium
- Confidence: Confirmed (version from `backend/uv.lock`; advisory text from the Django release notes)
- Category: security (dependency)
- Where: `backend/uv.lock` (`django` 5.2.17); every unauthenticated endpoint of this slice parses `Content-Type`/`Accept`
- Evidence: `backend/uv.lock:454-455` `name = "django"`, `version = "5.2.17"`. Django 5.2.18 fixes CVE-2026-84429 (moderate: `parse_header_parameters()` quadratic on quoted parameters with many separators, reachable by unauthenticated requests through `Accept` or `Content-Type`), CVE-2026-87975 (moderate: edit-only model formsets with a settable primary key; the admin's `ProfileInline` has a `BigAutoField` key, so likely not affected), CVE-2026-87890 (GIS, not used) and CVE-2026-77050 (low: long language codes). Other auth libraries are current for what is known: `djangorestframework-simplejwt` 5.5.1 is the fixed version of PYSEC-2026-1305 / CVE-2024-22513 (disabled user keeps access through `for_user`); PyJWT 2.15.0 is past the 2.14.0 fixes of the 2026 algorithm-confusion advisories (CVE-2026-102271 also needs an RSA key accepted as an HMAC secret, which `IdTokenValidator` never allows: `RS256` only). `pip-audit` could not be run in this session (the tool's network call was refused by the session's permission rules), so this list is from advisories searched by name, not a full scan.
- Impact: any visitor can send headers that make a request handler spend quadratic CPU; one uvicorn process serves the whole API.
- Recommended fix: `uv add "django>=5.2.18,<5.3"` and rebuild; run `pip-audit` from B4 on the exported lock. Fix size: S
- Related: B4 dependency review; sources: https://docs.djangoproject.com/en/5.2/releases/5.2.18/, https://osv.dev/vulnerability/PYSEC-2026-1305, https://advisories.gitlab.com/pypi/pyjwt/CVE-2026-102271/

### B3a-009 — Signing out, resetting the password or having the account taken over leaves every issued access token working for up to 30 minutes
- Severity: Low
- Confidence: Confirmed (local stack)
- Category: security (session revocation)
- Where: `backend/accounts/tokens.py` (`RefreshTokens.revoke_all`: refresh tokens only, by design), `views.py:563-574` (`LogoutView`), `settings.py:373-381` (`SIMPLE_JWT`: `CHECK_REVOKE_TOKEN` left at its default `False`)
- Evidence: `B3a/p1_session.out`: `GET /auth/me with the access token after logout: 200`; `B3a/p8_reset.out`: `old refresh token after the reset: 401 session_expired`, `old ACCESS token after the reset: 200`.
- Impact: the recovery actions (reset after a compromise, a Google take-over of an unproved account) do not cut off an attacker who holds an access token: they keep full API access for up to 30 minutes (enough to spend the learner's credits or read their data). The docstring states it; it is a decision worth revisiting because the fix is one setting.
- Recommended fix: set `"CHECK_REVOKE_TOKEN": True` (simplejwt 5.5 puts a hash of the password hash in each token and refuses tokens minted before a password change: a reset and a take-over both change the password hash); for logout, either accept the 30 minutes or add a small `jti` deny-list in the cache checked by `CookieJWTAuthentication`. Test: an access token minted before a reset is `401` after it. Fail-without: fails on the baseline.
- Fix size: S
- Related: AU-10

### B3a-010 — A Google identity for `victim+anything@domain` signs into `victim@domain`'s account (the `+tag` rule is applied to linking)
- Severity: Low
- Confidence: Confirmed on the stand-in provider; the real-world precondition is Likely rare
- Category: security (identity linking)
- Where: `backend/accounts/identity/signin.py:139-160` (`_resolve` looks the account up by `EmailCanonicalizer.of(identity.email)`), `emailrules/canonical.py:19-29` (drops `+tag` for every domain, decision D7)
- Evidence (`B3a/p7_oauth.out`): `Google identity audit-hindi+other@ (an alias by our rule) -> (302, '/auth') signed in as: audit-hindi@example.test` (`LINK_AND_SIGN_IN`).
- Impact: D7 (one account per inbox, `+tag` dropped everywhere) is right for sign-up throttling and uniqueness, but for linking it treats Google's proof of `bob+x@d` as proof of `bob@d`. Where `+` is sub-addressing (Gmail, Outlook, most hosts) only Bob can prove `bob+x@d`, so nothing is lost. Where a domain treats `bob+x` as a different mailbox (some self-hosted and institutional systems), its owner signs into Bob's account. Low because such domains are rare.
- Recommended fix: link by email only when the provider's address equals the account's address case-insensitively (`identity.email.lower() == by_email.email.lower()`); otherwise answer `sign_in_failed` (or `NEEDS_FINISH`, which then fails on the unique canonical email). Test: an alias identity is refused and links nothing. Fail-without: fails on the baseline.
- Fix size: S
- Related: AU-06, AU-09, SP D6, D7

### B3a-011 — The "one last step" cookie (`lc_finish`) is not single use: replayed within 15 minutes, it signs in to the account it created
- Severity: Low
- Confidence: Confirmed (local stack)
- Category: security
- Where: `backend/accounts/identity/state.py:96-115` (`FinishState`: signed, time-limited, no one-time id), `signin.py:115-127` (`finish` → `_resolve` → `SIGN_IN` once the link exists)
- Evidence (`B3a/p7_oauth.out`): `finish: 201 balance: 30` then, in a second browser with the same cookie value, `same lc_finish replayed in another browser after use: 201 signed in as: audit-b3a-g7@example.test`.
- Impact: whoever obtains the cookie (it is httpOnly and scoped to `/api/auth/oauth`, so a shared or compromised browser, a proxy log, a support screenshot of devtools) has a 15-minute bearer credential for the new account, and the response clears it only in the first browser. `lc_oauth` is protected by `state`; `lc_finish` has nothing equivalent.
- Recommended fix: put a random `jti` in the finish ticket and record it as used (a cache key with the ticket's lifetime, or a column on `ExternalIdentity`) when the account is made; a second use answers `finish_expired`. Test: the second POST with the same cookie is `400 finish_expired`. Fail-without: fails on the baseline.
- Fix size: S
- Related: AU-09

### B3a-012 — Per-address limits accept any string as an address: a garbage `X-Forwarded-For` is its own bucket and turns code-sending requests into 500 (B2d-004 confirmed through Next)
- Severity: Low
- Confidence: Confirmed (local stack)
- Category: security / correctness
- Where: `backend/accounts/views.py:69-72` (`client_address`), DRF `get_ident` (no parsing), `frontend/lib/client-address.ts` (forwards the entry unchecked)
- Evidence (`B3a/p11_xff_garbage.out`): through Next and directly, `X-Forwarded-For: not-an-ip`, `1.2.3.4, not-an-ip` and a 4,000-character value all give `register -> 500`.
- Impact: as B2d-004 (self-inflicted 500s, log noise). The security side: the throttle bucket is the raw text, so any client that can choose the header also has unlimited buckets without even needing IPv6 (B3a-001); one parser that returns a valid address (and the /64 for IPv6) fixes both.
- Recommended fix: one `ClientAddress` class in `accounts` that parses with `ipaddress`, returns `None` for garbage (the throttle then falls back to `REMOTE_ADDR`, the proxy) and the /64 network for IPv6; use it in `_PublicAuthView.client_address`, `_PerAddress` and `AuthRateThrottle` (override `get_ident`). Also validate in `ClientAddress.of` on the frontend. Tests as B2d-004 plus "two addresses in one /64 share a bucket".
- Fix size: S
- Related: B2d-004, B3a-001

### B3a-013 — The OAuth callback writes 40 characters of the provider's `error` parameter into the log unescaped
- Severity: Info
- Confidence: Likely (read from the code)
- Category: security (log forging)
- Where: `backend/accounts/identity/google.py:86-87` (`ProviderError("sign_in_failed", f"google answered error={params['error'][:40]}")`), logged by `identity/signin.py:110-111`
- Evidence: `?error=` comes from whoever opens the callback URL (it needs a valid `lc_oauth` and `state` from the same browser, so an attacker can do it to their own session). A newline in it starts a new line in the stream log.
- Impact: a fake log line of up to about 30 characters; misleading during an incident, nothing more.
- Recommended fix: log `refused.code` plus `params["error"]` filtered to `[a-z_]{1,40}` (Google's error codes are plain words). Fix size: S

### B3a-014 — The OpenAPI schema and both API browsers are public, including in production
- Severity: Info (decision to revisit; brief early warning 5)
- Confidence: Confirmed (`GET http://127.0.0.1:7200/api/schema` through the Next proxy, no cookie: `200`, 116 paths including all 44 `/api/console/*` routes; `/api/dev/outbox` is excluded)
- Category: security (information exposure)
- Where: `backend/config/urls.py:21-23` (`SpectacularAPIView`, `SpectacularSwaggerView`, `SpectacularRedocView`, all `AllowAny`)
- Impact: the full route list, every request field and the auth design are one GET away; nothing secret is in it (the security scheme names only the `lc_access` cookie), but it lowers the cost of every attack above (for example the purposes of `/auth/verify/resend`).
- Recommended fix: serve the three views only when `DEBUG` is on, or behind `IsAdminUser`; or block them at the edge (For B4/D1). Fix size: S

### B3a-015 — Every live refresh token is stored in clear text in `token_blacklist_outstandingtoken` (and kept for ever: B2d-002)
- Severity: Info
- Confidence: Confirmed (simplejwt's model; `RefreshToken.for_user` writes the token text)
- Category: security (data at rest)
- Where: `rest_framework_simplejwt.token_blacklist.models.OutstandingToken.token`; `backend/accounts/views.py:76` (`RefreshToken.for_user`)
- Impact: anyone who reads the database (a leaked backup, a Supabase dashboard user, a SQL injection elsewhere) gets a 7-day session for every active learner and staff member, without the signing key. This is simplejwt's design; the purge B2d-002 asks for shortens the exposure of old tokens but not of live ones.
- Recommended fix: accept and document (Privacy page and the Supabase RLS work: the token tables must not be readable by the anon/service roles), or keep only the `jti` (simplejwt does not support that without a custom blacklist). Fix size: S (document) / L (custom blacklist)
- Related: B2d-002, roadmap "Supabase RLS script"

### B3a-016 — The stand-in provider, the readable outbox and the fake gateway are each kept out of production by `DEBUG` alone, and `.env.example` sets `DJANGO_DEBUG=true`
- Severity: Info
- Confidence: Confirmed (read; and on the audit stack the stand-in provider signs in as any learner by email, which is its purpose)
- Category: security (deploy)
- Where: `accounts/identity/checks.py` (`E005`, `E006`), `accounts/mail/checks.py` (`E002`, `E003`), `views.py:502-519` (`DevOutboxView`), `.env.example:22`
- Evidence: on this stack `GET /api/auth/oauth/fake/start?fake={"email":"<any learner>","email_verified":true}` signs in as that learner (`B3a/p7_oauth.out`, "proved account (code) … /auth/me as: audit-new-learner@example.test"), and `GET /api/dev/outbox?email=` returns any address's codes. Each needs two explicit switches **and** `DEBUG`; the start-up checks (run by `manage.py bootstrap` before uvicorn) refuse them otherwise. I found no path that turns one on by default.
- Impact: none today. The single shared condition is `DEBUG`, which the template turns on; a production `.env` built from the template with one test switch copied along would expose every account. Worth one more line of defence.
- Recommended fix: refuse `AUTH_ALLOW_FAKE_PROVIDER`, `MAIL_ALLOW_OUTBOX` and `PAYMENT_ALLOW_FAKE_GATEWAY` also when `AUTH_PUBLIC_BASE_URL` is not a `localhost`/`127.0.0.1` address (a second, independent condition), and set `DJANGO_DEBUG=false` in `.env.example` with a comment for local use. Fix size: S
- Related: B3a-002, For B4/D1

### B3a-017 — Staff two-factor is not built, and staff can reset their password with an emailed code
- Severity: Info (planned item; launch-blocking assessment below)
- Confidence: Confirmed (no 2FA code in `accounts`; roadmap open work "staff 2FA"; launch checklist "staff two-factor before a second staff account exists")
- Category: security
- Where: `accounts/verification/reset.py` (`PasswordReset._account`: any active account), `/admin/login/` (B3a-007), `/api/auth/login`
- Impact and launch view: today the staff account is protected by its password and its mailbox only, the admin login can be guessed at full speed (B3a-007) and the reset code at 15 an hour (B3a-003). **My assessment: this blocks launch in combination, not on its own.** If, before launch, (1) `/admin/` is not reachable from the internet, (2) staff accounts are refused by the email-code reset (staff reset through `manage.py changepassword` on the host), and (3) the admin login is throttled, then one staff account with a long unique password is an acceptable launch state and the roadmap's "before a second staff account" stands. If any of the three is missing, build 2FA (TOTP for staff on the admin and the console) before launch.
- Recommended fix: the three steps above (S each), then TOTP for staff (M). Related: B3a-003, B3a-007

### B3a-018 — The auth throttles fail closed when the cache is down (B2d-007, security view)
- Severity: Info
- Confidence: Confirmed by B2d (not re-run: it needs Redis stopped, which would also stop the worker on this shared stack)
- Category: security (failure mode)
- Where: DRF `SimpleRateThrottle` on every auth view
- Impact: with Redis down sign-in answers 500 rather than letting unlimited guesses through. From the security side this is the right direction; any fix of B2d-007 should answer 503 and **keep refusing**, never fail open for the code and login limits.
- Recommended fix: as B2d-007 with that constraint. Fix size: S

## 5. Existing findings: confirmed, deepened or deduplicated

| ID | What B3a did | Result |
|---|---|---|
| B2d-001 / F2a-001 / F3-001 (open redirect) | Ran the full chain through the stand-in provider | **Backend-side severity Medium (B3a-005).** The backend's `safe_next` *is* reachable from a server redirect chain (callback `302 /auth?next=…` → Next `307 http://evil.com/`) with `/%2e%2e//evil.com`; the `/.//evil.com` family is neutralised by the frontend. The fix in B2d-001/F3-001 must also refuse percent-encoded dot segments in the backend. |
| B2d-004 (garbage `X-Forwarded-For` → 500) | Reproduced through Next and directly (3 shapes, 6 × 500) | Confirmed; security side folded into B3a-012 (any string is a throttle bucket). |
| B2d-005 (sliding lock window) | Read; measured that the per-email check limit (15/h), not the lock, binds the guess rate | Folded into B3a-003's fix (cap counted from the first strike, escalation). |
| B2d-006 (login JSON list → 500) | Read `LoginAccountThrottle.get_cache_key` | Confirmed by code; not security-relevant beyond log noise. Not repeated. |
| B2d-007 (cache down → 500) | Not re-run (would stop the shared worker) | B3a-018: keep it failing **closed**. |
| B2d-008 (refresh race clears cookies) | Read | Confirmed by code; availability only, not repeated. |
| B2d-011 (unauthenticated login-code resend) | Proven on a synthetic unverified account | **Deepened to B3a-003:** not only an annoyance, the resent code alone is a session (`/auth/me` 200, no password). |
| B2d-013 / B1d-001 (broker outage) | Not re-run (would stop the shared broker) | Enumeration side stands (B2d proved `forgot` 500 vs 202); B3a-004 is a second, always-on oracle with the same fix direction. |
| B2d-016 (admin login unthrottled) | 30 wrong admin logins in 4.8 s, no refusal | **Raised to Medium (B3a-007)** because staff are single-factor and powerful. |
| B2d-002 (refresh-token purge) | Read simplejwt's model | Security side B3a-015: live refresh tokens sit in clear text; the purge does not change that. |
| B1e-001 / B2e-010 (`probe_forwarded_header` reads the local Redis) | Read `core/proxy_probe.py` | Agree (High stays B1e's). From the auth side: even when run on the right host the probe tests only one IPv4 header shape; it cannot see the IPv6 /64 gap (B3a-001), so a pass would still leave the farming open. Add an IPv6 case when it is fixed. |
| B2e-004 (`core.E001`) | Forged a staff token with the template key, in-process | **Raised to High from the auth side (B3a-002).** Also: `.env.example` sets `TRUSTED_PROXY_COUNT=1`, so `core.E002` passes on a template copy too. |
| F3-006 (proxy buffers bodies) | Read `route.ts` | Confirmed by code; not re-measured (memory on this machine). Django's `DATA_UPLOAD_MAX_MEMORY_SIZE` (2.5 MB default) applies only after Next has buffered the whole body. D1 item. |
| F3 §5 (`AUTH_COOKIE_SECURE` default false, `EDGE_PROXY_HOPS`) | Live `Set-Cookie` (p1): `HttpOnly; SameSite=Lax`, **no `Secure`** with the default | Confirmed; nothing refuses `AUTH_COOKIE_SECURE=false` with `DEBUG` off: For B4/D1 item 2. `EDGE_PROXY_HOPS`: with no edge, a single client-sent entry is the address (p3); For B4/D1 item 6. |

## 6. What's good (a fix must not break these)

- Code tries are counted with `UPDATE … WHERE attempts < max` before the compare: 20 parallel wrong guesses spent exactly 5 tries and the right code was dead afterwards (p6). The hash is a keyed HMAC salted with purpose, email and row id; compare is constant time.
- The `lc_signup` ticket really binds a code to the registering browser; a ticketless verify spends no try (only the per-email budget, B3a-006).
- Replies are identical for known and unknown addresses on register, forgot, resend and login (status, body, cookie names: p2); register and login also take the same time (the password is always hashed; Django's dummy hash for unknown users).
- ID-token validation: `alg` allow-list before key lookup, required `exp/iss/aud/sub/iat`, issuer set, audience = client id, nonce always required and compared in constant time, subject length bounded; PKCE S256 with a 64-character verifier; `prompt=select_account`; the code is exchanged server-side and no token reaches the browser.
- OAuth `state` is in a signed, httpOnly, path-scoped cookie and compared with `compare_digest`; a forged state and a callback opened in another browser are both `state_mismatch` (p7). Staff are never linked (`sign_in_failed`), `email_verified` must be exactly `true`, a different Google subject on the same address is refused.
- Cookies: tokens never reach JavaScript; `lc_refresh` only travels to `/api/auth`; markers carry no authority. CSRF is enforced on every public auth POST and on every cookie-authenticated unsafe request; Bearer requests need none (they are not ambient). No CORS is configured.
- Refresh rotation with blacklist; a replayed rotated token and a logged-out token are both `401` (p1); a reset revokes every refresh token (p8).
- Mail: no user-supplied text in any mail (name and address are never in the body or subject), no links, code never in the subject; header injection is impossible (`EmailField` refuses CR/LF and the Brevo API takes JSON) (p12). The Brevo key is never in an error or a repr.
- The fake provider, outbox and console mailer each need explicit switches plus `DEBUG`, and `manage.py bootstrap` runs the system checks before uvicorn starts, so a wrong combination stops the backend.
- Disposable domains: the list matches subdomains and case (p10); major providers can never be blocked by a bad upstream line.
- Celery uses JSON only (`CELERY_ACCEPT_CONTENT = ["json"]`), so no pickle; the mail task returns only an outcome word.

## 7. For B4/D1 (deployment items from this slice)

1. **`DJANGO_SECRET_KEY`** must be a fresh random value; the template value passes every check (B3a-002). `.env.example` also has `DJANGO_DEBUG=true` and `TRUSTED_PROXY_COUNT=1` (so `core.E002` passes on a copy).
2. **`AUTH_COOKIE_SECURE=true`** (also sets `SESSION_COOKIE_SECURE`/`CSRF_COOKIE_SECURE`); nothing fails when it is left `false` with `DEBUG` off. Suggest a start-up error for that combination.
3. No `SECURE_PROXY_SSL_HEADER`, `SECURE_SSL_REDIRECT` or `SECURE_HSTS_*` is set; Django sees plain HTTP from the Next proxy. Do TLS and HSTS at the edge; set `DJANGO_CSRF_TRUSTED_ORIGINS` to the public `https://` origin (Django's Origin check compares against it because the proxy rewrites `Host` to `backend`); keep `ALLOWED_HOSTS` explicit (it must contain the name the proxy uses, `backend`), never `*`.
4. Never set `AUTH_ALLOW_FAKE_PROVIDER`, `MAIL_ALLOW_OUTBOX`, `PAYMENT_ALLOW_FAKE_GATEWAY` or `DJANGO_DEBUG` in production (B3a-016); `MAIL_BACKEND=brevo` with `MAIL_FROM` on the sending domain.
5. **Edge proxy**: overwrite or append `X-Forwarded-For`, set `EDGE_PROXY_HOPS` and `TRUSTED_PROXY_COUNT`; run the forwarded-header probe on the host whose Redis the site uses (B1e-001); per-address limits still need the IPv6 /64 change (B3a-001, B3a-012). A request body limit of a few hundred KB on `/api/` (F3-006).
6. **Do not expose** `/admin/` (B3a-007), `/api/schema`, `/api/docs`, `/api/redoc` (B3a-014) or Django's port; `BIND_ADDRESS` stays loopback; `NEXT_PUBLIC_DJANGO_ADMIN_URL` should not point at a public admin.
7. Redis must require a password and stay private: it holds the throttle counters (sign-in fails closed without it, B3a-018) and, for a few seconds per mail, the sign-in **code** in the `accounts.send_mail` task payload.
8. Upgrade Django to 5.2.18 or later (B3a-008); run `pip-audit` on the exported lock (not possible in this session).
9. Google OAuth client: the exact redirect URI `<AUTH_PUBLIC_BASE_URL>/api/auth/oauth/google/callback`; confirm PKCE against the real client (plan U4); Turnstile keys if B3a-001 is answered with "challenge on".
10. Supabase: the `token_blacklist_*`, `accounts_verificationcode`, `accounts_pendingsignup` and `accounts_outboundmail` tables must not be readable through any public role (B3a-015; RLS item on the roadmap).

## 8. Coverage ledger

| Unit | Status |
|---|---|
| `backend/accounts/views.py` (18 views), `urls.py`, `serializers.py`, `throttling.py`, `authentication.py`, `cookies.py`, `tokens.py`, `redirect.py` | reviewed (every line read) and probed live |
| `accounts/verification/` (issuer, checker, locks, hasher, ticket, config, signup, login, reset, activation) | reviewed; probed (p5, p6, p6b, p8, p13) |
| `accounts/identity/` (signin, linking, links, state, google, tokens, fake, provider, registry, checks, `__init__`) | reviewed; probed with the stand-in provider (p7, p7b); Google's real endpoints not called (no live calls) |
| `accounts/mail/` (templates, mailer, tasks, brevo, console, outbox, registry, checks, `__init__`) | reviewed; outbox probed (p12) |
| `accounts/abuse/` (captcha, counters, events, records) | reviewed; Turnstile not exercised live (keys blank on the stack, by design) |
| `accounts/emailrules/` (canonical, policy, disposable, providers, snapshot) | reviewed; probed (p10, p4) |
| `accounts/models.py`, `admin.py`, `purge.py`, `timezones.py`, `signals.py`, `tasks.py`, `clock.py`, `dblock.py`, `options.py`, `schema.py`, `apps.py` | reviewed |
| `accounts/management/commands/` (`refresh_disposable_domains`, `require_reverification`) | reviewed |
| `accounts/migrations/*`, `accounts/data/*.txt` | not reviewed — migrations are schema (B1d/B2d read them); data files (spot-checked six disposable names with `grep`) |
| `backend/config/settings.py` | reviewed (auth, cookies, throttles, Celery serializer, cache, security settings) |
| `backend/config/urls.py` | reviewed (admin and schema exposure probed) |
| `backend/core/checks.py`, `core/exceptions.py`, `core/proxy_probe.py` | reviewed |
| `frontend/app/api/[...path]/route.ts`, `frontend/lib/client-address.ts`, `frontend/proxy.ts` | reviewed; probed through the running Next server (p3, p4, p7b, p11) |
| `tests/accounts/**` | not reviewed — B2d attacked them with 65 mutations; this slice relied on live probes instead |
| Django admin views other than the login | partial — login throttling probed; admin permissions are Django's (staff + model perms), not audited further (B3f owns console/admin data access) |
| Throttle behaviour with Redis down, broker outage | not re-run — would stop the shared worker and broker; B2d's proofs cited (B3a-018, B2d-013) |
| `pip-audit` of the lock | not run — the session's permission rules refused the tool's network call; replaced by advisory searches for Django, DRF, simplejwt, PyJWT (B3a-008) |

## 9. Commands run (no secret output)

```
git rev-parse audit-baseline-2026-11-21 HEAD; git diff --stat audit-baseline-2026-11-21 [HEAD | -- backend frontend tests]   # empty
grep -c -E '^(LLM_TRACING|LANGSMITH_[A-Z_]*|LANGFUSE_[A-Z_]*)=' .env                                                     # 0 (names only)
make audit-up MODE=mock AUDIT_RUN=2026-11-21                                                                             # stack up, 10 personas seeded
docker compose -p socra-audit exec -T backend python manage.py shell -c "<make 3 synthetic unverified users, random passwords, not printed>"
docker compose -p socra-audit exec -T backend python manage.py shell -c "<read VerificationCode attempts / EmailLock for audit-b3a-legacy>"
cd docs/audit/2026-11-21/B3a && python3 p1_session.py | p2_enumeration.py | p2b_forgot_timing.py | p3_xff_and_race.py | p4_farm.py
   | p5_login_code_without_password.py | p6_guess_budget.py | p6b_throttle_race.py | p7_oauth.py | p8_reset.py <farm address>
   (and inline: p6c send race, p7b redirect chain, p9 admin login, p10 disposable, p11 XFF garbage, p12 mail injection,
    p13 lock-out, p14 login flood: API latency 10 ms idle -> 29 ms under 12 parallel logins, not a finding)
docker compose -p socra-audit exec -T -e DJANGO_SECRET_KEY=change-me-to-a-long-random-string backend python -   # B3a-002 in-process proof
curl -s http://127.0.0.1:7200/api/schema                                                                         # B3a-014
grep -n 'name = "django"' -A1 backend/uv.lock (and drf, simplejwt, pyjwt, celery, httpx)                         # versions
WebSearch/WebFetch: Django 5.2.18 notes, OSV PYSEC-2026-1305, GitLab CVE-2026-102271                              # advisories
make audit-down                                                                                                  # stack and volumes removed
```
