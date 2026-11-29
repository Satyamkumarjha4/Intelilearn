# B2c — Backend functionality: LLM registry and gateway

- **Stage:** B2 (backend functionality), slice c · **Agent:** audit-backend-functionality (general-purpose agent following the agent file), resumed after an interrupted run · **Model:** Claude Sonnet 5.5, high effort
- **Baseline:** tag `audit-baseline-2026-11-21` = `c56dc680c3c238d948894a63bb2b21cc09182bcb`. `HEAD` equals it; `git status` shows only the untracked `docs/audit/2026-11-21/` and `prompt`.
- **Date:** 2026-11-22 · **Mode:** mock/offline. No live LLM call, no provider call of any kind. Only the throwaway `db-test` Postgres container was used. · **Live tokens / spend:** 0 / $0.00
- **Scope:** `backend/llm_registry/**` (32 files), `backend/graph/context.py`, `backend/graph/schemas/nullable.py`; tests `tests/llm_registry/**`, `tests/e2e/test_fake_llm_*.py`, `tests/live/**` (offline checks), `tests/support/fakes.py`. Scratch and proofs: `docs/audit/2026-11-21/B2c/`.

## What came from the earlier (interrupted) run, and what is new

Reused as they were, each re-checked where the table says so:

| Earlier-run artefact | Used for | Re-checked now? |
|---|---|---|
| `B2c/gateway_matrix_probe.py` / `.out` | the offline matrix: real `ChatOpenAI`, `ChatGroq`, `ChatGoogleGenerativeAI` clients behind `httpx.MockTransport`, 9 failure kinds each | read in full; not re-run (offline, deterministic; its numbers agree with B1c's probes) |
| `B2c/strict_probe.py` / `.out` | which output schemas are strict-eligible on Groq; what the strict request looks like on the wire | read; plus a new nested-schema probe (below) |
| `B2c/test_b2c_proofs.py` (001-005, 007, 008) | proofs | **re-run: all 7 pass** |
| `B2c/test_b2c_proofs2.py` (009-011) | proofs | **re-run: 009 and 010 pass; 011 FAILED, so its claim was wrong and the proof was rewritten** (see B2c-011) |
| `B2c/coverage-slice.txt`, `coverage-full.txt` | coverage of the slice (498 passed, 96%) and of the whole suite (7,518 passed, 9 failed, 98%) | read; not re-run. Baseline is unchanged. |
| `B2c/vulture60.txt`, `vulture80.txt` | dead-code candidates | every hit confirmed by hand (inventory below) |

New in this run: `B2c/test_b2c_proofs3.py` (proofs 006, 012, 013, 014: all pass), `B2c/proofs_run.out`, a nested-schema strict probe, the env-dependence runs, the full source read of every file in scope, the spec-compliance table and the findings below. B2c-006, 010 and 012 were never written up in the earlier run (only their proofs exist); they are merged into B2c-005 and B2c-007 here.

## Summary

The gateway is small, well injected and mostly correct. Retry, backoff, fallback, the rate-limit window, the breaker, the cost arithmetic and the secret redaction all do what the specs say on the paths that return. The defects sit at the edges between our code and the LangChain/SDK clients, and in two places where a cache is cleared at the wrong moment.

- **The registry cache is wrong in two ways (B2c-001, B2c-009).** It bakes "this provider has a key" into a value with no expiry, so a key added after the first resolve is never picked up. It is also cleared before a console edit commits, so another worker can re-cache the old registry and keep a switched-off provider routed.
- **A reply cut off at the output cap is accepted as a good answer (B2c-003)**, and the default seed gives two Groq layers (`diagnostic.generate`, the Quick check, and `lesson.plan`) an output cap below the node's own minimum, which the registry accepts (B2c-005). Together with the fact that a validation retry restarts at layer 1 (B2c-020, planned), the Quick check on the free profile can spend all its attempts on a Groq layer that cannot finish. L1a must measure this; I cannot, offline.
- **LLM-01:** the offline matrix confirms B1c-014 and narrows it. On `groq` and `google_genai` an invalid 200 reply is repaired once in place, as the docs say. On `openai_compatible` (the mock stack, OpenRouter, vLLM) every invalid reply raises inside the client and the layer is lost without a repair. Groq's `400 json_validate_failed` is also fatal, which `model-strategy.md` §3.2 itself says should go to the next layer with no retry. So on the default Groq+Gemini registry LLM-01 is mostly a documentation conflict. Details and the numbers L1a needs are in B2c-019.
- Smaller defects: a wait that ran out is logged as no wait; Retry-After as a date, in milliseconds or negative is mishandled; the breaker is not "in a row"; the fake-LLM refusal is not on the start path; reply text sits in `ModelCall.error` past the 14-day purge; a down cache escapes `invoke`; a key in an env var not named `*_API_KEY` is not masked; three tests depend on the shell environment.
- Coverage of the slice is 96% lines (98% for the whole suite). `costing.py`, `recorder.py`, `breaker.py` and `redaction.py` are 100%. The gaps are listed under B2c-017.
- No TODO, FIXME or XXX in the slice. `makemigrations --check --dry-run`: no changes. Two data migrations are one-way (`noop` reverse), both harmless.

| Severity | Count | IDs |
|---|---|---|
| Critical | 0 | |
| High | 0 | |
| Medium | 4 | B2c-001, 003, 005 (pending L1a), 009 |
| Low | 11 | B2c-002, 004, 007, 008, 011, 013, 014, 015, 016, 017, 018 |
| Info | 3 | B2c-019, 020, 021 |

## Spec compliance

Rules are the LLM gateway rules of the product brief digest (§3.16) and the rules in `docs/architecture/model-registry.md` that touch this slice.

| Rule ID | Verdict | Evidence | Finding ID |
|---|---|---|---|
| LLM-01 one in-place repair, then the next model | **PARTIAL** (settled: docs right, code wrong on raising paths) | `gateway.py:190-201` repairs only a *returned* `parsing_error`. Matrix: `groq` and `google_genai` repair prose, wrong-shape and empty replies (2 HTTP calls, `invalid_output` then `ok`); `openai_compatible` raises on all invalid replies (1 HTTP call, `fatal_error`, next layer); Groq `400 json_validate_failed` is fatal, no repair. Pinned wrongly by `tests/e2e/test_fake_llm_failure_modes.py::TestInvalidJson`. | B1c-014, B2c-019 |
| LLM-02 transient retry with backoff and Retry-After, `max_retries` 2 | PARTIAL | `retry.py`. Timeouts, 429, 5xx retried (matrix, all three clients); 3 calls on `max_retries=2`; per-minute 429 honours `retry-after: 1`; daily-quota 429 is fatal on Groq/OpenAI. Gaps: Gemini drops the status so a spent daily quota is retried and the breaker never trips (B1c-007); Retry-After as a date or in ms is ignored, negative crashes `invoke` | B1c-007, B2c-007 |
| LLM-02 401/402 three in a row trips the breaker for 300 s | PARTIAL | `breaker.py`. Opens on the 3rd refusal, 4th call skipped with 0 HTTP calls (matrix, OpenAI-compatible and Groq). Not "in a row": other errors and bad 200 replies between refusals do not reset the count. Never opens for Gemini. | B2c-004, B1c-007 |
| LLM-03 layer without a key is skipped at resolve time | PARTIAL | `resolver.py:127`. Skipped correctly, but the decision is cached with no expiry, so adding a key later changes nothing until a registry row is saved. | B2c-001 |
| LLM-03 binding that fails its spec is skipped | PARTIAL | `models.py:357-379` (`problems`) checks capabilities, the *model's* maximum output against the spec, context, params, `max_request_tokens`. It does not check the layer's own cap against the spec minimum or the model's maximum. | B2c-005 |
| LLM-04 snapshot per lesson, resumes use it | PARTIAL | Snapshot and `from_json` correct (`resolver.py`). A snapshot can be taken from a stale cache (a switched-off provider still in it). | B2c-009 |
| LLM-05 rpm windows, a call over the limit waits up to 120 s | OK, one logging defect | `ratelimit.py`: fixed 60 s windows, `waited + delay > max_wait` raises, two scopes checked in turn. The in-request nodes bound the wait to 1 s through an injected limiter (`quizzes/traits.py`, `onboarding/topic_model.py`). A wait that runs out is logged with `rate_limit_wait_ms = 0`. The exact-120 s boundary is not pinned. | B2c-008, B2c-017 |
| LLM-06 cost of the day's price, cached/cache-write at their prices, thinking = output | OK | `costing.py` 100% covered and boundaries pinned: threshold is `<=` short (test at 200,000 and 200,001), promo end 2026-12-31 inclusive, 2027-01-01 the new price, cached and written never also billed as fresh (`max(.., 0)`). Matrix: Gemini output = candidates + thoughts (500), cached 400 subtracted. Day is the UTC date (`timezone.now().date()`). | |
| LLM-06 an invalid-output reply is billed | PARTIAL | True when the client returns the failure (matrix: `invalid_output` rows carry 1000/500/400 tokens and a cost). False when the client raises (`LengthFinishReasonError`, validation error): row has no tokens, no cost. | B2c-002, B1c-014 |
| LLM-06 USD to INR at 90 | OK | `settings.USD_INR_RATE` default 90; `Rupees` half-up to paise, pinned in `test_costing.py`; used by `console/services/usage.py`. | |
| LLM-07 fake LLM refused outside DEBUG | PARTIAL | The checks fire under `manage.py check` (including `--deploy`) and the CLI `migrate`/`runserver`. They do not fire on the documented start path: `bootstrap` calls `call_command("migrate")` (checks skipped) and `uvicorn` runs none. Design §4.27 says "refuses to start". | B2c-011 |
| RT-01 refused model outputs emptied after 14 days | PARTIAL | `RejectedOutputs.forget_before` empties `rejected_output` and `rejection` (pinned). The reply text also sits in `ModelCall.error` and is never purged. | B2c-013 |
| RT-02 refused outputs stored ≤ 20,000 chars, secrets masked, staff-only | OK | `MAX_CHARS` 20,000 plus a 7-character marker (the data-model doc says "cut at 20,000 characters"); masked through `REDACTOR`; the test allows +80. The `rejection` text is not capped (Info, not written up). | |
| LS-07 `topic.traits` / `onboarding.suggest_topics`: 4 s, 1 attempt, no retry, safe fallback | OK (gateway side) | Seed sets `timeout_s` 4, `max_attempts` 1, `max_retries` 0, rate wait 1 s. Gemini's client converts seconds to ms (`chat_models.py:3850-3854`). Callers catch every exception. A real timeout is not exercised offline. | |
| MR secrets never stored or shown | PARTIAL | `Redactor` masks env values named `*_API_KEY/_TOKEN/_SECRET/PASSWORD` and common key formats; applied in the recorder, `AllModelsFailed`, events, probes. A key held in a variable with another name (the provider's `api_key_env` is free text) is not masked. | B2c-015 |
| MR one `ModelCall` row per attempt | PARTIAL | Every attempt is recorded. The repair round reuses the failed attempt's number (`attempt -= 1`), so a repaired call shows as an `ok` first attempt next to an `invalid_output` row (B1c-014 point 3). | B1c-014 |
| MR params and reasoning precedence, reasoning translation | OK | `resolver._resolve_binding`, `profiles.py`; pinned by `test_resolver.py` and `test_profiles.py` (but see B2c-016 for the budget tests' environment dependence). | B2c-016 |
| MR strict structured output on Groq/OpenAI only where the schema allows | OK | `Gateway._strict`. All graph schemas except `FinalTest` are strict-eligible (strict_probe.out). New nested probe: for `DiagnosticBundle`, `QuestionBatch`, `GradeReport` the Groq request has `strict: true`, every nested object has `additionalProperties: false`, no optional property. | |
| MR default seed per node chain and caps | PARTIAL | Chains match the doc table. Two Groq layers are capped below their node's minimum output (`diagnostic.generate` 4,500 against 8,192; `lesson.plan` 5,000 against 8,192) and the registry accepts them. | B2c-005 |
| MR migrations in step with the models | OK | `makemigrations --check --dry-run`: "No changes detected". `0008` and `0009` are data migrations with a `noop` reverse. | |

## Findings

### B2c-001 — A provider key added after the registry was first resolved is never picked up
- Severity: Medium
- Confidence: Confirmed (proof `test_b2c_001`, earlier run, re-run now)
- Category: correctness
- Where: `backend/llm_registry/resolver.py:110-115` (`_resolved_dicts`, cache `timeout=None`) and `:127-130` (`has_api_key` read from `os.environ` inside `_build`); `backend/llm_registry/models.py:76-78`
- Evidence:
  ```python
  monkeypatch.delenv("GROQ_API_KEY"); bind(... llama ...); bind(... flash ...)
  before = [m.provider_key for m in RegistryResolver().resolve()["learner.assess"].chain]   # ["gemini"]
  monkeypatch.setenv("GROQ_API_KEY", "now-set")
  after  = [m.provider_key for m in RegistryResolver().resolve()["learner.assess"].chain]   # ["gemini"]
  ```
- Impact: the cache lives in Redis (DB 2, append-only file) and has no expiry, so restarting the backend does not rebuild it. An operator who adds `GROQ_API_KEY` and restarts sees nothing change: every new lesson skips the Groq layers (the first layer of 7 default nodes) until some registry row is saved or Redis is flushed. The only hint is the W003 warning if *no* usable layer has a key. This is exactly the L1a procedure ("run the audit stack with no Gemini key via env overrides"): a stack started with a different key set than the one that filled the cache will route by the old set. The reverse (a key removed) only costs one fatal attempt per call.
- Recommended fix: keep key presence out of the cached value, or key the cache on it. Simplest: add a fingerprint of the set `api_key_env` names that hold a value to `CACHE_KEY` (for example `llm_registry:resolved:<sha1 of sorted present names>`). Alternatively filter on read in `resolve()`/`snapshot()`. Add tests in `tests/llm_registry/test_resolver_layers.py`: resolve with no key, set the key, resolve again, expect the layer; the reverse. The proof inverted is the fail-without test.
- Fix size: S
- Related: LLM-03; B1c-005 (resolution logic duplicated); L1a procedure

### B2c-009 — The resolver cache is cleared before the transaction commits, so another worker can re-cache the old registry for good
- Severity: Medium
- Confidence: Confirmed (proof `test_b2c_009`, earlier run, re-run now; it forces the interleaving with a thread)
- Category: correctness
- Where: `backend/llm_registry/signals.py:13-19` (`post_save`/`post_delete` call `RegistryResolver().invalidate()` immediately); writers inside `transaction.atomic()`: `console/services/registry.py:68,91,101,110`, `RegistrySerializer.load` (so `seed_registry`), the Django admin; `resolver.py:114` (`timeout=None`)
- Evidence:
  ```python
  with transaction.atomic():
      groq = Provider.objects.get(key="groq"); groq.is_enabled = False; groq.save()  # cache cleared now
      thread(RegistryResolver().resolve)   # another worker resolves before the commit: re-caches the OLD registry
  assert Provider.objects.get(key="groq").is_enabled is False   # committed
  assert chain() == ["groq", "gemini"]                           # but every new lesson still routes to Groq
  ```
- Impact: a staff edit (switch off a provider whose quota is spent or whose key leaked, change a chain, change a price-bearing model) is silently ignored by every new lesson until the next registry save. The window is the length of the console transaction (milliseconds) against a resolve that runs on every lesson, quiz and onboarding call, so it is rare per edit but the failure is persistent and invisible. Lessons also store that stale chain in their snapshot (LLM-04).
- Recommended fix: invalidate on commit: `transaction.on_commit(RegistryResolver().invalidate)` inside `_invalidate` (it runs at once outside a transaction). Add a finite backstop timeout (for example 300 s) to the cached value. Test: the proof with the assertion flipped. Keep `test_resolver.py` green.
- Fix size: S
- Related: B2c-001; LLM-04

### B2c-003 — A reply cut off at the output cap is accepted and logged `ok` (Groq and Gemini), and the Groq caps make it likely
- Severity: Medium (pending L1a measurement)
- Confidence: Confirmed (proof `test_b2c_003` and matrix rows "truncated, required keys present" for `groq` and `google_genai`)
- Category: correctness / llm-quality
- Where: `backend/llm_registry/outputs.py:68-73` (`StructuredOutputAdapter.interpret`); `gateway.py:190-207`; no `finish_reason` / `MAX_TOKENS` read anywhere in `backend/`
- Evidence: matrix output for both clients: `{"layer": 0, "status": "ok", ...}, "result": "layer 0: Answer(value=7, note='the reply was cu')"`, one HTTP call, `finish_reason: "length"`. The proof's Groq reply `{"value": 7, "note": "the explanation stops mid-sen` becomes `Answer(note="the explanation stops mid-sen")` and one row with status `ok`.
- Impact: confirms B1c-015 with a proof and adds the consequence for the default profile. The partial-JSON parser closes the open string and brackets, Pydantic accepts it when the required keys made it in, and the call is logged `ok`, billed and handed to the graph. Text fields end mid-sentence; lists come back shorter. The graph's validators catch some of that (counts), which then triggers a *graph* retry, and a graph retry restarts at layer 1 (B2c-020). So a Groq layer that keeps cutting off can consume every attempt of the node. `max_output_tokens` on the Groq layers is 3,400 to 5,700 including reasoning (B2c-005), so cuts are plausible. On the OpenAI client the same cut raises `LengthFinishReasonError` (fatal, next layer: right by accident, B2c-002).
- Recommended fix: as B1c-015: `ProviderProfile.truncated(message)` reading `response_metadata["finish_reason"] == "length"` (OpenAI, Groq) or `"MAX_TOKENS"` (Gemini); `interpret` returns a non-repairable invalid outcome so the gateway goes to the next layer; apply to text mode too (a cut TSX page is only caught later by the sandbox). Tests: `tests/llm_registry/test_gateway_parse_failures.py` with real clients over `httpx.MockTransport` (the matrix is the recipe), both providers, plus a text-mode case. Fail-without: the proof flipped.
- Fix size: S
- Related: B1c-015; B2c-005; B2c-020; L1a (measure rows with `output_tokens` within 2% of the layer cap)

### B2c-005 — A binding's own output cap is never checked against the node's minimum or the model's maximum
- Severity: Medium (pending L1a; High if the measurement shows the Quick check failing on the free profile)
- Confidence: Confirmed (proofs `test_b2c_005`, `test_b2c_010` from the earlier run, `test_b2c_006` new; all re-run)
- Category: correctness / spec-mismatch
- Where: `backend/llm_registry/models.py:357-379` (`NodeModelBinding.problems`: line 364 compares `model.max_output_tokens`, never `self.max_output_tokens`); `backend/llm_registry/seed.py:165-173` (`_request_cap`); `resolver.py:151-152`
- Evidence:
  ```
  test_b2c_010: below == [("diagnostic.generate", "openai/gpt-oss-120b", 4500, 8192),
                          ("lesson.plan",         "openai/gpt-oss-120b", 5000, 8192)]
                RegistrySerializer().load(data)     # every binding passes full_clean
                chain[0] -> ("groq", max_tokens 4500)  # the Quick check's first layer
  test_b2c_005: bind("diagnostic.generate", llama, max_output_tokens=1000).problems() == []   # spec needs 8192
  test_b2c_006: bind("learner.assess", llama, max_output_tokens=500_000).problems() == []     # model max is 32,768
  ```
- Impact: three consequences of one missing check.
  - (a) The default free profile routes the Quick check (`diagnostic.generate`, a bundle of 10 diagnostic questions plus 5 prerequisite questions, spec minimum 8,192) to a Groq layer that may write 4,500 tokens including reasoning. `model-registry.md` states the cap as intended, but it also states the node needs 8k and that the registry refuses a binding that cannot meet it. The model-strategy live log (before strict mode) had 11 "Failed to generate JSON" 400s and 8 invalid outputs in 60 attempts on this node. Whether a 4,500-token cap is enough is a measurement, not something offline code can show.
  - (b) `lesson.plan` has the same cap problem on its second layer.
  - (c) A cap above the model's maximum (typed in the console, which only bounds `min_value=1`) is sent as `max_tokens`, so every call to that layer is a provider 400: fatal, next layer, silently, on every call.
- Recommended fix: in `problems()` compare the layer's effective cap (`self.max_output_tokens`, else merged `max_tokens`, else the model's maximum) with `spec.min_output_tokens` (below it: a problem) and with `model.max_output_tokens` (above it: a problem). Then `seed.py` must stop binding Groq to a node whose cap cannot reach the minimum, or its `_request_cap` must be documented as an accepted exception with a lower `min_output_tokens` for those two nodes. Tests: `test_models.py` three cases above; `test_seed.py` asserting no seed binding has a problem; the serializer round-trip test must then fail on the old seed. L1a: on `diagnostic.generate` through Groq, record the share of calls whose `output_tokens` is within 2% of 4,500 and the validator pass rate.
- Fix size: S (check) / M (seed and docs)
- Related: B2c-003; B2c-020; B1c-005; model-strategy §3.2; LLM-03

### B2c-002 — A billed reply that made the client raise is logged with no tokens and no cost
- Severity: Low
- Confidence: Confirmed (proof `test_b2c_002`)
- Category: correctness
- Where: `backend/llm_registry/gateway.py:177-182` (`record(..., error=repr(exc))` has no `message`); `recorder.py:49-51`
- Evidence: `ModelCall.get()`: `status == "fatal_error"`, error text contains `prompt_tokens=1000` (the `LengthFinishReasonError` carries the usage), `(input_tokens, output_tokens, cost_usd) == (None, None, None)`.
- Impact: LLM-06 and the model-registry doc say a reply that did not match the schema is billed. On `openai_compatible` and `openai` clients every invalid or cut-off reply raises, so those tokens are missing from the usage page, `Rupees` revenue-versus-cost and `audit_spend`. Does not touch the default Groq+Gemini registry; it distorts the mock stack and any OpenRouter/OpenAI layer.
- Recommended fix: part of B1c-014 step 3 (read usage from the exception's `completion`/`response` where present). Test: the proof flipped.
- Fix size: S
- Related: B1c-014; LLM-06

### B2c-004 — The breaker opens on refusals that were not "in a row"
- Severity: Low
- Confidence: Confirmed (proof `test_b2c_004`)
- Category: spec-mismatch
- Where: `backend/llm_registry/breaker.py:24-32`
- Evidence: `record_failure(401); record_failure(429); record_failure(401)`, then `record_failure(401)`: `is_open("groq")` is true. A 200 reply that fails its schema calls neither `record_failure` nor `record_success` either.
- Impact: LLM-02 says three 401/402 in a row. Only a successful call resets the count; a 429 or a bad reply between refusals does not, and the count's lifetime is refreshed on every refusal. A provider with a flaky key could be skipped for 300 s after three scattered refusals. Small, and it fails safe (the next layer answers).
- Recommended fix: reset the count on any non-refusal outcome (`record_other(provider)` from the gateway's `except` and invalid-output branches), or reword the doc. Test: the proof flipped, plus the existing `test_a_success_resets_the_count`.
- Fix size: S
- Related: LLM-02; B1c-026 (non-atomic counter); B1c-007 (Gemini never opens it)

### B2c-007 — Retry-After: a date or a millisecond header is ignored, and a negative value makes `invoke` raise a bare `ValueError`
- Severity: Low
- Confidence: Confirmed (proofs `test_b2c_007` earlier run, `test_b2c_012` new)
- Category: correctness
- Where: `backend/llm_registry/retry.py:66-73` (`_retry_after`) and `:45-48` (`delay`); `gateway.py:187`
- Evidence:
  ```
  policy.delay(1, WithHeaders({"retry-after": "Sun, 22 Nov 2026 10:00:20 GMT"})) == 1.0   # the base backoff
  policy.delay(1, WithHeaders({"retry-after-ms": "20000"}))                    == 1.0
  Gateway(...).invoke(...)  # a 503 with "retry-after: -5"  ->  ValueError: sleep length must be non-negative
  ```
  In the negative case the `ValueError` is raised inside the gateway's `except` handler, so it escapes `invoke`: the second layer is never tried, and the run fails with "Something went wrong (ValueError)".
- Impact: RFC 9110 allows a date, and `retry-after-ms` is what the OpenAI API sends. The default providers send seconds, so the practical effect is a shorter backoff than asked for. A negative value is not a legal header; the point is that one malformed header from a proxy ends the whole chain.
- Recommended fix: parse seconds, an HTTP date (`email.utils.parsedate_to_datetime`) and `retry-after-ms`; clamp the result to `[0, max_s]` and treat NaN as absent. Tests in `tests/llm_registry/test_retry.py` (this also covers the two uncovered lines 72-73).
- Fix size: S
- Related: LLM-02; B1c-007

### B2c-008 — A wait that ran out is logged as no wait
- Severity: Low
- Confidence: Confirmed (proof `test_b2c_008`)
- Category: correctness
- Where: `backend/llm_registry/gateway.py:163-169` (`waited_ms` is set only after `acquire` returns); `ratelimit.py:44-51`
- Evidence: the limiter slept 30+ s and then raised `RateLimitWaitExceeded`; the row has `rate_limit_wait_ms == 0` and a latency that includes the wait.
- Impact: the console's "waiting for a window" figures understate real waiting exactly when it is worst (the layer was given up on). It hides the case that causes the long fallbacks the model-strategy doc worries about.
- Recommended fix: have `RateLimitWaitExceeded` carry `waited_s` and read it in the `except` branch (or let `acquire` record progress on the limiter). Test: the proof flipped.
- Fix size: S
- Related: LLM-05

### B2c-011 — The fake-LLM refusal does not run on the documented start path
- Severity: Low
- Confidence: Confirmed (proof `test_b2c_011`, rewritten; the earlier draft wrongly said `check --deploy` skips these checks)
- Category: spec-mismatch / deploy
- Where: `backend/llm_registry/checks.py:145-147` (`@register(Tags.database)`); `backend/core/management/commands/bootstrap.py:18` (`call_command("migrate")`); `docker-compose.yml:115-117`; `docs/architecture/design.md:3693` ("Refuses to start"), `docs/process/testing.md:206`
- Evidence:
  ```
  assert "llm_registry.E002" in {m.id for m in run_checks(include_deployment_checks=True)}   # check --deploy: yes
  call_command("migrate", interactive=False)                                                  # bootstrap: no refusal
  with pytest.raises(SystemCheckError, match="llm_registry.E002"):
      call_command("migrate", interactive=False, skip_checks=False)                           # only when asked
  ```
- Impact: the checks work under `manage.py check [--deploy]`, the CLI `migrate` and `runserver`. The container start (`bootstrap` then `uvicorn`) runs none of them, and there is no production start path in the repo yet. So "refuses to start" holds only if the deploy runbook runs `manage.py check --deploy` and treats errors as fatal. Fake LLM on a real site would hand every learner the same canned lesson. Same pattern as `payments.E004`.
- Recommended fix: have `bootstrap` call `call_command("check", deploy=True)` (or `migrate` with `skip_checks=False`), or make the deploy gate `check --deploy` explicit in D1/B4 and reword the docs to "fails `check --deploy`". Test: a `bootstrap` test with the fake key set.
- Fix size: S
- Related: LLM-07; B4/D1; B1e (same class of start-path gap)

### B2c-013 — The text of a refused or invalid reply is kept in `ModelCall.error`, outside the 14-day purge
- Severity: Low
- Confidence: Confirmed (proof `test_b2c_013`)
- Category: privacy
- Where: `backend/llm_registry/gateway.py:192-194`, `recorder.py:66` (`error[:4000]`); `rejections.py:42-48` (`forget_before` empties only `rejected_output` and `rejection`)
- Evidence: a Groq reply of prose (`"MY-LEARNERS-PRIVATE-ESSAY-TEXT " * 20`) gives two `invalid_output` rows whose `error` contains it; after `RejectedOutputs().forget_before(now + 365 days)` the text is still in both rows.
- Impact: RT-01/RT-02 say what a model wrote is emptied after 14 days and is staff-only. The parser's message embeds the reply (`Invalid json output: <text>`, `Failed to parse X from completion {...}`, the OpenAI `input_value=...`), so up to 4,000 characters of model output about the learner's topic live as long as the row (until the lesson or account is erased, RT-04/05). Staff-visible and masked for secrets, so small; but it defeats the stated retention.
- Recommended fix: store only the parser's reason (cut the message at the first newline or at a marker), or purge `error` of `invalid_output` rows in `forget_before`. Tests in `test_rejections.py` and `test_gateway.py`.
- Fix size: S
- Related: RT-01, RT-02; B3g

### B2c-014 — With the cache down, `Gateway.invoke` raises the cache's own error, before any model or after a good reply
- Severity: Low
- Confidence: Confirmed (proof `test_b2c_014`)
- Category: correctness
- Where: `backend/llm_registry/gateway.py:141` (`breaker.is_open`, outside the `try`) and `:203` (`breaker.record_success`, after a billed reply); `breaker.py:22-23,34-35`
- Evidence: `ProviderBreaker(cache=DownCache({"get"}))` makes `invoke` raise `ConnectionError`, with zero model calls and zero `ModelCall` rows. With a cache whose `delete` fails, the model answers (one call, billed), then `invoke` raises and the reply is lost with no row logged.
- Impact: Redis is also the Celery broker and the rate-limit store, so a full outage stops everything anyway. The new part is a *partial* failure (a Redis blip): a reply that cost money is discarded, and the node fails as "Something went wrong (ConnectionError)" instead of using layer 2. Credits are refunded by the run's failure path (lessons slice), so the learner loses time, not credits.
- Recommended fix: make the breaker fail open: wrap its cache calls in `try/except Exception` (log once), return "closed" on `is_open` and ignore errors in `record_*`. Test: the proof flipped.
- Fix size: S
- Related: B1c-013, B1c-026

### B2c-015 — A key held in an environment variable not named like a secret is not masked
- Severity: Low
- Confidence: Confirmed (run against `Redactor` directly)
- Category: security
- Where: `backend/llm_registry/redaction.py:15,38` (`SECRET_ENV = (_API_KEY|_TOKEN|_SECRET|_SECRET_KEY|PASSWORD)$`); `Provider.api_key_env` is a free-text field
- Evidence: `Redactor(environ={"OPENROUTER_KEY": "or-live-1234567890abcdef", "GEMINI_API_KEY": "gem-live-1234567890"}).redact("401 for key or-live-1234567890abcdef and gem-live-1234567890")` gives `"401 for key or-live-1234567890abcdef and [redacted]"`.
- Impact: a provider whose key variable is called `OPENROUTER_KEY` or `MYPROVIDER_AUTH` has its key stored in `ModelCall.error` and shown in `AllModelsFailed`, events and admin messages if an SDK error echoes it. The format patterns catch only Google, Groq, OpenAI/Anthropic and bearer shapes. Default providers are safe.
- Recommended fix: also mask the value of every `Provider.api_key_env` variable (the redactor takes a `names` callable fed by the registry), and test with an odd name.
- Fix size: S
- Related: B3g

### B2c-016 — Three llm_registry tests depend on the shell's environment
- Severity: Low
- Confidence: Confirmed (ran the slice with variables set; 3 failures, all passing without them)
- Category: test-gap
- Where: `tests/llm_registry/test_profiles.py::test_translation_per_provider[anthropic-budget_tokens-low-expected4]` and `tests/llm_registry/test_resolver.py::test_reasoning_precedence_and_translation` (both read `settings.LLM_REASONING_BUDGETS`, which `settings.py:191-195` fills from `LLM_REASONING_BUDGET_LOW/MEDIUM/HIGH`); `tests/llm_registry/management/test_probe_models.py::test_probes_the_given_model_and_runs_a_node` (reads `LLM_TRACING`)
- Evidence: with `-e LLM_REASONING_BUDGET_LOW=7`: `assert {'thinking': {... 'budget_tokens': 7}} == {... 2048}`. With `LLM_TRACING=langsmith`: `AllModelsFailed ... TypeError: Chat.with_structured_output.<locals>.Runnable.invoke() got an unexpected keyword argument 'config'`. Other variables I set (`FAKE_LLM_API_KEY`, `USD_INR_RATE=83`, empty `GROQ_API_KEY`/`GEMINI_API_KEY`, `REJECTED_OUTPUT_RETENTION_DAYS=1`) broke nothing in `tests/llm_registry` and `tests/e2e`. `.env.example` lists both `LLM_REASONING_BUDGET_*` and `LLM_TRACING`, so a developer who tunes them in `.env` gets red tests (the same failure class as the PR #1 revert). CI has no `.env`, so CI stays green.
- Impact: noise for developers. With `LLM_TRACING=langsmith` the test run also tried to send traces (synthetic test messages) to the LangSmith service; see "Things I did" at the end.
- Recommended fix: an autouse fixture in `tests/llm_registry/conftest.py` that sets `settings.LLM_TRACING = "none"` and `settings.LLM_REASONING_BUDGETS` to the documented values (as the existing fixture does for provider keys). Fail-without: run with the variables set.
- Fix size: S
- Related: the orchestrator's B2 note on environment-dependent tests; B2e

### B2c-017 — Rules and branches no test pins
- Severity: Low
- Confidence: Confirmed (coverage-slice.txt, coverage-full.txt, and reading the tests)
- Category: test-gap
- Where / what:
  - `retry.py:72-73` (`except (TypeError, ValueError)` of a malformed Retry-After): uncovered; B2c-007's cases are the tests to add.
  - `ratelimit.py:60-62` (a key evicted between `add` and `incr`): uncovered; and the exact boundary `waited + delay == max_wait_s` (the documented 120 s) is not tested.
  - `gateway.py:208` (`return None` after the loop): uncovered and unreachable as written (the loop always returns inside, since `attempt` only exceeds `max_retries` through a branch that returns). Dead code; remove or assert.
  - `rejections.py:37-39` ("writing it must never fail a lesson"): the failure path is untested.
  - `resolver.py:87` (`RegistrySnapshot.node_keys`): unused (dead code) and untested.
  - `checks.py:15-16, 25, 36`: the "not migrated yet" path and `llm_registry.W001` (a required node with no enabled config) are never exercised.
  - `models.py:313` (`NodeConfig.clean` tool-step rule) and `:386->388`.
  - `tests/e2e/test_fake_llm_failure_modes.py::TestInvalidJson` pins the LLM-01 defect as expected behaviour (B1c-014, B1c-018).
  - No gateway test covers: a reply cut off at the cap; a retryable error inside the repair round; both layers skipped by the breaker followed by a later success; the repaired call's two rows.
- Impact: money and marks are not touched by these (costing and recorder are 100%), but each unpinned branch is one the bugs above live in.
- Recommended fix: add the tests named under each finding; remove the dead lines.
- Fix size: M
- Related: B1c-018, B1c-019

### B2c-018 — Dead code in the slice
- Severity: Low
- Confidence: Likely (grep over `backend/` and `tests/`; see the inventory below)
- Category: dead-code
- Where: `RegistrySnapshot.node_keys` (`resolver.py:86`), `ProviderProfiles.kinds` (`profiles.py:315`), `ModelPriceQuerySet.next_after` (`models.py:213`, used by tests only; the console has its own `_next`), `ModelPrice.batch_discount` (`models.py:238`, never read), `StrictSchema.prepare` and the Anthropic rules (B1c-016), `fall_through_on` (resolved into the snapshot, never read: B1c-017), the unreachable `return None` at `gateway.py:208`.
- Impact: code that tests and docs keep alive; `batch_discount` is a money-shaped field staff can edit that does nothing.
- Recommended fix: remove, or wire in (`batch_discount` only when batch calls exist). One change, with the matching tests.
- Fix size: S
- Related: B1c-016, B1c-017, B1c-025

### B2c-019 — LLM-01 and LLM-02 behaviour matrix for L1a/L1b (Info)
- Severity: Info
- Confidence: Confirmed offline (real clients, `httpx.MockTransport`; reused from the earlier run's `gateway_matrix_probe.out`, agrees with B1c's `*_repair_probe.out`)
- Category: spec-mismatch
- Where: `docs/audit/2026-11-21/B2c/gateway_matrix_probe.out`
- Evidence (layer 0 is the client under test, `max_retries=2`; layer 1 a stub that always answers):

  | Failure | `openai_compatible` | `groq` | `google_genai` |
  |---|---|---|---|
  | prose / wrong shape | 1 HTTP call, `fatal_error`, **no repair**, layer 1 answers | 2 calls, `invalid_output` then `ok` (repaired) | repaired |
  | empty reply | repaired (the only raise-free case) | repaired | repaired |
  | cut off (`length`/`MAX_TOKENS`), keys present | `fatal_error` (LengthFinishReasonError), next layer | **`ok`**, text cut (B2c-003) | **`ok`**, text cut |
  | cut off, a key missing | `fatal_error` | repaired | repaired |
  | timeout / 429 per minute / 500 | retried, `[0.81]`, `[1.0]`, `[0.55]` s sleeps | same | same |
  | 429 daily quota | fatal at once | fatal at once | **retried twice**, then falls (B1c-007) |
  | 401 | fatal; breaker open after 3 | fatal; breaker open after 3 | fatal; **breaker never opens** (B1c-007) |
  | Groq `400 json_validate_failed` | n/a | fatal, no repair | n/a |

- Impact, as input to the severity of B1c-014: the repair works on both providers of the default registry for any 200 reply. What is lost is (a) every invalid reply on `openai_compatible`/`openai` layers, which includes the whole mock/audit stack and the planned OpenAI layers; (b) Groq's server-side `400 json_validate_failed`, which `model-strategy.md` §3.2 ("400 schema or 'Failed to generate JSON': next layer, no retry") itself defines as a next-layer event. So against the settled decision (docs are right) the code is wrong for (a) and the docs disagree with each other for (b). My recommended severity for B1c-014: Medium, unless L1a finds `json_validate_failed` common on strict gpt-oss calls.
- What L1a should record: on Groq, `ModelCall` rows with `fatal_error` and `json_validate_failed` in `error`, divided by calls (the strategy doc measured 11 in 60 before strict mode); the share of `invalid_output` rows followed by an `ok` row on the same layer; rows whose `output_tokens` is within 2% of the layer cap (B2c-003, B2c-005). On Gemini (L1b): the repair share and the daily-quota extra attempts.
- Recommended fix: none here; see B1c-014, B1c-007.
- Fix size: n/a
- Related: B1c-014, B1c-007, B1c-015, B2c-003

### B2c-020 — A graph retry restarts at layer 1 (planned, Info; a launch consideration for the free profile)
- Severity: Info — planned item (`docs/process/roadmap.md:282` M4: "escalate on retry (attempt k starts at layer k)", unticked; `model-strategy.md` problem 4)
- Confidence: Confirmed by reading (`graph/nodes/base.py:81-84`, `Gateway.invoke` always walks from index 0)
- Category: design
- Where: `backend/graph/nodes/base.py` (`LLMNode.run` → `ctx.invoke`); `backend/llm_registry/gateway.py:123`
- Impact: the gateway's fallback only covers transport and parse failures. When a layer's output is valid but the validator refuses it (or is cut off, B2c-003), the graph asks again and the gateway starts at the same first layer, so a layer that cannot produce a valid result is paid for on every attempt and the second layer is never reached. `model-registry.md` says of `fall_through_on`: "today every failure falls through"; for a validator rejection that is not true. Not a bug (it is planned and documented), but with B2c-003 and B2c-005 it decides whether the Quick check works on the free profile, so I list it as a launch consideration: if M4 is not done, the default free chain for `diagnostic.generate` needs measuring in L1a, and the doc line should say "except validation".
- Recommended fix: M4, or the interim: let `GatewayResult` carry `fallback_index` into the retry so `invoke(start_at=...)` skips layers already refused.
- Fix size: M
- Related: B1c-017, B2c-003, B2c-005

### B2c-021 — Observations for other slices (Info)
- Severity: Info
- Confidence: Confirmed (earlier run's `coverage-full.txt`)
- Category: test-gap
- Where: `B2c/coverage-full.txt` (a full-suite run with `RUN_TEST_DB` and no dependent services): `9 failed, 7518 passed, 5 skipped`. Seven are in `tests/lessons/test_events.py` and two in `tests/lessons/test_views.py` (`test_the_event_stream_of_a_finished_run_ends_after_the_snapshot_and_done`, `test_keeps_the_quiz_scores_after_a_reload`); the traces show `redis.exceptions.ConnectionError: Error -2 connecting to redis:6379. Name or service not known` (and, for one, a Celery result-store retry error).
- Impact: these tests need a running Redis at host `redis`, so they depend on the environment (B2e's minimal-environment question). `ci.yml` provides a Redis service, which is why CI is green. A developer who runs `make test` with only `db-test` up (as the earlier run did) sees nine failures. Not re-run now.
- Recommended fix: hand to B2e: confirm with a minimal-environment run; either mark them as needing Redis or make `make test` start Redis.
- Fix size: S
- Related: B2e, the orchestrator note on environment-dependent tests

## What's good

- The gateway is a clear Facade over a Chain of Responsibility. A `max_retries` of 2 gives exactly 3 calls; the repair round does not consume a transport retry; a second invalid reply moves on; all of this is pinned.
- Errors are redacted at every exit (the log row, `AllModelsFailed`, events, probes), and `Redactor` reads the environment at call time.
- Costing is exact: Decimal arithmetic, prices as text, thresholds at `<=`, cached and cache-write never billed as fresh input, rows priced by the day, and the whole file is at 100% coverage with boundary tests. Thinking tokens come out as output on all three real clients (matrix).
- Strict structured output is sent correctly for nested schemas on Groq (`strict: true`, `additionalProperties: false` at every level, no optional property), and `_strict` falls back to best effort for a schema that cannot be sent strictly.
- The in-request nodes (`topic.traits`, `onboarding.suggest_topics`) bound their rate-limit wait to 1 s, set a 4 s timeout and 0 retries, and every caller catches all exceptions.
- `makemigrations --check` is clean; the fake-LLM stack and its failure modes are exercised by real-client tests.

## Dead-code inventory

`uvx vulture` at 80% (20 hits) and 60% (about 90 hits), reused from the earlier run (`B2c/vulture80.txt`, `vulture60.txt`), every hit confirmed by hand.

| Group | Items | Verdict |
|---|---|---|
| Protocol and framework parameters | `graph/context.py:46-51` (`CodeSandbox` Protocol arguments), `checks.py` `app_configs` (3), the command `args`/`options` (3 commands), migration `schema_editor` (2), `signals.py` `sender` (2) | false positives; keep |
| Framework entry points | `admin.py` classes and `has_*_permission`, `apps.py`, the 3 management commands, `Meta`/`clean` methods, `checks.py` registered functions, `@receiver` | false positives; used by Django |
| Used through a template or a string | `Usage.success_rate`, `Usage.failed` (`usage.html`), `ProbeTarget`, `Rupees` (`console/services/usage.py:53`), `NodeBudget`, `FlowContext.warn`/`reject_result`, `NullableFields` and `none`, `default_context`, `RejectedOutputs.forget_before` (`accounts/purge.py`), `RegistrySnapshot.to_json` | false positives |
| **Dead: no caller outside tests, or none at all** | `RegistrySnapshot.node_keys`, `ProviderProfiles.kinds` (no caller anywhere); `ModelPriceQuerySet.next_after` (tests only); `StrictSchema.prepare`, `NoNumericConstraints`, `NoRecursion` and the Anthropic rule list (tests only, B1c-016); `Gateway` `return None` at line 208 (unreachable) | remove with their tests (B2c-018) |
| Dead data | `ModelPrice.batch_discount` (never read); `NodeModelBinding.fall_through_on` (resolved, never read: B1c-017); `ModelCall.cost` (mirror of `cost_usd`: B1c-025) | remove or implement |
| Routes, serializers, settings, tasks | the slice has no URL routes, no Celery task and no feature flag; all three management commands have callers (the Makefile uses `seed_registry`; `probe_models` and `export_registry` are documented in `model-registry.md`) | none |

Not dead although it looks it: `ModelCallAdmin.usage_view` (routed in `get_urls`).

TODO / FIXME / XXX in the slice: none (grep over `backend/llm_registry`, `graph/context.py`, `graph/schemas/nullable.py`).

Migrations: `manage.py makemigrations --check --dry-run` reports "No changes detected". `0008_copy_cost_to_cost_usd` and `0009_retire_models` are `RunPython(..., noop)`: the reverse does nothing (data migrations; rolling back leaves the copied column and the deleted rows), which is acceptable. `0009` treats a node whose chain is two retired models as having "another layer" for each, so it would delete both; it has already run on any existing database.

## Coverage summary

- **Slice run (earlier run, reused):** `tests/llm_registry` and its neighbours, 498 passed in 35 s, **96%** statements and branches over `llm_registry/**`, `graph/context.py`, `graph/schemas/nullable.py` (`coverage-slice.txt`).
- **Full suite (earlier run, reused):** 7,518 passed, 5 skipped, 9 failed (all need Redis at host `redis`, B2c-021); total **98%** (`coverage-full.txt`).
- Money and marks code in the slice: `costing.py` 100%, `recorder.py` 100%, `prices.py` 99% (line 46, a defensive `None`), `breaker.py` 100%, `redaction.py` 100%, `usage.py` 100%. Uncovered branches in the gateway family are in B2c-017.
- Lowest files: `probe_models.py` 87% (52, 66-67, 77-79, 81), `export_registry.py` 88% (21), `rejections.py` 90%, `admin.py` 92%, `graph/context.py` 91-70% depending on the run (`default_context` and `warn` paths), `serialization.py` 93%.
- New proofs: 14 tests in `B2c/test_b2c_proofs{,2,3}.py` run in a throwaway worktree at the baseline: 14 passed (`B2c/proofs_run.out`). The 011 proof failed on first run, which is how B2c-011's earlier claim was corrected.

## Coverage ledger

| Unit | Status |
|---|---|
| `llm_registry/gateway.py` | reviewed |
| `llm_registry/retry.py` | reviewed |
| `llm_registry/breaker.py` | reviewed |
| `llm_registry/ratelimit.py` | reviewed |
| `llm_registry/resolver.py` | reviewed |
| `llm_registry/costing.py` | reviewed |
| `llm_registry/recorder.py` | reviewed |
| `llm_registry/prices.py` | reviewed |
| `llm_registry/outputs.py` | reviewed |
| `llm_registry/profiles.py` | reviewed |
| `llm_registry/providers.py` | reviewed |
| `llm_registry/strict_schema.py` | reviewed (plus nested wire probe) |
| `llm_registry/models.py` | reviewed |
| `llm_registry/node_specs.py`, `node_configs.py` | reviewed |
| `llm_registry/seed.py` | reviewed |
| `llm_registry/serialization.py` | reviewed |
| `llm_registry/checks.py` | reviewed |
| `llm_registry/signals.py`, `apps.py` | reviewed |
| `llm_registry/redaction.py`, `rejections.py`, `usage.py` | reviewed |
| `llm_registry/tracing.py` | reviewed |
| `llm_registry/probes.py` | reviewed |
| `llm_registry/admin.py` | reviewed |
| `llm_registry/management/commands/{seed_registry,probe_models,export_registry}.py` | reviewed |
| `llm_registry/migrations/0001-0010` | partial: 0008 and 0009 (the data migrations) read in full; the schema migrations only through `makemigrations --check` |
| `llm_registry/templates/**` (usage page) | partial: the one field list checked against `Usage` |
| `graph/context.py` | reviewed |
| `graph/schemas/nullable.py` | reviewed |
| `tests/e2e/fake_llm_server.py`, `fake_failures.py`, `fake_registry.json`, `canned_lesson.py` (reference) | not reviewed line by line: used through the failure-mode tests and the earlier matrix; the fake is test tooling |
| `tests/llm_registry/**` | partial: `test_gateway.py`, `test_gateway_strategy.py`, `test_breaker.py`, `test_retry.py`, `test_ratelimit.py`, `test_costing.py`, `test_rejections.py` read; the rest judged through the coverage report and use-case lists |
| `tests/e2e/test_fake_llm_*.py` | partial: `test_fake_llm_failure_modes.py` read in full; the other two by their use-case lists |
| `tests/live/**`, `tests/support/fakes.py` | partial: the offline checks were not run (they make no calls) and were only searched for environment reads |
| Rules LLM-01 to LLM-07, RT-01, RT-02, LS-07 (gateway side), and the model-registry doc rules | reviewed; see the table |
| Failure paths: all layers fail, a task crashing after charging, Redis down, partial output | partial: gateway side reviewed (B2c-003, 014, 019); the credit hold/release behind `AllModelsFailed` is the lessons slice's, not read here |
| Real-provider adapters under live load | not reviewed: offline only. Quick check pass rate, strict-mode `json_validate_failed` frequency and cap sufficiency need L1a |

## Commands run

Nothing printed or stored a secret.

- Read: every file in `docs/audit/2026-11-21/B2c/`, `00-product-brief.md` (digest sections), `00-scope-map.md` (B2c row), `STATUS.md`, `B1c-llm-gateway.md`, `AUDIT-RULES.md`, `docs/architecture/model-registry.md`, relevant lines of `model-strategy.md`, `lesson-graph.md`, `design.md`, `testing.md`.
- `git worktree list`, `git status --short`, `git log -1 --format=%H`: baseline unchanged, working tree clean apart from the untracked audit folder.
- In the existing proof worktree `../socra-proof-B2c` (removed at the end), against the already running `db-test` container: `docker compose -p lessoncrafter run --rm --no-deps -e POSTGRES_HOST=db-test backend pytest -c pyproject.toml -p no:cacheprovider /tests/llm_registry/test_b2c_proofs.py .../test_b2c_proofs2.py .../test_b2c_proofs3.py` (first run: 9 passed, 1 failed (011); after the rewrite: 14 passed).
- `... backend python manage.py makemigrations --check --dry-run` (no changes).
- Environment-dependence runs: `... pytest /tests/llm_registry /tests/e2e -n 4 -k "not b2c"` with `-e FAKE_LLM_API_KEY=... -e USD_INR_RATE=83 -e GROQ_API_KEY= -e GEMINI_API_KEY= -e REJECTED_OUTPUT_RETENTION_DAYS=1 -e LLM_REASONING_BUDGET_LOW=7` (2 failures) and an earlier run that also set `LLM_TRACING=langsmith` (1 more failure).
- `backend/.venv/bin/python -I` scripts: the nested-schema strict probe (`ChatGroq` over `MockTransport`), a `Redactor` check, an `AIMessage.text` check, an installed-source grep of `langchain_google_genai` for the timeout unit.
- Greps over `backend/` and `tests/` for callers of each dead-code candidate, TODO markers and `skip_checks`.
- Not re-run: the full suite with coverage (baseline unchanged; the earlier run's `coverage-*.txt` are used), `vulture` (earlier outputs used), the matrix and strict probes.

## Things I did that you should know about

- **A test run reached out to LangSmith.** To test environment dependence I started the test container with `LLM_TRACING=langsmith`. The tests ran with no LangSmith key, so the service answered `401 Unauthorized`, but each test model call tried to send a trace of its synthetic test messages (node names, fake prompts such as "hello") to `api.smith.langchain.com`. No learner data, no key, no `.env` value was involved, and the posts were rejected, but this is the exact kind of external send the rules forbid for probes. I did not repeat it. The run is the evidence for B2c-016, and one more reason that finding exists (a test run with tracing on is not hermetic).
- The `db-test` container was already up when I started (left by the earlier run); I stopped it at the end. No audit stack, browser or live call was started. `../socra-proof-B2c` was removed with `git worktree remove --force` after copying the proofs into `docs/audit/2026-11-21/B2c/`.
