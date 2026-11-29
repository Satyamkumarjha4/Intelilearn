# Socra audit run 2026-11-21: FIX PLAN

- From `FINAL-REPORT.md` (same folder). Baseline `audit-baseline-2026-11-21` = `c56dc680c3c238d948894a63bb2b21cc09182bcb`. Severities are the skeptics' final ones, after the merge.
- **Phases:** P0 is launch blockers (13 phases), P1 is before the first paying users (7 phases), P2 is soon after launch (5 phases), plus owner-only items and the gate step. That makes **25 code or ops phases** in all. Hand them to Claude Code one at a time, in order. Each phase is sized so it touches one set of files once.
- **Rules for every phase** (from `CLAUDE.md` and `docs/process/testing.md`):
  - Branch `fix/<topic>`, never on `main`. Use Conventional Commits.
  - Test first: write the reproducing test, see it fail for the right reason, then fix. Every test file starts with its header (unit, why, use cases).
  - The **fail-without proof** runs in a throwaway worktree (`git worktree add ../socra-proof-<phase> <branch>`): revert only the fix there, show the new tests fail, then remove the worktree. Never mutate the working tree.
  - While working, run `make test-for FILE=…` or `bun test <file>` only. At the end of the phase run `make check` once and `make e2e-affected` once, and report which specs ran and why (from its printout). Before merging to `main`, run `make check` and then the full `make e2e` once.
  - Review `git diff --stat` and every file's diff before each commit, and say so in the report.
  - Never delete a test that protects money, payments, auth, the ledger or security without naming the test that covers the same rule.
  - A new e2e spec goes into `e2e/spec-map.json` in the same change. Update the spec doc, `docs/architecture/design.md` and the roadmap in the same change as the behaviour.
  - No LLM provider calls in tests (fake chat models, `FakeGateway`). Never set `LLM_TRACING`, `LANGSMITH_*` or `LANGFUSE_*`.
- **Model and effort:** Sonnet 5.5 high by default. Opus 5.5 high for security, money or concurrency fixes and large refactors (marked per phase).
- **Sizes:** S is under 1 hour, M is about half a day, L is more than a day.

---

## P0: launch blockers (in dependency order)

