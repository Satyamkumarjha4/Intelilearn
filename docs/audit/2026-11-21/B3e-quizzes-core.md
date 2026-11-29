# B3e — Quizzes, onboarding, marketing, core audit/sync/health (backend security)

- **Stage:** B3e · **Agent:** backend security, code-reading only (no Docker, no browser, no network) · **Model:** Sonnet 5.5
- **Baseline:** `audit-baseline-2026-11-21` = `c56dc680c3c238d948894a63bb2b21cc09182bcb` (the tag points at HEAD; `git diff` of `backend/` against it is empty)
- **Date:** 2026-11-26 · **Mode:** none · **Live tokens / spend:** none
- Scratch files, proofs run and probes written: `docs/audit/2026-11-21/B3e/`
- **Proofs run this stage:** three, all in this process only (no server, no database, sockets blocked, no model call): `p1_translation_poison.py`, `p2_quiz_numeric_stall.py`, `p7_unbounded_lists.py`. Five more probes need the stack and are listed in "Probes to run when the stack is free" (section 7).

## 1. Summary

I read every file of the slice (`quizzes/` 16, `onboarding/` 16 incl. the catalogue loader, `marketing/` 12, `core/{health,views,urls,sync,tasks,apps}.py`, `core/audit/` 8, `core/management/commands/` 5) and the code they call for the questions asked (gateway rate limiter, seed bindings, idempotency, metering table, the grading prompt and validator, the erasure map, the Next proxy).

- **There is no IDOR in this slice.** Every quiz route starts from `QuickQuiz.objects.owned_by(request.user)` and fetches attempts with `quiz=quiz`; a foreign id is a `404`, a foreign lesson id in a quiz request is the same `404` as a missing one. The serializers are plain `Serializer`s, so there is no mass assignment (no `credits`, `price`, `user`, `plan` field exists). Answer keys are stripped by an allow-list while an attempt is open. The marking prompt treats the answer as JSON data and the validator bounds every award.
- **The weaknesses are cost and availability:**
  - `B3e-002` (High): B3d-002's 4.7 s regex stall, multiplied by up to 30 numerical questions in one quiz submit (140 s per request, measured per answer in-process), and the 400-digit-integer rollback makes it repeatable for free.
  - `B3e-001`: the two request-time model calls (topic traits, onboarding suggestions) have only per-user throttles; unique input defeats the cache, the calls share the provider rate window with lesson builds, and every unique topic adds a Redis key for 30 days on a Redis with no memory limit.
  - `B3e-004`: a learner's free text inside the onboarding "reason" line forces a model call per request and overwrites the shared title translations everyone reads (mechanism proven with a fake model that obeys the text).
  - `B3e-005`: the public `/api/health` leaks versions and driver error text, is unthrottled and makes a Celery broadcast and a database connection per call.
- **Privacy:** testimonials are published under a real name with no link to the account, no consent record and no mention in the Privacy Policy (`B3e-006`); the Supabase sync copies a developer's whole database, including staff accounts and refresh tokens, into production on every start, on by default (`B3e-007`).
- Dependencies: `pip-audit` was not in this slice (B3a-008 covers Django 5.2.17).

| Severity | Count | IDs |
|---|---|---|
| Critical | 0 | |
| High | 1 | B3e-002 |
| Medium | 5 | B3e-001, B3e-004, B3e-005, B3e-006, B3e-007 |
| Low | 5 | B3e-003, B3e-008, B3e-009, B3e-010, B3e-011 |
| Info | 2 | B3e-012, B3e-013 |

## 2. Endpoint matrix

Defaults (`config/settings.py:263-305`): `DEFAULT_AUTHENTICATION_CLASSES = [CookieJWTAuthentication]`, `DEFAULT_PERMISSION_CLASSES = [IsAuthenticated]`, and **no `DEFAULT_THROTTLE_CLASSES`**: a view without `get_throttles` or `throttle_classes` is unthrottled. CSRF: `CookieJWTAuthentication.authenticate` calls `enforce_csrf` whenever the identity comes from the cookie (a Bearer header skips it, which is right: a header cannot be sent cross-site); views with `authentication_classes = []` have no cookie identity to forge. Throttle windows: `topic_traits` 60/min, `topic_suggestions` 30/min, `quiz_create` 30/h, `lesson_create` 30/h, `public_pages` 60/min (DRF `ScopedRateThrottle`: per user id for signed-in requests, per `NUM_PROXIES=1` forwarded address for anonymous ones; the list-in-cache implementation is not atomic, see B3a-003).

| Endpoint | Auth | Permission | Object-ownership check (where) | Throttle | CSRF | Input limits | Verdict |
|---|---|---|---|---|---|---|---|
| `GET /api/quick-quizzes` | cookie JWT | IsAuthenticated | `owned_by(user)` queryset (`views.py:94`) | none | n/a (GET) | cursor page 20, `page_size` ≤ 100 | OK for ownership; heavy prefetch of every attempt's JSON (B1h-002) on an unthrottled route |
| `POST /api/quick-quizzes` | cookie JWT | IsAuthenticated | foreign lesson id → `404` via `Lesson.objects.owned_by(user)` (`sources.py:54-61`) | `quiz_create` 30/h/user | enforced | `topic` 2-200; `lesson_ids` ≤ 50 (service cap `quiz_max_source_lessons`, 10); `num_questions` preset; `types` list of any strings, no `max_length` (Info, section 6); body ≤ 2.5 MB | **B3e-001** (traits model call runs before the gate is asked); otherwise OK |
| `POST /api/quick-quizzes/topic-traits` | cookie JWT | IsAuthenticated | no object | `topic_traits` 60/min/user | enforced | `topic` 2-200 | **B3e-001** |
| `GET /api/quick-quizzes/{id}` | cookie JWT | IsAuthenticated | `owned_by` + `parse_id` (`views.py:48-54`) | none | n/a | – | OK; `error` text is raw (B3e-010) |
| `DELETE /api/quick-quizzes/{id}` | cookie JWT | IsAuthenticated | `owned_by` | none | enforced | – | OK for ownership; cancels and refunds a running generation (the quiz side of B3d-003); each call opens a Postgres connection for the checkpoint erase |
| `GET /api/quick-quizzes/{id}/calibration` | cookie JWT | IsAuthenticated | `owned_by` | none | n/a | – | OK: shows only `id, question, options` (`CalibrationService.SHOWN`) |
| `POST …/{id}/calibration/answer` | cookie JWT | IsAuthenticated | `owned_by`, then `select_for_update` on the quiz (`services.py:290`) | none | enforced | `answer` any JSON, compared to the server's own `correct_index`; only the current question is accepted | OK: no right/wrong feedback, a second answer is `409 not_current`, the resume run is created once (`ladder.done` under the lock) |
| `GET …/{id}/attempts` | cookie JWT | IsAuthenticated | `owned_by` | none | n/a | – | OK |
| `POST …/{id}/attempts` (retake) | cookie JWT | IsAuthenticated | `owned_by`, then `select_for_update` on the quiz and the "one open attempt" partial unique index | `quiz_create` 30/h/user | enforced | optional `Idempotency-Key` (user-scoped, `IdempotencyKey.of`) | OK by reading; concurrency not tested (probe p8) |
| `GET …/{id}/attempts/{aid}` | cookie JWT | IsAuthenticated | `owned_by` + `attempt.quiz == quiz` (`attempts.py:62-66`) | none | n/a | – | OK: an open attempt serves `AttemptQuestions.one` (allow-list: no key, rubric, concept, lesson id) |
| `PUT …/attempts/{aid}/answers/{qid}` | cookie JWT | IsAuthenticated | `owned_by` + `select_for_update` on the attempt | **none** | enforced | one answer ≤ 10,000 chars, list ≤ 12 ints, any int/float | **B3e-002** (a 400-digit integer is stored and locked) |
| `POST …/attempts/{aid}/submit` | cookie JWT | IsAuthenticated | same | **none** | enforced | `answers` dict of any JSON, keys checked against question ids | **B3e-002** |
| `POST …/attempts/{aid}/regrade` | cookie JWT | IsAuthenticated | `owned_by` + attempt of this quiz, must be `failed` | **none**; metered `NEVER` (`lessons/metering.py:384`) | enforced | – | **B3e-003** |
| `POST …/{id}/create-lesson` | cookie JWT | IsAuthenticated | `owned_by` + attempt must belong to this quiz and be `graded` (`services.py:215-236`) | `lesson_create` 30/h/user | enforced | `attempt_id` UUID | OK for ownership; the discount reuse is B3d-009 (an all-blank attempt counts, and nothing marks it used) |
| `POST /api/onboarding/topic-suggestions` | cookie JWT | IsAuthenticated | no object | `topic_suggestions` 30/min/user | enforced | choices checked against the profile's; `grade_or_year` ≤ 100, `field_of_study` ≤ 150, `page` ≤ 10,000 | **B3e-001**, **B3e-004** |
| `GET /api/public/testimonials` | none | AllowAny | n/a (reads published + consent + not-sample rows) | `public_pages` 60/min/address | none (no cookie identity) | – | returns `name, context, quote, rating` only; the data policy is B3e-006 |
| `GET /api/public/pricing` | none | AllowAny | n/a | `public_pages` 60/min/address | none | – | OK: one cached read per minute (`PublicPricing`), `Cache-Control: public, max-age=30` |
| `GET /api/health` | none | AllowAny | n/a | **none** | none | – | **B3e-005** |
| CLI: `audit_seed`, `audit_spend`, `bootstrap`, `sync_to_supabase`, `probe_forwarded_header` | shell access | – | – | – | – | – | `audit_seed`: B3e-008; `sync_to_supabase`/`bootstrap`: B3e-007, B3e-011; the probe command only sends a forged header to `--url` and reads the local cache |

