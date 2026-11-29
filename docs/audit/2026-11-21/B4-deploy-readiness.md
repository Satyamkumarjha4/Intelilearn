# B4 — Backend production readiness

## 1. Header

- **Stage:** B4, backend deploy readiness. Code and config reading only, plus `manage.py check --deploy` and small in-process probes. No Docker, no browser, no stack, no network.
- **Agent:** `audit-b4` run as a general-purpose agent on Sonnet 5.5 (effort as set by the orchestrator).
- **Baseline:** tag `audit-baseline-2026-11-21`, commit `c56dc680c3c238d948894a63bb2b21cc09182bcb`. The working tree was clean of code changes: `git status` showed only `docs/audit/`, `prompt` and the orchestrator's edit to `AUDIT-RULES.md`.
- **Date:** 2026-11-26. **Mode:** none (no live calls). **Live tokens and spend:** 0.
- **How the checks were run:** a throwaway worktree of the tag (`../socra-proof-B4`, removed at the end; it has no `.env`), `env -i` with dummy placeholder values, inside `unshare -rn` (a network namespace with no network), with the repo's own `backend/.venv` interpreter. No `LLM_TRACING`, `LANGSMITH_*` or `LANGFUSE_*` variable was set. Every secret-shaped value used was an obvious dummy; none is quoted here.
- **Evidence files** (in `docs/audit/2026-11-21/B4/`): `check-deploy-matrix.txt` (19 one-change-at-a-time runs of `check --deploy`), `p1_sync_views_serialised.py` and its `.out`.
- **Limits:** I could not build an image, run Docker or measure memory and image size, so those are estimates marked as such. The registry-fake check (`llm_registry.E001`) needs a reachable database; I read it but could not run it against rows.

## 2. Summary

The backend is a well-guarded **development** stack, and no production deployment exists yet. There is no production image, no production process definition, no backup, no error tracking and no alerting. The deploy checks are good at what they cover (the fake gateway, fake sign-in provider, outbox mailer, console mailer, fake LLM key and live Stripe keys each stop a `DEBUG=false` start) and weak at the one thing the audit already proved exploitable: the signing key.

1. **There is nothing to deploy yet** (B4-001). `backend/Dockerfile` runs `uvicorn --reload` as root with dev dependencies, and does not copy the `sandbox/` sources the lesson builder needs (they exist in dev only through a bind mount), so a production container would fail every lesson build. The frontend image is `next dev`.
2. **`check --deploy` lets the documented mistakes through** (B4-002), proven in the matrix: the `.env.example` key placeholder, a 5-character key, `DJANGO_DEBUG=true` and `AUTH_COOKIE_SECURE=false` all exit 0. Hosts, CSRF origins, the database and Redis passwords, the public URLs and the sender address all keep silent development defaults, so "required variable missing" never fails loudly except for four variables.
3. **One uvicorn process serves every sync view one at a time** (B4-004). Proven: three one-second sync views "at once" take 3.0 s, because Django hands them all to asgiref's single-thread executor. Scaling needs `--workers`, and the stalls in B3d-002/B3e-002 and the 6 s health check each freeze a whole process.
4. **No backups and no restore plan** (B4-005), and one Celery queue with four slots shared by lesson builds (minutes each), sign-in mail and payment reconciliation (B4-006). The worker that runs learner-steerable code holds every secret (B4-007). Nothing bounds model spend (B4-008).
5. **Redis is one unauthenticated-by-default server** that holds the queue, the cache (pickle), locks, throttles and pub/sub (B4-009), and a lost queue strands held credits.

| Severity | Count | IDs |
|---|---|---|
| Critical | 0 | |
| High | 8 | B4-001, B4-002, B4-004, B4-005, B4-006, B4-007, B4-008, B4-011 |
| Medium | 10 | B4-003, B4-009, B4-010, B4-012, B4-013, B4-014, B4-015, B4-016, B4-017, B4-019 |
| Low | 1 | B4-018 |
| Info | 1 | B4-020 (what already holds) |

Sections: 3 launch-blocking list (ordered), 4 findings, 5 production environment variables (names only), 6 what is good, 7 first production deploy checklist, 8 coverage ledger, 9 commands run.

## 3. Launch checklist: items that block launch (ordered)

The order is the order in which each item has to be true. "Who" is the owner of the work. Everything here also appears in a finding and in the deploy checklist (section 7).

