# V1 — Verification, batch V1 (money and credits)

- Stage: V (skeptic), batch V1. Agent: audit-skeptic. Model: Opus 5.5.
- Baseline: tag `audit-baseline-2026-11-21` (tag object `fcfd294`) = commit `c56dc68`. Date: 2026-11-29.
- Mode: code reading plus proof tests in a throwaway worktree (`../socra-proof-V1`). The tests ran in the `socra-audit-backend` image against my own Postgres 17 (tmpfs) and Redis, on an `--internal` Docker network (`socra-v1-net`, no published ports, no route off the machine). No `.env` was copied, no LLM or tracing setting was set, and no live calls were made (0 tokens, $0). The audit stack, the L1a volumes and the `lessoncrafter-*` containers were not touched.
- Proof file: `docs/audit/2026-11-21/V1/test_v1_proofs.py` (copied out of the worktree before it was removed). Run output: 4 passed, plus the 3 B2b-001 proofs from `B2b/test_b2b_proofs.py -k B2b001`, which also passed.

| ID | Original severity | Verdict | Final severity | Proof or reason (<=3 lines) | Duplicate of |
|---|---|---|---|---|---|
| B3b-001 | Critical | Confirmed | Critical | My test sent 8 parallel `POST /api/lessons/{id}/retry` through the real views (one APIClient per thread): `[202 x8] runs: 8, reserves: 1, balance 20`. Stopping 7 through `POST /runs/{id}/cancel` brought the balance back to 30. The survivor reached `ready`: balance 30, holds `released, released`, and the commit was ignored at INFO. Nothing in the production path stops it (note 1). | canonical (B1g-003, B3f-010 and B3d §5's "K runs on one hold" are the same root cause) |
| B3b-002 | High | Confirmed | High | My test made a real calibration quick quiz over `POST /api/quick-quizzes`. It held 4 credits from a plan bucket, and its paused run kept the hold. After the bucket lapsed, `DELETE` put the 4 credits into a new `refund` bucket valid 29 d 23 h. The cancelled→refund rule is documented (design.md:2941, 3071), but parking with no time limit and repeating it is not (note 2). | — (related: B2g-008) |
| B2b-001 | High | Confirmed | High | `clawback.py:55-57` and `fulfilment.py:62-68` read the live `Plan.credits`, which the console edits in place (`ConsolePlanSerializer`; `Plan` is not versioned). The B2b proofs, re-run here, pass 3/3. An edit down plus a full refund leaves 200 of 400 credits (credits created); an edit up records a phantom 200 shortfall. This breaks `Plan`'s own docstring and DS §4.26. | canonical |
| B1b-001 | High | Confirmed | High | The same code and root cause as B2b-001. B2b-001 also covers fulfilment and has the proofs. | B2b-001 |
| B3a-001 | High | Confirmed | High | My test shows `CodeSendAddressThrottle` keys on the exact string: `2001:db8:b3a::1` and `::2` get two budgets. A correct edge (`EDGE_PROXY_HOPS`) fixes only the forged-XFF half; per-/128 IPv6 keys survive it. It is wider than reported: even one IPv4 behind a perfect edge allows 20 verified accounts an hour (`auth_code_send_ip` 20/hour), which is 600 credits an hour (note 3). | — |
| B3d-001 | High | Confirmed | High | My test does what `persist_lesson` does (`advance_to(READY)` while the run is `running`), then calls `LessonService.cancel` and the runner's `on_stopped`. Result: stage `ready`, balance 30, hold `released`. `B3d/p2_cancel_race.out` (mock stack): a Stop sent the moment `persist_lesson` starts wins 2/2. A miss is free (note 4). | canonical (B1g-001 and B1a-024 describe the same interleaving at Medium) |

## Notes

### 1. B3b-001: is it an artefact of the mock stack? No.

- **No LLM in the race.** The race happens entirely in request handling and the ledger. `LessonService.retry` (`lessons/services.py:244-263`) does this with no lock:
  1. stage check;
  2. `has_active_run`;
  3. `ask_again`, which builds the key `…:resume{count}` from a count read before any run exists (`lessons/metering.py:262-273`);
  4. `GraphRun.objects.create`.

  When `CreditGate._reserve` is asked again for a key whose hold is still held, it returns that same hold (`credits/gate.py:94-109`). Settlement is marked per run (`AuthorizationLedger.settle_once`, `metering.py:232-244`), so the first run to settle decides the outcome. A later commit hits `HoldNotHeld` and is logged at INFO (`gate.py:81-82`). The fake LLM only shortens the survivor's build; a real one builds the same lesson.
- **Real queue and production server.** B3b's HTTP probe used the real Celery worker. The cancelled duplicates never execute: `FlowRunner.execute` returns for a run that is not active (`runner.py:139-141`). Django on ASGI runs each sync request in its own thread (`ThreadSensitiveContext` per request), so production uvicorn or gunicorn with more workers is at least as parallel as the dev stack.
- **Guards I looked for, none of which helps:**
  - the partial unique constraint `credit_hold_one_held_per_action_and_subject` (`credits/models.py:124-130`): never triggered, because the second ask gets the same hold;
  - Idempotency-Key: `LessonRetryView` (`lessons/views.py:186-197`) does not use `IdempotentRequest`, and it has no throttle;
  - `ATOMIC_REQUESTS` is not set, and no middleware takes a lock (`config/settings.py:65-74`);
  - the only `GraphRun` constraint is the subject check (`lessons/models.py:420-428`), so nothing limits one active run per lesson;
  - `RunLock` is keyed by run id (`runner.py:100-117`);
  - `HoldReconciler` only scans `held` holds (`credits/reconcile.py:46`);
  - `LedgerAudit` balances (one hold, one release).
- **Limit.** One new lesson per free lesson, so `lesson_create` allows 30 an hour per account. B3d-003's missing per-user cap on active runs means nothing else caps it.

### 2. B3b-002: documented in part, but the exploit is not

- **What is documented.** design.md §4.26 (lines 2941 and 3071) says `cancelled` also releases into a refund bucket "so a late failure loses nothing". The pooling on a Stop or Delete is therefore written down.
- **What is not weighed anywhere:**
  - a paused calibration run keeps its hold with no limit (`CompletionPoints.TABLE` QUIZ_CREATE = run end, `metering.py:92-94`; `STILL_OWING` includes PAUSED, `reconcile.py:25`);
  - `_give_back` pools a refund bucket's own lapsed credits again (`ledger.py:333-346`), so the cycle repeats for ever.
- **Effort and gain.**
  - Parking 500 to 750 plan credits takes about 125 to 190 quiz creates at 4 credits each. At the 30/hour `quiz_create` throttle that is about 4 to 6 hours of scripted calls per 30-day cycle.
  - It costs the owner one pool-writing model call per quiz.
  - The learner keeps paid credits that should have expired (EX-01), which undoes the price gap between plans and one-time credits.
- **Verdict.** Moderate effort and a real money effect, so it stays High. It is not Critical: no credits are created beyond what was paid for.
- **Fix.** Fixes 1 and 2 of the finding are right. The spec text in design.md:3071 needs the same change.

### 3. B3a-001: the proxy chain, and what an edge changes

- **The chain.** `frontend/app/api/[...path]/route.ts` keeps the client's own `X-Forwarded-For` and forwards `ClientAddress.of(header, EDGE_PROXY_HOPS)`, which is the Nth entry from the right. DRF `NUM_PROXIES` (`TRUSTED_PROXY_COUNT`, default 1) then takes the last entry.
- **With no edge,** the client picks the address. This is the documented limitation (brief §6, `core.E002`).
- **With a correct edge,** the address is the real socket address, but:
  - every per-address limit keys on that exact string (`accounts/throttling.py:57-58`), so each IPv6 /128 is a fresh bucket;
  - even without IPv6, one IPv4 gets 20 code mails an hour (`AUTH_CODE_SEND_IP_RATE`), which is 20 accounts or 600 credits an hour, 480 accounts a day;
  - the per-email limits do not apply across catch-all addresses, the disposable list does not know a private domain, and the abuse board (`accounts/abuse/counters.py`) only displays counts.
- **What would neutralise it.** Only an edge WAF rule per /64 or per ASN, or switching Turnstile on (a console switch, off at launch by decision). Neither is in the app.
- **Severity.** It stays High: it is abuse of a designed grant, so not Critical. Since B3b-001 needs just one account, B3b-001 is the bigger hole while it is open.

### 4. B3d-001: the window in production

- **Where the window is.** `persist_lesson` writes `READY` with one UPDATE (`graph/nodes/build.py:303-311`). The commit happens later, in `FlowRunner._execute` (`runner.py:154-170`), after:
  - the checkpoint write;
  - the `updates` chunk being recorded and published;
  - `is_cancelled`, `get_state`, `is_cancelled` again, `fresh_subject` and `finish`.

  Throughout that stretch the run is `running`, so `LessonService.cancel` (`services.py:265-274`) succeeds. `Lesson.fail` leaves a `READY` lesson as it is (`models.py:141-145`; `READY` has no exits, `stages.py:110`). The gate releases anything but SUCCEEDED (`gate.py:76-80`).
- **Production widens the window.** Against a remote database (Supabase) every one of those round trips is slower than on the local mock stack, so the mock does not overstate it.
- **A miss is free.** A Stop that lands before the READY write fails the lesson (FAILED→READY is illegal). Retry then takes a new hold and resumes at `persist_lesson` with no model call, and the attacker tries again.
- **Timing signals.** The learner can time the Stop from the SSE `node` event, or by polling `GET /lessons/{id}` for `ready`.
- **Severity.** It stays High rather than Critical, because it needs timing and works once per lesson. B3b-001 is the deterministic route to the same gain.

### 5. Do B3d-003, B3c-001 and B2g-002/B3d-009 change any of these?

None of them neutralises or downgrades a finding above.

- **B3d-003** (Medium, decision to revisit: full release on Stop/Delete, no per-user cap on active runs). It is the documented rule that makes B3d-001's misses free and gives B3b-002 its lesson variant. Its missing cap also leaves B3b-001's parallel runs unbounded. The two fixes overlap: settle by what was delivered, and cap active runs.
- **B3c-001** (Medium: a refund while credits are reserved forfeits the reserve). It sits in the same `claw_back` / `_give_back` code as B2b-001 and B3b-002 and should be fixed with them. A revoked bucket forfeits rather than pools, so it does not block B3b-002 for purchases that were never refunded.
- **B2g-002 / B3d-009** (Low: the recommendation discount can be reused). It is worth 1 credit a lesson and does not interact with these findings; B3b-001 already makes the price 0.

## Commands run

- `git worktree add ../socra-proof-V1 audit-baseline-2026-11-21`
- `docker network create --internal socra-v1-net`; `docker run -d --name socra-v1-dbtest … postgres:17-alpine` (tmpfs); `docker run -d --name socra-v1-redis … redis:7-alpine`
- `docker run --rm --network socra-v1-net -v <worktree>/backend:/app -v <worktree>/tests:/tests -e POSTGRES_HOST=db-test -e REDIS_HOST=redis socra-audit-backend:latest pytest -c /app/pyproject.toml --rootdir /app -p no:cacheprovider -q -s /tests/credits/test_v1_proofs.py` → 4 passed
- the same with `/tests/payments/test_v1_b2b_proofs.py -k B2b001` (a copy of `B2b/test_b2b_proofs.py`) → 3 passed
- `/tests/lessons/test_metering.py` (baseline sanity) → all passed
- Cleanup: my containers, the network and the worktree removed (root-owned `__pycache__` through a throwaway container).