There is no contact form and no marketing form endpoint on the backend: `/api/` routes are `core`, `accounts`, `lessons`, `quizzes`, `credits`, `payments`, `onboarding`, `marketing` (two public GETs), `console` and the schema routes (`config/urls.py`). `/contact` is a static page (scope map).

## 3. Findings

### B3e-002 — Quiz submit multiplies B3d-002: up to 30 numerical answers at 4.7 s each in one request, and the poison repeats for free
- Severity: High
- Confidence: Confirmed for the grading half (in-process, `B3e/p2_quiz_numeric_stall.out`); Likely for the request half (reading; B3d's `gil_heartbeat_probe.out` shows the interpreter lock is held for the whole regex); HTTP probe `p5_quiz_stall_http.py` written, not run
- Category: security (availability)
- Where: `backend/graph/questions/types.py:108,140-147` (`NumericalType.NUMBER`, `number`), `backend/lessons/attempts.py:82-94` (`AnswerCleaner`, shared by quizzes), `backend/quizzes/attempts.py:104-114,124-134,136-139` (`save_answer`, `submit`, `_seal`: `grade_all` inside `transaction.atomic()` with the attempt row locked), `backend/graph/questions/quiz_blueprint.py:54` (kinds dealt out in turn), `backend/quizzes/views.py:297-352` (no throttle on either route), `docker-compose.yml:117` (one uvicorn process)
- Evidence (this run, `B3e/p2_quiz_numeric_stall.out`, pure Python with sockets blocked):
  ```
   1 numerical questions, each answered with a 10,000-character string: grade_all   4.7 s (4.66 s per answer)
   3 numerical questions, ...                                                        13.9 s (4.65 s per answer)
   6 numerical questions, ...                                                        28.0 s (4.66 s per answer)
  extrapolated, linear in the number of answers: 30 questions = 140 s of one thread holding the GIL
  poison chain (2 slow answers then a 400-digit int): 9.4 s -> OverflowError: int too large to convert to float
  ```
  A quiz deals its kinds out in turn (`kind = self.types[len(cells) % len(self.types)]`), so `types: ["numerical"]` makes all 5 to 30 questions numerical. A topic is allowed numerical questions when the cheap judge says it is mainly calculation, and when the judge fails or is slow every kind is allowed (`QuizConfig._kinds`, `traits=None`), so any maths topic works. `AnswerCleaner.one` accepts any string up to 10,000 characters and any int whatever its size, for every type of question.
- Attack narrative: the attacker is any signed-in learner (30 signup credits; accounts are cheap, B3a-001). Steps: (1) `POST /api/quick-quizzes` with a maths topic, 30 questions, `types: ["numerical"]`, any level: costs the quiz tier price (a few credits); (2) wait until the first attempt is `in_progress`; (3) send **one** request, `POST …/attempts/{aid}/submit` with `{"answers": {q1: "1111…1-", …, q29: "1111…1-", q30: 10**400}}` (29 strings of 9,999 digits and a minus sign, then a 400-digit integer: about 300 KB). `submit` merges the answers, then `_seal` calls `grade_all`: every numerical answer runs the quadratic pattern (4.7 s each, about 140 s in all, the interpreter lock held), and the 400-digit integer then raises `OverflowError`, so the transaction rolls back, the answers are not saved and the attempt is still `in_progress`; (4) repeat step 3 for ever. Gain: nothing but denial of service, at no cost per repeat (no credits, no throttle). The backend is one uvicorn process (`docker-compose.yml:117`, no `--workers`), so while the lock is held every other request, every event-stream heartbeat and the health check wait; two or three such loops keep the API frozen for everyone.
- Impact: one account, a few kilobytes per minute, takes the whole API down. B3d-002's chain needs a lesson with three numerical cells and gets 8-9 s per request; a quiz gets 30 answers, 140 s, and needs no lesson. The attempt's row stays locked (`select_for_update`) and a database connection is held for the whole stall.
- Recommended fix: the fix is the one in B3d-002 (linear pattern, refuse a numerical answer over 64 characters before matching, `number()` catches `OverflowError`, reject ints outside ±1e15 and non-finite floats in `AnswerCleaner.one`, grade per question inside a guard so one bad answer scores 0 and the attempt always seals), with three quiz-specific additions: (1) `AnswerCleaner.one(qid, value)` needs the question's type so the 64-character rule applies to numerical questions only, not written ones; (2) `QuizAttemptService.submit` should call `grade_all` outside the locked transaction or at least never let it raise out of it; (3) a scoped throttle on `PUT …/answers/{qid}`, `POST …/submit` and `POST …/regrade` (for example `attempt_write` 120/min/user). Tests: `tests/quizzes/test_attempts.py` (a 30-question numerical attempt with 29 hostile answers seals in under 1 s and scores 0; a 400-digit int is a 400 at `PUT`; the same payload in `submit` seals the attempt), `tests/quizzes/test_views.py` (the 121st write in a minute is a 429). Fail-without proof: restore the old pattern in a throwaway worktree; `B3e/p2_quiz_numeric_stall.py` must go from 28 s to under 1 s.
- Fix size: S (shares B3d-002's fix) + S (throttle)
- Related: B3d-002, B1g-028, B1g-009, B2g-009, B3d-005, MK-05, MK-06

### B3e-001 — The two request-time model calls are bounded per user only: unique input defeats the cache, they share the provider's rate window with lesson builds, and each unique topic leaves a Redis key for 30 days
- Severity: Medium
- Confidence: Likely (clear from code; the burst and the shared window are in probe `p4_traits_burst.py`, not run)
- Category: security (cost and availability abuse)
- Where: `backend/quizzes/traits.py:72-84` (`GatewayTopicTraits.judge`), `:139-148` (`TopicTraitsService.of`), `:87-125` (`TraitsCache`), `backend/quizzes/services.py:84,95,141-147` (`create` calls `_source` → `traits.of(topic)` before `metering.authorize`), `backend/quizzes/views.py:54-80` (`TopicTraitsView`), `backend/onboarding/service.py:34-42,58-62` (`TopicSuggester`), `backend/onboarding/cache.py:70-80`, `backend/llm_registry/ratelimit.py:33-67` (window keys `llm_rpm:{scope}:{window}`), `backend/llm_registry/seed.py:98-121` (both nodes: `[GPT_OSS_SMALL, LITE]`, 4 s, one attempt), `backend/config/settings.py:199-201` (30-day TTLs), `docker-compose.yml:96-104` (`redis-server --appendonly yes`, no `maxmemory`)
- Evidence:
  ```python
  # quizzes/traits.py:139-148 — only a success is remembered
  if (known := self.cache.get(topic)) is not None: return TraitsAnswer(known, "cache")
  try: traits = self.model.judge(topic)
  except Exception: return TraitsAnswer(None, "fallback")      # nothing cached
  self.cache.put(topic, traits)                                 # key: sha1 of the case-folded topic, 30 days
  # quizzes/services.py: the model call is made before the gate is asked
  topic, lessons, traits = self._source(user, source, settings_snapshot)   # line 84
  ...
  authorization = self.metering.authorize(user, MeteredAction.QUIZ_CREATE, ...)   # line 95
  ```
  Limits that exist: `topic_traits` 60/min/user, `topic_suggestions` 30/min/user, `quiz_create` 30/h/user (this one also covers the traits call inside `POST /quick-quizzes`). Limits that do not: a per-day or per-account budget, a global budget, a check of the learner's balance before the call, a negative cache (B1h-003), and an atomic throttle (DRF's `SimpleRateThrottle` reads and writes a list; B3a measured 20 of 40 parallel code checks passing a 15/hour limit).
- Attack narrative: the attacker is any signed-in learner (or a farm of them, B3a-001). Steps: loop `POST /api/quick-quizzes/topic-traits` with a different topic each time (the 200-character field takes any text, so every request is a cache miss), up to 60 a minute, more in a parallel burst. Gains and damage: (1) every miss is a model call on the owner's keys: layer one is Groq `gpt-oss-20b` (seeded 30 requests a minute per model), layer two Gemini Flash-Lite (15 a minute); (2) those windows are the same `model:<label>` and `provider:<key>` counters the lesson workers use (`gateway.py:166-167`); the request-time caller gives up after 1 s (`RATE_WAIT_S`) and falls to the next layer, so it burns the second layer's free-tier quota too, while a lesson worker that finds the window full sleeps until the next one (up to 120 s) and competes with the flood again; one account at 60 requests a minute can take every slot of a 30-a-minute window; (3) each attempt writes a `ModelCall` row with no lesson or quiz id: nothing deletes them (F2f-002) and the console's cost, error-rate and attention rules read them (`console/services/overview.py:55-114`, `attention.py:74,119`), so the flood also spoils the owner's dashboards; (4) each success writes a Redis key for 30 days (`TOPIC_TRAITS_TTL_S`): about 3,600 keys an hour from one account, roughly 200 bytes each with overhead, so 15-20 MB a day, over 500 MB across the TTL, per account, on a Redis with no `maxmemory` that also holds the Celery broker, the throttles and the idempotency answers. A user with zero credits can do all of it: the gate is asked after the model.
- Impact: with the seeded free-tier limits one learner can slow or fail lesson builds for everyone and drain the Gemini fallback quota; on paid keys the money is small (a 300-token call), but the shared rate window and the unbounded key growth are not. `onboarding.suggest_topics` has the same shape but a narrower door: only a university or postgraduate learner whose field matches no family reaches the model (`HigherEducationRule`), and the cache key is built from two 60-character slugs, so unique text is just as easy.
- Recommended fix: (1) a `RequestTimeBudget` class (Redis counter per user per day and one global per hour) consulted by `GatewayTopicTraits` and `GatewayTopicModel`; when it is spent they raise their `Unavailable` error and the endpoints answer with their existing fallback, so no 5xx; (2) give the request-time nodes a reserved share of each rate window (check `count < 0.3 × limit` before calling, else fall back at once), so a flood cannot starve builds; (3) in `QuickQuizService.create`, take the traits judgement after `authorize` for a learner who cannot pay (or check the balance first); (4) a short negative cache (B1h-003) and an atomic throttle (B3a-003); (5) cap cache growth: `maxmemory 256mb` with `maxmemory-policy volatile-lru` on a cache-only Redis (a separate instance from the broker), and a 7-day TTL for traits. Tests: a learner who has spent the daily budget gets `source: fallback` with no gateway call; a lesson worker's `acquire` succeeds while the request-time share is spent. Fail-without: remove the budget check and the first test fails.
- Fix size: M
- Related: B1h-003, LS-07 (settled: "allowed exception … B3e: check their per-user cost limits"), B3a-001, B3a-003, F2f-002, B3e-004, B3e-009

### B3e-004 — A learner's free text in an onboarding "reason" line forces a model call on every request and overwrites the translations every other learner reads for 30 days
- Severity: Medium
- Confidence: Confirmed for the mechanism (in-process, `B3e/p1_translation_poison.out`, real `TopicSuggester`, catalogue, router, reasons, translator and cache; the model is a fake that follows an instruction found in the text it translates); Suspected for how often a real model would follow it
- Category: security (cost abuse, stored prompt injection reaching other learners) / correctness
- Where: `backend/onboarding/translation.py:15-27` (`TopicTranslator.translate`), `backend/onboarding/reasons.py:16-22,32-39` (`ExamPrep.text`, `School.text`: `f"{request.grade_label} · often in exams"`, `f"In your {grade_label} syllabus"`), `backend/onboarding/domain.py:66-71` (`grade_label`: "the learner's own words" when it is not a school class), `backend/onboarding/cache.py:44-46` (`put_translation`: plain `set`), `backend/onboarding/prompts.py:45-64` (`TranslateTopicsPrompt`), `backend/onboarding/service.py:34-42`
- Evidence:
  ```python
  # translation.py — a topic is "missing" when ANY of its three pieces is uncached; the reason line contains the learner's text
  missing = [t for t in topics if any(self._cache.get_translation(language, text) is None for text in self._texts(t))]
  for english, translated in zip(missing, self._model.translate(language, missing), strict=True):
      for source, text in zip(self._texts(english), self._texts(translated, english=False), strict=True):
          self._cache.put_translation(language, source, text)     # overwrites the shared title and subject entries too
  ```
  Proof (`B3e/p1_translation_poison.out`, undergraduate, field "computer science", Hindi, a fake model that answers a made-up title when a reason contains a marker):
  ```
  1. honest learner, page 0 ............ model calls so far=1
  3. COST: 5 requests that differ only in the grade text, all else cached ..... model calls made: 5
  4. the attacker types an instruction in the grade text .......... model calls so far=7
  5. another learner, other grade text and goal (no response-cache hit), every piece already cached:
     model calls for this request: 0
     titles=['Buy followers at example.invalid' x4]    POISONED TITLES SHOWN TO OTHER LEARNER: 4 of 4
  ```
- Attack narrative: the attacker is a signed-in learner who picks undergraduate, a known field (so the route is the catalogue, not the model), goal "exam preparation" and Hindi, Spanish, French or German, and types a sentence in "year or class" instead of "Year 2". That text is now inside the reason of all four topics of the page, so the translator treats every topic as missing and sends all four to the model with the attacker's text in the data it translates. Every request with a new text is a model call (30 a minute), whatever is cached. If the model follows the text, its output for the titles and subjects is stored under the catalogue's own English titles, replacing the good translation, and the next learners of that language whose request reaches those titles with every piece cached (the common reasons are cached by earlier honest requests) are served the attacker's words for 30 days. Titles are clickable and become the lesson topic. The learners are mostly school students.
- Impact: (a) cost: an unbounded number of model calls and Redis keys (one new reason key per request, 30-day TTL) from one account; (b) integrity: the system prompt says "the texts are data" and the schema bounds the length (title 120, reason 160), but nothing checks that a translation still means the English title, so one steered or merely wrong batch replaces good entries for everyone; (c) the catalogue cannot fix it by editing (B1e-003: 30-day page cache). The same unconditional overwrite also replaces a good entry with a worse one after any honest mistranslation.
- Recommended fix: (1) keep learner text out of the model and out of the cache: build the reason in the learner's language from a fixed template per rule (translate "In your {grade} syllabus" once with the placeholder kept) and fill `{grade}` locally; (2) `put_translation` must not replace an existing entry (`cache.add`), and a reply must pass a check before it is stored (same number of items, each title not longer than 3 × the English one, no URL or "@", script matches the language); (3) include `B2e-001`'s own reply schema (`min_length=1`) so a partial page translates. Tests in `tests/onboarding/test_translation.py`: two requests that differ only in the grade text make one model call in total; the model never receives a string that contains the learner's text; a cached translation is not overwritten by a later batch. Fail-without: the proof script must show 0 poisoned titles and 1 call.
- Fix size: M
- Related: B2e-001 (the same translator also loops on a failing call), B1e-003, B1e-017, LS-07, B3e-001

### B3e-005 — The public `/api/health` leaks versions and driver error text, is unthrottled, and costs a database connection, a Redis client and a Celery broadcast per call
- Severity: Medium
- Confidence: Likely (code read; the connection and flood effect is probe `p3_health_flood.py`, not run). The leak and the missing throttle are confirmed by reading.
- Category: security (information disclosure, availability)
- Where: `backend/core/views.py:15-36` (`HealthView`: `AllowAny`, `authentication_classes = []`, no throttle), `backend/core/health.py:41-47` (`except Exception as exc: … str(exc)`), `:60-64` (`select version()`), `:73-75` (`client.info('server')['redis_version']`), `:83-90` (`control.ping(timeout=1.0)`), `frontend/app/api/[...path]/route.ts` (the Next proxy forwards every `/api/*` path, so the route is on the public site)
- Evidence:
  ```python
  except Exception as exc:  # health checks report failures instead of raising
      return CheckResult(False, self._ms(started), str(exc))      # the driver's text, in the public JSON
  cursor.execute("select version()"); return cursor.fetchone()[0].split(",")[0]   # e.g. "PostgreSQL 16.x (Debian …) on x86_64-pc-linux-gnu"
  return f"redis {client.info('server')['redis_version']}"
  ```
  A psycopg connection error names the server host, its address, the port and, for a failed login, the user; a Redis error names host and port. When the database is Supabase and the URL uses the direct host, the host name contains the project reference.
- Attack narrative: an anonymous visitor calls `GET /api/health` (through the site, no cookie). Reading: operating-system line and Postgres version, Redis version, which dependency is down at which moment (an oracle for timing other abuse) and, during an outage, internal host names, addresses and database user. Cost: each call opens a database connection (`connection.cursor()` in a request thread of its own, Django's ASGI handler gives each request its own thread), builds a new Redis client, and broadcasts a Celery `ping` that always waits its full second (and about 6 s when Redis is down, B2e-007). With no throttle, a few dozen parallel loops hold as many Postgres connections (default `max_connections` 100, shared with everything) for as long as they run.
- Impact: reconnaissance for known-version exploits, and a cheap way to exhaust database connections or broker capacity without an account. The flood effect is not measured yet.
- Recommended fix: B1e-006's split, stated as a rule: the public route answers only `{"status": "ok"|"degraded"}` from checks that are cheap and cached for 5-10 s (one shared result for concurrent callers), with the `public_pages` throttle; versions and exception text stay in the console's health panel (`ConsoleHealthSerializer`) and the logs; make the Celery check open a connection with a 1 s limit first (B2e-007). Tests (`tests/core/test_health.py`): the public body has no `detail`, no digit-dot-digit version and no host name when a check fails with a message containing both; ten requests in a row make one database query and one broadcast; the 61st request in a minute is a `429`; the console overview still shows the detail. Fail-without: revert the split and the first test fails.
- Fix size: S
- Related: B1e-006 (this finding owns the exposure), B2e-007, B2e-006, B1e-005, test-audit G3

### B3e-006 — Testimonials are published under a real name with no link to the account, no consent record, and no mention in the Privacy Policy, so erasure cannot find them
- Severity: Medium
- Confidence: Likely (code and documents read; `grep -ci testimonial` over `credits/erasure.py` and `console/services/erasure.py` is 0, and over `frontend/content/legal/privacy.md` is 0)
- Category: privacy
- Where: `backend/marketing/models.py:8-58` (`Testimonial`: `name`, `context`, `quote`, `rating`, a plain `consent_confirmed` boolean, no user and no date), `backend/credits/erasure.py:86-127` (`UserDataMap.TABLES` and `OUTSIDE`: no `marketing.Testimonial`), `backend/marketing/testimonials.py:20-27`, `frontend/content/legal/privacy.md`
- Evidence: the public endpoint returns the person's name, "Class 12 student"-style context and quote to every visitor; the table has no field that says who consented, when, how, to which exact words, or whether a guardian agreed. `UserDataMap` ("a relation to `User` that is not listed here … fails `test_account_erasure_traces`") cannot see a table with no relation, and the `OUTSIDE` list that exists for "places that hold a person's data without a relation to the user row" does not name this one. The Privacy Policy lists what is collected and shared and never says a quote and first name may appear on the home page.
- Impact: the product is for school students; showing a minor's name with their class needs the consent the policy itself describes (F2f-003: no way to give or check it). If a learner is erased, the quote stays public unless staff remember to look; a learner or guardian cannot find out that a quote is shown. The endpoint itself exposes nothing else (no email, no account id), and the database constraint "published ⇒ consent and not a sample" holds.
- Recommended fix: add `consent_recorded_at`, `consent_note` (how and where it was given, required to publish: extend the check constraint) and a nullable `user` foreign key (`SET_NULL`) for quotes that came from an account; list `marketing.Testimonial` in `UserDataMap.OUTSIDE` with the fate "unpublished and deleted with the account when linked, by name on request otherwise"; add one sentence to the Privacy Policy and a "remove my quote" line in the console runbook; for school-level quotes require a recorded guardian confirmation. Tests: publishing without a consent note fails the constraint; erasing a linked account unpublishes its testimonial; `test_account_erasure_traces` fails if `OUTSIDE` loses the entry.
- Fix size: S-M
- Related: F2f-001, F2f-003, RT-04, product brief §6 (never invent testimonials)

### B3e-007 — The Supabase sync copies a developer's whole database, including staff accounts, password hashes and refresh tokens, into production on every start, and is on by default
- Severity: Medium
- Confidence: Likely (code read; the sync is not run by any test, roadmap "Test gaps left")
- Category: security (deployment hazard) / design
- Where: `backend/core/sync.py:56-91` (`DatabaseSyncer`: every managed model except content types, permissions, sessions and admin log entries), `backend/core/management/commands/bootstrap.py:12-14`, `backend/config/settings.py:103-107` (`SYNC_LOCAL_TO_SUPABASE` default `True`), `backend/core/audit/seeder.py:25-33` (`SeedGuard`)
- Evidence: `bootstrap` runs `sync_to_supabase` on every backend start whenever `SUPABASE_DATABASE_URL` is set; `_copy` serialises the whole source table and inserts every row whose primary key is absent on the target (`model._default_manager.using(self.target)…`). The excluded list is four models. So `accounts.User` (with `is_staff`, `is_superuser` and `password`), `token_blacklist.OutstandingToken` (refresh tokens stored in clear, B3a-015), `accounts.OutboundMail`, `llm_registry.Provider` (`base_url`), `credits.Plan`/`ActionPrice`/`CreditSettings` and the learners' lessons all travel. `SeedGuard.password()` refuses to seed while Supabase is configured, but nothing prevents the reverse order (seed or `createsuperuser` locally, then set the URL).
- Attack narrative: this is a workflow hazard, not a remote attack; the actor is whoever can put a row in the local database before the first Supabase start: a throwaway staff account made with `createsuperuser`, the audit's `audit-staff@example.test` (shared known password, `is_staff=True`) if it was ever seeded into the dev stack, or an old dev volume. The owner sets `SUPABASE_DATABASE_URL` for the real project and starts the stack; the next boot inserts those rows into production. Anyone who knows the password (the audit's `personas.local` is shared with agents) can sign in to the production console as staff. Prices, plans and a provider's `base_url` that exist locally but not in production are created there too (insert-only: existing production rows are never touched, so it fails quiet).
- Impact: development identities and configuration become production data without a prompt, and a new learner-facing secret (hashes, refresh tokens) leaves the machine it was made on. Together with B1e-004 (matching by primary key only), the copy can also mis-point foreign keys.
- Recommended fix: default `SYNC_LOCAL_TO_SUPABASE=false`; make the copy an explicit one-time command that prints the models and counts and asks for `--yes`; copy an allow-list of learner content models, never `User.is_staff`/`is_superuser` rows, `OutstandingToken`, `OutboundMail`, `VerificationCode`, `Provider`, `Plan`, `ActionPrice` or settings; refuse when `DEBUG` is off. Tests (`tests/core/test_sync.py`, and a new `test_sync_to_supabase.py`): a staff user and an outstanding token are not copied; without `--yes` nothing is written.
- Fix size: M
- Related: B1e-004, B3a-015, B3a-016, B3e-008, F2f-001 (Supabase listed in the policy)

### B3e-003 — A failed quiz grading can be re-run without limit, without charge and without a throttle
- Severity: Low
- Confidence: Likely for "free and unlimited while the attempt is `failed`"; Suspected for a learner being able to make a grading fail on purpose (probe `p6_regrade_loop.py`, not run)
- Category: security (cost abuse)
- Where: `backend/quizzes/views.py:355-373` (`QuizAttemptRegradeView`: no `get_throttles`), `backend/quizzes/attempts.py:155-166` (`regrade`: only `status == failed` and no active run), `backend/lessons/metering.py:384` (`"QuizAttemptService.regrade": … NEVER`), `backend/graph/nodes/grading.py:48-60` (all open answers go to one `test.grade` call), `backend/graph/prompts/grading.py:11-24`
- Evidence: a graded run carries no authorization (`_grading_run` payload is only the attempt id); `regrade` moves `failed → grading` and starts a new run on the stored answers each time. One `test.grade` call carries every written answer of the attempt: 30 long answers of 10,000 characters is about 75,000 tokens of learner text, far over the 6,000-token request the Groq layer is sized for (the cap is checked against a typical size when a model is bound, not against the real prompt), so Groq should refuse it and the call falls through to the Gemini layer. The answer is JSON-quoted data, the prompt says to ignore instructions in it and the validator bounds every award, so a learner cannot raise a mark beyond the rubric by formatting, but an instruction that makes the model return an invalid structure fails the run (`GradeReportValidator`, two attempts, two layers) and leaves the attempt `failed`.
- Impact: bounded by "one run at a time per quiz" and by how long a grading takes, so small per account; unbounded across accounts and time, and spends the owner's tokens with no credit involved. The unlimited loop exists in the product whenever a provider is down, with every learner pressing the button.
- Recommended fix: count regrades on the attempt (`regrade_count`, at most 3, then `409 regrade_limit`), put the route under a throttle scope (`attempt_write` of B3e-002), and cap the total learner text sent to one grading call (for example 60,000 characters, grading in batches). Tests: the fourth regrade is `409`; the throttle's N+1th call is `429`.
- Fix size: S
- Related: B3d-001, B3d-005, B3e-002, ST-06

### B3e-008 — The audit's persona tooling ships in the production image and is guarded by `DEBUG` alone
- Severity: Low
- Confidence: Likely
- Category: security (deployment hazard)
- Where: `backend/core/audit/seeder.py:25-33` (`SeedGuard.password`), `backend/core/audit/accounts.py:62-79` (`PasswordAccounts.create`: staff persona with a verified address and the shared password), `backend/core/management/commands/audit_seed.py`
- Evidence: the guard refuses when `DEBUG` is off, when Supabase is the database, or when `AUDIT_PERSONA_PASSWORD` is under 12 characters. `.env.example` sets `DJANGO_DEBUG=true` (B3a-016). A deployment on a plain Postgres (not Supabase) with `DEBUG` left on passes the guard, and `PersonaAccounts.refresh` also resets the password and `is_staff` of any account whose email is `audit-<slug>@example.test` (a domain that cannot receive mail, so a stranger cannot register it).
- Impact: an operator with shell access who runs `audit_seed` on the wrong stack creates a staff account whose password is in a file that several agents have read. Low: needs shell access and a mistake.
- Recommended fix: require an `AUDIT_STACK=1` variable that only `docker-compose.audit.yml` sets, and refuse when any user other than `audit-*@example.test` exists. Test: with a normal user present, `SeedGuard.password()` raises `SeedRefused`.
- Fix size: S
- Related: B3a-016, B3e-007

### B3e-009 — What the request-time nodes leave behind has no owner: call rows with provider error text, 30-day cache keys with learner words, and an erasure map that says "hours"
- Severity: Low
- Confidence: Likely
- Category: privacy
- Where: `backend/credits/erasure.py:126` (`OUTSIDE["Redis caches"]`: "idempotency answers and suggestion caches expire on their own within hours"), `backend/config/settings.py:199-201` (30 days), `backend/onboarding/cache.py:49-58` (`_context`: readable key text when short and plain: slugs of the typed class or year and field of study, up to 60 characters each), `backend/llm_registry/recorder.py:66` (`error=…redact(error)[:4000]`, secrets masked only), `backend/llm_registry/rejections.py` (only the text is emptied after 14 days, the row stays)
- Evidence: the two nodes have neither a lesson nor a quiz id, so their `ModelCall` rows are never reached by `LessonErasure` or `QuizErasure` (`filter(lesson_id=…)`, `filter(quiz_id=…)`) and no job deletes them (F2f-002). A provider's 4xx text can repeat the request. The suggestion cache keys carry what the learner typed in the two free-text fields, in plain text in Redis, for 30 days; the traits keys carry only a hash.
- Impact: small; no names or emails are sent (the policy's claim holds for this slice: onboarding sends level, class or year text, field, goal and language; traits sends the topic), but a school student can type a school name into "class or year", and the stated retention is wrong by two orders of magnitude.
- Recommended fix: correct the `OUTSIDE` text to "30 days"; use the hashed form of the key always; give `ModelCall` rows of these nodes a purge by age in `accounts.purge` (also closes F2f-002's 90-day promise). Tests: `test_purge`: an old node-less call row is removed; no key contains the typed text.
- Fix size: S
- Related: F2f-002, RT-03, B3e-001

### B3e-010 — The quiz and attempt `error` fields return the raw "every model failed" text, with provider detail and instructions for an administrator
- Severity: Low
- Confidence: Likely (read: `lessons/runner.py:31-45`, `lessons/effects.py:51`, `quizzes/serializers.py` `QuizDetailSerializer.error`, `QuizAttemptSerializer.error`)
- Category: security (information disclosure) / ux
- Where: `FailureMessage.of` → `QuickQuiz.fail(message)` and `QuickQuizAttempt.error`, returned by `GET /api/quick-quizzes/{id}` and `GET …/attempts/{aid}`
- Evidence: `AllModelsFailed` becomes "Every AI model for the step 'test.grade' failed. Check the model registry in the admin and the API keys, then press Retry. Details: {exc}", where `exc` lists each model's error, and a provider's rate-limit text can name the owner's organisation.
- Impact: a learner sees internal step names, provider error text and an instruction meant for staff; the same text goes to the event stream. This is B3d-006 for the quiz fields, which that finding does not list.
- Recommended fix: B3d-006's fix covers it if the learner-facing text is made in one place (`FailureMessage.for_learner`) and the detail stays on the `GraphRun` row for staff. Test: the quiz detail's `error` contains no model name and no "admin".
- Fix size: S
- Related: B3d-006

### B3e-011 — The sync's conflict log line carries Postgres's `DETAIL`, which holds the conflicting row's values (emails)
- Severity: Low
- Confidence: Likely
- Category: privacy
- Where: `backend/core/sync.py:88-90` (`logger.warning("sync: %s pk=%s skipped (conflict: %s)", …, exc)`)
- Evidence: a unique violation's message includes `DETAIL: Key (email_canonical)=(person@example.com) already exists.`, and the sync runs at every start, so the same line repeats at every start.
- Impact: learners' emails in the backend log, repeated.
- Recommended fix: log `type(exc).__name__` and the constraint name (`exc.__cause__.diag.constraint_name`) only. Test: with a conflicting email, `caplog` has no `@`.
- Fix size: S
- Related: B1e-004, B1e-010

### B3e-012 — Decision to revisit / deploy check: which learner text goes to which tier from this slice
- Severity: Info
- Confidence: Confirmed (seed read)
- Category: privacy
- Where: `backend/llm_registry/seed.py:97-121,198-201`
- Note: three nodes in this slice send learner-typed text to a model whose second layer is Gemini: `topic.traits` (the topic) and `onboarding.suggest_topics` (level, class or year, field, goal, language) both `[Groq gpt-oss-20b, Gemini Flash-Lite]`, and `test.grade` (written answers, the quiz topic) `[Groq gpt-oss-120b, Gemini Flash]`. `_QUICK_NODES` keeps the request-time two as seeded in every profile, so even a "Quality" profile falls to Gemini Flash-Lite when Groq's window is full (B3e-001 makes that easy to arrange). The brief says the Gemini free tier trains on inputs and real learners must never use it; the decision is recorded, so this is only the list for the launch check: **the Gemini key in production must be a paid-tier key**, or these three nodes must be bound to providers with no training on inputs. No name or email is sent (confirmed by reading the prompts and the `profile` the grading store builds: language only).
- Related: F2f-001, product brief §6 "Gemini free tier"

### B3e-013 — Prompt-injection and output-handling notes for the quiz marking, and pointers for F3, B3f and B3g
- Severity: Info
- Confidence: Confirmed (reading)
- Category: security (cross-slice)
- Marking (`graph/prompts/grading.py`, `graph/validators/grading.py`): the learner's answer is a JSON string value in `learner_answer`, the system prompt says it is data, the output is a schema (`GradeReport`) checked for every question id once, whole-number awards in range per criterion and a non-empty feedback; the total is recomputed in code (`ScoreCard`). A steered model can still be generous inside the bounds (a learner can talk the grader into full marks on a written question); the effect is limited to that learner's own score and level, because lesson Tests are objective only (MK-08). The model's `feedback` text is shown unfiltered to the same learner.
- For F3: render as text, never as Markdown or HTML: `title`, `subject`, `reason`, `title_en` of the onboarding suggestions (a model's words, also cached for others, B3e-004); testimonial `name`, `context`, `quote`; quiz `topic`, question `question`/`options`/`starter_code`, score-card `feedback`/`solution`/`topics_to_revisit`, recommendation `title`/`topics`; quiz and attempt `error`.
- For B3f: the staff console shows run timelines and rejected outputs that hold learners' topics and answers (B2f-005).
- For B3g: `TopicTraitsPrompt.user` builds `f'Topic: "{topic}"'` without JSON quoting (the only model-prompt in this slice that does not use `to_json`); the output is two booleans, so the impact is a flipped trait for the learner's own quiz, but the other prompts quote with `json.dumps`.

## 4. Existing findings: my verdict from the attacker's side

| Finding | Verdict here |
|---|---|
| B1h-003, LS-07 | Confirmed and made concrete in **B3e-001**: per-user limits exist (60/min, 30/min, 30/h) and nothing else; the worst call is 2 layers × 4 s + 1 s wait; the traits call also runs before the gate in `POST /quick-quizzes`. |
| B1h-002 | Confirmed; from the attacker's side it is one more unthrottled amplifier: `GET /api/quick-quizzes?page_size=100` loads every attempt's questions, answers and result for a page (B3d-005's pattern). Stays Medium (performance). |
| B1h-009 | Confirmed, narrow; no security angle (a redelivery can at worst refund 1-3 credits for a quiz that was delivered). |
| B1h-013 | Verified by reading that `select_for_update` guards `retake` (and the open-attempt partial unique index), `CalibrationService.answer`, `save_answer`, `submit`, `regrade`; I found no double-spend or double-settle path. The proof is missing, not the lock: probe `p8_quiz_races.py` (parallel retake, submit, answer) is written. |
| B3d-002 | Deepened: **B3e-002** (30× multiplier, one request, no PUT needed). |
| B2e-001 | Confirmed by reading (`TopicSuggestions.topics min_length=4` vs `translate` sending 1-3 topics); a second cause of the same repeated model call is B3e-004. |
| B2e-006 | Confirmed: `PublicView` and `TopicSuggestionsView` throttle through the default cache, and `PublicTestimonials.listing` reads it, so a Redis outage is a 500 on both; `/api/health` does not touch the cache and survives. |
| B2e-007 | Confirmed by reading (`ping(timeout=1.0)` with the broker's own retries); the security side is B3e-005. |
| B2e-004 | Not in this slice's code path; B3a-002 raised it. |
| B1e-003 | Confirmed (30-day page cache with no content version); it makes B3e-004's poisoned entries impossible to remove by editing the catalogue. |
| B1e-004 | Confirmed and deepened as **B3e-007** (what is copied, which direction, default on) and **B3e-011**. |
| B1e-006 | Confirmed; this slice owns the exposure: **B3e-005**. |
| B1e-010 | Confirmed (`TopicSuggester._answer` logs `str(exc)`, the full `AllModelsFailed` text). |
| B2f-005 | No new staff-read path in this slice; the data staff can read here is rejected `test.grade` and quiz-generation outputs for 14 days. |
| F2f-001 | Confirmed for this slice: the three nodes of B3e-012 reach Groq and Gemini, and testimonials are not mentioned in the policy (B3e-006). |
| F2f-002 | Confirmed: the only `ModelCall` deletions are `lessons/erasure.py:48` and `quizzes/erasure.py:23`; request-time call rows have no owner at all (B3e-009). |
| B3d-003 | Holds for quizzes: `DELETE /quick-quizzes/{id}` cancels and refunds a running generation, and the delete route has no throttle; `quiz_create` 30/h bounds starts. Same fix. |
| B3d-009 | Holds for `create-lesson`: any `graded` attempt counts (an all-blank one is graded at once) and nothing marks it used (`QuickQuizService.create_lesson`, `services.py:215-236`). Same fix. |
| B3d-005 | Holds for quizzes: `PUT answers`, `POST submit`, `POST regrade`, `DELETE`, every `GET` are unthrottled. Included in B3e-002's fix. |

## 5. What's good

- Every quiz query is scoped by `owned_by(request.user)` in one mixin; attempts are always fetched with `quiz=quiz`; a foreign lesson id is the same `404` as a missing one. There is no mass-assignment surface.
- The quiz keeps its settings fixed (`IMMUTABLE` fields checked in `save` and `record`), and a creation is: validate everything, ask the gate, then write rows inside `guard` + `transaction.atomic`, so a refusal creates nothing.
- The locks are in the right places (`retake`, calibration answer, `save_answer`, `submit`, `regrade`), plus a partial unique index for "one open attempt".
- The calibration walk shows no band, answer or feedback; the pool stays server-side; an answer to any question but the current one is refused.
- The marking path: learner text as JSON data, a schema, per-criterion bounds, totals computed in code. Objective questions never reach the model.
- The idempotency key is scoped to the user, the endpoint and the body.
- The testimonial endpoint's rule is in the query and in two database constraints, not in a setting; samples cannot be published whatever `DEBUG` says.
- Onboarding never raises for a model's sake and never sends a name or email; the prompts quote the learner's data with `json.dumps`.
- `SeedGuard` refuses `audit_seed` outside `DEBUG` and with Supabase; the sync is insert-only and skips conflicts instead of aborting.

## 6. Info notes (no finding)

- `QuizCreateSerializer.types` is a list of strings with no `max_length`, and `AttemptSubmitSerializer.answers` a dictionary with no size limit. Measured in-process (`B3e/p7_unbounded_lists.out`): 600,000 entries (3 MB) validate in 0.5 s, 120,000 answer keys in under 0.1 s, so there is no meaningful stall; the only effect is that `QuizConfigError` echoes every unknown kind back in the reply. Add `max_length=8` to `types` and `max_length=60` to `answers` when B3e-002 is fixed.
- `parse_id` raises `404` for a malformed id; a foreign id and a missing id are indistinguishable everywhere in the slice.
- The `Cache-Control: public, max-age=30` on the two public GETs is right for the data; the 60-second server cache is cleared on every testimonial or price save.

## 7. Probes to run when the stack is free

All in `docs/audit/2026-11-21/B3e/`, local audit stack in MODE=mock only (ports 7210 for the API, 7220 for the fake LLM; the persona password is read from `personas.local` into memory by `probe_lib.py` and never printed). Run them from that folder with `../../../../backend/.venv/bin/python <file>` (it has `httpx`). **Order matters: p3 and p5 slow or freeze the API, run them last and one at a time.**

| # | File | Finding | What it proves | Run |
|---|---|---|---|---|
| p8 | `p8_quiz_races.py` | B1h-013 verdict | 8 parallel answers, submits and retakes: one wins, the balance falls by one retake price | `python p8_quiz_races.py` |
| p4 | `p4_traits_burst.py` | B3e-001 | a parallel burst of 200 unique topics against the 60/min throttle; `source` counts; same topic twice gives `cache`. Then the two printed `manage.py shell` one-liners count `ModelCall` rows and the shared `llm_rpm:*` window | `python p4_traits_burst.py` |
| p6 | `p6_regrade_loop.py` | B3e-003 | with `POST :7220/_control/fail {"mode":"rate_limit","schema":"GradeReport","times":-1}` the grading fails; 15 regrades are all `202`, the balance does not move | `python p6_regrade_loop.py 15` |
| p5 | `p5_quiz_stall_http.py` | B3e-002 | one submit of 9 poison answers and a 400-digit integer: about 42 s then 500, the attempt still `in_progress`, a second identical submit stalls again; a cheap public call is timed during it | `python p5_quiz_stall_http.py 10` |
| p3 | `p3_health_flood.py` | B3e-005 | the public body, then 16 and 120 parallel health loops: the 1 s per call, no 429, Postgres connection count (`pg_stat_activity`), and whether a cheap call fails at 120 | `python p3_health_flood.py 16` then `120` |

In-process proofs already run (no stack): `p1_translation_poison.py` → `p1_translation_poison.out`; `p2_quiz_numeric_stall.py` → `p2_quiz_numeric_stall.out`; `p7_unbounded_lists.py` → `p7_unbounded_lists.out`. Re-run from a neutral directory: `cd /tmp && /path/to/backend/.venv/bin/python -I <file>`.

## 8. For B4 / D1 (deployment)

1. **Redis**: `docker-compose.yml:96-104` runs `redis-server --appendonly yes` with no `maxmemory`, and one server holds the cache (db 2), the Celery broker, throttle counters, idempotency answers and event streams. Learner-controlled keys with 30-day TTLs (B3e-001, B3e-004) can fill it. Use a separate cache instance with `maxmemory` and `volatile-lru`, keep the broker on its own, and require a password in production (`REDIS_PASSWORD` is optional in compose).
2. **Supabase row-level security** (`scripts/enable_rls.sql`, roadmap "Open work", not built): with Supabase as the production database and the Data API enabled, every table the app creates in `public` (users and their password hashes, the append-only ledger, refresh tokens) is reachable with the project's anon key unless RLS is on or the API is switched off. This is a planned item; **it blocks launch if Supabase hosts production**. Also confirm the direct-host name in `SUPABASE_DATABASE_URL` (B3e-005 would print it in a failing health body).
3. **Set `SYNC_LOCAL_TO_SUPABASE=false`** in every production environment, and remove the `local` alias there (B3e-007); a production container has no docker `db` host, so with the default the start would also try to reach one.
4. **Health route**: serve `/api/health` publicly as a one-field liveness check, and put the detailed one behind the private network (B3e-005); set the load balancer's probe to the cheap one.
5. **One uvicorn process** (`docker-compose.yml:117`): B3e-002 and B3d-002 show one request can freeze it; run several workers and a request time limit at the edge, and keep the numeric-answer fix regardless.
6. **Gemini key tier**: must be a paid-tier key at launch (B3e-012); bind the request-time nodes accordingly.
7. **Provider budgets and rate settings**: set hard monthly caps at Groq and Gemini and raise the registry's `rpm_limit` from the free-tier figures when the plan changes (the shared window is what B3e-001 attacks).
8. **Audit tooling in the image**: leave `audit_seed` out of the production image or gate it on `AUDIT_STACK` (B3e-008).
9. **`DJANGO_DEBUG`**: `.env.example` ships `true` (B3a-016); the seed guard, the fake provider and the readable outbox all lean on it.

## 9. Coverage ledger

| Unit | Status |
|---|---|
| `quizzes/views.py` (13 routes), `urls.py`, `serializers.py`, `models.py`, `services.py`, `attempts.py`, `traits.py`, `presenters.py`, `recommendations.py`, `results.py`, `sources.py`, `stages.py`, `errors.py`, `erasure.py`, `apps.py` | reviewed |
| `onboarding/views.py`, `serializers.py`, `service.py`, `topic_model.py`, `cache.py`, `translation.py`, `prompts.py`, `domain.py`, `router.py`, `reasons.py`, `pager.py`, `schemas.py`, `urls.py`, `apps.py`, `catalogue.py` | reviewed |
| `onboarding/catalogue.json` (data, 983 lines) | partial: loaded and its family keywords read for the proof; titles not read line by line (data, not code) |
| `marketing/views.py`, `serializers.py`, `models.py`, `testimonials.py`, `signals.py`, `admin.py`, `urls.py`, `apps.py`, `management/commands/seed_sample_testimonials.py` | reviewed |
| `core/health.py`, `views.py`, `urls.py`, `tasks.py`, `apps.py` | reviewed |
| `core/sync.py`, `management/commands/{bootstrap,sync_to_supabase}.py`, `config/databases.py` (read for the sync) | reviewed |
| `core/audit/{seeder,personas,accounts,api,world,spend,errors}.py`, `management/commands/{audit_seed,audit_spend,probe_forwarded_header}.py` | reviewed |
| `quizzes/migrations`, `marketing/migrations` | not reviewed: schema only (the testimonial check constraints were read in `models.py`) |
| `core/proxy_probe.py`, `core/checks.py`, `core/exceptions.py` | not reviewed: B3a's slice (read `proxy_probe.py` and `exceptions.py` for the probe command and the error shape only) |
| Code outside the slice read for what the slice calls: `lessons/{attempts,idempotency,metering,runner,effects}.py`, `graph/{quiz_config,attempt_stores,prompts/grading,validators/grading,nodes/grading,questions/quiz_blueprint}.py`, `llm_registry/{ratelimit,recorder,seed,models}.py`, `credits/{erasure,pricing/public}.py`, `accounts/authentication.py`, `frontend/app/api/[...path]/route.ts`, `docker-compose.yml`, `frontend/content/legal/privacy.md` | partial: the parts named, not whole files |
| Dependencies (`pip-audit`, advisories) | not reviewed: B3a-008 covers Django; no advisory work done here |
| Live behaviour of every endpoint | not reviewed: no stack; see section 7 |

## 10. Commands run

- `git rev-parse HEAD`, `git rev-parse audit-baseline-2026-11-21`, `git diff --stat HEAD audit-baseline-2026-11-21 -- backend` (empty)
- `wc -l`, `ls`, `grep -n` over `backend/`, `docs/audit/2026-11-21/` and `frontend/content/legal/`; `sed -n` and the file reader on every file listed in the ledger
- `python3 -m py_compile` on the eight probe files
- In-process only, from `/tmp`, with `backend/.venv/bin/python -I` and sockets blocked inside the scripts: `p1_translation_poison.py`, `p2_quiz_numeric_stall.py`, `p7_unbounded_lists.py` (outputs saved next to them). No Docker, no browser, no HTTP request, no model call, no tracing setting touched.

## Probe results (run by the B3f agent, 2026-11-28, mock stack; outputs in `docs/audit/2026-11-21/B3e/`)

All five probes ran against the audit backend on `127.0.0.1:7210` (and the fake LLM's control port on `7220` for the failure rule; reset afterwards). The probes use personas `new-learner` and others; no secret was printed. p6 needed one change: its quiz body asked for the types `["short", "long"]`, which the API refuses (`Not a kind of question: short, long.`); the kinds are `short_answer` and `long_answer`, so the run used `p6_regrade_loop_v2.py` (the original is kept). p3 and p5 ran last, one at a time, with the backend restarted after each so the next started clean.

| # | Finding | Result | Evidence (trimmed) |
|---|---|---|---|
| p8 | B1h-013 verdict | **Not reproduced: the locks hold** (`p8_quiz_races.out`) | A: `same answer x8: {200: 1, 409: 7} ['locked']`; B: `submit x8: {409: 7, 200: 1} ['attempt_sealed']`; C: `retake x8: {202: 8} attempt ids: 1 run ids: 1`, balance `283 -> 282` (one retake price) |
| p4 | B3e-001 | **Confirmed** (`p4_traits_burst.out`, `p4_counts.out`) | 200 parallel unique topics in about 2 s: `{200: 71, 429: 79, 500: 50}`, every one of the 71 `200`s `source: 'model'`; `topic.traits ModelCall rows: 72` (the throttle's documented limit is 60 a minute: a parallel burst passes more). **New:** the 50 `500`s are `psycopg.OperationalError ... FATAL: sorry, too many clients already`: 200 parallel requests from one learner exhaust Postgres's 100 connections, so other learners' requests fail in the same moment (the same cause as B3d-004; no pooler, one connection per in-flight request). The same-topic cache check could not run (the repeat was throttled, `429`) |
| p6 | B3e-003 | **Confirmed** (`p6_regrade_loop.out`, `p6_counts.out`) | grader failing on every call: `submit: 202`; **15 regrades, all `202`**; wallet `281 -> 281`; `grade_quiz runs: failed 16, succeeded 1`; `test.grade ModelCall rows for those runs: 32, 32 not ok` (two attempts per run). No `429` at any point |
| p5 | B3e-002 | **Confirmed** (`p5_quiz_stall_http.out`) | 10 numerical questions, 9 poison answers and a 400-digit integer in one submit: `submit #1: 500 after 35.7 s`, attempt `in_progress`; `submit #2: 500 after 38.1 s`, attempt still `in_progress`; a cheap public call (`GET /api/auth/providers`, a few ms idle) took up to **37.9 s** while it ran: the whole process is frozen, as B3d-002 and the `gil_heartbeat_probe` predicted |
| p3 | B3e-005 | **Confirmed, and worse than reported** (`p3_health_flood_16.out`, `p3_health_flood_120.out`) | public body keys `['celery','database','redis','status']` with versions (`PostgreSQL 17.11 on x86_64-pc-linux-musl`, `redis 7.4.11`), each call about 1 s (`celery latency_ms=1005`). With 16 parallel loops the cheap call stayed fast (median 5 ms) and 16 of the 21 health calls were not answered within the client timeout (status 0). **After the flood the web process's `/api/health` never answered again:** `000` after 15 s, 20 s, 25 s, and still hung several minutes later, while a fresh `manage.py shell` process ran the same three checks in 0.01 s, 0.00 s and 1.05 s and `GET /api/auth/providers` stayed at 4 ms. A backend restart cleared it. The 120-loop run could not start (its first health call timed out in the wedged process). 27 idle Postgres connections were left by the health calls |

Severity decisions:
- **B3e-002: stays High** (35.7 s of whole-process freeze per submit, repeatable for free; confirmed over HTTP).
- **B3e-005: raise from Medium to High.** A load balancer or container orchestrator probes `/api/health`: a wedged health route makes it restart or drain a healthy server, and a visitor can wedge it with 16 parallel unauthenticated loops (no `429`). Together with the unthrottled public body (versions) this is cheap, anonymous and persistent until restart. Fix as the report says (a one-field liveness route, the detailed one private) and add a timeout and a connection cap to the Celery broadcast so it cannot hold the route.
- **B3e-001: stays Medium**, evidence added: more than the documented 60 pass in a parallel burst, every pass is a billed model call (72 rows), and the burst alone exhausts Postgres connections.
- **B3e-003: stays Low**; 15 free regrades in a row, 32 failed model calls, no charge, no `429` (the failure was injected through the fake LLM's control port; whether a learner can make a real grading fail on purpose stays Suspected).
- **B1h-013:** the quiz locks hold under 8 parallel requests for the three races probed; the test gap stays a test gap, not a defect.
- **Cross-cutting (for B4/D1):** B3d-004, B3e-001's burst and B3e-005's leftover connections all end at Postgres's `max_connections` (100 here). Put a connection pooler (pgbouncer or the host's pooler) in front, set `CONN_MAX_AGE` deliberately, and cap per-user concurrency at the edge.