| # | Blocker | Finding | Who | Size |
|---|---|---|---|---|
| 1 | A production backend image (multi-stage, non-root, no dev dependencies, with the `sandbox/` sources and built runtime, pinned bases, a healthcheck) and a production frontend image (`next build` and `next start`) | B4-001 | code | M |
| 2 | A fresh `DJANGO_SECRET_KEY` (at least 50 random characters) that `check --deploy` can enforce, `DJANGO_DEBUG` false enforced, `AUTH_COOKIE_SECURE=true` enforced; the other production variables set explicitly (section 5) | B4-002 | code (S) + owner | S |
| 3 | `check --deploy --fail-level ERROR` is the first command of every container and of the release job (web, worker, beat), not something someone remembers | B4-003 | code | S |
| 4 | Postgres with backups switched on, a written restore procedure and one restore drill that ends with `manage.py credits_audit` clean | B4-005 | owner / D1 | M |
| 5 | Two database roles: the owner that migrates, and a runtime role that cannot touch the ledger trigger; if Supabase hosts production, RLS on (the roadmap's `scripts/enable_rls.sql`, not built) and `SYNC_LOCAL_TO_SUPABASE=false` | B4-010, B4-011 | code + owner | M |
| 6 | Redis private, password set, persistence on (AOF) or a managed Redis that persists, TLS scheme supported if it is remote | B4-009 | D1 + code (S) | S |
| 7 | Several uvicorn workers, a request time limit at the edge, Redis socket timeouts, and the numeric-answer stall fixed (B3d-002, B3e-002) | B4-004 | code + D1 | M |
| 8 | Separate Celery queues (lessons vs everything else), task time limits, memory limits, `stop_grace_period` and a drain step in the runbook | B4-006 | code + D1 | M |
| 9 | The render check moved out of the secret-holding worker, or run with a scrubbed environment, as non-root (B3g-001) | B4-007 | code | M |
| 10 | Hard monthly spend caps and a budget alert at every provider key in use; a paid Gemini key (the free tier trains on content) | B4-008 | owner | S |
| 11 | Release step runs migrations once as the owner role, not from every web container (and starts nothing until it finishes) | B4-012 | code + D1 | S |
| 12 | Health: a cheap liveness route, a readiness route with timeouts, container healthchecks; an error tracker; an alert on failed Celery tasks and on "beat or worker silent" | B4-013, B4-014 | code + D1 | M |
| 13 | A shared volume or object storage for lesson media, in the backup plan | B4-016 | code / D1 | M |
| 14 | Purge jobs for the tables that grow without a limit, and the 90-day AI log promise made true or reworded (B3g-008, B2f-002, B2d-002) | B4-015 | code + owner | M |
| 15 | Django 5.2.18 or later; `pip-audit` on the lock before the first deploy | B4-017 | code | S |
| 16 | The first-deploy steps in section 7 written into the runbook (the registry seed is not part of `bootstrap`) | B4-019 | D1 | S |

Items that are not blockers but are cheap: the HTTP-level settings in B4-018, a crontab for the purge (B4-013), and logging format (B4-014).

---

## 4. Findings

### B4-001 — There is no production image or process definition: the backend image runs `--reload` as root with dev dependencies and cannot build a lesson without a bind mount
- Severity: High
- Confidence: Likely (from the files; not built, because I may not start Docker)
- Category: deploy
- Where: `backend/Dockerfile:1-34`; `docker-compose.yml:15-36, 115-131`; `frontend/Dockerfile`; `backend/.dockerignore`; `.gitignore:34-35`
- Evidence:
  ```
  FROM python:3.12-slim                       # single stage, floating tag, no USER (root)
  RUN … uv sync --frozen --no-install-project  # includes the dev group (pytest, xdist, ruff)
  COPY --from=sandbox package.json bun.lock /sandbox/   # ONLY the manifests of the sandbox
  RUN cd /sandbox && bun x playwright install --with-deps chromium
  CMD ["uvicorn", "config.asgi:application", …, "--reload"]
  ```
  `SANDBOX_DIR` defaults to `BASE_DIR.parent / "sandbox"` = `/sandbox` (`settings.py:~192`). `SandboxRunner.available()` needs `/sandbox/scripts/check.mjs`; `render_available()` also needs `/sandbox/dist/runtime.js` (`graph/sandbox.py:54-71`). In the image only `package.json`, `bun.lock` and `node_modules` exist; `scripts/` and `dist/` arrive through the compose bind mount `./sandbox:/sandbox` and the `sandbox-build` service. `sandbox/dist/` and `frontend/public/sandbox/` are git-ignored build products.
- Impact:
  - A container started from this image without the bind mounts raises `SandboxError("The sandbox is not installed …")` at the first lesson's code step (`FailureMessage` shows the learner "The code sandbox could not run"), so **no lesson can be built**.
  - It also serves with `--reload` (file watcher in production), runs as root, carries pytest and ruff, and has no `HEALTHCHECK`. Only `db` and `redis` have healthchecks in compose; `backend`, `worker` and `beat` have none.
  - The frontend image runs `next dev` (F3-007), and a production frontend also needs `frontend/public/sandbox` built before `next build`/`next start`.
  - Hygiene gaps I could read: tags are floating (`python:3.12-slim`, `node:22-slim`, `oven/bun:1.3`, `uv:0.11`, no digests); `backend/.dockerignore` lists `.env` but not `.env.*` (a stray `backend/.env.local` would be copied; the root `.env` is outside the build context, so no secret is baked in today); no stage separation, so Chromium's system libraries, bun, node and the build tools ship in the runtime image. Estimated image size 1.8–2.2 GB (venv 305 MB, sandbox modules 140 MB, Chromium about 700 MB, plus node, bun and system libraries); not measured.
- Recommended fix:
  1. `backend/Dockerfile` becomes a multi-stage file with a dev target (today's) and a `prod` target: a builder stage (`uv sync --frozen --no-dev`, `bun install --frozen-lockfile`, `bun run build` in the sandbox), a runtime stage that copies `/opt/venv`, the backend code, the whole `sandbox/` tree including `dist/`, and Chromium with a non-root `USER`, pinned by digest.
  2. Entry point `exec`s the server (see B4-006 on signals); `HEALTHCHECK` on the liveness route (B4-014). Remove `--reload`.
  3. Frontend `prod` target: `bun run build`, then `bun run start` as non-root with `frontend/public/sandbox` copied in from the sandbox build stage.
  4. A `docker-compose.prod.yml` (or the platform's equivalent) that sets no bind mounts, publishes nothing but the edge, sets `mem_limit`, `restart`, `stop_grace_period` and the services in B4-006.
  5. `.dockerignore`: add `.env*`, `.git`, `**/tests`, `*.md`.
  6. Test: a CI job that builds the `prod` targets and runs `python -c "…SandboxRunner().render_available()"` inside the image; fail-without: leave out the `COPY` of `sandbox/`, and the job fails.
- Fix size: M
- Related: F3-007, B3g-001, B1g-033, B4-006

### B4-002 — `check --deploy` passes the template key, a 5-character key, `DJANGO_DEBUG=true` and insecure cookies; most "required" variables have silent development defaults
- Severity: High
- Confidence: Confirmed (run; matrix in `B4/check-deploy-matrix.txt`)
- Category: deploy / security
- Where: `backend/core/checks.py:20-34` (`DeploySecurityChecks.secret_key`); `backend/config/settings.py:26-29, 383` and the `env(…, default=…)` lines for the hosts, CSRF origins, database, Redis and public URLs
- Evidence (one change at a time on a production-like environment of dummy values; `exit` is the process exit code):
  ```
  DJANGO_SECRET_KEY unset                          exit=1  core.E001 security.W009
  DJANGO_SECRET_KEY = .env.example placeholder     exit=0  security.W009
  DJANGO_SECRET_KEY = 5 characters                 exit=0  security.W009
  DJANGO_DEBUG=true                                exit=0  security.W018
  AUTH_COOKIE_SECURE=false                         exit=0  security.W012 security.W016
  hosts, CSRF origins, POSTGRES_HOST/PASSWORD, REDIS_HOST/PASSWORD,
    AUTH_PUBLIC_BASE_URL, PAYMENT_RETURN_BASE_URL, MAIL_FROM, EDGE_PROXY_HOPS all unset
                                                   exit=0  (no issue at all)
  ACTION_GATE=lessons.metering.OpenGate / MEDIA_ALLOW_PRIVATE_HOSTS=true   exit=0
  ```
  Django's own `security.W009` (short or placeholder key) and `W018` (debug on) are warnings, and `check --deploy` exits 0 on warnings (`--fail-level` defaults to ERROR). The settings defaults I printed in a production-like `DEBUG=false` process: `ALLOWED_HOSTS` is `localhost,127.0.0.1,backend`, `CSRF_TRUSTED_ORIGINS` is `http://localhost:3000,…:8000`, the database host is `localhost`, the database password is `lessoncrafter`, the Redis password is empty, `AUTH_PUBLIC_BASE_URL` and `PAYMENT_RETURN_BASE_URL` are `http://localhost:3000`, `MAIL_FROM` is `Socra <no-reply@localhost>`.
- Impact:
  - Account takeover through the signing key is already proven for the template key (B3a-002, B2e-004). `.env.example` is the first file an operator copies, and it also sets `DJANGO_DEBUG=true` and `AUTH_COOKIE_SECURE=false` (B3a-016). Nothing refuses a deployment that keeps those.
  - A missing host or URL variable does not stop the app. It starts with localhost values: sign-in links and Google redirects point at localhost, payment return URLs point at localhost, and the Postgres default password (`lessoncrafter`) stays valid if the operator forgot `POSTGRES_PASSWORD`. These fail later and quietly rather than at start.
  - What does fail loudly today, and works: the dev signing key (`core.E001`), a missing `TRUSTED_PROXY_COUNT` (`core.E002`), the console mailer (`accounts.E001`), a selected mail or payment backend with a missing key (`accounts.E004`, `payments.E002`), the outbox, the fake gateway, the fake sign-in provider, the fake-LLM key and a live-prefixed Stripe key without `PAYMENTS_LIVE_MODE` (`accounts.E003`, `payments.E004`, `accounts.E006`, `llm_registry.E002`, `payments.E005`).
- Recommended fix: in `core/checks.py`, one more class per rule, each registered with `deploy=True` and each testable with injected values like the existing class:
  1. `core.E001` also refuses a key that starts with `change-me`, `dev-`, `django-insecure-`, is under 50 characters or has under 20 distinct characters (B2e-004's wording).
  2. `core.E003`: `DEBUG` true under `--deploy`. The test stacks never run `check --deploy`.
  3. `core.E004`: `AUTH_COOKIE_SECURE` false when `DEBUG` is false (B3a's suggestion).
  4. `core.E005`: with `DEBUG` false, error when `ALLOWED_HOSTS` or `CSRF_TRUSTED_ORIGINS` still equal their development defaults, when `AUTH_PUBLIC_BASE_URL` or `PAYMENT_RETURN_BASE_URL` is not `https://`, when `POSTGRES_PASSWORD` equals the default or `REDIS_PASSWORD` is empty, and when `ACTION_GATE` names `OpenGate` or `MEDIA_ALLOW_PRIVATE_HOSTS` is true. Tests: one per branch, plus "a complete production environment passes".
  5. Use `--fail-level WARNING` in the release step after silencing the two edge-level warnings on purpose (`SILENCED_SYSTEM_CHECKS = ["security.W004", "security.W008"]` with a comment saying HSTS and the HTTPS redirect are the edge's job; see B4-018).
- Fix size: S
- Related: B3a-002, B2e-004, B3a-016, B3c-003, B3e-009; brief early warning 4

### B4-003 — The deploy checks run only when someone runs `check --deploy`; no container runs them at start, and the worker and beat never run any check
- Severity: Medium
- Confidence: Confirmed (read, plus the matrix)
- Category: deploy
- Where: `core/checks.py:60-67` and `accounts/mail/checks.py:101` (`deploy=True`); `docker-compose.yml:115-131`; `llm_registry/checks.py:145-150, 98-119` (`FakeLLMSafety`, tag `database`)
- Evidence:
  - `core.E001`, `core.E002` and `accounts.E001` are registered with `deploy=True`. Django runs them only for `check --deploy`.
  - `bootstrap` (a management command) runs the non-deploy checks (payments, sign-in providers, outbox, fake LLM key). `uvicorn config.asgi:application`, `celery worker` and `celery beat` run **no** checks (B3c-"For B4/D1").
  - `FakeLLMSafety.registry_points_at_the_fake` returns `[]` on `DatabaseError`, which includes "cannot connect", with the comment "not migrated yet". Run with no reachable database, `check --deploy` is silent about a fake provider.
  - With the fake-LLM *key* unset, a fake provider has no key (`has_api_key`) and its layer is skipped, so it cannot be called at run time; with the key set, `llm_registry.E002` fires (matrix row `FAKE_LLM_API_KEY set`). The fake LLM therefore refuses a `DEBUG=false` start only through the check, not in the gateway.
- Impact: a worker or a web container started directly (an orchestrator restart policy, a scaled-out replica, a rolled-back image) runs without the guard that the release job had. The fake-LLM provider row check is also skipped exactly when the database is down.
- Recommended fix: make the entrypoint of every image run `python manage.py check --deploy --fail-level ERROR` before the process starts (a few hundred milliseconds), or call `django.core.checks.run_checks(include_deployment_checks=True)` from a small `config/startup.py` imported by `asgi.py` and `celery.py`. Narrow `FakeLLMSafety`'s `except DatabaseError` to `ProgrammingError` (table missing) so that an unreachable database is an error. Test: with a fake provider row and `DEBUG=false`, the check raises `E001`; with the connection refused, it raises too.
- Fix size: S
- Related: B3c "For B4/D1", B4-002, B1e-011

### B4-004 — One uvicorn process runs every sync view one at a time; no worker count, no request time limit, no Redis socket timeout
- Severity: High
- Confidence: Confirmed (proof run; the process model is read from compose)
- Category: deploy / performance
- Where: `docker-compose.yml:115-117` (`uvicorn … --reload --lifespan off`, no `--workers`); `backend/Dockerfile:34`; `config/settings.py:160-166` (Redis cache without timeouts); `core/health.py:62-69`
- Evidence:
  ```
  $ backend/.venv/bin/python -I docs/audit/2026-11-21/B4/p1_sync_views_serialised.py
  3 sync views, 1 s each, concurrent requests: 3.0 s
  ```
  `asgiref/sync.py:409,488`: `single_thread_executor = ThreadPoolExecutor(max_workers=1)`, which `sync_to_async(thread_sensitive=True)` uses when no outer sync caller exists, and `django/core/handlers/base.py:249-288` wraps every sync view (and the sync middleware chain) that way. Every DRF view in this project is sync; the only async view is the SSE stream (`lessons/events.py`, which itself calls `sync_to_async(snapshot)`).
- Impact:
  - Throughput is one in-flight request per uvicorn process, whatever the CPU count. A 4.7 s numeric-answer regex stall (B3d-002, B3e-002), a 6 s `/api/health` with Redis down (B2e-007), a slow Supabase query or a hung Redis call each stops all other requests of that process, including sign-in and payment returns.
  - The Redis cache (`RedisCache`) has no `socket_timeout`; the throttles and the idempotency lookups call it on the same thread. A half-open connection (a network blip, a managed Redis failover) hangs forever instead of failing.
  - Each SSE connection holds an async task, not a thread, so streams are cheap, but each snapshot goes through the one thread.
- Recommended fix:
  1. Run `uvicorn config.asgi:application --workers $WEB_CONCURRENCY` (or gunicorn with `uvicorn-worker`), 2 to 4 processes on a small box, `--timeout-graceful-shutdown 30`, `--limit-concurrency` at a figure the pool can bear, and `--timeout-keep-alive` longer than the edge's upstream keep-alive. Keep `--proxy-headers` off or `--forwarded-allow-ips` empty: Django and DRF read `X-Forwarded-For` themselves (`NUM_PROXIES`).
  2. Cache options: `{"OPTIONS": {"socket_connect_timeout": 2, "socket_timeout": 2}}`; Celery `broker_transport_options` the same.
  3. Edge: a 30 s upstream read timeout on `/api/` and a longer one for `/api/runs/*/events`.
  4. The longer-term option, if the request-bound load grows: serve every non-SSE route from WSGI (gunicorn `gthread`) and only the SSE route from ASGI.
  5. Test: a settings test that pins `CACHES["default"]["OPTIONS"]`; a deploy-check that `WEB_CONCURRENCY` is at least 2 is unnecessary.
- Fix size: M
- Related: B3d-002, B3e-002, B2e-007, B3d "For B4/D1" item 1

### B4-005 — No backup, no restore procedure and no durable-storage plan for the database that holds the credit ledger
- Severity: High
- Confidence: Confirmed (searched `docs/`, `Makefile`, `.github/`, compose: no occurrence)
- Category: deploy / data safety
- Where: whole repo (`grep -ri "backup\|pg_dump\|restore"` over `docs/` finds only unrelated model-registry and lesson text); `docker-compose.yml` (`postgres-data` and `redis-data` named volumes)
- Evidence: the only persistence is two Docker named volumes. The Makefile has no backup target; `docs/getting-started/local-setup.md` mentions `docker volume rm … postgres-data` as the way to reset. Nothing in the repo says what backs Supabase up, and the brief's Supabase tier is unknown.
- Impact: the database holds money (an append-only ledger, orders, refunds, plan periods), every learner's lessons and checkpoints, and the audit trail. Losing it, or having it corrupted by one bad migration, is data loss and an unrecoverable ledger. With the Postgres container's volume as the only copy, a disk failure or a `docker compose down -v` ends the business. "A backup that has never been restored" is the other half of the risk; no restore has been tried.
- Recommended fix (a decision for the owner and D1, with the code part small):
  1. Decide where Postgres lives (managed with point-in-time recovery is the safe default for a ledger). If it is Supabase, record the plan tier and what it keeps (free projects have no point-in-time recovery) and take a daily `pg_dump -Fc` to storage outside the host as well.
  2. If it is the docker `db` on a VM: a nightly `pg_dump -Fc` plus WAL archiving, copied off the machine, 14 days kept, with the schedule in the runbook and a `make backup-db` target.
  3. A restore drill before launch: restore the latest dump into a scratch database, run `manage.py migrate --check`, then `manage.py credits_audit` (it exits non-zero on a ledger break). Write the elapsed time and the data-loss window into the runbook.
  4. Include the media files (B4-016) and the LangGraph checkpoint tables (they live in the same database, so a `pg_dump` of the whole database covers them).
  5. Redis: see B4-009; queued runs are lost if it does not persist, which strands held credits.
- Fix size: M
- Related: B4-009, B4-016, B3e "For B4/D1" item 2

### B4-006 — One Celery queue and four slots for everything: a lesson build waits as long as minutes, the sign-in mail, payment reconciliation and the hourly credits job queue behind it; no task limits, no memory limits, and a deploy stalls running lessons for ten minutes
- Severity: High
- Confidence: Likely (from the settings and tasks; load and memory not measured)
- Category: deploy / correctness under load
- Where: `docker-compose.yml:121-124` (`--concurrency 4`); `config/settings.py:141-172` (no `CELERY_TASK_ROUTES`, no `CELERY_TASK_TIME_LIMIT`, `…SOFT_TIME_LIMIT`, `CELERY_WORKER_MAX_MEMORY_PER_CHILD`, `…MAX_TASKS_PER_CHILD`); `lessons/tasks.py:17-24`, `accounts/mail/tasks.py:101`, `payments/tasks.py:11`, `credits/tasks.py:6`
- Evidence: the probe of the settings object printed `CELERY time limit None None None None`. All tasks use the default `celery` queue. The lesson tasks run a whole graph (`FlowRunner.execute`: many model calls, a Chromium render check of up to `SANDBOX_RENDER_TIMEOUT_S=180`), with the run lock and Redis `visibility_timeout` at 600 s. `accounts.send_mail` carries the sign-in code (valid 10 minutes); `payments.reconcile` runs every 5 minutes.
- Impact:
  - **Queue starvation.** Four concurrent lesson builds occupy every slot. A new learner's sign-in code mail (a Celery task), a payment sweep and the hourly credits tick wait in the same queue. Mail delay beyond the 10-minute code life means a failed sign-up; this needs only four people building lessons at the same time.
  - **A stuck node pins a slot for ever** (B1g-013): no hard or soft time limit.
  - **Memory.** Four prefork children each load Django and LangChain (several hundred MB each, estimated) and a render check launches a Chromium (about 300 to 500 MB). No `mem_limit` exists in the base compose (the audit compose sets 1 GB for the worker at concurrency 2). One out-of-memory kill on a small host takes the whole worker. There is no recycling of children, so a slow leak is not bounded.
  - **Graceful shutdown.** On `SIGTERM` Celery does a warm shutdown and waits for running tasks; Docker's default grace is 10 s, then `SIGKILL`. The task is `acks_late`/`reject_on_worker_lost`, so Redis hands it to another worker only after the 600 s `visibility_timeout` (and the 600 s lock expiry). Result: **every deploy stalls each running lesson for about ten minutes**, then resumes from its checkpoint. The hold stays held (a `RUNNING` run is "left alone" by the reconciler), so no credits are lost, but learners see a frozen build.
  - **Process signals** (Suspected, needs one `docker compose exec backend ps` to confirm): the backend command is `sh -c "python manage.py bootstrap && uvicorn …"`; a shell that does not `exec` the last command does not forward `SIGTERM`, so uvicorn would be killed without its graceful shutdown (open SSE streams cut).
- Recommended fix:
  1. Two queues: `celery` for mail, payments, credits, accounts, and `lessons` for `lessons.start_flow` and `lessons.resume_flow` (`CELERY_TASK_ROUTES`), with two worker services (`-Q celery -c 2` and `-Q lessons -c N`). A lesson storm then cannot delay a sign-in code.
  2. `CELERY_TASK_TIME_LIMIT` (hard, for example 1,500 s) and `CELERY_TASK_SOFT_TIME_LIMIT` (for example 1,200 s) on the lessons queue, `CELERY_WORKER_MAX_TASKS_PER_CHILD` (for example 50) and `CELERY_WORKER_MAX_MEMORY_PER_CHILD` (for example 800 MB), `mem_limit` per service. Pick the concurrency from a measured peak of one lesson build (X2 can read `docker stats`).
  3. `stop_grace_period: 60s` on `backend`; on the lessons worker either a longer grace and a drain step in the runbook (scale the lessons worker to zero, wait for `celery inspect active` to be empty, then deploy) or accept the 10-minute stall and tell learners. Lower `FLOW_RUN_LOCK_TTL_S`/`visibility_timeout` only after checking the longest single step.
  4. `exec` in every `sh -c` entrypoint.
  5. Test: `tests/config/test_celery_routing.py` pinning the route of each task name; fail-without: remove the route and the mail task lands on the lessons queue.
- Fix size: M
- Related: B1g-013, B3d "For B4/D1" item 4, B4-001, B4-013

### B4-007 — The worker that executes learner-steerable generated code holds every production secret
- Severity: High (deployment half of B3g-001; the exploit chain itself is B3g's)
- Confidence: Likely (from code; the browser half is B3g's probe P1, pending)
- Category: security / deploy
- Where: `graph/sandbox.py:73-90` (`subprocess.run(..., cwd=self.dir)` with no `env=`); `docker-compose.yml:15-36` (`env_file: ./.env` for backend, worker and beat alike)
- Evidence: `SandboxRunner._run` calls `subprocess.run([node, script], input=…, capture_output=True, text=True, timeout=…, cwd=self.dir)`; with no `env` argument the child inherits the worker's whole environment. In compose the same `.env` goes to all three Python services, so the worker's environment holds the signing key, the database and Redis passwords, every provider and payment key and the webhook secrets.
- Impact: B3g-001 shows the generated code is accepted by a scan that can be bypassed and is then run in a root, `--no-sandbox` Chromium with network blocked by `page.route` only (popups not covered). In production, a successful escape reads the worker's environment, which is the keys to the database, the ledger, the payment accounts and the signing key. The same image is the base for any deployment (B3g report).
- Recommended fix (deployment shape; the code fix is B3g's):
  1. Run `render-check.mjs` in its own container or queue (`render`) with no secrets: no database, no Redis password, no provider keys, no egress except the message broker; the lessons worker sends it the code and reads the verdict.
  2. If one container must stay: pass `env={"PATH": …, "HOME": …, "PLAYWRIGHT_BROWSERS_PATH": …}` to `subprocess.run`, run as a non-root user, drop capabilities, and set a seccomp profile so Chromium's own sandbox can be on.
  3. Give each service only the variables it uses (beat needs none of the provider keys). A table of "which service needs which variable" belongs in the runbook (section 5 marks them).
  4. Test: a unit test that the subprocess environment contains none of `DJANGO_SECRET_KEY`, `POSTGRES_PASSWORD` and `*_API_KEY`; fail-without: remove the `env=`.
- Fix size: M
- Related: B3g-001, B3g-002, B4-001

### B4-008 — Nothing bounds or alerts on model spend; credits do not cap it and the console budget only displays
- Severity: High
- Confidence: Confirmed (read: `CONSOLE_MONTHLY_BUDGET_USD` comment "nothing is cut off when it is passed"; no alert code exists)
- Category: deploy / money
- Where: `config/settings.py` (`CONSOLE_MONTHLY_BUDGET_USD`); `console/services/*` (overview line); B3b-001, B3b-002, B3d-003, B2f-003, B3e-001
- Evidence: the setting's own comment: "The console's overview shows month to date against it; nothing is cut off when it is passed." `audit_spend` is an audit tool. The roadmap lists "a budget pause/alert" under open work.
- Impact: credits stop a learner from spending more than they hold, but several findings show model spend that credits do not meter (a Stop or Delete after the last write gets a full refund, an unthrottled retry race, `/repair` with learner text, the model probe in the console, the traits burst). A single compromised or abusive account, or a bug, can run up a provider bill with no stop, and nobody is told.
- Recommended fix:
  1. Before launch, set a hard monthly limit at every provider whose key is in the environment (Groq's spend limit, a Google Cloud budget with a quota cap for the Gemini API, the same for OpenAI or Anthropic if their keys are added), with an e-mail alert at 50, 80 and 100 percent. This is a provider-console action for the owner, and the only control that works if the app is wrong.
  2. Use a paid-tier Gemini key (the free tier trains on submitted content; B3e-012, brief decisions).
  3. In the app: a daily task that compares month-to-date `ModelCall.cost_usd` with `CONSOLE_MONTHLY_BUDGET_USD` and logs at ERROR over 80 percent (so the error tracker of B4-014 alerts), and optionally switches off the non-essential nodes over 100 percent. Test: the task with a fake clock and a seeded sum.
- Fix size: S (owner action) and M (the in-app guard)
- Related: B3b-001, B3b-002, B3d-003, B3e-001, B2f-003

### B4-009 — Redis is one server for the queue, locks, throttles, pub/sub and a pickle cache, with no password, memory limit or TLS by default, and a lost queue strands held credits
- Severity: Medium (High if Redis is reachable from anything but the app)
- Confidence: Likely (config read; no failure drill run)
- Category: deploy / security / data safety
- Where: `docker-compose.yml:96-110`; `config/settings.py:136-166` (`_redis_base = f"redis://…"`, `REDIS_PASSWORD` default empty, no `maxmemory`, `CACHES` on `RedisCache`)
- Evidence and impact:
  - **Pickle.** Django's `RedisCache` pickles values. Anyone who can write to Redis db 2 runs code in the web process (B3b §8, B3d §10 item 3, B3e §8 item 1). The password is optional and empty by default.
  - **No TLS scheme.** The URL is built as `redis://` and there is no variable for `rediss://`, so a managed Redis that requires TLS (most hosted ones do) cannot be used without a code change.
  - **One instance for everything.** Learner-controlled keys with 30-day TTLs (B3e-001, B3e-004) can fill it, and there is no `maxmemory`. With the default `noeviction`, writes then fail and every throttled endpoint and the Celery enqueue return 500 (B2d-007, B2d-013). A `volatile-lru` policy would evict TTL'd keys, which include the run locks.
  - **Persistence.** The compose Redis uses `--appendonly yes`, which is right. Messages for queued runs live only there. If a managed or restarted Redis has no persistence, the `GraphRun` row stays `QUEUED` and its hold stays `HELD` for ever: `HoldReconciler` deliberately leaves `QUEUED/RUNNING/PAUSED` alone (`credits/reconcile.py:30,61`) and nothing re-enqueues a run that has no message. The learner can recover by pressing Stop (cancel releases the hold), but cannot know to. The idempotency answers, run locks (a lost lock allows a second worker on the same run) and throttle counters also live only in Redis.
- Recommended fix:
  1. Production Redis: private network only, `requirepass` or an ACL user, AOF `everysec`, `maxmemory` with `noeviction` on the broker instance. Preferably two instances: broker plus locks (persisted, no eviction) and cache (evictable, `allkeys-lru`).
  2. `config/settings.py`: read `REDIS_SCHEME` (default `redis`, production `rediss`) and `REDIS_DB_*`, or take a full `REDIS_URL`; give `CACHES` a `serializer`-free alternative or keep it behind a private network. Test: URL built with `rediss` and a password containing `@`.
  3. A stale-run sweeper in `credits.tick`: a `GraphRun` that has been `QUEUED` for more than N minutes with no worker lock is re-enqueued (the task is idempotent: `execute` returns if the lock is held or the run is not active). Test: a queued run older than N with an empty broker is enqueued once.
- Fix size: M
- Related: B3a-018, B2d-007, B2d-013, B3e §8, B3d §10 item 3

### B4-010 — The app's database role owns the append-only ledger, so its trigger can be dropped; one role also does everything
- Severity: Medium
- Confidence: Likely (from the migration and how roles are created; not tried against a live role)
- Category: security / data safety
- Where: `credits/migrations/0002_ledger_append_only.py` (trigger `credits_transaction_append_only`, `TRUNCATE` not refused); `config/databases.py` (one set of credentials for `migrate` and runtime)
- Evidence: the append-only rule is a `BEFORE UPDATE OR DELETE` trigger. Its docstring: "TRUNCATE is not refused … it needs a privilege the app's role does not need." In the shipped setup the app role is the one that ran `migrate`, so it owns the table: it can `DROP TRIGGER`, `ALTER TABLE … DISABLE TRIGGER`, or `TRUNCATE`.
- Impact: the guarantee "whoever sends it (a shell, the admin, a dashboard)" holds against accidents and against a bug, not against anyone who obtains the app's database credentials (the worker environment, B4-007; a leaked connection string; a Supabase dashboard user). The ledger is the evidence in a payment dispute.
- Recommended fix: two roles. `owner` (runs `bootstrap` in the release job) and `app` (runs web, worker, beat). In the release SQL:
  ```
  GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO app;
  REVOKE UPDATE, DELETE, TRUNCATE ON credits_credittransaction FROM app;
  GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO app;
  ALTER DEFAULT PRIVILEGES FOR ROLE owner IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO app;
  ```
  The `ALTER DEFAULT PRIVILEGES` line would give a future ledger-like table full rights, so add the revoke to the release step each time. The checkpoint tables are created by `setup_checkpointer` (by `owner`), then covered by the default privileges. Add `DATABASE_URL_APP` and `DATABASE_URL_OWNER` style settings (today `POSTGRES_USER` serves both). Verification: as `app`, `UPDATE credits_credittransaction SET amount = amount` fails with "permission denied". Test: a migration test on the in-memory Postgres that a role without ownership cannot disable the trigger.
- Fix size: M
- Related: B3b-005, B3b §8, B4-011

### B4-011 — Supabase as the database: the sync defaults to on and needs a `local` host that production does not have, and RLS is not in place
- Severity: High (only if Supabase hosts production; the roadmap and B3e say it blocks launch then)
- Confidence: Likely (code read; no Supabase call made)
- Category: deploy / security
- Where: `config/settings.py:103-107`; `core/management/commands/bootstrap.py:12-21`; `core/management/commands/sync_to_supabase.py:13-21`; `core/sync.py:62-100`; roadmap "Supabase RLS script (not in place)"
- Evidence:
  - `SYNC_LOCAL_TO_SUPABASE` defaults to true. With `SUPABASE_DATABASE_URL` set, `USING_SUPABASE` is true and `bootstrap` calls `sync_to_supabase`, which runs `migrate --database local` against the docker `db` host first. A production container has no such host, so the start fails (B3e-007). It fails loudly, but the fix is only in a runbook line.
  - The sync loads the target's whole primary-key set and serialises the source table to JSON per model, on every backend start (`core/sync.py:_copy`). This is acceptable for a dev copy and not for a start-up step on a live database.
  - `POSTGRES_*` builds the local URL without `sslmode`; only `SUPABASE_DATABASE_URL` can carry `?sslmode=require`. So any managed Postgres with TLS needs the variable named for Supabase (it works as a general URL once the sync is off).
  - Row-level security: without `scripts/enable_rls.sql`, every table in `public` (users with password hashes, the ledger, refresh tokens) is readable with the project's anon key if the Supabase Data API is on (B3e §8 item 2, B3a-015).
- Impact: a first deploy with Supabase and the default sync fails at start; with the sync switched off and RLS not enabled, user data and the ledger are one anon-key request away unless the Data API is disabled.
- Recommended fix: a production settings rule: with `DEBUG=false`, `SYNC_LOCAL_TO_SUPABASE` must be false and no `local` alias is created (`DatabaseConfig.build` returns `default` only); add `DATABASE_URL` as the neutral name (keep `SUPABASE_DATABASE_URL` as an alias); `core.E006` fails `check --deploy` when a Supabase host is used and the sync is on. For Supabase: switch the Data API off for the project (or ship and run the RLS script), use the session pooler URL with `sslmode=require`, and verify with an anon-key `GET` that returns 401/empty. Tests: `DatabaseConfig` with `debug=False` returns no `local` alias.
- Fix size: M
- Related: B3e-007, B3e §8 items 2-3, B3a-015, B1e-004

### B4-012 — Migrations run from `bootstrap` in every backend container start: two containers race, the worker has no ordering, and the removal of the legacy cost columns has no safe sequence
- Severity: Medium
- Confidence: Likely (read; the race was not reproduced)
- Category: deploy
- Where: `docker-compose.yml:115-118`; `core/management/commands/bootstrap.py`; `lessons/checkpoints.py:42-45`; `credits/migrations/0002`, `lessons/migrations/{0003,0008,0010,0012,0019,0021}`, `llm_registry/migrations/0008`; roadmap line 285
- Evidence:
  - `bootstrap` (migrate, then `PostgresSaver.setup()`) is the backend's start command. Two web containers starting together run `migrate` at the same time. Django has no migration lock; the second one fails with "already exists" or a duplicate `django_migrations` row, and the container exits. LangGraph's `setup()` is also a table-creating routine with its own version table, with no advisory lock that I could find.
  - `worker` and `beat` do not wait for `bootstrap` (compose `depends_on` lists `db`, `redis`, `sandbox-build`). On a deploy that changes the schema, a new worker can run against the old schema, and an old worker against the new.
  - Migration shapes that lock or run long on a big table, none dangerous on the empty first-deploy database: `lessons/0010`, `0008`, `0012`, `0019`, `0003` and `llm_registry/0008` are `RunPython` backfills inside one transaction (`0008` is a full-table `UPDATE` of `llm_registry_modelcall`, the largest table); `AddConstraint` checks and plain `AddIndex` (not `CONCURRENTLY`) take a lock that blocks writes while they build (lessons 0007/0014/0016/0018, credits 0006, payments 0001); `lessons/0021` refuses to run while a lesson waits at the old sheet choice (so a database seeded from development data may refuse to migrate).
  - **Removing the legacy cost columns** (roadmap: `ModelCall.cost`, `LLMModel.input_cost_per_mtok`, `output_cost_per_mtok`): the recorder still writes `cost` and `cost_usd` (`llm_registry/recorder.py:75-76`) and about 26 readers use the old columns (`console/services/usage.py`, `revenue.py`, `registry.py`, `runs.py`, `prices.py`, `llm_registry/costing.py`, `resolver.py`, `serialization.py`, `admin.py`). A single release that drops the columns breaks any container still running the old code (every `ModelCall` insert fails, so every model call raises). Dropping a column is a short lock in Postgres; the risk is the code ordering, not the lock.
- Recommended fix:
  1. A release job that runs once, as the owner role, before any service starts: `check --deploy --fail-level ERROR`, `bootstrap`; web, worker and beat `depends_on` it with `service_completed_successfully`. The web command drops `bootstrap` and keeps `check --deploy`. Take `pg_advisory_lock` in `bootstrap` so an accidental second run waits instead of racing.
  2. For the column removal, three releases: (a) move every reader to `cost_usd` and `ModelPrice`, stop reading the old columns, keep writing both; (b) stop writing (`cost` becomes `null=True` with no writer; `input_cost_per_mtok` ignored), deploy and wait one release; (c) `RemoveField` migration. Each step is one release and one rollback unit. Before (c), run `makemigrations --check` and read the generated SQL (`sqlmigrate`) for each column.
  3. A rule in `docs/process/`: any migration that rewrites or constrains a table over 100,000 rows is split into schema and data steps, with `RunSQL` using `CREATE INDEX CONCURRENTLY` (`atomic = False`) and `NOT VALID` constraints validated in a second step.
  4. Test: a migration-order test is not worth it; the proof is the release job's `service_completed_successfully` and one drill with two simultaneous `bootstrap` runs against a scratch database.
- Fix size: M
- Related: B4-011, B4-010, roadmap "Remove the legacy cost columns"

### B4-013 — Beat: interval schedules on an ephemeral file mean the daily purge may never run, exactly one beat is not enforced, and nothing tells you when it stops
- Severity: Medium
- Confidence: Likely (Celery's source read; not run)
- Category: deploy
- Where: `config/settings.py:148-158` (`CELERY_BEAT_SCHEDULE`: `credits.tick` 3600 s, `payments.reconcile` 300 s, `accounts.purge` 86400 s, all numeric intervals); `docker-compose.yml:129-131` (`--schedule /tmp/celerybeat-schedule`)
- Evidence: Celery's `ScheduleEntry.__init__` sets `last_run_at = last_run_at or self.default_now()` (`celery/beat.py:127`), and an interval schedule is due `run_every` after `last_run_at`. A new beat with no schedule file therefore runs `accounts.purge` 24 hours after it starts, not at start. The schedule file is in the container's `/tmp`, which a recreated container loses. `CELERY_TIMEZONE` is `UTC` and there is no crontab entry. Nothing in the repo enforces a single beat (compose has one `beat` service; `--scale beat=2`, or a platform with two replicas, would double every task).
- Impact:
  - **Purge starvation.** A host that is redeployed more often than daily recreates beat each time, so the 24-hour purge (mail log, codes, sign-up records, auth events, refused outputs: the privacy-retention promises) never fires. The hourly tick (3600 s) survives a daily deploy; the 5-minute sweep survives anything.
  - **Two beats** queue each task twice. All three tasks are idempotent by design (comment in settings), so the harm is wasted work and doubled `payments.reconcile` provider calls. Not a correctness failure.
  - **Time zone.** Nothing on beat depends on an IST boundary: the daily credit, the streak and repair are decided at activity time in the learner's zone, and the plan-period sweep is hourly. So `CELERY_TIMEZONE=UTC` is right and no change is needed (Info).
  - **Silent failure.** If beat dies, the credits tick, the payment sweep (which is what settles a payment whose webhook was lost) and the purge stop and nobody is told; the console does not show the last run.
- Recommended fix:
  1. `accounts.purge` becomes `crontab(hour=21, minute=30)` (03:00 IST) so it runs at a fixed time whatever restarts happen; keep the two short intervals.
  2. `--schedule` on a mounted volume, or use `django-celery-beat`'s database scheduler only if a second beat is ever needed (not required now).
  3. Exactly one beat: one service, `replicas: 1`, `restart: unless-stopped`, no autoscaling; for a platform that may run two, a Redis lock (`cache.add("beat-lock", …, 120)` refreshed by the tick) taken at the top of each periodic task. Test: the second concurrent call returns without work.
  4. A dead-man's alert: each periodic task writes `last_ok:<name>` to the cache or a table, and the liveness job (B4-014) alerts when `payments.reconcile` is older than 15 minutes or `credits.tick` older than 2 hours.
- Fix size: S
- Related: B2d-002, B3g-008, brief §5 (retention variables)

### B4-014 — Health, logging and error reporting are not production grade: one health route, 6 s with Redis down, no container probes, unformatted logs, no error tracker and no alert on failed tasks
- Severity: Medium
- Confidence: Confirmed (read; B2e-007 measured the 6.1 s)
- Category: deploy / observability
- Where: `core/health.py`, `core/views.py`; `config/settings.py:422-427` (`LOGGING`); `pyproject.toml` (no sentry-sdk or similar); `docker-compose.yml` (no `healthcheck` on backend, worker, beat)
- Evidence:
  - `GET /api/health` is the one probe: it checks the database (no connect timeout in `DATABASES` options), Redis (`socket_connect_timeout=2`, no read timeout) and **pings Celery workers over the broker** (1 s). It returns 503 when no worker answers, and the failure text of each dependency in the body (B3e-005: it can name the database host). With Redis down it takes 6.1 s (B2e-007). Used as a liveness probe it restarts the web container when the worker is down; used as readiness it keeps a healthy web out of rotation. Being a sync view, a slow probe also blocks that process (B4-004).
  - `LOGGING` is a bare `StreamHandler` with no formatter, so web logs have the message and nothing else: no time, level, logger or request id (B1e noted this). Celery sets its own format, so the three services log in two styles.
  - Dependencies contain no error tracker, no metrics and no APM. A Celery task that raises is logged and forgotten: nothing alerts on `lessons.start_flow` failures, a mail that stays unsent, or `credits.tick` reporting `audit_breaks > 0` (it only logs at ERROR).
  - Secrets and personal data in logs: `httpx` logs every request URL at INFO, so a `GIPHY_API_KEY` in a query is logged on each media search (B3g-005); uvicorn's access log records the query string, so the sign-in OAuth `code`/`state` and signed media `?exp=&sig=` URLs are logged; the rest of the `logger.*` calls I grepped name ids, not addresses or tokens (`accounts/identity/signin.py:111`, `payments/events.py:62`, `payments/checkout.py:67`).
- Recommended fix:
  1. `/api/health/live` returns `{"status":"ok"}` with no dependency calls (async view, so it never queues behind a stalled thread); `/api/health/ready` checks the database with a `connect_timeout` of 3 s and Redis with `socket_timeout=1`, no Celery ping, and returns generic words (`database: ok`), no exception text; the existing `/api/health` stays for staff, behind the private network (B3e-005). Add `OPTIONS: {"connect_timeout": 5}` to the databases.
  2. Container healthchecks: web calls `/api/health/live`; worker `celery -A config inspect ping -d celery@$HOSTNAME -t 5`; beat none by itself, so use the dead-man's alert of B4-013.
  3. A JSON or key-value formatter on `LOGGING` with time, level, logger and request id; set `LOG_LEVEL=INFO` and `logging.getLogger("httpx").setLevel("WARNING")`; run uvicorn with `--no-access-log` or a filter that drops the query string.
  4. An error tracker (Sentry or equivalent) with `send_default_pii=False`, initialised in `config/settings.py` only when its DSN is set, and Celery integration so a task failure is an event; alert rules on: any `credits.tick` ERROR "ledger break", repeated `lessons.start_flow` failures, 5xx rate. Never send prompt text (the tracing note in `.env.example` applies).
  5. Test: health routes return in under 1 s with Redis unreachable (injected check), and the body contains no exception text.
- Fix size: M
- Related: B2e-007, B3e-005, B3g-005, B1e (logging note), B4-004, B4-013

### B4-015 — Tables that are never purged grow without limit: model calls, checkpoints, refresh tokens, sessions, runs; the privacy page promises a 90-day deletion nobody performs
- Severity: Medium
- Confidence: Likely (the purge job read; sizes not measured)
- Category: deploy / privacy / data safety
- Where: `accounts/purge.py:41-62` (what the daily job purges); `config/settings.py:148-158` (no other job); B2d-002, B3g-008, B2f-002, F2f-002
- Evidence: the daily purge covers the mail log, pending sign-ups, spent codes, sign-up records, auth events and refused model output text. It does not touch: the simplejwt `OutstandingToken` and `BlacklistedToken` tables (two rows per silent refresh, every 30 minutes of use; B2d-002), Django sessions (the admin's), `ModelCall` rows (kept as "the usage log" with the 90-day promise in the Privacy page false; B3g-008), the LangGraph checkpoint tables (full graph state per step, kept for every lesson for ever), `GraphRun` rows and events, payment webhook events, and `EmailLock`.
- Impact: on a small Postgres (a hosted free tier has a few hundred MB) the storage fills first from checkpoints (each lesson's state holds its pages and code, probably megabytes per lesson; **Suspected**, measure `pg_total_relation_size('checkpoint_blobs')` after one lesson on the audit stack) and `ModelCall` (about 20 to 30 rows with text per lesson, five indexes). The privacy promise is a legal exposure (F2f-002).
- Recommended fix: extend `AccountsPurge` or a new `housekeeping.purge` task (daily, crontab): `manage.py flushexpiredtokens` equivalent; `clearsessions`; `ModelCall` older than 90 days deleted after rolling their cost into a daily table the console reads (B3g-008's wording); checkpoints of lessons deleted by the learner already go with the erasure, and for the rest decide a retention (the owner's choice; the learner can reopen a lesson, so this is not free). Add `pg_total_relation_size` of the five largest tables to the readiness metrics. Tests: each purge deletes only rows past its window; fail-without: remove the window filter.
- Fix size: M
- Related: B2d-002, B3g-008, B2f-002, F2f-002, B1e-004

### B4-016 — Lesson media files are written to local disk by the worker and read by the web process: they need a shared volume or object storage, and a backup
- Severity: Medium
- Confidence: Confirmed (restates B1g-033 with the deploy consequence)
- Category: deploy
- Where: `lessons/models.py:225` (`MediaAsset.file`, default storage); `config/settings.py:134` (`MEDIA_ROOT=BASE_DIR/media`); `lessons/views.py` `MediaView`; `backend/.dockerignore` (`media`)
- Evidence: the worker downloads and saves the file, the web process serves it by a signed URL. Dev works because both containers bind-mount `./backend`. `docs/architecture/data-model.md:189`: "Local MEDIA_ROOT for now."
- Impact: web and worker on different containers or hosts without a shared volume show every lesson image as 404 (the row exists, the file is on the other machine). A redeploy without a volume deletes every file. The files are not in a Postgres dump.
- Recommended fix: for a single host, one named volume mounted at `MEDIA_ROOT` in both services, in the backup plan (B4-005). For more than one host, `django-storages` with an object store and `MediaView` redirecting to a short signed object URL. A readiness check that writes and reads a probe file under `MEDIA_ROOT`. Test: `MEDIA_ROOT` is not under the image's `/app` in the production compose.
- Fix size: M
- Related: B1g-033

### B4-017 — Dependencies: Django is behind a fixed security release, versions are floors, base images float, no advisory scan runs in CI
- Severity: Medium
- Confidence: Confirmed (lock read; advisories not fetched, no network)
- Category: deploy / security
- Where: `backend/uv.lock` (`django 5.2.17`), `backend/pyproject.toml` (`>=` on every dependency except Django `<5.3`), `.github/workflows/ci.yml`, `backend/Dockerfile`
- Evidence: the lock pins Django 5.2.17; B3a-008 reports 5.2.18 as the fix release. Reproducibility is good: the image installs with `uv sync --frozen`, so a build uses exactly the lock. The CI has no `pip-audit`, no `bun audit`, and there is no dependabot or renovate file in `.github/`. The dev dependency group (pytest, xdist, ruff) is installed in the image. Next 16.3.6 has advisories (F3-005). The provider SDK family (LangChain and six provider packages) has only lower bounds, so a lock refresh can jump several majors at once. The Python version is 3.12 in the Dockerfile, `.python-version` and `requires-python >=3.12`; consistent.
- Impact: a known-vulnerable framework version on a public host; supply-chain drift between builds that regenerate the lock.
- Recommended fix: `uv lock --upgrade-package django` to 5.2.18 or later and run the suite; add a CI job that runs `uvx pip-audit -r <(uv export --frozen --no-dev)` (and `bun audit` for the frontend) and fails on known fixes; enable Dependabot for `uv`, `bun`, `docker` and `github-actions`; pin image digests (B4-001); build the production image with `--no-dev`.
- Fix size: S
- Related: B3a-008, F3-005, B4-001

### B4-018 — The HTTP-level security settings are left to the edge, undocumented, and two Django warnings will stay on purpose
- Severity: Low
- Confidence: Confirmed (settings printed and `check --deploy`)
- Category: deploy
- Where: `config/settings.py` (no `SECURE_PROXY_SSL_HEADER`, `SECURE_SSL_REDIRECT`, `SECURE_HSTS_*`, `USE_X_FORWARDED_HOST`); `config/urls.py:13-24` (`/admin/`, `/api/schema`, `/api/docs`, `/api/redoc` always mounted)
- Evidence: printed settings: `SECURE_PROXY_SSL_HEADER None`, `SECURE_SSL_REDIRECT False`, `SECURE_HSTS_SECONDS 0`, `X_FRAME_OPTIONS DENY`, `DATA_UPLOAD_MAX_MEMORY_SIZE 2621440`. `check --deploy` therefore reports `security.W004` and `W008` on every run, including the best production environment.
- Impact: none by itself if the edge does TLS, HSTS and the redirect (D1). Django sees plain HTTP from the Next proxy; `SECURE_SSL_REDIRECT=True` must **not** be set in Django (it would redirect the proxy's own `http://backend:8000` calls). The two warnings will hide real ones if nobody decides about them. `/admin/`, the OpenAPI schema and the Swagger page answer to anyone who can reach Django's port (B3a-007, B3a-014).
- Recommended fix: `SILENCED_SYSTEM_CHECKS = ["security.W004", "security.W008"]` with a comment that the edge does both (then run the release step with `--fail-level WARNING`); decide whether `/api/docs` and the schema are mounted when `DEBUG` is false (an `if settings.DEBUG or settings.EXPOSE_API_DOCS`); keep Django's port off every public interface and route `/admin/` only from an allow-listed address at the edge (D1).
- Fix size: S
- Related: B3a-007, B3a-014, F3 §5, D1

### B4-019 — The first-deploy steps are not written down for a production host, and the registry seed is not part of `bootstrap`
- Severity: Medium
- Confidence: Confirmed (docs read; `bootstrap` read)
- Category: deploy / docs
- Where: `docs/getting-started/local-setup.md` (development only); `core/management/commands/bootstrap.py`; `llm_registry/management/commands/seed_registry.py`
- Evidence: what a fresh production database gets by itself and what it does not:
  | What | How it arrives | Idempotent? |
  |---|---|---|
  | Tables, action prices (`credits/0004`), plans (`credits/0007`, prices raised in `0009`), the node configs for every `NodeSpec` | `migrate` (data migrations; `post_migrate` receiver in `llm_registry/signals.py`) | yes |
  | LangGraph checkpoint tables | `setup_checkpointer`, inside `bootstrap` | yes ("safe to repeat") |
  | Providers, models, bindings, `ModelPrice` rows | **`manage.py seed_registry`** (loads the profile, then fills prices from the price book); not in `bootstrap` | yes without `--force` (an existing registry is left alone, a node with no binding is bound); `--force` overwrites |
  | Singletons `FlowSettings`, `CreditSettings`, `AuthSettings` | `get_or_create(pk=1)` on first read | yes |
  | Staff user | `createsuperuser` (the custom manager makes it verified and staff) | fails if it exists |
  | Testimonials | the console (the sample seeder refuses unless `DEBUG`) | n/a |
  | Signup-credit backfill | `grant_signup_credits` (needed only if accounts pre-date credits) | yes |
  | Existing accounts' re-verification | `require_reverification --keep-staff` (only on a database that inherits legacy accounts) | per its help |
- Impact: a first deploy that skips `seed_registry` starts, passes every check (`llm_registry.W001-W003` are warnings, not errors) and fails every lesson at its first model step. A staff account with no credits is refused paid actions unless `credits_exempt` is set (decision: staff are not exempt by default). `ModelPrice` rows for a model that has none leave cost at 0 in the console (`seed_registry` prints a warning for each).
- Recommended fix: write section 7's steps into `docs/getting-started/` as `deploying.md`; have the release job run `seed_registry` (safe) after `bootstrap`; add `llm_registry.W001`, `W002`, `W003` to a deploy-level error (`E003`) when `DEBUG` is false and the registry has no usable binding for a required node; a `make first-deploy` target that prints the checklist. Verification for the checklist is in section 7.
- Fix size: S
- Related: B4-012, B2e-009 (outdated docs)

### B4-020 — Info: what already holds up
- Severity: Info
- Confidence: Confirmed
- Category: deploy
- Evidence and notes (do not break these):
  1. **Fakes refuse a `DEBUG=false` start.** `payments.E004`, `accounts.E003`, `accounts.E006`, `llm_registry.E002`, `payments.E005` and `accounts.E001` each stopped the check in the matrix, with messages naming settings, never values.
  2. **Seeders refuse outside debug.** `audit_seed` (`SeedGuard`) and `seed_sample_testimonials` refuse without `DEBUG`; the console mailer raises `PermanentMailError` without `DEBUG`; the outbox needs both switches.
  3. **Beat time zone.** `CELERY_TIMEZONE=UTC` with interval schedules is correct for this product: nothing runs "at midnight IST" on beat.
  4. **Static files.** With `DEBUG=false`, WhiteNoise serves the admin and Swagger assets without `collectstatic` (`WHITENOISE_USE_FINDERS=True`): `/static/admin/css/base.css` and the Swagger sidecar CSS answered 200 with `Cache-Control: max-age=60`. `STATIC_ROOT` is unset, so `collectstatic` itself would fail; it is not needed. Only the admin and Swagger use it.
  5. **Database connections.** `CONN_MAX_AGE=60` and `CONN_HEALTH_CHECKS=True` are set. Roughly: one connection per web process (all sync views share one thread), up to four worker children plus one checkpoint connection per running lesson, one for beat, and one for `bootstrap`: about 15 to 25 in all. Check this against the plan's limit; a session pooler on a small plan may have fewer. The checkpointer opens its own connection per run (`CheckpointerFactory.saver`), outside `CONN_MAX_AGE`.
  6. **Python version.** One version everywhere (3.12).
  7. **Installs are reproducible** (`uv sync --frozen`, `bun install --frozen-lockfile`).
  8. **Idempotent first-deploy commands** (table in B4-019).
  9. **All outbound HTTP has a timeout** (Brevo, Google, Turnstile, Stripe, Razorpay, model clients).
  10. **Ledger audit** (`credits_audit`) exits non-zero on a break, so it works as a deploy and restore verification; its hourly run reads every learner (`check_all`), which is fine for thousands of learners and worth a look past tens of thousands.
- Fix size: n/a

---

## 5. Production environment variables (names only; never values)

"Where" is the service that needs it: **W** web, **K** Celery worker, **B** beat, **R** release job, **F** frontend. A secret is never put in a compose file or an image; use the platform's secret store, and give each service only its own (B4-007).

### 5.1 Must be set, and are secrets

| Name | Where | Production rule |
|---|---|---|
| `DJANGO_SECRET_KEY` | W K B R | at least 50 random characters; never the template or the dev value (B4-002) |
| `POSTGRES_PASSWORD` (or `SUPABASE_DATABASE_URL` carrying the password) | W K B R | not the default; the **app** role for W K B, the **owner** role for R (B4-010) |
| `REDIS_PASSWORD` | W K B | set; Redis private (B4-009) |
| `GEMINI_API_KEY` (paid tier), `GROQ_API_KEY`; `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` only if bound | K (and W, for `topic.traits` and `onboarding.suggest_topics`) | with a hard monthly cap at each provider (B4-008) |
| `BREVO_API_KEY` | K (the mail task) | with a sending domain's SPF, DKIM, DMARC |
| `GOOGLE_OAUTH_CLIENT_SECRET` | W | if Google sign-in is on |
| `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET` | W | only the gateways enabled; live keys only with `PAYMENTS_LIVE_MODE=true` |
| `TURNSTILE_SECRET_KEY` | W | optional at launch |
| `GIPHY_API_KEY` | K | optional; logged by `httpx` today (B3g-005) |
| error-tracker DSN (proposed, B4-014) | W K B | |

### 5.2 Must be set, not secret

| Name | Where | Production rule |
|---|---|---|
| `DJANGO_ALLOWED_HOSTS` | W | the real hosts, plus `backend` if the Next proxy reaches Django by that name; never `*` |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | W | the public `https://` origin(s) |
| `AUTH_COOKIE_SECURE` | W | `true` |
| `TRUSTED_PROXY_COUNT` | W | the number of proxies in front of Django (Next counts as one, plus the edge's appends) |
| `EDGE_PROXY_HOPS` | F | the proxies in front of Next; both numbers are checked with `probe_forwarded_header` run **inside** the production backend container |
| `AUTH_PUBLIC_BASE_URL`, `PAYMENT_RETURN_BASE_URL` | W | the site's `https://` address, no trailing slash |
| `DJANGO_API_ORIGIN`, `NEXT_PUBLIC_BACKEND_URL`, `NEXT_PUBLIC_DJANGO_ADMIN_URL` | F | internal Django origin; the two public ones are inlined at build, and `NEXT_PUBLIC_DJANGO_ADMIN_URL` must not advertise a public admin |
| `POSTGRES_HOST`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PORT` | W K B R | the managed host; note `POSTGRES_*` cannot carry `sslmode` (B4-011) |
| `SUPABASE_DATABASE_URL` | W K B R | only if Supabase hosts production; then `SYNC_LOCAL_TO_SUPABASE=false` |
| `REDIS_HOST`, `REDIS_PORT` | W K B | and a TLS scheme if remote (B4-009: a code change) |
| `MAIL_BACKEND` | W K | `brevo` |
| `MAIL_FROM` | K | `no-reply@<sending domain>` |
| `AUTH_PROVIDERS_ENABLED` | W | `google` when the client exists |
| `GOOGLE_OAUTH_CLIENT_ID`, `STRIPE_PUBLISHABLE_KEY`, `RAZORPAY_KEY_ID`, `TURNSTILE_SITE_KEY` | W | public identifiers |
| `PAYMENT_GATEWAYS_ENABLED`, `PAYMENT_DEFAULT_GATEWAY` | W | the gateways that have keys; empty keeps buying closed |
| `PAYMENTS_LIVE_MODE` | W | `true` only together with live keys (`payments.E005`) |
| `MEDIA_ROOT` | W K | a path on the shared volume (B4-016) |
| `SANDBOX_DIR`, `NODE_BINARY` | K | where the image keeps the sandbox (B4-001) |
| `WEB_CONCURRENCY` (read by uvicorn) | W | 2 to 4 (B4-004) |

### 5.3 Must be unset or false in production

`DJANGO_DEBUG` (false), `PAYMENT_ALLOW_FAKE_GATEWAY`, `PAYMENT_FAKE_GATEWAY_SECRET`, `AUTH_ALLOW_FAKE_PROVIDER`, `MAIL_ALLOW_OUTBOX`, `MEDIA_ALLOW_PRIVATE_HOSTS`, `FAKE_LLM_API_KEY`, `LLM_TRACING` (none), `LANGSMITH_*`, `LANGFUSE_*`, `LANGSMITH_TRACING`, `LANGCHAIN_TRACING_V2` (B3g-007), `AUDIT_*`, `E2E_*`, `LIVE_MAX_COST_USD`, `ACTION_GATE` (default `credits.gate.CreditGate`; never `OpenGate`), `ACTIVITY_SINK` (default), `SYNC_LOCAL_TO_SUPABASE` (false when Supabase is used), `FORWARDED_ALLOW_IPS` (not `*`).

### 5.4 Worth setting on purpose (defaults are development-sized)

| Name | Default | Note |
|---|---|---|
| `DB_CONN_MAX_AGE` | 60 | check against the database's connection limit |
| `FLOW_RUN_LOCK_TTL_S` | 600 | also the Redis `visibility_timeout`; at least the longest single step (B4-006) |
| `MEDIA_URL_TTL_S` | 21600 | signed media URL life |
| `SANDBOX_CHECK_TIMEOUT_S`, `SANDBOX_RENDER_TIMEOUT_S`, `SANDBOX_PAGE_TIMEOUT_MS` | 30, 180, 8000 | |
| `CONSOLE_MONTHLY_BUDGET_USD` | 25 | display only today (B4-008) |
| `USD_INR_RATE` | 90 | |
| `JWT_ACCESS_MINUTES`, `JWT_REFRESH_DAYS` | 30, 7 | |
| `LOG_LEVEL` | INFO | |
| `CODE_LOG_RETENTION_DAYS`, `SIGNUP_RECORD_RETENTION_DAYS`, `AUTH_EVENT_RETENTION_DAYS`, `REJECTED_OUTPUT_RETENTION_DAYS`, `MAIL_LOG_RETENTION_DAYS` | 7, 30, 30, 14, 30 | the Privacy page must match |
| every `*_THROTTLE_RATE`, `AUTH_*_RATE` | see brief §5 | production values are the defaults unless load testing says otherwise |
| `BIND_ADDRESS` | 127.0.0.1 | keep it; publish only the edge |

### 5.5 Proposed new variables (do not exist yet)

`REDIS_SCHEME` or a full `REDIS_URL`; `DATABASE_URL_OWNER` and `DATABASE_URL_APP` (B4-010); `CELERY_TASK_TIME_LIMIT`, `CELERY_WORKER_MAX_TASKS_PER_CHILD`, `CELERY_WORKER_MAX_MEMORY_PER_CHILD` (B4-006); `SENTRY_DSN` or the tracker's equivalent (B4-014); `EXPOSE_API_DOCS` (B4-018).

---

## 6. What's good

- The check design: injected values, one class per rule, tested both ways, messages that name settings and never values. Extending it (B4-002) is a few lines.
- Each fake (gateway, sign-in provider, mailer, outbox, LLM key, audit and sample seeders) has two independent guards: a switch and a `DEBUG` condition, and most also have a check.
- `uv sync --frozen`, `bun install --frozen-lockfile`: builds use exactly the lock files; no `requirements.txt`; one Python version.
- `bootstrap`, `seed_registry`, `setup_checkpointer`, `grant_signup_credits` and `credits_audit` are idempotent and have a dry run or a non-zero exit where it matters.
- Task design: `acks_late`, `reject_on_worker_lost`, prefetch 1, JSON-only serialisation (no pickle on the broker), idempotent periodic tasks, a run lock with a refreshed TTL, holds that are never released by age while a run is paused.
- Every outbound HTTP call has a timeout; the DB has `CONN_HEALTH_CHECKS`; WhiteNoise works without a collect step.
- The root `.env` is outside the backend build context, so no secret is baked into a layer today; the compose audit file blanks provider keys for the audit stack.

---

## 7. First production deploy: backend checklist

This is for D1 to merge into the full runbook. It assumes the images and the production compose of B4-001 exist (they do not yet). `$RUN` stands for "run a one-off container of the production backend image with the production environment", for example `docker compose -f docker-compose.prod.yml run --rm backend`. Each step ends with how to know it worked. Never print an environment file; check variables by name.

**1. Build and inspect the images.**
- `docker build --target prod -t socra-backend:<tag> backend` (with the `sandbox` build context), and the frontend `prod` target.
- Verify: `docker run --rm socra-backend:<tag> id -u` prints a non-zero id; `docker run --rm socra-backend:<tag> sh -c 'ls /sandbox/scripts/check.mjs /sandbox/dist/runtime.js'` lists both; `docker run --rm socra-backend:<tag> sh -c 'test ! -e /app/.env && pip list 2>/dev/null | grep -ci pytest'` prints `0` for pytest; `docker history --no-trunc socra-backend:<tag> | grep -ci 'key\|secret\|password'` is `0`; the image size is written into the runbook.

**2. Provision Postgres.**
- Create the database and two roles (owner, app); enable backups (B4-005) and TLS. If Supabase: switch the Data API off or apply the RLS script, use the session pooler URL with `sslmode=require` (B4-011).
- Verify: `psql "$OWNER_URL" -c 'select 1'` and `psql "$APP_URL" -c 'select 1'` both succeed from the app network and fail from outside it; the backup job has produced one dump.

**3. Provision Redis.**
- Private network, password, AOF `everysec`, a `maxmemory`, no published port (B4-009).
- Verify: `redis-cli -h <host> ping` fails without the password and returns `PONG` with it; `redis-cli config get appendonly` is `yes`; a port scan from outside the network shows the port closed.

**4. Create the production environment** from section 5 in the platform's secret store (never in a file in the repo). Generate the key with `python -c "import secrets; print(secrets.token_urlsafe(64))"` and do not paste it anywhere.
- Verify: `$RUN python manage.py check --deploy --fail-level ERROR` exits 0. With B4-002 and B4-003 fixed, also `--fail-level WARNING` (after the two edge warnings are silenced on purpose). Today it does not catch the template key, `DEBUG=true` or insecure cookies, so also print their values' truthiness without echoing secrets: `$RUN python -c "import django,os;os.environ['DJANGO_SETTINGS_MODULE']='config.settings';django.setup();from django.conf import settings as s;print(s.DEBUG, s.AUTH_COOKIE_SECURE, len(s.SECRET_KEY)>=50, s.SECRET_KEY.startswith(('change-me','dev-')), s.ALLOWED_HOSTS, s.CSRF_TRUSTED_ORIGINS)"` must print `False True True False` and the real hosts.

**5. Run the release job once** (owner role; nothing else is running):
- `$RUN python manage.py bootstrap` (migrate, then the checkpoint tables). With Supabase, `SYNC_LOCAL_TO_SUPABASE=false` first.
- Verify: `$RUN python manage.py showmigrations | grep -c '\[ \]'` prints `0`; `$RUN python manage.py makemigrations --check --dry-run` prints "No changes detected"; `psql "$OWNER_URL" -c "select tgname from pg_trigger where tgname='credits_transaction_append_only'"` returns one row; `psql "$OWNER_URL" -c '\dt checkpoint*'` lists the LangGraph tables.

**6. Grant the app role its rights** (SQL of B4-010) and revoke update, delete and truncate on `credits_credittransaction`.
- Verify: as the app role, `UPDATE credits_credittransaction SET amount = amount` answers "permission denied", and `INSERT` into a normal table (for example `accounts_authevent`) works.

**7. Seed the model registry and prices.**
- `$RUN python manage.py seed_registry` (default profile; on an existing registry it only binds nodes with no binding). Decide the profile on purpose; `--force` overwrites, never use it on a live registry.
- Verify: `$RUN python manage.py check` prints no `llm_registry.W001`, `W002` or `W003`; `$RUN python manage.py shell -c "from llm_registry.models import ModelPrice, LLMModel; print(ModelPrice.objects.count(), LLMModel.objects.filter(is_enabled=True).count())"` shows a price for each enabled model (counts above zero, and `seed_registry --prices` prints "Every model already has its prices"); the provider list holds no fake provider (`llm_registry.E001` silent; run `check` with the database reachable).

**8. Create the staff user.**
- `$RUN env DJANGO_SUPERUSER_PASSWORD=<from the secret store> python manage.py createsuperuser --noinput --email <owner email>` (the password never goes to a shell history: use the secret store's one-off job feature). Decide on `credits_exempt` for it in the console.
- Verify: sign in on the site, open `/console` (200), and a non-staff account gets 404 there. Staff two-factor does not exist yet (roadmap): keep to one staff account until it does.

**9. Existing data only** (skip on an empty database): `$RUN python manage.py require_reverification --keep-staff --help`, then `$RUN python manage.py grant_signup_credits --dry-run`, then without `--dry-run`.
- Verify: the dry run prints a count; the real run prints the same count; running it again gives zero.

**10. Start the services in this order**, each only after the previous is healthy: worker(s) (queue split of B4-006), web, **exactly one** beat, then the frontend and the edge.
- Verify: `celery -A config inspect ping` answers once per worker; `celery -A config inspect active_queues` shows `celery` and `lessons` on the right workers; the platform lists one beat (`docker compose ps beat | grep -c Up` is `1`); `curl -fsS https://<site>/api/health/live` is 200 (the full `/api/health` from inside the network is `ok` for `database`, `redis` and `celery`); the logs show `beat: Starting...` once and `Scheduler: Sending due task payments.reconcile` within five minutes.

**11. Edge checks** (D1 owns the config): headers, body size limit, block `/admin/`, `/api/docs`, `/api/schema` from the public side, `X-Forwarded-For` overwritten.
- Verify, **inside the production backend container** so it reads the production Redis (B1e-001): `$RUN python manage.py probe_forwarded_header --url https://<site>` prints "The forged address was not counted."; `curl -sI https://<site>/api/docs` is not 200 from outside.

**12. Provider caps and alerts** (owner): hard monthly limits on every provider key in use, a paid Gemini key, a budget alert at 50, 80 and 100 percent (B4-008).
- Verify: screenshots of each provider's limit page in the runbook, and a test alert received.

**13. Mail, Google, payments in test mode first.**
- Set `MAIL_BACKEND=brevo` and the sending domain; set Google's redirect URI exactly (`<AUTH_PUBLIC_BASE_URL>/api/auth/oauth/google/callback`); payments in test mode with `PAYMENTS_LIVE_MODE` unset.
- Verify: a sign-up from a real inbox delivers a code in under a minute, and the mail log row ends `sent`; a Google sign-in finishes; a test-mode order credits the account; the webhook arrives on the public address (Stripe/Razorpay dashboards show 200). Only then set live keys with `PAYMENTS_LIVE_MODE=true`, redeploy and check `check --deploy` shows no `payments.E005`.

**14. One real lesson, small budget.**
- A synthetic topic from a new account; stop the beat and worker mid-build once to see the redelivery (B4-006) in a rehearsal environment, not in production.
- Verify: the lesson reaches ready; `ModelCall` rows exist with `cost_usd` filled (console Usage page); lesson images load through the signed media URL from the web container (B4-016); `$RUN python manage.py credits_audit` prints "the books balance"; `$RUN python manage.py stranded_threads` prints "No stranded threads".

**15. Backups and restore drill** (B4-005).
- Take a dump, restore it into a scratch database, run `manage.py migrate --check` and `credits_audit` against it.
- Verify: the elapsed time and the data-loss window are written in the runbook with the date.

**16. Monitoring** (B4-014).
- Raise a test exception in a Celery task and in a request in a rehearsal environment.
- Verify: the error tracker shows both; an alert fires when the worker is stopped for 5 minutes and when `payments.reconcile` has not run for 15; logs contain time, level and logger and no `key=` or `Authorization` text (`docker logs <svc> 2>&1 | grep -ci 'api_key\|authorization'` is `0`).

**17. Rollback and redeploy procedure** for every later release.
- Run `check --deploy`, then the release job (migrations), then roll the services; drain the lessons worker first (stop consuming, wait for `celery inspect active` to be empty) or accept a ten-minute stall for running lessons. A release that removes a column or a node is two releases (B4-012). After a deploy: `credits_audit`, `stranded_threads`.
- Verify: the previous image tag is still available; the previous release runs against the current schema (the contract/expand rule).

---

## 8. Coverage ledger

| Unit | Status |
|---|---|
| `backend/config/settings.py`, `databases.py`, `asgi.py`, `celery.py`, `urls.py` | reviewed (every line) and printed in a production-like process |
| `backend/core/checks.py`, `accounts/mail/checks.py`, `accounts/identity/checks.py`, `payments/checks.py`, `llm_registry/checks.py` | reviewed; all rules exercised by `check --deploy` except `llm_registry.E001` (needs a database with a fake provider row) and `payments.E001-E003`, `accounts.E007-E008` (read only) |
| `backend/core/health.py`, `views.py`, `urls.py`, `tasks.py`, `management/commands/{bootstrap,sync_to_supabase,probe_forwarded_header}.py`, `core/sync.py` | reviewed |
| `backend/Dockerfile`, `frontend/Dockerfile`, `backend/.dockerignore`, `frontend/.dockerignore`, `docker-compose.yml`, `docker-compose.audit*.yml`, `.env.example`, `.gitignore`, `Makefile` (targets list), `.github/workflows/ci.yml` (step names) | reviewed |
| `lessons/{runner,tasks,checkpoints,events}.py`, `graph/sandbox.py`, `accounts/{purge,tasks}.py`, `accounts/mail/tasks.py`, `payments/tasks.py`, `credits/{tasks,tick,reconcile,audit}.py`, `credits/migrations/0002` | reviewed for the deploy questions only |
| Celery 5.6.3 `beat.py` and asgiref 3.12.1 `sync.py`, Django `core/handlers/base.py` | read for the two behaviours cited |
| Other migrations (`lessons/*`, `llm_registry/*`, `credits/0004-0009`, `payments/*`, `quizzes/0001`) | partial: operation types listed with `grep` (RunPython, RunSQL, AddIndex, AddConstraint, RemoveField); no SQL generated |
| First-deploy docs (`docs/getting-started/local-setup.md` credits and commands sections) | reviewed |
| Inputs: "For B4/D1" sections of B3a, B3b §8, B3c, B3d §10, B3e §8, F3 §5; B3g, B2e, B1e, B2d, B1g-033, B2f items named in the task | reviewed |
| Image size, memory per process, peak connections, checkpoint table growth, real restore, real two-container migration race, `sh -c` signal forwarding | **not measured** (no Docker); each is an estimate or a Suspected note, with the command that settles it in section 7 |
| `pip-audit` | not run (no network); B4-017 relies on B3a-008 |
| Frontend production build | not reviewed beyond `package.json` scripts and `next.config.ts` (F3-007 and D1 own it) |
| Server, nginx, TLS, hosting platforms | out of scope (D1) |

## 9. Commands run

```
git rev-parse 'audit-baseline-2026-11-21^{commit}' ; git status --short
git worktree add ../socra-proof-B4 audit-baseline-2026-11-21        # removed at the end
# production-like check, one change per row; env -i, no network, dummy placeholders only:
unshare -rn env -i HOME=/tmp PATH=/usr/bin:/bin <dummy variables> backend/.venv/bin/python manage.py check --deploy
#   19 rows, results in docs/audit/2026-11-21/B4/check-deploy-matrix.txt
# settings printed in a DEBUG=false process with no other variables (PYTHONPATH=. python probe.py): hosts, CSRF, DB, cookies, STATIC_ROOT, SECURE_*, CELERY time limits
# whitenoise with DEBUG=false: django.test.Client GET /static/admin/css/base.css -> 200; /static/nonexistent.css -> 404
backend/.venv/bin/python -I docs/audit/2026-11-21/B4/p1_sync_views_serialised.py        # 3.0 s
grep / sed / ls / du over backend/, docs/, .github/, Makefile, docker-compose*.yml, uv.lock, celery and asgiref sources
```
No Docker, no browser, no stack, no HTTP request, no model call, no `.env` read (only variable names in `.env.example`), no tracing variable set. The worktree was removed afterwards.