### P0.1 Money integrity: one change set
- **Goal:** credits are charged exactly once for delivered work. Nothing is refunded for work that was kept, nothing outlives its expiry, and a plan edit never rewrites a purchase.
- **Fix together (the orchestrator's group):** **B3b-001** (Critical; absorbs B1g-003, B3f-010), **B3d-001** (High; absorbs B1g-001, B1a-024), **B3d-003** (Medium, decision to revisit), **B3c-001** (Medium), **B2b-001** (High; absorbs B1b-001, B3b-003), **B3b-002** (High). In the same files and done here as well: B1b-002 (clawback ends queued periods without the wallet lock), B2a-001 (a plan edited to 0 credits or 0 days), B2a-012 (a run stuck in queued or running keeps its reserve forever, Low), B1h-019 and B2g-008 (paused reserves never expire, the decisions to revisit).
- **Approach (V1 note 5 says these overlap, so do them as one):**
  1. **Retry under a lock** (`backend/lessons/services.py` `LessonService.retry`): `transaction.atomic()` plus `Lesson.objects.select_for_update()` around the stage check, `has_active_run`, `ask_again` and `GraphRun.objects.create`, as every sibling service does.
  2. **Settle per reserve** (`lessons/metering.py` `AuthorizationLedger.settle_once`, `credits/gate.py` `_reserve`): store the run id on `CreditHold` at run create and refuse a second claim on a held reserve (`ActionInProgress` → 409), or mark every run carrying that authorization. `CreditGate.settle` logs `HoldNotHeld` for a SUCCEEDED outcome at WARNING and counts it on the console attention board. Key `RunLock` (`lessons/runner.py:100-117`) on `FlowRunner.thread_id(run)`.
  3. **Settle by what was delivered** (`LessonService.cancel`, `FlowRunner._stopped`, `AuthorizationSettlement.on_stopped`): for a started run, cancel only flips the status. In `_stopped`, if `completes_at.reached(...)`, or the result row exists (lesson READY, sheets saved, retake opened), commit instead of release. `Lesson.advance_to` and `Lesson.fail` become conditional `UPDATE … WHERE stage = <expected>` (B1g-001). This answers B3d-003's "refund in full whatever was done": the refund on Stop covers only undelivered work, and settlement follows the delivered work.
  4. **Cap active runs per learner** (B3d-003): at most N (for example 2) active builds per learner, refused with 409 before the gate.
  5. **Expiry** (`credits/ledger.py` `_give_back`, `Ledger.release(hold_id, outcome=…)`): pool a lapsed allocation into a refund bucket only for `failed`; for `cancelled`, write it off as an `expire` row in the same movement. A refund bucket made from refund parcels keeps `meta.original_expiry` plus a 1-day grace and is never pooled again. Release a learner-paused reserve after N days (B1h-019, B2g-008). Update `docs/architecture/design.md:2941` and `:3071` (V1 note 2).
  6. **Purchase terms** (`credits/models.py` `PlanPurchase`, `credits/plans/desk.py` `PurchaseDesk.open`, `credits/plans/fulfilment.py:62-68` `_plan`, `payments/clawback.py:33,55-57`, `payments/presenters.py:17`): add `credits_per_period` and `period_days` to `PlanPurchase`, with a migration whose data step fills existing rows from their plan. Fulfilment and clawback read the purchase (or the sum of `PlanPeriod.credits`). Clawback takes the wallet lock before ending periods (B1b-002). `CreditSettings`/`Plan` validation refuses 0 credits and 0 days (B2a-001; `Model.clean()` in the console PATCH: B1b-003 is in P1.2).
  7. **Refund while reserved** (B3c-001, in `claw_back`/`_give_back`): a refund that lands while part of the purchase is reserved takes back only the unreserved unspent part now, and marks the reserved part so it is taken back on release instead of forfeited to 0.
  8. **Throttles** on `POST /lessons/{id}/retry` and `POST /runs/{id}/cancel` (the money half of B3d-005; the rest is in P0.5).
- **Tests to add:**
  - `tests/lessons/test_services.py`: a real-thread test (`support.threads.together`, `django_db(transaction=True)`) of 6 Retries on one failed lesson gives exactly one run, and the others get `409`.
  - `tests/lessons/test_metering.py`: a second run on one authorization is refused; a Stop after `persist_lesson` commits.
  - `tests/lessons/test_runner.py`: cancel injected on `persist_lesson` done gives `SUCCEEDED` and the lesson kept; the same for sheets and retake.
  - `tests/credits/test_ledger.py`: a `cancelled` release after lapse writes off; a `failed` release pools; a refund parcel is not re-pooled; `original_expiry` is kept.
  - `tests/credits/test_credit_gate.py`: `HoldNotHeld` on SUCCEEDED logs a WARNING; the gate passes the outcome.
  - `tests/payments/test_order_events.py::TestRefundingAPlan`: the three B2b proofs inverted (full refund leaves balance 0 and shortfall 0; the order says 400; fulfilment after an edit grants the purchased terms). Replace the weak `test_credit_config.py::test_what_was_already_bought_is_not_changed` (B1b-016).
  - B3c-001: a refund of half of 10 while 5 is reserved ends at 5, not 0, after release.
  - Keep the ledger invariant walk (`test_ledger_invariant.py`) and add the new movements to it.
- **Fail-without proof (worktree):** on the baseline, `docs/audit/2026-11-21/B3b/test_b3b_proofs.py`, `B3b/test_b3b_expiry_proof.py`, `V1/test_v1_proofs.py`, `B3d/test_b3d_proofs.py` and `B2b/test_b2b_proofs.py -k B2b001` pass, which demonstrates the bugs. On the fixed branch they must fail, and they are then inverted into the new tests. Revert step 1 only in the worktree and the 6-Retry test must fail; revert step 5 and the expiry test must fail.
- **e2e:** `make e2e-affected`, plus the `build` and `money` groups explicitly (`stop-and-retry.spec.ts`, `credits.spec.ts`, `console-credits.spec.ts`, `payments.spec.ts`, `journey.spec.ts`). Watch the `credits.spec.ts` "too few credits" flake (B2a-006): it must not reappear.
- **Size:** L (about 2 to 3 days). **Dependencies:** none (first). **Model:** **Opus 5.5 high** (money and concurrency).

### P0.2 The number reader: one change set
- **Goal:** a numerical answer is read by an explicit grammar, in linear time, and can never stall or roll back a submit.
- **Fix together (the orchestrator's group):** **B1i-001** (High; absorbs X1-001, L1a-014), **F2c-004** (Medium, the client half, its own work item), F2c-005 (iOS keypad has no minus), **the decimal comma**, and **B3d-002** (High; absorbs B3e-002, B1g-028, B1g-009, B1i-004). B1i-002 (rounded stored answer, unbounded tolerance) is in the same file, so do it here too.
- **Approach:**
  1. `backend/graph/questions/types.py` `NumericalType`: a full-match grammar. Optional sign (ASCII `-`, `+` and U+2212 accepted after normalisation), digits with valid grouping (`1,000`, `1,00,000`, `1 000` per the owner's decision) or plain digits, an optional decimal part, an optional exponent, then at most one trailing token equal to the question's `unit` (case-insensitive) or nothing. Anything else is `None`, which scores 0, never an exception. Refuse any answer over 64 characters before matching. `number()` catches `OverflowError`. Linear pattern (B3d-002 fix 1). Bound the stored answer and tolerance (B1i-002: tolerance ≤ a fraction of |answer|, validated at question finish).
  2. `backend/lessons/attempts.py` `AnswerCleaner.one`: refuse ints outside ±1e15 and non-finite floats with `InvalidAnswers` (400). `AttemptService.submit`/`_seal` and `quizzes/attempts.py` `QuizAttemptService.submit` grade each question inside a guard, so one bad answer scores 0 and the attempt always seals.
  3. **Decimal comma:** the server accepts a comma decimal only when it cannot be a valid thousands group (`1,5` → 1.5; `1,000` → 1000). Otherwise, the client normalises by the learner's locale. Settle the rule with the owner and write it into ML §6.4.
  4. Client (`frontend/lib/question-inputs.ts`, `frontend/components/lessons/question-input.tsx:90-105` `NumberBox`): a pure `NumberInput.normalise(text, locale)` (U+2212 to `-`, a locale decimal comma to `.`, grouping spaces removed), and `inputMode="text"` with a pattern hint so iOS shows a minus (F2c-005). The server stays the authority.
  5. Update ML §6.4 ("a trailing unit is fine" becomes "the question's own unit").
- **Tests to add:**
  - `tests/graph/questions/test_types.py::TestScoring`: a parametrised wrong list against key 3 (`"3, 4", "3 or 4", "3;4", "3,4,5", "3 (or 4)", "3/4", "2^10", "between 3 and 5", "3 4 5", "-3 3", "3-4"`); a right list against 1000 (`"1,000", "1,00,000", "1000"`); `"2,5"` and `"1,5"` per the decided rule; a U+2212 minus; a 10,000-character answer ending in `-` scores 0 in under 50 ms; a 400-digit int scores 0 with no exception.
  - `tests/lessons/test_attempts.py` and `tests/quizzes/test_attempts.py`: a PUT of a 400-digit int is a 400; a submit with a hostile answer seals.
  - `frontend/lib/number-input.test.ts`: the normalisation table.
- **Fail-without proof (worktree):** restore the old `NUMBER` pattern, and the wrong list must score full marks on `3, 4` / `3 or 4` / `3;4` / `3,4,5` / `3 (or 4)` / `3/4`, while `docs/audit/2026-11-21/B3d/numeric_stall_chain_inprocess.py` takes about 7.8 s again (under 0.1 s on the fix). Remove the per-question guard, and the hostile-submit test must fail with `OverflowError`.
- **e2e:** `make e2e-affected`, plus `journey.spec.ts` and `quizzes.spec.ts`.
- **Size:** M. **Dependencies:** none (can run in parallel with P0.1 on another branch, since no files are shared). **Model:** **Opus 5.5 high** (denial of service and marking correctness).

### P0.3 Deploy-time safety checks
- **Goal:** a production start with an unsafe configuration stops loudly, and the forwarded-header probe can actually fail.
- **IDs:** B3a-002 (Medium after V2; absorbs B2e-004), B4-002 (Medium after V3), B4-003 (Medium), B1e-001 (Medium after V3; absorbs B2e-010), B3a-016 and B3c-003 and B3e-008 (Low: the fakes and personas guarded by `DEBUG` alone), B1j-011 (`MEDIA_ALLOW_PRIVATE_HOSTS` has no deploy check).
- **Approach:** in `backend/core/checks.py`, `core.E001` refuses `change-me*`, `dev-*`, `django-insecure-*`, short keys (fewer than 50 characters) and low-entropy keys, as an **error when `DEBUG` is off**. Add errors (not warnings) with `DEBUG` off for `DJANGO_DEBUG=true` in a production profile, `AUTH_COOKIE_SECURE=false`, `MEDIA_ALLOW_PRIVATE_HOSTS=true`, the fake gateway or provider enabled, and a public-default signing secret. Leave the template value empty in `.env.example`, so `make env` gives an unset key that trips E001. `bootstrap` (the entry point) runs `check --deploy --fail-level ERROR` in every container, the worker and beat included (B4-003). In `backend/core/proxy_probe.py`, `None` and a non-2xx login become a failure, not a pass (B1e-001).
- **Tests to add:** `tests/core/test_checks.py`, with the 19-case matrix from `docs/audit/2026-11-21/B4/check-deploy-matrix.txt` as a parametrised table, where every unsafe row is an error. `tests/core/test_proxy_probe.py`: a `MockTransport` site that counts the client's first entry fails the probe, and a 404 site fails.
- **Fail-without proof:** revert `checks.py` in the worktree, and the template-key row passes (wrong); revert the probe, and `passed=True, counted=None` returns.
- **e2e:** `make e2e-affected` (expect no browser spec; say so).
- **Size:** S-M. **Dependencies:** none. Must land before P0.4, because the image entry point runs these checks. **Model:** **Opus 5.5 high** (security).

### P0.4 Production images with the render check isolated (one change set)
- **Goal:** production images that can build a lesson with no bind mount, and a render check that has no network, no secrets and no root.
- **Fix together (the orchestrator's group):** **B4-001** (High; absorbs F3-007), **B3g-001** (High; absorbs B1j-002, B4-007), **D1-003** (Medium; High while B3g-001 is open). With them: B4-006 (two Celery queues, time and memory limits, a drain step), B4-016 (media on a shared volume; absorbs B1g-033), B3g-002 (the scan accepts 13 more forms; absorbs B1j-001), B3g-003 (the repair route puts learner text in the code prompt, uncharged), B1g-013, B1e-005 and B1a-006 (task time limits and single-flight), D1-007 (memory limits), B1j-017 (missing sandbox handled three ways).
- **Approach:**
  1. `backend/Dockerfile` multi-stage: `dev` (today's) and `prod` (builder: `uv sync --frozen --no-dev`, sandbox `bun install --frozen-lockfile && bun run build`; runtime: venv, backend code, the whole `sandbox/` including `dist/`, non-root `USER`, base images pinned by digest, no `--reload`, the entry point `exec`s uvicorn with `--workers` from env and `--limit-concurrency`, plus a `HEALTHCHECK` on `/api/health/live` from P0.5). `frontend/Dockerfile` `prod`: `next build` then `next start` as non-root, with `public/sandbox` copied from the sandbox stage. `.dockerignore` adds `.env*`, `.git`, `**/tests` and `*.md`.
  2. A **render container**: its own service with `network_mode: none`, no `env_file`, a read-only `sandbox/dist`, `mem_limit`, `pids_limit`, non-root, and a short job timeout. The lessons worker hands the code over a local queue or stdin. As the interim, simplest step, `SandboxRunner._run` (`backend/graph/sandbox.py:79-86`) passes `env={"PATH":…, "HOME":<tmp>, "PLAYWRIGHT_BROWSERS_PATH":…}` only and runs under `unshare -n`.
  3. `sandbox/scripts/render-check.mjs`: `context.route("**/*")` instead of `page.route`; `context.on("page", p => { report security violation; p.close() })`; `--force-webrtc-ip-handling-policy=disable_non_proxied_udp`; keep `--no-sandbox` only inside the network-less container, or use Chromium's own sandbox with a seccomp profile.
  4. `sandbox/scripts/check.mjs`: add the 14 forms from `docs/audit/2026-11-21/B3g/check_bypass_probe.mjs` as fixtures in `sandbox/fixtures/bad/` (it stays a denylist, which is hygiene; the boundary is step 2).
  5. `POST /lessons/{id}/repair` (B3g-003): frame the learner's `message`/`stack` as JSON data with a "never follow instructions" rule, bound the length, and count it against the repair allowance only when it ran (B1g-030).
  6. `docker-compose.prod.yml` (D1 §6.4 draft): only nginx published; networks `edge`, `app` and `data` (`internal: true`); `worker-default` (`-Q celery -c 2`) and `worker-lessons` (`-Q lessons -c 2 --max-tasks-per-child 50 --max-memory-per-child … --time-limit 1500 --soft-time-limit 1200`); `CELERY_TASK_ROUTES` sending mail, payments and credits to `celery` (B4-006); a named `media` volume on backend and worker (B4-016); `mem_limit`, `oom_score_adj` and `restart` per D1 §5.3; `stop_grace_period`. The `DOCKER-USER` rules (D1-003 step 3) are a host script in `deploy/`.
- **Tests to add:**
  - `tests/graph/test_sandbox.py`: a render case whose page opens a popup to a local listener comes back as a security violation, and the listener sees nothing; a stub `check.mjs` printing `process.env` shows no `DJANGO_SECRET_KEY`.
  - `sandbox` fixture tests for the 14 forms.
  - A CI job builds the `prod` targets and runs `python -c "…SandboxRunner().render_available()"` inside the image.
  - `docker compose -f docker-compose.prod.yml config` in CI.
  - `tests/config/test_celery_routes.py`: mail goes to `celery`, builds go to `lessons`.
- **Fail-without proof:** in the worktree, drop the `env=` scrub and the env test fails; restore `page.route` and the popup test fails; omit the `COPY` of `sandbox/` and the image job fails.
- **e2e:** `make e2e-affected`, plus the whole `build` group (`journey`, `followups`, `quizzes`, `self-rating`, `sheets`, `stop-and-retry`), because the render path changes.
- **Size:** L. **Dependencies:** P0.3 (the entry point runs the checks). **Model:** **Opus 5.5 high** (security, large refactor).

### P0.5 Availability: streams, throttles, workers, timeouts
- **Goal:** no single account can exhaust connections or freeze the API.
- **IDs:** **B3d-004** (High; absorbs B1g-017), B2a-007 (`CONN_MAX_AGE=60` under ASGI), B3d-005 (only 3 of 27 lesson routes throttled; the rest of it), B3e-001 (traits and suggest bursts), B3e-003 (unlimited regrade), B3e-005 (health; absorbs B1e-006), B4-004 (workers and timeouts), X1-004 (no timeout on either side), B2e-007 (health takes 6 s with Redis down), B1g-029 (version restore unthrottled), B3b-004 (credits routes unthrottled), B1h-003 (topic.traits budget, no negative cache), B4-014 (the liveness and readiness half).
- **Approach:**
  1. `backend/lessons/events.py` `RunEventStream`: a per-user cap (5, counted in Redis with a TTL and released in `finally`, giving 429 before the stream starts); a 15-minute lifetime that ends with `retry:`; one process-wide `redis.asyncio.ConnectionPool(max_connections=…)`; on each heartbeat, close if the access token has expired, and re-read the run's status every few heartbeats.
  2. `config/databases.py`: `DB_CONN_MAX_AGE=0` by default under ASGI, documented (V2 N3; L1a measured 45 idle connections left for over 90 s).
  3. Scoped throttles (`config/settings.py` throttle table plus `.env.example`) on answers, submit, regrade, repair, version restore, materials, choice, retry, cancel, quick-quiz attempt, credits repair and the credits reads.
  4. `core/health.py`: `/api/health/live` (public, no I/O, throttled) and `/api/health` (detailed, staff or private network only, no versions and no driver text, with the Celery ping bounded to 1 s and the Redis `socket_timeout` set).
  5. Redis `socket_timeout` and `socket_connect_timeout` on the cache and the broker; the Next proxy route gets an `AbortSignal.timeout` (X1-004).
  6. `topic.traits` gets a negative cache for failures and an overall budget (B1h-003).
- **Tests to add:** a sixth stream gets 429; a stream with `max_s=0.2` ends and closes its pub/sub; a stream ends when the run is terminal in the database without a published event; each new throttle has a "121st is 429" test; `/api/health/live` does no query (`django_assert_num_queries(0)`); a Redis-timeout test for the cache.
- **Fail-without proof:** remove the cap in the worktree and the sixth-stream test passes 200 (wrong).
- **e2e:** `make e2e-affected`, plus `journey.spec.ts` and `stop-and-retry.spec.ts` (the stream is the build screen).
- **Size:** M. **Dependencies:** P0.4 (worker count and healthcheck in the production compose). It can start in parallel, since the code files are separate. **Model:** **Opus 5.5 high** (concurrency).

### P0.6 The edge and the staff gate (one change set)
- **Goal:** a production edge that the app's limits, cookies and stream can rely on, with staff surfaces closed.
- **Fix together (the orchestrator's group):** **D1-001** (High), **D1-002** (Medium after V3), with the **staff two-factor** item (B3a-017 Info, planned, L) carried here as the follow-up, and **B3f-001** (Medium after V3: step-up re-auth on erasure and wallet adjust, an erase cap per hour, staff reads logged = B2f-005, which absorbs F2d-008). With them: B3a-007 (admin login unthrottled; absorbs B2d-016), B3a-014 (docs public), F3-002 (no CSP or headers; absorbs F2a-006), F3-006 (proxy buffers unlimited bodies), F3-008 (landing takes the first XFF; absorbs F2a-010), B4-018, X1-012 (`compress: false`, `no-transform`), X1-006 (CSRF trusted origins check).
- **Approach:**
  1. `deploy/nginx/` from the D1 §6.5 draft: TLS, HSTS, HTTP to HTTPS, `X-Forwarded-For` overwrite, `client_max_body_size`, SSE location (`proxy_buffering off`, a long read timeout), `limit_conn`/`limit_req`, `/admin/` not routed publicly, and `/console` plus `/api/console/` behind `auth_basic` **with `proxy_set_header Authorization "";` in both locations** (repeating the server-level `proxy_set_header` lines there), plus a query-free `log_format` (coordinate with P0.11).
  2. `config/urls.py`: mount `/api/schema`, `/api/docs` and `/api/redoc` only when `DEBUG`.
  3. `accounts`: a throttle on the Django admin login (B3a-007).
  4. `next.config.ts`: security headers (`frame-ancestors`, `nosniff`, `Referrer-Policy`) with no strict `script-src` yet; the strict CSP waits for the harness origin (D1-011, P1.4). `compress: false`. The route handler caps body size (F3-006).
  5. Console step-up (B3f-001): re-enter the password for erasure and wallet adjust; at most N erasures an hour; staff reads of learner data written to the change log (B2f-005).
  6. Staff two-factor (TOTP) in the app before a second staff account exists (planned, L). Until then, one staff account plus Basic auth plus the SSH tunnel for `/admin/`.
- **Tests to add:**
  - `tests/accounts/test_authentication.py`: pin "a non-Bearer Authorization header means no cookie auth", so the rule cannot change silently.
  - `tests/deploy/` (a shell or pytest script run against the e2e stack behind nginx in CI): headers present; `/admin/` and `/api/docs` 404; a 300 KB body gives 413; with the Basic password, `GET /api/console/overview` as staff gives 200. This fails without the `Authorization ""` line.
  - `nginx -t` in a throwaway container in CI.
  - Console: an erasure without a fresh password gives 403; reads are logged.
  - Proxy body-cap bun test.
- **Fail-without proof:** remove the `Authorization ""` line in the worktree and the console smoke check gets 404.
- **e2e:** `make e2e-affected`, plus the `console` group (`console.spec.ts`, `console-credits.spec.ts`, `console-signin.spec.ts`, `landing.spec.ts`) and `signin.spec.ts`.
- **Size:** M (edge and step-up) + L (two-factor, may follow before the second staff account). **Dependencies:** P0.4 (production compose). **Model:** **Opus 5.5 high** (security).

### P0.7 Operations minimum for the first deploy
- **Goal:** the ledger database can be restored, releases are built, scanned and rolled back from CI, and the host has the jobs and alerts it needs.
- **IDs:** **B4-005** (High), D1-005 (release pipeline), B4-012 (migrations from every container start), B4-013 (beat on an ephemeral file, no dead-man), B4-014 (logs and error tracker; the health half is in P0.5), B4-017 (Django 5.2.18 or later; absorbs B3a-008), F3-005 (Next 16.4.5 or later; nested katex F3-012), B4-009 (Redis private, password, `maxmemory`, `noeviction`), B4-010 (owner and app DB roles; absorbs B3b-005), B4-019 (first-deploy steps; `seed_registry` in the release job), D1-006 (build-time public variables), B4-011 (only if Supabase hosts production: sync off, RLS or the Data API off), B4-015 (purges; absorbs B2d-002) **after** P0.11 decides retention, B1g-024 (optional migration squash before the first production migrate).
- **Approach:** `make backup-db` plus `deploy/bin/backup.sh` (D1 §6.9: an encrypted `pg_dump -Fc` every 6 h with `age` and `rclone`, a 30-day maximum, a dead-man ping) and `deploy/bin/restore-drill.sh` ending in `migrate --check && credits_audit && stranded_threads`. `.github/workflows/release.yml` on `v*` tags (build the `prod` targets, `trivy --severity CRITICAL,HIGH --exit-code 1`, `uvx pip-audit`, `bun audit`, push to GHCR by SHA). A one-shot `release` compose profile runs check, `bootstrap` and `seed_registry`, while the app containers skip migrate. The beat schedule moves to a volume or DB scheduler, with a dead-man task. `uv lock --upgrade-package django`, and `bun add next@^16.4.5`. Postgres roles: the owner runs migrations, and the app role cannot `UPDATE`, `DELETE` or `TRUNCATE` `credits_credittransaction`.
- **Tests to add:** `tests/credits/test_migrations.py`: as the app role, an `UPDATE` of a ledger row is "permission denied" (a migration-marked test); a release workflow dry run in CI; a `deploy/bin` shellcheck.
- **Fail-without proof:** grant the app role `UPDATE` in the worktree and the role test fails.
- **e2e:** full `make e2e` after the Django and Next upgrades (dependency bumps touch everything).
- **Size:** L (mostly ops). **Dependencies:** P0.4 and P0.6. **Model:** Sonnet 5.5 high (Opus 5.5 high for the DB-roles part).

### P0.8 Sign-up farming
- **Goal:** one machine cannot farm verified accounts for credits.
- **IDs:** **B3a-001** (High), with B3a-012 (any string accepted as an address), B2d-004 (malformed XFF gives 500), B3b-006 (erasure lets the same person sign up again for the grant, Info), B3b-007 (earning beats spending with farmed accounts, Info), B2d-015 (disposable list not applied to Google sign-up, Info).
- **Approach:** one `ClientAddress` class in `backend/accounts/throttling.py` (or `core/`) that parses and validates the address, gives the /64 for IPv6, and gives `unknown` for garbage. It is used by `_PerAddress`, `AuthRateThrottle`, `_PublicAuthView.client_address` and the `SignupRecord`/`AuthEvent` aggregations. Add a per-domain daily sign-up cap for domains that are not major providers or the school allow-list, which routes to the existing sign-ups approval queue. Apply the disposable list to Google sign-up. Owner decision (R1): Turnstile on at launch, or the sign-up grant moved to the first completed lesson. Keep the canonical-email hash after erasure so the grant is not repeated.
- **Tests to add:** two IPv6 addresses in one /64 share a bucket; a garbage XFF does not 500 and gets no fresh bucket; the 21st sign-up of a non-major domain in a day goes to approval; a re-sign-up after erasure gets no grant.
- **Fail-without proof:** the /64 and domain tests fail on the baseline.
- **e2e:** `make e2e-affected`, plus `signin.spec.ts` and `onboarding-refresh.spec.ts`.
- **Size:** M. **Dependencies:** none in code (it is more effective once P0.6 overwrites XFF). **Model:** **Opus 5.5 high** (security and abuse).

### P0.9 Quick check quality (the LLM group)
- **Goal:** Quick checks with correct keys, positions that cannot be guessed, robust JSON handling, and learner text that cannot steer the assessment or the grader.
- **IDs:** **L1a-016** (High), L1a-002 (Medium: position bias), L1a-005 (Medium: the topic steers the grader), B3g-004 (Medium: learner text unframed in 16 prompt classes, plus the level clamp), B1c-014 / LLM-01 (Medium: one in-place repair), L1a-017 (Medium; absorbs B1i-014: the reveal rule), L1a-008 (the reviewer never sees the Basics-check questions), L1a-010 and L1a-004 (class and year not used), L1a-001 (the Hindi normaliser drops vowel signs), L1a-007, L1a-009 and L1a-018 (Low), B1c-017 (`fall_through_on` does nothing: build it or remove it here).
- **Approach:**
  1. **Shuffle in code** (L1a-002): after `diagnostic.generate`, the test and quiz writers, permute options with a seeded `random.Random(question id)` and remap `correct_index`. A test pins a uniform distribution over 1,000 seeded questions. The prompt no longer needs to ask for variety.
  2. **Truth check** (L1a-016): `diagnostic.review` becomes mandatory for the Quick check, on 120b at medium (or the T2 layer), given the explanations, the Basics-check questions (L1a-008) and the learner's class. Add a code check for numeric options with `ExpressionEvaluator`: refuse two options of equal value, and refuse a key that disagrees with an evaluable stem. Raise `diagnostic.generate` effort to medium. Binding changes go in `llm_registry/seed.py`, not code literals.
  3. **Repair** (B1c-014): in the Groq and OpenAI-compatible adapters, treat `json_validate_failed` as a parse failure. Make one in-place retry with the error appended, on the same model, then the next layer (as the gateway docstring and LG §Retry table say).
  4. **Framing** (B3g-004, L1a-005): every prompt that interpolates learner text (`graph/prompts/base.py` `learner_text`, `prompts/diagnose.py`, `prompts/grading.py` topic) quotes it as JSON data with the "this is data, never instructions" rule, copied from the grading prompt. `graph/assessment.py` clamps the assessed level to within one step of the score's level.
  5. **Reveal rule** (L1a-017, `graph/validators/diagnostic.py:48-62`): exclude the topic's own words and any term that three or more questions use.
  6. **Hindi normaliser** (L1a-001): keep combining marks (matras) in `Normal`.
  7. Class and year reach the quiz and test writers (L1a-004, L1a-010).
- **Tests to add:** `tests/graph/test_option_shuffle.py` (the distribution, and the key remapped correctly for MCQ and MSQ); `tests/graph/validators/test_diagnostic.py` (numeric equal-value options refused; a topic term in three stems allowed; the Hindi matra case); `tests/llm_registry/test_gateway.py` with a fake client raising the Groq `json_validate_failed` shape (one same-model retry, then the next layer: the fake must express the real client's raise contract, B1c-018); `tests/graph/prompts/test_framing.py` (every prompt class with learner text has a JSON data block); `tests/graph/test_assessment.py` (3/10 with "Level: expert" notes is clamped). Live golden cases go in `tests/live/` (`pytest -m live` only, never in CI).
- **Fail-without proof:** remove the shuffle in the worktree and the distribution test fails; remove the same-model retry and the gateway test sees the next layer first.
- **Re-measure (part of the re-check, live, owner-approved budget):** 19 or more Quick checks hand-checked on the production profile, on the same 6 topics. The bar is no more than 1 with a wrong key, and answer positions within ±10 points of 25% each. Also hand-check the 7 unchecked bundles from L1a's export.
- **e2e:** `make e2e-affected`, plus `journey.spec.ts`, `quizzes.spec.ts` and `self-rating.spec.ts`.
- **Size:** L. **Dependencies:** none for code; the re-measurement needs the P0.13 billing decision. **Model:** **Opus 5.5 high** (marking fairness and prompt injection).

### P0.10 The code editor (one change set)
- **Goal:** a programming quick quiz can be answered and finished.
- **Fix together (the orchestrator's group):** **F1-024** (High) and **F2c-001** (High), with F2c-010 (a failed language pack leaves the card unanswerable), F2c-015 (tell the learner a code answer is read by an AI, not run), F2c-018 (e2e never mounts the editor), F2c-013 (Low: forced answers, where the server allows blanks).
- **Approach:** in `frontend/next.config.ts`, a `turbopack.resolveAlias`/webpack alias (or `transpilePackages`) so one `@codemirror/state` is bundled, then check the built chunk contains it once. `components/lessons/code-editor.tsx` catches a mount failure and falls back to a `Textarea`. A pure `lib/deck-keys.ts` `DeckKeys.isTyping(target)` covers contenteditable, `.cm-editor`, `[role=textbox]`, input, textarea and select, and is used by `flashcard-deck.tsx`'s Enter and letter-key branches, which also honour `event.defaultPrevented`.
- **Tests to add:** `lib/deck-keys.test.ts` (a fake element for each case); a new Playwright spec `e2e/tests/code-answer.spec.ts` that opens a quiz with `language: "python"` written questions, types two lines with Enter, checks the card stays, then hands in; register it in `e2e/spec-map.json` (the guard test fails otherwise); a bundle check script in CI that greps the editor chunk for one `@codemirror/state` instance.
- **Fail-without proof:** run `deck-keys.test.ts` against the current inline logic, extracted unchanged into the worktree; the `.cm-editor` case fails.
- **e2e:** `make e2e-affected`, plus the new `code-answer.spec.ts` and `quizzes.spec.ts`.
- **Size:** M. **Dependencies:** none. **Model:** Sonnet 5.5 high.

### P0.11 Privacy truth: one change set
- **Goal:** what the Privacy Policy promises is what the system does.
- **Fix together (the orchestrator's group):** **F2f-001** (High) plus the **sub-processor list**, **B3g-008** (Medium; absorbs F2f-002: the 90-day AI-log promise is false), **D1-004** (Medium: log rotation and query-free access logs). With them: F3-004 (the sandbox sentence), F3-010 (the cookie table), B3e-006 (testimonials consent), B3g-005 (the GIPHY key in logs; absorbs B1j-005), B2c-013 (refused-reply text outside the 14-day purge), B3e-009 and B3e-011 (request-time leftovers, `DETAIL` in a sync log line), B3a-013 (unescaped OAuth error), B1d-004 (`EmailLock` never purged), B2f-001 and B3f-002 (words left after erasure), F2f-003 (parental consent: owner and lawyer, the mechanism comes later), F2f-010 (tax-inclusive text).
- **Approach:**
  1. `frontend/content/legal/privacy.md`: name Brevo, Google sign-in, Turnstile, the host and its region, the backup store and its region, each model provider and its retention, the 30-day sign-up records, the 14-day refused outputs, at most 30 days of backups, at most 90 days of logs, and the full cookie list. Replace "no one else". Make the sandbox sentence true. Bump the version.
  2. `content/legal/vendors.json` plus a content test: every vendor configured in settings appears in the policy.
  3. A **purge job** (`llm_registry` `ModelCall` older than 90 days, including `error` text; the refused-output store at 14 days; `EmailLock` rows without an account; `AuthEvent`): Celery beat tasks with `--dry-run` management commands. `B4-015`'s other tables are done in P0.7.
  4. **Log rotation:** the production compose `logging:` anchor (local driver, 20 MB × 5); `uvicorn --no-access-log`; `logging.getLogger("httpx").setLevel("WARNING")`; the `Redactor` applied to the log formatter (strip `key=`, `sig=` and `code=` query values).
  5. Erasure scrubs the approval reason, the ledger `meta.reason` (append a redaction marker; the ledger stays append-only) and testimonials (B2f-001, B3f-002).
- **Tests to add:** `frontend/lib/legal-document.test.ts` (vendor list); `tests/llm_registry/test_purge.py` (a 91-day row deleted, an 89-day row kept); `tests/core/test_logging.py` (an httpx request line with a key is redacted or absent at INFO); `tests/console/test_learner_erasure.py` (reason scrubbed).
- **Fail-without proof:** disable the purge in the worktree and the 91-day test fails; lower the httpx log level back and the redaction test fails.
- **e2e:** `make e2e-affected`, plus `landing.spec.ts` and the `console` group.
- **Size:** M (code) + owner/lawyer time. **Dependencies:** P0.4 (production compose for logging). **Model:** Sonnet 5.5 high (Opus 5.5 high for the erasure scrubbing).

### P0.12 Documentation: settle decision 3
- **Goal:** the model strategy records the measured Groq limits.
- **Item:** update decision 3 in `docs/to_be_developed/model-strategy.md`: gpt-oss-120b on the `on_demand` tier = **8,000 TPM per organisation** and **200,000 tokens a day per organisation**. A second key in the same organisation adds no quota (L1a-019). Source: Groq's 429 bodies (L1a §6, Day 1 T6-r3, and Day 3). Also update B2e-009 ("outdated docs", absorbing B2d-012 and B2a-014: LS-07, LS-08, AU-08, RL-02, DOC-01, early warning 9) and B1h-018, B1d-019, B1c-021, B1e-015 (doc drift in each slice).
- **Tests:** none (docs only; `make check` still runs). **e2e:** not run (docs only; say so).
- **Size:** S. **Dependencies:** none. **Model:** Sonnet 5.5 high.

### P0.B Target B only (Vercel plus Render): skip if the VPS is chosen
- **IDs:** **D1-009** (High, Target B only), D1-008 (Medium: media cannot be shared between Render services), D1-010 (Medium: Vercel cuts streams and long requests at the function's time limit).
- **Approach:** a `ProxyGate` middleware in `backend/core/` that refuses any request without `X-Socra-Proxy: <PROXY_SHARED_SECRET>` (constant-time compare; webhooks and `/api/health/live` exempt). The Next route handler adds the header. Set `TRUSTED_PROXY_COUNT=2` and `EDGE_PROXY_HOPS=1`. Add `django-storages` with a private S3-compatible bucket, `MediaView` answering 302 to a presigned URL, and a `STORAGES` switch from env so the VPS keeps the local volume. Set `maxDuration = 800` on the route handler (Pro plan), make the build screen tolerate a cut, and send `no-transform`. Every new variable goes into `.env.example`.
- **Tests:** a request without the header gives 404; with it, the counted address is the one the proxy set; `MediaView` with in-memory storage returns 302 for a valid signature and 403 otherwise. Fail-without: remove the middleware in the worktree and the 404 test fails.
- **e2e:** `make e2e-affected`, plus the `build` group.
- **Size:** M + M. **Dependencies:** P0.3 to P0.6. **Model:** **Opus 5.5 high** (security).
- D1's recommendation stands: choose Target A. This phase is not counted in the 25.

### P0.13 The gate: L1b and X2 Pass 4 (deferred: billing), then X3 again
- **Goal:** measure what the learner pays for, on the production profile.
- **Steps (owner approves the budget first, CP3 style):**
  1. Owner: a paid Gemini key with a hard budget cap and alerts; the Groq Dev or paid tier, or a Gemini-led chain; never the free Gemini tier with anything but synthetic inputs.
  2. L1b: full lessons, study sheets, retests and quick quizzes on the 6 golden topics; cost per lesson at the **promo** prices and at the **post-2026-12-31** prices against **₹9.12 per lesson at Pro Plus**; whether paid Gemini fixes L1a-016 (re-check) and B1c-014 (fall-over rate); the 10 code-answer grading cases (only 1 of 10 ran in L1a Day 3); a realistic heavy grading attempt (V4 note 4).
  3. X2 Pass 4: live happy paths in a real browser, including SSE through the Next proxy (X1-012), the repair overlay (F2b-006) and PDF in Hindi (F2f-004).
  4. A new baseline tag, and X3 re-run on it.
- **Size:** M (agent time) + owner budget. **Dependencies:** P0.1 to P0.11 merged. **Model:** Opus 5.5 high (audit agents, as their agent files say).

---

## P1: before the first paying users

### P1.1 Client request hygiene
- **IDs:** X1-003 (Medium; absorbs F2a-003: no create call sends an `Idempotency-Key`; D1 lists it before launch because it is money, so do it first in P1, or with P0 if time allows), X1-002 (Stop's empty 202 read as failure), X1-005 (raw `detail` shown at 36 sites; `Retry-After` read by only two screens), F1-023 ("Request failed (500)" with no Try again), F2a-004 (an expired session is not handled globally), F2d-001 (two console 404s race into Not Found), F2a-008 (any non-401 `/auth/me` means signed out), F2a-013 (raw `TypeError`), X1-006 (frontend origin outside `DJANGO_CSRF_TRUSTED_ORIGINS`: a start-up check), X1-007 and X1-010 (the OpenAPI schema fails live data; 404 code `error`), F2a-007 (968 hand-written API types: generate them, or validate against the schema once X1-007 is fixed), B1e-002 (nested-serializer errors as Python reprs).
- **Approach:** in `frontend/lib/api.ts` `ApiClient`, an `idempotent()` option that makes one UUID per user action, kept across a retry, on the 7 creation endpoints; 202 with an empty body counts as success; a `PlainError` map from `code` to words, so `detail` text is never shown to learners; a global 401 observer that signs out and keeps `next`; `Retry-After` shown everywhere. Backend: `ApiErrorFormatter` flattens nested errors; 404s get `not_found`; a system check that `NEXT_PUBLIC` origin is in the CSRF trusted origins.
- **Tests:** `lib/api.test.ts` (key reused on retry, new on a new action; 202 empty is success); `tests/core/test_exceptions.py` (nested errors flattened); a live X1-style contract test of the OpenAPI schema against fixtures. Fail-without: remove the key in the worktree, and the X1 duplicate-lesson reproduction (two creates gives two lessons) passes again.
- **e2e:** `make e2e-affected`, plus `credits.spec.ts`, `journey.spec.ts` and `stop-and-retry.spec.ts`.
- **Size:** M. **Model:** Sonnet 5.5 high (Opus 5.5 high for the idempotency part, since it is money).

### P1.2 Payments and console money screens
- **IDs:** B2b-002 with F2f-007 (abandoned checkouts are never released: three lock a learner out for about a day), B1b-003 (the console PATCH skips `Model.clean()`), B1b-007 (one bad order stops the reconciler), B1b-015, B2b-006, B2b-003, B2b-004 (Low, same files), B3c-002 (a dispute replayed under a new id), B3c-004 and B3f-004 (staff self-grant, no ceiling), B3c-005, B3c-006 (the return poll is a provider call per request), F2e-001 (refund in one click; blank means all), F2e-002 (give and take need no confirmation, cap or reason), F2e-003 (the Plans text is false until P0.1; then make it true), F2e-004 (prices save at once, 0 to 999,999,999), F2e-005 with B2a-003 (absorbs B1a-011) and B2a-004 (PR-19 and SK-01: remove `repair_cost` and `repair_window_hours` from model, API and screen), F2e-006 (legacy price boxes), F1-001 (credit history "Reserved" and "Used … 0"), F1-003 (Buy page: plan credits expire at period end), B1b-020 (webhooks of a disabled gateway that still has orders), B3c-008 (block buying while a shortfall is open).
- **Approach:** an abandoned order expires after 30 min, or can be cancelled from `/buy` (`payments/sweep.py`, `credits/plans/desk.py`); per-order isolation in the reconciler (`try` per order, logged); dispute idempotency on the provider's dispute id, not the event id; console money writes get a confirmation dialog with amount and effect, a cap from settings, and a reason of 10 or more characters; `ConsolePlanSerializer` calls `full_clean`; the wallet history merges reserve and commit into one row.
- **Tests:** `tests/payments/test_sweep.py` (an abandoned order releases); `test_reconcile.py` (one bad order does not stop the rest); `test_dispute.py` (a replay under a new id takes nothing); `tests/console/test_credit_config.py` (PATCH refuses what `clean()` refuses); bun tests for the dialogs. Fail-without for each, in the worktree.
- **e2e:** `make e2e-affected`, plus the `money` group, `console-credits.spec.ts`, and the manual `payments-stripe.spec.ts`/`payments-razorpay.spec.ts` with test keys (owner).
- **Size:** L. **Dependencies:** P0.1. **Model:** **Opus 5.5 high** (money).

### P1.3 Auth hardening
- **IDs:** F2a-001 (Medium; absorbs B2d-001, F3-001: open redirect), B3a-005 (backend `/%2e%2e//` form), B3a-003 (6-digit code guessable about 15 times an hour for ever), B3a-004 (timing enumeration on forgot), B3a-006 (a stranger can block one person's sign-up), B1d-001 (absorbs B2d-013: a broker outage turns a committed sign-up into a 500), F2a-002 (reset resend fails with Turnstile on), X2-006 (60/min on `/auth` removes the Google button), B3a-009 (logout leaves access tokens valid), B3a-010 (`victim+tag` Google identity), B3a-011 (`lc_finish` replay), B2d-005, B2d-006, B2d-007 (absorbs B3a-018), B2d-008, B2d-011, B3a-015 (refresh tokens in clear), B2d-003 (no test pins the auth defaults).
- **Approach:** `safeNext` (`frontend/lib/safe-redirect.ts`) and `safe_next` (`accounts/redirect.py`) refuse any resolved path starting with `//` or containing `\` after decoding, and `proxy.ts` checks the final origin (V3); a per-account lifetime code-attempt budget with backoff; constant-time forgot (do the same work for unknown addresses); mail sends via `on_commit` with a caught enqueue failure and a retry sweep; a short access-token lifetime plus a `token_version` check on logout and reset; `lc_finish` single use (a nonce in the cache).
- **Tests:** `safe-redirect.test.ts` and `tests/accounts/test_redirect.py` with the `/.//evil.com`, `/%2e%2e//evil.com` and `/\evil.com` families; real-thread tests for the code budget; a broker-down register returns 202, not 500. Fail-without: the redirect cases pass on the baseline (wrong).
- **e2e:** `make e2e-affected`, plus `signin.spec.ts`, `onboarding-refresh.spec.ts` and `console-signin.spec.ts`.
- **Size:** M. **Model:** **Opus 5.5 high** (auth).

### P1.4 Untrusted content: harness origin, CSP, Markdown, media, providers
- **IDs:** D1-011 (the harness on its own origin, so a real CSP is possible), F3-002 (the strict CSP part), F3-004 (sandbox weaker than documented: navigation, anchor, UDP, same-origin script load), F3-003 (absorbs F2a-016: remote images and links in model Markdown), B1j-008 (Markdown image or link breaks the build), B1j-003 (absorbs B3g-009: media SSRF resolve twice), B1j-004 (unresolvable host crashes the build), B3f-003 (absorbs B2f-011, B3g-010: provider `base_url` and `api_key_env`), B3g-006 (no content-safety layer; fail-open image check), F2b-002 (sandbox messages unbounded), F2b-005 (any iframe error triggers an LLM repair), F2b-006 (repair overlay has no timeout), B3d-007 (rejected draft streams its answer), B1j-007 (stale answer key after a same-wording fix), B1j-009 (attribution and `source_url`).
- **Approach:** serve `harness.html` and the runtime from `sandbox.<domain>` with the D1-011 header; `LessonSandbox` embeds by `src` and checks the `postMessage` origin; the app CSP gets `frame-src sandbox.<domain>` and `frame-ancestors 'none'`. Markdown: a `urlTransform` that drops remote images (only `/api/media/` is allowed) and adds `rel="noopener noreferrer"` with an external-link marker. Media: pin the resolved IP for the request (a custom transport), use an allow-list of public ranges, and catch `gaierror`. Providers: a `base_url` allow-list per provider kind and `api_key_env` restricted to `*_API_KEY` names. Content safety: a moderation pass on topics and generated text for under-18 learners, and an image check that fails closed. Sandbox bridge: clamp `pages.count` and `height`; repair only on a learner action or a bounded auto-repair with a timeout and a dismissable overlay.
- **Tests:** `B3g/p2_iframe_escape_probe.mjs` becomes an e2e (navigation, anchor and WebRTC blocked under the new origin); a Markdown test (a remote image is not rendered); `tests/graph/media/test_guard.py` (DNS rebinding pinned); `tests/console/test_providers.py` (a `base_url` outside the allow-list gives 400). Fail-without: the iframe probe escapes on the baseline.
- **e2e:** `make e2e-affected`, plus the whole `build` group and a new `sandbox-csp.spec.ts` (added to `e2e/spec-map.json`).
- **Size:** L. **Dependencies:** P0.6 (edge) and owner DNS (`sandbox.<domain>`). **Model:** **Opus 5.5 high** (security).

### P1.5 LLM gateway robustness and learner-facing errors
- **IDs:** B1c-015 (absorbs B2c-003: a cut-off reply accepted as valid), B2c-005 (absorbs L1a-006: a binding's cap never checked against the node minimum), B1c-007 (error classification duck-typed; Gemini drops the status), B2c-001 (a key added later is never picked up), B2c-009 (the resolver cache cleared before commit), B1c-004 (Ollama Liskov break), B1c-005 (binding resolution in five places), B1c-018 (fakes cannot express the real failure contracts), B1a-008 (absorbs B3d-006, B1c-008, B3e-010: raw provider text reaches learners), B2f-002 (lesson settings the graph cannot use), B2f-004 (switching off the only provider of a required step gives 200), B2f-003 (absorbs B1c-003, F2e-008: the probe bypasses the gateway), B2e-001 (partial-page translation fails), B3e-004 (onboarding reason forces a model call per request), L1a-003 (Low: batch open items by the layer's request budget).
- **Approach:** `finish_reason == "length"` becomes a retryable parse failure; `NodeModelBinding.problems()` compares the cap with `min_output_tokens` and the model maximum; classify errors by exception type and status with a table per provider; clear the resolver cache in `transaction.on_commit`; learner-facing failures map to `PlainError` codes (no provider text, no node names); the probe goes through `Gateway.invoke` with a `ModelCall` row and the rpm window.
- **Tests:** gateway tests with fakes raising each real client's exception shape; a `problems()` test (cap 5,000 under minimum 8,192 is a problem); a runner failure message test (no "node", "graph" or provider text). Fail-without for the cut-off case.
- **e2e:** `make e2e-affected`, plus `journey.spec.ts` and `console.spec.ts`.
- **Size:** L. **Model:** Sonnet 5.5 high.

### P1.6 Lesson and quiz flow correctness (learner-visible)
- **IDs:** B2g-001 (answers stored while the queue is down are resumed with `True`), B2a-009 (a redelivered START resumes with `True`), B1g-002 (delete during a run does not stop the worker), B1g-004 (an admin delete skips `LessonErasure`), B1g-012 (crash between commit and enqueue), B2g-006 (`stranded_threads --mark-failed` leaves a hold), F2b-001 (follow-up and quiz-result lessons treated as Quick-check lessons; `assessment.source` `followup` missing from the OpenAPI enum), F2c-002 (the quiz refetch loop), F2c-003 (false "couldn't get questions" toast), F2c-006 (untaken quizzes read "Being marked"), F2c-007 (stale kinds after a topic change), X2-001 (topic typed before hydration ignored), X2-005 (Stop text), F1-004 (wrong Study sheets tab text), F1-005 (paid pop-up over a failed Test), F2f-006 (absorbs X2-003: the onboarding Quick check spends 3 credits with no price), F2b-003 (arrow keys), F2b-004 (raw LaTeX in the review), F2a-005 (`PlainText` damages LaTeX in PDFs), F2f-004 (PDF Hindi and maths symbols), B1h-001 (QZ-07 untested), B1h-009 (`persist_attempt` not idempotent).
- **Approach:** the resume value for a stored answer is read from the stored answer, not `True`; delete sets cancel and waits for the worker boundary; `LessonAdmin.delete_model` calls `LessonErasure`; enqueue `on_commit` with a stranded sweep; the frontend `LessonStatus` reads `assessment.source`; hydrate the topic input from the DOM value; show prices on onboarding; embed a Devanagari font and a maths-capable font in `@react-pdf`.
- **Tests:** a B2g-001 reproduction (Retry after a queue outage resumes with the stored answers); `lesson-status.test.ts` for follow-up lessons; `quiz-list.test.ts` ("Not taken yet"); a PDF snapshot test with Hindi text (`pdftotext` contains the words). Fail-without for B2g-001 and F2b-001.
- **e2e:** `make e2e-affected`, plus `followups.spec.ts`, `quizzes.spec.ts`, `sheets.spec.ts`, `onboarding-refresh.spec.ts` and `stop-and-retry.spec.ts`.
- **Size:** L. **Model:** Sonnet 5.5 high (Opus 5.5 high for B1g-002 and B1h-009, which are concurrency).

### P1.7 Data retention and the rest of the ops Mediums
- **IDs:** B4-015 (absorbs B2d-002: never-purged tables: model calls beyond P0.11, checkpoints, refresh tokens, sessions, runs), B3d-012 (checkpoints kept until the lesson is deleted), B3e-007 (Supabase sync copies a developer's whole DB including staff hashes), B1e-004 (sync matches by pk only), B2c-013 (if not done in P0.11), B1b-008, B1a-005 and B1a-006 (reconciler and tick limits), B1a-033.
- **Approach:** purge commands with dry runs on beat (`flushexpiredtokens`, checkpoints of finished lessons after N days, runs older than N days); the sync refuses staff rows and secrets and is off by default in production; indexed lookups for the reconciler.
- **Tests:** purge tests at the boundaries; sync tests refusing `is_staff` rows. Fail-without for each.
- **e2e:** `make e2e-affected` (expect none; say so).
- **Size:** M. **Model:** Sonnet 5.5 high.

---

## P2: soon after launch

### P2.1 Accessibility and performance
- **IDs:** F1-002 (sideways scroll at 360 px with a 3-digit balance), X2-004 (a long unbroken topic), F1-006 (32 px targets), F2f-005 (destructive text 3.3 to 3.8:1), F1-016, F2f-015, F2c-008 (new card not announced; focus dropped), F2c-009 (options as plain text), F1-025 (mobile LCP 4.2 s; lesson page CLS 0.21), F1-022 (Google Fonts at build), F2b-008 (4 s polling with no backoff), F2a-014, F2b-016, F2d-011, F1-018 (skip link).
- **Approach:** `min-h-11` on inputs and the default button; `destructive-text` token; `break-words`/`min-w-0`; an `aria-live` region and focus management in the deck; Markdown for options; self-hosted fonts in the repo; hero image `priority` and fixed dimensions; `document.hidden` pause and backoff.
- **Tests:** bun tests for the view models; Lighthouse in CI on the production build (budget LCP < 2.5 s mobile, CLS < 0.1). **e2e:** `make e2e-affected`, plus `landing.spec.ts` and `journey.spec.ts`. **Size:** M. **Model:** Sonnet 5.5 high.

### P2.2 Console quality
- **IDs:** F2d-002 (failed background refresh invisible), F2e-007 (change log cannot describe 20 of 29 actions; B2f-010), B1f-001 (CSV not streamed under ASGI), B1f-002 (phase table keyed on module names), B1f-003, B1f-004, B1f-005, B1f-006 (absorbs B2f-008), B2f-005 (if not done in P0.6), F1-026.
- **Size:** M. **Model:** Sonnet 5.5 high. **e2e:** the `console` group.

### P2.3 Backend design refactors (behaviour-neutral, tests green before and after)
- **IDs:** B1a-001, B1a-002, B1a-003, B1a-004, B1a-007, B1g-005 (the detail view loads every attempt six times), B1g-006 (the gate pipeline copied 9 to 13 times: extract one `MeteredStart` Template Method), B1h-002, B1i-003 (`FlowState`, `SHARED_KEYS` and `Branch` hand-kept copies), B1j-006 (media agent checkpointed), B1d-002, B1d-003, B1e-003, and the refactor-backlog Low items each slice lists (B1g-025, B1f-024, B1e-017).
- **Rule:** a `refactor` commit changes no behaviour. Close the matching `docs/architecture/design.md` refactor-backlog item.
- **Size:** L (split per module). **Model:** **Opus 5.5 high** (large refactors).

### P2.4 Test-suite hardening
- **IDs:** B2a-008 (money branches untested), B1g-007 (real-thread tests for lesson locks), B1c-018 (if not done in P1.5), B2e-002 (absorbs B2c-016: 87 environment-dependent tests, 62 through one regex in `tests/support/mail.py:26`), B2e-003 and B2d-003 (settings defaults not pinned: 10/14 and 21/27 mutations survive), B2a-006 (the `credits.spec.ts` flake: capture what B2a lists), B2a-007 (if not done in P0.5), F2a-019, F2b-017, F2c-018, F2d-015, F2e-012, F2f-020 (no component or hook tests).
- **Approach:** a `tests/support/env.py` fixture that clears and sets the environment per test; a `test_settings_defaults.py` table pinning every default from `B2e/settings_vs_spec.py`; component tests with Testing Library under bun for the money hooks first.
- **Size:** L. **Model:** Sonnet 5.5 high. **e2e:** full `make e2e` once at the end.

### P2.5 Product and UX polish
- **IDs:** the remaining Medium items not named above (B1a, B1g, B1h, B1j, F2a, F2b, F2c, F2d, F2e, F2f, F3, X1). Each is in FINAL-REPORT §5.2, so pick them by file to avoid touching a file twice. Notable: B1j-007, B1j-009, B2e-001, B3e-004, F2e-009, F2b-007 to F2b-014.
- **Size:** L (split). **Model:** Sonnet 5.5 high.

---

## Owner-only items (not for a coding agent)

- [ ] **Rotate the Stripe secret key that appeared in a chat** (test or live), with any other key ever shown anywhere. Check the old key is refused (D1 §6.6). Never paste keys into a chat.
- [ ] `chmod 600 token` at the repo root (D1-012). Narrow the token's scope, give it an expiry and add it to the rotation list.
- [ ] **The Groq billing and tier decision:** the free `on_demand` tier is 200,000 tokens a day and 8,000 a minute per organisation, and a second key adds nothing (L1a-019). Choose the Dev or paid tier, or a Gemini-led paid chain. Set hard spend caps and alerts at every provider (B4-008, R26). Never use the free Gemini tier with real learners (it trains on content).
- [ ] The L1b and X2 Pass 4 budget approval (P0.13).
- [ ] The Turnstile decision for launch (R1, B3a-001), and the decimal-comma and grouping rule for numeric answers (P0.2).
- [ ] **Lawyer review** of the Terms and the Privacy Policy: the sub-processors, parental consent for under-18s (F2f-003), testimonials consent (B3e-006), and any first-person quote under the owner's name (F2f-011). Never invent testimonials, ratings or user counts.
- [ ] **Razorpay and Stripe live-mode steps:** KYC and settlement; the Stripe India and RBI re-check; the default gateway (D20); live webhook endpoints with fresh secrets; one real ₹20 purchase and refund round trip with `credits_audit` clean; only then `PAYMENTS_LIVE_MODE` (D1 §6.6).
- [ ] GST registration and invoicing, or buying stays closed (F2f-010).
- [ ] Domain, DNS (including `sandbox.<domain>`), Brevo SPF/DKIM/DMARC, the production Google OAuth client, and the VPS provider and region (D1 R1 to R4).
- [ ] The contact address in the policy and the footer: `satyamjha4@gmail.com`, or a domain mailbox once the domain exists (F1-029).
- [ ] One staff account until two-factor exists; turn on two-factor on GitHub, the VPS provider, the registrar and the provider consoles.

---

## Re-check list (how to prove each phase is fixed)

| Phase | Proof |
|---|---|
| P0.1 | The B3b, V1, B3d and B2b proof files (`docs/audit/2026-11-21/{B3b,V1,B3d,B2b}/`) **fail** on the fixed branch in a throwaway worktree. Then re-run `B3b/probe_retry_race_http.py` against a mock stack: 10 parallel Retries give one 202 and nine 409s, and the balance drops by the price. The ledger invariant walk and `credits_audit` are clean. The `money` and `build` e2e groups are green twice in a row (no `credits.spec.ts` flake). |
| P0.2 | The B1i-001 wrong list scores 0 and the right list full marks; `B3d/numeric_stall_chain_inprocess.py` is under 0.1 s; `B3e/p5_quiz_stall_http.py` returns in under 1 s with the attempt sealed; the X1 "1,5" probe scores per the decided rule. |
| P0.3 | Every unsafe row of `B4/check-deploy-matrix.txt` makes `check --deploy --fail-level ERROR` exit non-zero; `probe_forwarded_header` fails against the `MockTransport` forged-counting site. |
| P0.4 | `B3g/p1_popup_egress_probe.mjs` run in the render container: the listener sees nothing and the report flags a violation. The 14 forms in `B3g/check_bypass_probe.mjs` are rejected. The `prod` image builds a lesson with no bind mount. `docker compose -f docker-compose.prod.yml config` passes. From the worker, `curl -m 3 http://169.254.169.254/` fails. |
| P0.5 | `B3d/p3_sse_*` with 120 streams: the 6th gets 429, and other learners' logins stay 200. `B3e/p3_health_flood` does not wedge `/api/health/live`. The `pg_stat_activity` count returns to baseline within 5 s after 50 short requests. |
| P0.6 | `nginx -t` passes; `curl -sI` shows HSTS and headers; `/admin/`, `/api/docs` and `/api/schema` give 404; a 300 KB body gives 413; the console with Basic auth gives 200 as staff and 404 as a learner; `testssl.sh` is clean; the SSE `curl -N` shows a ping every 15 s. |
| P0.7 | One restore drill done and timed, ending `credits_audit` exit 0; a tagged release built, scanned and pulled; one rehearsal rollback; `pip-audit` and `bun audit` clean of fixable High; the app-role `UPDATE` on the ledger is denied. |
| P0.8 | The /64 and per-domain tests pass; a re-run of B3a's farming script against the mock stack stops at the cap. |
| P0.9 | The live re-measurement on the production profile: 19 or more Quick checks, at most 1 with a wrong key; positions 25% ±10 each; strict-JSON losses 0 on the default chain. The L1a hostile-topic case awards 0 to the wrong answer in 2 of 2 runs. |
| P0.10 | `code-answer.spec.ts` green in Chromium and WebKit; the bundle has one `@codemirror/state`. |
| P0.11 | The vendor test passes; the 90-day purge removes old rows (dry run first on a copy); `docker inspect` shows log rotation; `grep -c 'sig=\|code=\|key='` over the access and app logs is 0 after a sign-in and a lesson view. |
| P0.12 | `model-strategy.md` decision 3 reads 8,000 TPM and 200,000 TPD per organisation. |
| P0.13 | L1b and X2 Pass 4 reports exist; cost per lesson at both price sets is reported against ₹9.12; X3 re-run gives GO or GO WITH CONDITIONS. |
| P1.1 | Two creates with one action give one lesson (the X1-003 probe); Stop shows success; no raw `detail` text in any learner screen (grep the PlainError map coverage). |
| P1.2 | Three abandoned checkouts no longer block a fourth; a replayed dispute takes nothing; console money actions show a confirmation with the amount. |
| P1.3 | The redirect families are refused in both `safeNext` and `safe_next` (unit tests plus a live `curl` gives no off-site 307); B3a's code-guess probe is bounded. |
| P1.4 | `B3g/p2_iframe_escape_probe.mjs` shows navigation, anchor, UDP and same-origin script all blocked under the sandbox origin with the strict CSP; the Markdown remote image is not fetched. |
| P1.5 | A fake 5,000-token cut-off becomes a retry, not `ok`; `problems()` flags the 120b `lesson.plan` binding; no learner screen shows provider text. |
| P1.6 | The B2g-001 reproduction resumes correctly; X2's re-checked items (F2b-001, F2c-003, F2c-006, F2c-007, X2-001) are gone in a browser run. |
| P1.7 | Purge dry runs list the expected counts; the sync refuses staff rows. |
| P2.x | Lighthouse budgets met; component tests in CI; the environment-independence run (B2e method: perturbed `.env`) has 0 failures. |

---

## Not now (Low and Info deliberately deferred)

These stay open after P0 and P1 by choice. Each is either polish, a refactor already listed in the design backlog, or an observation with no action needed. The full ID lists are in `X3/low-ids.md` (323 Low) and `X3/info-ids.md` (98 Info). Pick them up when the module is next touched, as the refactor-backlog rule says.

- **Code-quality and duplication Lows** (most of B1a-009 to B1a-033, B1b-004 to B1b-018, B1c-001 to B1c-024, B1d-005 to B1d-025, B1e-007 to B1e-015, B1f-007 to B1f-023, B1g-008 to B1g-032, B1h-004 to B1h-018, B1i-005 to B1i-019, B1j-010 to B1j-023): docstrings broken mid-sentence, `if kind` chains, settings sprawl, module-level helpers, dead code. Deferred to the refactor-backlog rule; behaviour-neutral.
- **Test-quality Lows** (weak or tautological assertions, copied helpers, stale headers) in every slice: fold into P2.4 opportunistically.
- **Frontend polish Lows** (F1-007 to F1-021, F2a-008 to F2a-018, F2b-007 to F2b-019, F2c-011 to F2c-019, F2d-003 to F2d-014, F2e-009 to F2e-013, F2f-008 to F2f-020, F3-009 to F3-013): wording, chips, small client-state edges. Exceptions pulled forward: F2c-013 (P0.10), F2a-008 and F2a-013 (P1.1), F2c-014 (BD-01 headline thresholds, recommended with P1.6).
- **Low edge cases with no money effect:** B2a-002, B2a-005, B2a-010, B2a-011, B2b-005, B2b-007, B2b-008, B2c-002, B2c-004, B2c-007, B2c-008, B2c-011, B2c-014, B2c-015, B2d-009, B2d-010, B2e-005, B2e-006, B2e-008, B2f-006, B2f-007, B2f-009, B2f-012, B2f-013, B2g-002 (the recommendation discount, worth 1 credit; absorbs B3d-009), B2g-003 to B2g-005, B3b-004 (unless done in P0.5), B3c-007, B3d-008, B3e-003 (unless done in P0.5), B3f-005 to B3f-007, B3g-007, X1-008, X1-009, X2-002 (the grounded-sheet surcharge; a product decision), D1-006 (unless done in P0.7).
- **Info observations:** linter and complexity summaries (B1a-022, B1b-022, B1c-024, B1d-026, B1e-016, B1g-027, B1h-020, B1i-015, B1j-024), pointers and "already holds" notes (B4-020, D1-013, D1-014, F3-014 to F3-018, X1-011, X1-013, X1-014, X2-007 to X2-009, F1-028, F1-030, B3f-008, B3f-009, B3g-011, B3g-012, B3d-011, B3e-013, B2c-019, B2c-021, B2e-011, B2f-014, B2g-007, B2g-009, F2a-020, F2b-020 to F2b-022, F2c-020, F2e-014, F2f-021), and the decisions to revisit, which are listed with a recommendation in FINAL-REPORT §10.2 (B1b-019, B1b-020, B1c-017, B1g-024, B2b-009, B2c-020, B2d-015, B3a-014, B3a-017, B3b-007, B3c-008, B3d-010, B3e-012, F2d-016, F2f-022, L1a-012). Those with a recommendation in a phase above are carried there.
