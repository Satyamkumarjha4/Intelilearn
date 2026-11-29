# B1c — Backend quality: LLM registry and gateway (providers, profiles, adapters, retry, breaker, costing)

- **Stage:** B1 (backend quality), slice c · **Agent:** backend-quality reviewer (B1c; resumed once after a usage-limit stop: no report draft had been written before the stop, the scratch probes had) · **Model:** Claude Opus 5.5, default effort
- **Baseline:** tag `audit-baseline-2026-11-21` = `c56dc680c3c238d948894a63bb2b21cc09182bcb` (HEAD equals it; `git diff --stat audit-baseline-2026-11-21` empty; untracked only `docs/audit/2026-11-21/`, `prompt`)
- **Date:** 2026-11-22 · **Mode:** none (read-only review; no Docker, browser, network or live calls). The offline proofs run the real `Gateway` with the real LangChain clients behind `httpx.MockTransport` in the backend virtualenv; nothing leaves the machine · **Live tokens / spend:** 0 / $0.00
- **Lens:** design and code quality against `docs/architecture/design.md` (§1 rules, §3 patterns, §4.3–4.5, 4.4a, refactor backlog), CLAUDE.md and maintainability. Behaviour is B2c's and security B3g's: findings that touch them say so. **Binding decision (Checkpoint 2, LLM-01):** the docs are right, so invalid structured output gets one in-place repair on the same model, then the next layer. B1c-014 is the design write-up. Its severity is "Medium pending measurement" (L1a on Groq, L1b on google_genai).
- Scratch (probe scripts and their outputs): `docs/audit/2026-11-21/B1c/`.

## Summary

The registry and gateway are well factored. There is a Facade over a Chain of Responsibility, and the output modes, provider kinds, strict-schema rules and tracing services are each a Strategy with a registry. Collaborators are injected with production defaults. Snapshots are value objects and secrets are redacted at every exit. Most of the problems sit at the **seam between our code and the LangChain or SDK clients**. Our code assumes things about how those clients fail, and the tests never check those assumptions against the real clients.

- (1) **LLM-01** (B1c-014). The in-place repair works only when the client *returns* its parse failure. Offline proofs through the real clients show what happens on each path:
  - `openai_compatible` raises inside the client on every invalid reply (prose, wrong shape, truncated), so there is no repair.
  - `groq` and `google_genai` repair correctly on a 200 reply.
  - A Groq server-side schema rejection (`400 json_validate_failed`) is fatal and is not repaired.
  - The raise path also logs no tokens or cost.
- (2) A reply cut off at the output cap is **accepted as valid** on Groq and Gemini. The parser closes the truncated JSON and the gateway never reads `finish_reason` (B1c-015).
- (3) Error classification is duck-typed on attribute names. The Gemini client drops the HTTP status, so a spent Gemini daily quota is retried, `Retry-After` is ignored, and the breaker never trips for Gemini (B1c-007).
- (4) `OllamaProfile` narrows a base method's signature. Any Ollama binding makes the resolver raise `TypeError`, which fails every new lesson (B1c-004).
- (5) Binding resolution and "is this binding usable" are re-implemented in four or five places, and the copies have already drifted (B1c-005).
- (6) The gateway's failure tests use fakes that cannot express the real clients' failure contracts. The one real-client test pins the LLM-01 defect as expected behaviour (B1c-018).

Ruff is clean on the project rules. The highest McCabe score is 11 (`RegistryHealth.warnings`, radon-C equivalent). `models.py` is the only file over 400 lines (443). mypy is not configured.

| Severity | Count |
|---|---|
| Critical | 0 |
| High | 0 |
| Medium | 6 (B1c-004, 005, 007, 014 *pending measurement*, 015, 018) |
| Low | 14 |
| Info | 7 |

Findings are grouped under the B1 headings in the order given (Architecture, SOLID, Duplication, Complexity, Errors, Data and transactions, Celery, LLM layer, Tests, Hygiene), most severe first within each group. Low: B1c-001, 002, 003, 006, 008, 010, 011, 016, 019, 020, 021, 022, 023, 024. Info: B1c-009, 012, 013, 017, 025, 026, 027.

---

## Findings

### Architecture

### B1c-001 — `NodeBudget` reads the registry snapshot's JSON layout directly and repeats the spec defaults
- Severity: Low
- Confidence: Likely (clear from code)
- Category: design
- Where: `backend/graph/context.py:65-80` (`NodeBudget.of`)
- Evidence:
  ```python
  node = (state.get("snapshot") or {}).get("nodes", {}).get(node_key, {})
  return cls(enabled=node.get("enabled", True) and bool(node.get("chain")),
             max_attempts=node.get("max_attempts") or 2,
             max_tool_steps=node.get("max_tool_steps") or 6)
  ```
- Impact: the graph knows the private JSON shape of `RegistrySnapshot` (`{"nodes": {key: {...}}}`). It also hard-codes `2` and `6`, which already exist as `NodeSpec.default_max_attempts` and `default_max_tool_steps`. A snapshot format change, or a new spec default (such as `diagnostic.generate`'s 3 attempts, if a snapshot ever lacked the field), silently diverges. An unknown node key silently means "enabled with 2 attempts", where `RegistrySnapshot.node()` would raise a clear `KeyError`.
- Recommended fix: add `RegistrySnapshot.budget(node_key) -> NodeBudget` (or `ResolvedNode.budget`) in `llm_registry/resolver.py`, falling back to `NODE_SPECS[key]` defaults. `NodeBudget.of` then delegates to it. Add tests in `tests/llm_registry/test_resolver.py` for a missing field taking the spec default (`diagnostic.generate` → 3) and an empty chain meaning disabled. Keep the existing graph tests green.
- Fix size: S
- Related: design.md §1.2 (D, I), §4.4

### B1c-002 — The snapshot reader is strict on field names and ignores its own version, so removing a `ResolvedModel` field breaks every stored lesson
- Severity: Low
- Confidence: Likely
- Category: design
- Where: `backend/llm_registry/resolver.py:60-75` (`ResolvedNode.from_dict`, `RegistrySnapshot.from_json`, `VERSION = 1`)
- Evidence: `ResolvedModel(**m) for m in data["chain"]` raises `TypeError` on any key the dataclass no longer has, and `from_json` never reads `data["version"]`. Defaults make *added* fields tolerant (tested in `test_resolver_layers.py::test_a_snapshot_stored_before_these_settings_existed_still_loads`); *removed* fields are not.
- Impact: lessons resume from `Lesson.config_snapshot` days later. Phase M plans to "remove legacy cost columns" (product brief §7), which would naturally drop `input_cost_per_mtok` and `output_cost_per_mtok` from `ResolvedModel`. That release would make every in-flight lesson's gateway call raise `TypeError` on resume, failing those lessons (credits come back through the failure path).
- Recommended fix: in `ResolvedNode.from_dict`, keep only `dataclasses.fields(ResolvedModel)` names and log the dropped ones once. Have `RegistrySnapshot.from_json` check `version` and raise a named `SnapshotVersionUnsupported` for a newer one. Test with a snapshot carrying an extra key and one with `version: 2`.
- Fix size: S
- Related: LLM-04 (snapshots), B1c-025

### B1c-003 — Model probes bypass the gateway's seams: no rate-limit window, no `ModelCall` row, no breaker
- Severity: Low
- Confidence: Likely
- Category: design
- Where: `backend/llm_registry/probes.py:155-207` (`ModelProber.probe`), `backend/llm_registry/management/commands/probe_models.py:32-40`, admin `LLMModelAdmin.test_model`
- Evidence: each `CapabilityProbe.check` calls `target.chat.invoke(...)` on a client from the chat factory directly. Neither `CacheWindowRateLimiter.acquire` nor `ModelCallRecorder.record` is involved. Only `probe_models --node` goes through `Gateway`.
- Impact:
  - A probe of a few bound models (up to 5 calls each, more with the console's probe queue, B1f) spends the provider's per-minute budget (Groq free tier 30 RPM, 8K TPM) without consuming the shared window, so lessons running at that moment take unexpected 429s.
  - The spend never appears in console usage or in `manage.py audit_spend`, which L1 relies on.
  - The probe reports a model as fine while the breaker has it open.
- Recommended fix: give `ModelProber` the gateway's `limiter` and `recorder` (constructor-injected, defaults as in `Gateway`). Acquire the provider and model windows before each probe call and record a `ModelCall` with `node_key="probe.<capability>"`. Better still, build the client through the resolver path from B1c-005. Tests in `tests/llm_registry/test_probes.py`: a recording limiter sees one acquire per probe; a probe writes a `ModelCall` with cost.
- Fix size: S
- Related: B1c-005; B3f (the console probe makes real calls)

### SOLID

### B1c-004 — `OllamaProfile.reasoning_kwargs` narrows the base signature (Liskov), so any Ollama binding crashes the resolver for every node
- Severity: Medium
- Confidence: Confirmed (reproduced offline)
- Category: correctness / design
- Where: `backend/llm_registry/profiles.py:283-287` (override) against `:131` (base) and `:175` (caller `apply_reasoning`); reached from `resolver.py:156` (`_resolve_binding`) and `probes.py:190`
- Evidence: the base method is `reasoning_kwargs(self, control, effort, *, levels=(), off="")`; the Ollama override is `reasoning_kwargs(self, control, effort)`, and `apply_reasoning` calls `self.reasoning_kwargs(control, effort, levels=levels, off=off)`. Output from `B1c/ollama_apply_reasoning.out`:
  ```
  low TypeError OllamaProfile.reasoning_kwargs() got an unexpected keyword argument 'levels'
  none TypeError OllamaProfile.reasoning_kwargs() got an unexpected keyword argument 'levels'
  ```
  `RegistryResolver._resolve_binding` calls `apply_reasoning` for **every** binding (even non-reasoning models, with effort `none`). `_build` has no per-binding isolation.
- Impact: Ollama is an offered provider kind (`ProviderKind.CHOICES`, admin and console). `Provider.clean` and `NodeModelBinding.clean` both pass, so staff can save an Ollama binding. After that, every `RegistryResolver().resolve()` or `snapshot()` raises `TypeError`, so every new lesson, quiz and onboarding call fails until the binding is removed, and the probe reports a "setup" failure. Reach is limited because Ollama is not in any seed profile. The tests miss it: `test_profiles.py` calls the override directly, and no test calls `apply_reasoning` or resolves an Ollama binding.
- Recommended fix: match the base signature (`def reasoning_kwargs(self, control, effort, *, levels=(), off="")`). Better, override only `_reasoning_kwargs` and `_off_kwargs` (Template Method): `_off_kwargs` returns `{"reasoning": False}` when control is not NONE, and `_reasoning_kwargs` returns `{"reasoning": True}`. Also isolate per binding in `_build`: catch, log and skip a binding whose resolution raises, as is already done for `problems()`. Tests:
  - `tests/llm_registry/test_profiles.py`: `apply_reasoning` for every registered kind, parametrised over `ProviderProfiles().kinds()`, so a future override cannot narrow the contract.
  - `tests/llm_registry/test_resolver.py`: an Ollama provider and binding resolves with `{"reasoning": False}` at effort none.
  - Fail-without proof: the new resolver test fails on the baseline with the `TypeError` above.
- Fix size: S
- Related: design.md §1.2 (L: "A subclass that ignores an argument…"); B2c

### Duplication

### B1c-005 — Binding resolution and "is this binding usable" are re-implemented in five places, and the copies have already drifted
- Severity: Medium
- Confidence: Likely (clear from code)
- Category: design / code-quality
- Where:
  - Resolution (params precedence, reasoning, per-layer settings):
    - `resolver.py:148-182` (`RegistryResolver._resolve_binding`, the real one)
    - `probes.py:187-207` (`ModelProber._resolved`)
    - `admin.py:110-117` (`BindingInline.effective`)
    - `tests/live/test_usage_payloads.py:47-52` (by hand)
  - Usability:
    - `resolver.py:125-133` (enabled, model enabled, provider enabled, key present, `problems()`)
    - `checks.py:68-73` (`RegistryHealth._usable_bindings`: no key check per binding)
    - `admin.py:184` (`NodeConfigAdmin.health`: no provider-enabled check, no key check)
    - `console/services/routing.py:107-122` (its own copy; B1f's slice)
- Evidence of drift:
  - `ModelProber._resolved` calls `apply_reasoning(...)` without `levels=` and `off=`, so the probe at effort "none" or "low" sends different reasoning parameters from a lesson. For example, the Groq gpt-oss models (seed `reasoning_off="unsupported"`) get `{}` at "none" in the probe but `{"reasoning_effort": "low"}` in a lesson. The probe also ignores `structured_mode`/strict and the binding's timeout and `max_output_tokens`.
  - `BindingInline.effective` shows `obj.reasoning_effort or obj.node.reasoning_effort`, without the spec default, the `supports_reasoning` translation or the binding's `max_output_tokens`.
  - `NodeConfigAdmin.health` marks a node ✔ when its only usable binding is on a switched-off provider or a provider whose key is missing, while the resolver gives that node an empty chain.
- Impact: every per-layer setting added (Phase M2 added five) has to be copied into four places, and the probe and admin copies were not updated. Staff are misled: a probe passes while the lesson's call sends other parameters, or the admin shows ✔ while lessons get `AllModelsFailed("… has no models")`.
- Recommended fix:
  - Make resolution one public method: `RegistryResolver.resolve_binding(binding, *, effort: str | None = None) -> ResolvedModel`, with an override effort for probes.
  - Make usability one public method: `NodeModelBinding.unusable_reasons() -> list[str]` in `models.py`. It covers the enabled flags, `has_api_key` and `problems()`.
  - The resolver, `RegistryHealth`, the admin `health`/`effective`, `ModelProber` and `console/services/routing.py` call these two.
  - Tests, all behaviour-neutral except the probe's corrected parameters:
    - `test_probes.py`: the probe's client is built with the same reasoning kwargs as `RegistryResolver` for a model with `reasoning_levels`/`reasoning_off`.
    - `test_admin.py`: a node whose only binding's provider is disabled shows "✘ no usable model".
    - `test_checks.py`: the same predicate is used, by asserting identical results on a table of bindings.
- Fix size: M
- Related: B1c-003; B1f (console routing copy)

### Complexity

### B1c-006 — `RegistryHealth.warnings` (CC 11) and `Gateway._try_model` (CC 9, a loop doing seven jobs with a hand-adjusted counter)
- Severity: Low
- Confidence: Confirmed (ruff McCabe; radon is not available offline)
- Category: code-quality
- Where: `backend/llm_registry/checks.py:9-65`; `backend/llm_registry/gateway.py:133-208`
- Evidence: `ruff check --select C901 --config lint.mccabe.max-complexity=8` reports `warnings` 11 and `_try_model` 9. `_try_model` does breaker check, bind, rate-limit acquire, tracing, invoke, error classification and sleep, interpret and repair, and recording, through a nested `record` closure that reads the mutable `waited_ms`. The repair is implemented as `attempt -= 1` followed by `continue`.
- Impact: the LLM-01 fix (B1c-014) and the truncation rule (B1c-015) both add branches here. The counter trick already makes the log ambiguous: a repaired call writes two `ModelCall` rows with `attempt=1` (see the probe outputs).
- Recommended fix: extract a `LayerRun` object (one model of the chain) holding `attempt`, `repaired` and `waited_ms`, with methods `start()`, `invoke_once()`, `on_error(exc)`, `on_invalid(outcome)` and `on_ok(outcome)`, so `_try_model` becomes a short loop. Split `RegistryHealth.warnings` into one small method per warning id that builds from a single pass's tallies. Do it as a refactor commit with `test_gateway*.py` and `test_checks.py` unchanged and green.
- Fix size: M
- Related: B1c-014

### Errors

### B1c-007 — Error classification is duck-typed on attribute names; the Gemini client drops the status, so a spent daily quota is retried, `Retry-After` is lost and the breaker never trips for Gemini
- Severity: Medium
- Confidence: Confirmed (offline, with the installed exception classes)
- Category: correctness / design
- Where: `backend/llm_registry/retry.py:34-73` (`is_retryable`, `_status_code`, `_retry_after`); `backend/llm_registry/breaker.py:24-25` (reuses the policy's private `_status_code`); installed `langchain_google_genai/chat_models.py:282-327` (`_handle_client_error`)
- Evidence: `langchain-google-genai` 4.4.0 re-raises every client error as a message-only exception: `raise GoogleRateLimitError(msg) from e` (`GoogleAuthenticationError` and `GoogleInvalidRequestError` likewise). These have no `status_code`, `code` or `response`; the real `ClientError` is only on `__cause__`. Output from `B1c/classify_probe.out`, using real exception instances:
  ```
  gemini 429 daily quota (GoogleRateLimitError)  status=None  retryable=True   breaker_counts=False
  gemini 401 (GoogleAuthenticationError)         status=None  retryable=False  breaker_counts=False
  groq 429 daily quota                           status=429   retryable=False  breaker_counts=False
  groq 401                                       status=401   retryable=False  breaker_counts=True
  ```
  The daily-quota rule (`_quota_spent`, which names Gemini's "...PerDay..." wording in its docstring) runs only when a status was found. For Gemini it never runs, and the class name "RateLimit" makes the error retryable.
- Impact:
  - On every Gemini layer (most of the default profile's heavy nodes), a spent daily quota is retried `max_retries` (seed 2) times with backoff before the fallback. That adds 2 more 429 round trips and about 1.5–3 s per call per node.
  - Gemini's retry hint is never honoured.
  - `ProviderBreaker` can never open for Gemini.
  - The policy also ignores the `is_retryable` attribute that `langchain_core.exceptions.ModelError` (the base of these classes) now provides.
  - Every new SDK needs its error shape guessed again.
- Recommended fix: make classification a Strategy owned by the provider profile.
  - Add `ProviderProfile.failure_of(exc) -> CallFailure`, a frozen dataclass with:
    - `kind`: `transient | quota | refused | invalid_output | truncated | fatal`;
    - `status: int | None`;
    - `retry_after_s: float | None`;
    - `provider_text: str` (redacted);
    - `failed_generation: str | None`.
  - A default implementation walks the `__cause__`/`__context__` chain and reads `status_code`/`code`/`response`. It honours `ModelError.is_retryable`, keeps today's name markers as the last resort, and recognises the daily-quota wording.
  - `GoogleGenAIProfile` reads the cause's `code` and `details` (`RetryInfo`, `quotaId`). `GroqProfile` reads `body["error"]["code"]` and `failed_generation`, which B1c-014 needs.
  - `ExponentialBackoffPolicy` and `ProviderBreaker` take a `CallFailure` instead of poking at exceptions, which removes the breaker's call into `ExponentialBackoffPolicy._status_code`.
  - Tests: a new `tests/llm_registry/test_failure_classification.py`, table-driven over *real* exception instances built offline (`groq.RateLimitError`/`BadRequestError`/`AuthenticationError` with an `httpx.Response`; `google.genai.errors.ClientError(429/401/400)` passed through `langchain_google_genai.chat_models._handle_client_error`; `openai.RateLimitError`; `pydantic.ValidationError` from `openai`'s parse). The scratch `B1c/classify_probe.py` is the recipe.
  - Fail-without proof: the Gemini daily-quota and breaker rows fail on the baseline.
- Fix size: M
- Related: LLM-02; B1c-014, B1c-018; B2c (behaviour)

### B1c-008 — Raw provider error text is the `reason` of learner-facing progress events; error text formatting is inconsistent
- Severity: Low
- Confidence: Likely
- Category: design (security exposure for B3g/F3 to judge)
- Where: `backend/llm_registry/gateway.py:124-127` (the `fallback_model` reason is `REDACTOR.redact(call.errors[-1])`, i.e. `"{label}: {Type}: {provider message}"`); `lessons/events.py:73-75` forwards `reason` into the SSE `RunEvent("model", …)`; `gateway.py:156` records `str(exc)` and `:181` records `repr(exc)`
- Evidence: `call.errors.append(f"{model.label}: {type(exc).__name__}: {exc}")` becomes the event's `reason`. Redaction masks only key-shaped strings.
- Impact: provider messages reach the learner's browser stream. These can include the model's own failed output (Groq's `failed_generation`), quota ids, request ids, `base_url` hosts (`fake-llm.lan`, a vLLM host) and model ids. That breaks the CLAUDE.md copy rule if ever rendered, and it is an information leak for B3g. Mixing `str`/`repr` makes `ModelCall.error` harder to search.
- Recommended fix: once B1c-007 exists, emit `reason=failure.kind` (a stable code) and keep the full redacted text only in `ModelCall.error` and `AllModelsFailed.errors` (staff-facing). Use one formatter `CallFailure.describe()` everywhere. Test in `test_redaction.py`/`test_gateway.py` that the event reason is one of the codes and never holds provider text.
- Fix size: S
- Related: B1c-007; B3g, F3

### Data and transactions

### B1c-009 — `ModelPrice` "no overlap" lives only in `clean()`, and `in_effect` would pick a NULL-start row first on Postgres
- Severity: Info
- Confidence: Likely
- Category: design
- Where: `backend/llm_registry/models.py:203-211` (`order_by("-valid_from").first()`), `:264-278` (`clean`)
- Evidence: there is no database constraint on overlapping windows, and Postgres sorts NULLs first in DESC. Today the only writer is `PriceBook.fill`, which calls `full_clean`. `ModelPrice` is not in the admin and the console only reads it (grep). So an overlap needs a shell or bulk write.
- Impact: none today. Once staff-added dated rows land (Phase M open item), a writer that skips `full_clean` could create an overlap. A promo's open-start row would then keep winning after the price change, so costs would be wrong without any error.
- Recommended fix: when the staff price editor is built, add an `ExclusionConstraint` (btree_gist, `daterange(valid_from, valid_until, '[]')` with `&&`), or at least `order_by(F("valid_from").desc(nulls_last=True))`. Add a test that two overlapping rows created without `clean` are refused.
- Fix size: S
- Related: LLM-06; product brief §7 Phase M

### B1c-010 — `UsageReport` runs 2 queries per group and loads every successful latency into Python
- Severity: Low
- Confidence: Likely
- Category: performance
- Where: `backend/llm_registry/usage.py:63-92` (`_grouped`, `_usage`)
- Evidence: for each distinct node (19) and model there is one `aggregate()` plus `values_list("latency_ms")` of all OK rows, sorted in Python. The "all" window is unbounded. It also sums the legacy `cost` column (B1c-025).
- Impact: the admin usage page (`/admin/llm_registry/modelcall/usage/`) slows linearly with the log, about 50 queries and a full-column read on "Everything". It is admin-only; the console has its own usage service (B1f).
- Recommended fix: one grouped query per table: `.values(*fields).annotate(n=Count, ok=…, …)`, with the p95 from Postgres `percentile_disc(0.95) WITHIN GROUP` (a `Func`) or a bounded sample. Sum `cost_usd`. Keep `test_usage.py` unchanged (its nearest-rank cases pin the semantics: `percentile_disc` matches nearest rank).
- Fix size: S
- Related: B1c-025

### B1c-011 — `RegistrySerializer.export` throws away its prefetch (N+1), and prices are not part of the "copy between machines" format
- Severity: Low
- Confidence: Likely
- Category: performance / design
- Where: `backend/llm_registry/serialization.py:31-60`
- Evidence: `NodeConfig.objects.prefetch_related("bindings")` is followed per node by `n.bindings.select_related("model__provider").order_by("priority")`, a new query per node. `ModelPrice` rows are not exported or imported, though the module docstring says "so a tuned setup can be copied between machines".
- Impact: about 20 extra queries per export (small). A registry copied to another machine keeps its models but loses staff-set prices until `seed_registry --prices` runs; an admin-set price never travels.
- Recommended fix: use `Prefetch("bindings", queryset=NodeModelBinding.objects.select_related("model__provider").order_by("priority"))` and iterate `n.bindings.all()`. Add `prices` to the format (bump `FORMAT_VERSION` to 2, still reading 1). Extend `test_serialization.py::test_export_then_import_round_trips` to include a price row, plus a query-count assertion (`django_assert_max_num_queries`).
- Fix size: S

### B1c-012 — `ModelCall` migrations used blocking patterns (non-concurrent index, whole-table update)
- Severity: Info
- Confidence: Likely
- Category: deploy
- Where: `backend/llm_registry/migrations/0003_probe_results_rate_limit_wait_indexes.py:40-51` (`AddIndex`); `0008_copy_cost_to_cost_usd.py` (one `UPDATE … SET cost_usd = cost` over the table)
- Impact: both are already applied. `ModelCall` is the hottest append table, written on every model attempt. The same patterns in a future migration on a production-sized log would block the recorder's inserts for the index build or update.
- Recommended fix: for future `ModelCall` migrations, use `AddIndexConcurrently` with `atomic = False`, and batched `RunPython` updates. Note this convention in `docs/architecture/data-model.md`.
- Fix size: S

### Celery

### B1c-013 — Rate-limit waits and backoff are in-process sleeps inside the Celery worker
- Severity: Info
- Confidence: Likely
- Category: design / performance
- Where: `backend/llm_registry/ratelimit.py:44-50` (up to `MAX_WAIT_S` 120 s per attempt); `gateway.py:187` (backoff up to 30 s)
- Impact: with `--concurrency 4` (2 on the audit stack), a few lessons queued behind Gemini's seeded rpm 10 occupy every worker slot while sleeping, so unrelated runs (another learner's Quick check) wait. Lock refresh is per stream chunk (`lessons/runner.py:197`), so this is not a correctness issue. This slice has no Celery tasks of its own.
- Recommended fix: none needed before launch. If load grows, route heavy-node runs to their own queue, or have `CacheWindowRateLimiter` raise a "retry at T" that the runner turns into a Celery `countdown` instead of sleeping.
- Fix size: L

### LLM layer

### B1c-014 — LLM-01: the in-place repair runs only when the client *returns* its parse failure; on the paths that raise (OpenAI-compatible and OpenAI clients, Groq server-side rejection) the layer is lost without a repair
- Severity: **Medium — pending measurement** (L1a measures on the real Groq adapter, L1b on google_genai; the final severity comes from those measurements)
- Confidence: Confirmed for the mechanism, offline through the real clients. How often Groq sends `json_validate_failed` for gpt-oss in strict mode is unmeasured.
- Category: spec-mismatch / design
- Where:
  - `backend/llm_registry/gateway.py:176-201` (`_try_model`: the `except` branch at `:177` versus `interpret` at `:190`)
  - `backend/llm_registry/outputs.py:55-83` (`StructuredOutputAdapter`, whose docstring reads "a parse failure comes back as data instead of an exception")
  - Docs: the gateway module docstring line 5; `docs/architecture/model-registry.md:187` ("With `include_raw=True`, a parse failure returns the raw text and the error instead of raising"); `lesson-graph.md:513` (Retry table); `docs/process/testing.md` §6.1c (which describes today's defect as behaviour)
  - Test pinning the defect: `tests/e2e/test_fake_llm_failure_modes.py:65-91` (`TestInvalidJson`: `assert statuses() == ["fatal_error"]  # no second try on this client path`)
- Root cause: the gateway has two channels. A *returned* reply goes to `adapter.interpret` (which can ask for a repair); a *raised* exception goes to `RetryPolicy` (transient or fatal, never a repair). Each LangChain integration decides on its own which channel a parse failure takes. `with_structured_output(include_raw=True)` only wraps the **parser step** (`RunnableMap(raw=llm) | parser.with_fallbacks(..., exception_key="parsing_error")`). A failure raised **inside the chat model's `_generate`** escapes it. Read from the installed packages (read-only):

  | Provider kind (client) | Where a reply is parsed for `json_schema` + Pydantic schema | Invalid 200 reply (prose / wrong shape / truncated) | Server-side schema rejection | Proof |
  |---|---|---|---|---|
  | `openai_compatible` (`ChatOpenAI`, Chat Completions; the fake LLM, OpenRouter, vLLM) | inside `_generate`: `root_client.chat.completions.with_raw_response.parse(...)` → `raw_response.parse()` → openai SDK `model_validate_json` (`langchain_openai/chat_models/base.py:1939-1944`; `openai/lib/_parsing/_completions.py:253-255`) | **raises `pydantic.ValidationError`** (langchain attaches `e.response`, status 200) → `is_retryable` False → `fatal_error`, next layer, **no repair**, for all three shapes | n/a | Confirmed: `B1c/openai_compat_probe.out` (A, C, D all `FATAL_ERROR`, 1 HTTP call) and the e2e test |
  | `openai` (`ChatOpenAI`, Responses API, `use_responses_api=True`) | `responses.with_raw_response.parse` and `_construct_lc_result_from_responses_api` (`schema(**parsed_dict)`; only `JSONDecodeError` is caught, base.py:5309-5317) | **raises** on a wrong shape (likely the same as above); `LengthFinishReasonError` on truncation | n/a | Likely (code read; no OpenAI key; but the roadmap plans OpenAI L4 layers before launch) |
  | `groq` (`ChatGroq`) | in the chain: `PydanticOutputParser` after `client.create` (`langchain_groq/chat_models.py:1244-1285`) | returned as `parsing_error` data → **repair works** (2 HTTP calls, `invalid_output` then `ok`) | Groq answers `400` with `error.code = "json_validate_failed"` and `failed_generation` (the SDK models these fields: `groq/types/shared/error_object.py:24-45`) → `groq.BadRequestError` → `fatal_error`, **no repair**, and the failed text is discarded | Confirmed: `B1c/groq_repair_probe.out` (C, D repaired; B `FATAL_ERROR`, 1 call). Whether gpt-oss in strict mode triggers B in practice: **L1a** |
  | `google_genai` (`ChatGoogleGenerativeAI`) | in the chain: `PydanticOutputParser` (`langchain_google_genai/chat_models.py:4497-4563`) | returned as data → **repair works** | not observed in this client's code | Confirmed: `B1c/gemini_repair_probe.out` (C, D repaired). Real-model frequency: **L1b** |
  | any kind with `function_calling` or `json_mode` ("off") | in the chain (`PydanticToolsParser` / `PydanticOutputParser`) | returned as data → repair works | n/a | code read |

  The repair also needs the bad text (the `AIMessage` appended by `repair_messages`). On the raise paths that text is either on the exception (`failed_generation`) or not available at all (the openai SDK's `ValidationError`, where only the error locations survive).
- Impact:
  - On a raise path, one invalid reply burns the whole layer: the cost, a quota slot, and the layer's remaining transport retries. A one-layer chain, or the last layer, then ends in `AllModelsFailed`: the node fails, the run fails, credits are returned, and the learner must Retry. With the free-tier quotas this can fail a Quick check (product brief early warning 1).
  - On the raise path the `ModelCall` row has **no tokens and no cost** (`record(..., error=repr(exc))` without `message`). Invalid replies the provider billed are therefore missing from usage and from `audit_spend`, which contradicts LLM-06 ("an invalid-output reply is billed").
  - Affected today: every mock or audit stack (the fake is `openai_compatible`), any OpenRouter or vLLM binding, and the planned OpenAI layers. On the default profile's Groq layers only the server-side rejection is affected. Gemini is not affected.
- Recommended fix. The repair belongs in **one place, the structured adapter**, independent of the provider. The provider-specific part (how *this* vendor says "your output failed my schema") belongs in the **provider profile** (Strategy), per the design's split.
  1. **Make the adapter own validation (durable fix).**
     - `StructuredOutputAdapter.bind` passes the **JSON schema dict** instead of the Pydantic class. That dict is `StrictSchemas.for_kind(kind).prepare(schema)` when strict, else `schema.model_json_schema()`, which gives `prepare` its production use (see B1c-016).
     - Every client then returns text and the chain's `JsonOutputParser` result (a dict). `langchain-openai` takes the dict `response_format` without the SDK's Pydantic parse, so nothing raises.
     - `interpret` then runs `schema.model_validate(parsed)` and turns a `ValidationError` into `Outcome(ok=False, problem=…)`. Every kind takes the same data path.
     - Verify on the wire with `httpx.MockTransport` that the request's `response_format` and `strict` are unchanged for Groq and OpenAI.
  2. **Provider-side rejection becomes an Outcome.**
     - Add `OutputAdapter.outcome_of_error(exc, profile) -> Outcome | None`. For the structured mode it asks `profile.failure_of(exc)` (B1c-007).
     - `GroqProfile` maps `400` with `code == "json_validate_failed"` to `kind="invalid_output"` and carries `failed_generation` as the reply text.
     - As a safety net, the default profile maps `pydantic.ValidationError`, `json.JSONDecodeError` and `OutputParserException` raised by the runnable to `invalid_output` (no text).
     - In `_try_model`'s `except` branch, call `outcome_of_error` first. If it returns an Outcome, take the same `_on_invalid` path as a returned invalid reply: record `INVALID_OUTPUT`, repair once, then the next layer.
  3. **Record the repair round distinctly.** Use a new status or an `attempt` that increments, instead of `attempt -= 1`, so the log shows "1 invalid, 1 repair". The raise path records the tokens when the exception carries a response with usage (Groq's error body does not; record `null` and say so).
  4. **Docs in the same change:** the gateway docstring, `model-registry.md` "Structured output", `testing.md` §6.1c (the defect sentence), and design.md §4.4 (`outcome_of_error`, `CallFailure`).
  - Minimal alternative, if (1) is too large before launch: do (2) only, with the safety net, so every structured raise of a parse error is repaired once. The repair prompt then carries the parse error but, for the openai SDK path, not the bad text.
- Tests to add:
  - New `tests/llm_registry/test_gateway_parse_failures.py`: table-driven over `openai_compatible` (`ChatOpenAI`), `groq` (`ChatGroq`) and `google_genai` (`ChatGoogleGenerativeAI`). Use **real clients** over `httpx.MockTransport` (`http_client=` for OpenAI and Groq, `client_args={"transport": …}` for Gemini), injected through the gateway's `chat_factory`; the scratch probes are working recipes. Cases:
    - prose reply;
    - JSON of the wrong shape;
    - Groq `400 json_validate_failed` with `failed_generation`.

    For each case assert:
    - two HTTP calls on the **same** layer;
    - the second request's last user message contains "did not match the required schema" and the parse error, and the bad text where it is known;
    - statuses are `["invalid_output", <repair>, "ok"]`;
    - a second invalid reply moves to the next layer.
  - Change `tests/e2e/test_fake_llm_failure_modes.py::TestInvalidJson`:
    - with `times=-1` and one model, expect two `invalid_output` rows, then `AllModelsFailed`;
    - with `times=1`, the same model answers after the repair (no fallback).

    This is a behaviour change that the docs already require, so it is not a refactor commit.
  - Fake server: add failure modes `schema_rejected` (Groq-shaped 400 with `failed_generation`) and `truncated` (200, `finish_reason: "length"`, for B1c-015). Register them in `FAILURES` and extend `test_every_failure_mode_has_a_test_here`.
  - Fail-without proof (throwaway worktree): on the baseline, the `openai_compatible` rows and the Groq-400 row fail (`fatal_error`, one HTTP call); the Groq and Gemini 200 rows already pass.
- Fix size: M (minimal) / L (durable)
- Related: LLM-01 (SETTLED 2026-11-21), LLM-06; B1c-007, 015, 016, 018; L1a/L1b (measure: on Groq, count `ModelCall` rows with status `fatal_error` and "json_validate_failed" in `error`; on both, the share of `invalid_output` rows answered by the repair); B2c

### B1c-015 — A reply cut off at the output cap is accepted as valid on Groq and Gemini (partial-JSON parsing, `finish_reason` never read)
- Severity: Medium
- Confidence: Confirmed for the mechanism (offline). Real-world frequency is Likely to be non-zero on the capped Groq layers; L1 to measure.
- Category: llm-quality / correctness
- Where: `backend/llm_registry/outputs.py:68-73` (`StructuredOutputAdapter.interpret`); installed `langchain_core/utils/json.py:142-170` (`parse_json_markdown(..., parser=parse_partial_json)` is the default, used by `PydanticOutputParser`); no `finish_reason`/`MAX_TOKENS` read anywhere in `backend/` (grep)
- Evidence: `B1c/groq_repair_probe.out` A (`'{"value": 7'`, a truncated reply) gives `logged [(1, OK)]`, `result Answer(value=7)`. `B1c/gemini_repair_probe.out` A gives the same for a reply with `finishReason: "MAX_TOKENS"`. The parser closes the open brackets and strings, and Pydantic accepts the object when the required fields made it in.
- Impact: the seed caps Groq layers at 3,400–5,700 output tokens **including reasoning** (`seed.py:_request_cap`), and gpt-oss reasons before answering, so cuts are plausible. A cut that happens after the required keys yields:
  - shortened lists (`prerequisites.plan` passes with fewer items, a `QuestionBatch` with fewer questions fails only if its validator counts);
  - text fields cut mid-sentence (`learner.assess.author_notes`, `test.grade` feedback, explanations), which no validator detects;
  - a call logged as `ok`, billed, and shown to the learner.

  On the openai SDK path a cut raises `LengthFinishReasonError`, which today is "fatal → next layer": correct by accident, with no log reason.
- Recommended fix: add `ProviderProfile.truncated(message) -> bool`, reading `response_metadata["finish_reason"] == "length"` (OpenAI, Groq) or `"MAX_TOKENS"` (Gemini). In `StructuredOutputAdapter.interpret` (and for text mode, which feeds the sandbox), return `Outcome(ok=False, problem="the reply was cut off at the output limit", repairable=False)`. The gateway skips the in-place repair, since the same cap would cut it again, and goes to the next layer. Log status `invalid_output` with that problem so staff can raise the cap. Tests in `test_gateway_parse_failures.py`: Groq `finish_reason: "length"` and Gemini `MAX_TOKENS` are rejected without repair and go to the next layer. The fake's `truncated` mode (B1c-014) gives mock mode the same path. Fail-without: both rows pass as `ok` on the baseline.
- Fix size: S
- Related: B1c-014; L1 (measure: rows where `output_tokens` is within 2% of the layer's `max_output_tokens`); model-strategy §3.2 (Groq request cap)

### B1c-016 — `StrictSchema.prepare` and Anthropic's strict rules never run in production
- Severity: Low
- Confidence: Likely (grep: no caller of `.prepare(` outside tests)
- Category: dead-code
- Where: `backend/llm_registry/strict_schema.py:108-115` (`prepare`), `:130-134` (`ANTHROPIC` rules); `gateway.py:210-217` (`_strict` returns early because `AnthropicProfile.supports_strict` is False)
- Impact: design.md §4.4a presents `prepare` as "the JSON schema to send", but the wire schema is built by LangChain from the Pydantic class, so `additionalProperties: false` and the numeric-constraint stripping are never applied by us. `NoNumericConstraints` and `NoRecursion` are tested and documented but unreachable. That is code to maintain, and readers are misled about what reaches the provider.
- Recommended fix: either wire `prepare` into `StructuredOutputAdapter.bind` (B1c-014 option 1, the preferred route) or delete `prepare`, `fix()` and the Anthropic rules with their tests (`test_strict_schema.py` cases 3–5) and update §4.4a.
- Fix size: S
- Related: B1c-014

### B1c-017 — `fall_through_on` is editable in the console and the admin data model but does nothing (decision to revisit)
- Severity: Info — decision to revisit
- Confidence: Confirmed (grep: resolved into the snapshot, never read by the gateway)
- Category: design / ux
- Where: `backend/llm_registry/models.py:344-348`, `resolver.py:181`; console routing serializers/services; documented in `docs/architecture/model-registry.md:117` ("Stored and validated; today every failure falls through")
- Impact: documented, so not a bug. But it is the same class of problem as PR-19 and SK-01, which the user settled as "a staff edit that does nothing": a routing setting a staff member can change with no effect.
- Recommended fix: label it in the console as "not used yet" or hide it until it is implemented. When implemented, map each event to the `CallFailure.kind` values from B1c-007, so `fall_through_on` becomes a per-layer filter in `_try_model`.
- Related: PR-19, SK-01 (settled pattern); B1c-007

### Tests

### B1c-018 — The gateway's failure tests use fakes that cannot express the real clients' failure contracts, and the one real-client test pins the LLM-01 defect as expected
- Severity: Medium
- Confidence: Confirmed
- Category: test-gap
- Where: `tests/llm_registry/conftest.py:107-133` (`FakeChat`); `test_gateway.py`, `test_gateway_strategy.py`, `test_retry.py`, `test_breaker.py`, `test_tracing.py`, `test_redaction.py` (exception doubles `class RateLimited(Exception): status_code = 429` and similar); `tests/e2e/test_fake_llm_failure_modes.py:65-72`
- Evidence: `FakeChat.with_structured_output` returns `self`, and the scripted items are already in the `{"raw","parsed","parsing_error"}` shape. So the unit tests never exercise LangChain's `include_raw` wiring, where a raise escapes. Every error double is a bare class with a `status_code` class attribute, which no real SDK uses for Gemini. The only test with a real client asserts the defect: `assert statuses() == ["fatal_error"]  # no second try on this client path`.
- Impact: two Medium defects (B1c-014 on the raise paths, B1c-007 on Gemini) pass a suite of over 100 gateway, retry and breaker tests. The fakes do not honour the port's contract (design §1.2 L: "Implementations honour the port's contract, including errors"). This is a property of the test doubles, which the testing contract (testing.md §4) asks to be faithful.
- Recommended fix:
  - Add contract tests that use the real clients over `httpx.MockTransport` (B1c-014 tests) and real exception instances (B1c-007 tests).
  - Add a small "fake conformance" table in `tests/llm_registry/test_fake_conformance.py`. For each failure scenario, record what the real client does over MockTransport (returns `parsing_error`, or raises type X with status Y) and assert that the `FakeChat` script used in `test_gateway.py` produces the same gateway outcome.
  - Replace the ad-hoc `status_code` exception classes with fixtures that build real SDK errors.
  - Rewrite `TestInvalidJson` to the settled behaviour (B1c-014).
- Fix size: M
- Related: B1c-007, B1c-014; testing.md §4; `docs/process/test-audit.md` (not repeated here: it does not cover these failure contracts)

### B1c-019 — Weak or tautological assertions in the registry and fake-LLM tests
- Severity: Low
- Confidence: Confirmed
- Category: test-gap
- Where:
  - `tests/llm_registry/test_gateway.py:177-183` (`test_missing_parsed_output_counts_as_invalid`): asserts only `result.attempts == 1`, not that a repair prompt was sent or the statuses `invalid_output`, `ok`
  - `test_model_strategy_fields.py:57`: `"weather" in msgs or "fall_through_on" in msgs` passes on any message naming the field
  - `test_admin.py:34`: `"✘" in html or "✔" in html` passes whatever the health is
  - `test_costing.py:136-139` (`test_the_setting_is_a_positive_number`): asserts a settings value is above 0, with an unused `settings` fixture
  - `test_models.py:96`: asserts `os.environ[...] == "k"`, which tests `monkeypatch`
  - `tests/e2e/test_fake_llm_coverage.py:50-51`: `assert SERVED_ANOTHER_WAY[key]` checks a non-empty string literal, not that the fake serves the node
  - `test_fake_llm_failure_modes.py:110`: `len(logged) >= 2` where the binding's `max_retries=1` makes exactly 2 knowable
- Impact: these tests cannot fail for the regressions their names promise (for example, a repair dropped for "no structured output").
- Recommended fix: assert the exact statuses and the repair prompt; match the exact message; assert the specific mark for a seeded healthy node and for an unhealthy one; delete the two tautologies, or replace the coverage one by actually calling the fake for `study.generate` and `media.search`. Update the use-case headers.
- Fix size: S

### B1c-020 — Duplicated test helpers, and a module-global monkeypatch where an injection seam belongs
- Severity: Low
- Confidence: Confirmed
- Category: code-quality (tests)
- Where:
  - `tests/e2e/test_fake_llm_gateway.py:106-123` (`bind_fake`) duplicates `tests/support/fake_llm.py:FakeLLMBinding.bind` line for line
  - `NoRateLimit`/`NoLimit` is defined in `test_gateway.py`, `test_gateway_strategy.py`, `test_tracing.py` and `test_redaction.py`
  - `RateLimited`/`Unauthorized` doubles appear in 4 files, and `Answer` plus `ok()`/`reply()` builders in 5
  - `tests/llm_registry/management/commands/test_probe_models.py:57,69` does `monkeypatch.setattr("llm_registry.providers.CHAT_MODEL_FACTORY", …)` because `probe_models` reads the module global (`probe_models.py:34,70`)
- Impact: the helpers drift (a fixed `FakeLLMBinding` does not fix `bind_fake`). CLAUDE.md asks for injected fakes over patching.
- Recommended fix: serve `no_limit`, `refusal(status)` and `structured_ok(value)` as fixtures from `tests/llm_registry/conftest.py` (built on real SDK errors, see B1c-018), and use `FakeLLMBinding` in `test_fake_llm_gateway.py`. Give the command a class attribute `chat_factory = None` that falls back to the default, set by the test.
- Fix size: S

### Hygiene

### B1c-021 — Outdated docs and diagrams for this slice
- Severity: Low
- Confidence: Confirmed
- Category: spec-mismatch (docs)
- Where:
  - `docs/architecture/design.md` §4.4 class diagram:
    - `GatewayResult` lists `raw` and `attempt`; the code has `message`, `attempts` and `call_id`;
    - `ModelCallRecorder +cost(model, input_tokens, output_tokens)$` no longer exists (it is now `CallCosts`);
    - `LLMGateway.invoke` lacks `quiz_id`;
    - `Gateway`'s breaker, tracing and profiles collaborators are missing.
  - `docs/architecture/model-registry.md`:
    - :187 claims the `include_raw` behaviour LLM-01 disproves for the raise paths;
    - :234 lists `temperature, top_p, top_k` as allowed for Anthropic, but the code allows only `max_tokens, stop` (`profiles.py:228`);
    - :243-251 shows an old `ResolvedModel` (`limits: dict`).
  - `docs/process/testing.md` §6.1c describes the LLM-01 defect as behaviour.
  - `tests/live/conftest.py:24` says "Gemini, with Groq Llama as fallback"; Llama was retired in `0009`.
  - `llm_registry/tracing.py:56` defaults the LangSmith project to `"lesson-crafter"` (the old name, in a value sent to an external service).
- Impact: readers trust stale contracts. The Anthropic table would make an admin set parameters the code refuses.
- Recommended fix: update each in the change that fixes B1c-014, and in a `docs:` commit for the rest. Make the LangSmith default `"socra"` (and change `.env.example:242`).
- Fix size: S
- Related: the audit-wide "outdated docs" Low (Checkpoint 2); B1c-014

### B1c-022 — Module-level functions holding logic, not listed in the refactor backlog
- Severity: Low
- Confidence: Confirmed
- Category: code-quality
- Where: `llm_registry/models.py:15` (`price_field`), `prices.py:49,71` (`entry`, `flash`), `seed.py:205,210` (`_own_effort`, `_raised`), `resolver.py:185` (`_float`), `graph/schemas/nullable.py:16` (`none`)
- Impact: small, but CLAUDE.md and design §1.1 forbid new module-level logic, and the backlog (design.md, Refactor backlog) does not list these, so they will multiply.
- Recommended fix: make them static methods of their owners (`PriceBook.entry`, `PriceBook.flash`, `DefaultRegistry._raised`, `ModelPrice.price_field` as a class-level factory, `ResolvedModel.price_of`), or add them to the backlog row. Behaviour-neutral, tests unchanged.
- Fix size: S

### B1c-023 — Environment variables are read four different ways
- Severity: Low
- Confidence: Confirmed
- Category: design
- Where: `os.environ` read directly, with no injection seam, in:
  - `models.py:78` (`Provider.has_api_key`, called by the resolver, checks, admin and console);
  - `checks.py:121,172` (`FakeLLMSafety`, `TracingHealth`);
  - `tracing.py:56` (`LANGSMITH_PROJECT`, a variable that is not in settings).

  By contrast, `providers.py:33` and `redaction.py:37` take an injectable `environ`.
- Impact: this is the cause of product brief early warning 8 (27 tests that depended on the machine's keys). The autouse key fixture in `tests/llm_registry/conftest.py:25-29` is the workaround. CLAUDE.md: "Every … key … comes from the environment, through the single root `.env`" (via settings).
- Recommended fix: add one `KeyPresence` port (`has(name) -> bool`), defaulting to `os.environ`, injected into `RegistryResolver`, `RegistryHealth`, `FakeLLMSafety` and the console. `Provider.has_api_key` delegates to it. Read `LANGSMITH_PROJECT` through `settings` (`env("LANGSMITH_PROJECT", default="socra")`).
- Fix size: S
- Related: early warning 8; B2e (CI-like environment run)

### B1c-024 — Lint and typing summary
- Severity: Low
- Confidence: Confirmed
- Category: code-quality
- Where: the slice's source (`llm_registry/**`, `graph/context.py`, `graph/schemas/nullable.py`)
- Evidence:
  - `ruff check` with the project rules (E, F, I, UP, B, DJ) over the slice and its tests: **All checks passed**.
  - With extra rules (`B1c/ruff_extra_rules.txt`): ANN001 **96**, ANN201 **39**, ANN204 33, ANN202 5, TRY003 18, BLE001 **6** (all intentional and commented: bind failure, attempt failure, probe, probe setup, tracing, `probe_models`), C901 1.
  - mypy is not configured (no `[tool.mypy]`, no django-stubs), so it was not run.
  - The untyped public port signatures are the ones that matter: `OutputAdapter.bind(chat, …, schema, tools)` and `interpret(reply)`, `ModelCallRecorder.record(lesson_id, run_id, message)`, and `ProviderBreaker(cache)` / `CacheWindowRateLimiter(cache)`.
- Impact: the LLM-01 fix changes exactly these signatures (`interpret`, a new `outcome_of_error`), and types would have shown the two channels.
- Recommended fix: type the `outputs.py`, `gateway.py`, `recorder.py` and `breaker.py` public signatures (`Runnable`, `BaseChatModel`, `type[BaseModel] | None`, `Sequence[BaseTool] | None`, a `CacheLike` Protocol). Optionally enable ruff `ANN` for `llm_registry/` only. Reproduce with `ruff check --select ANN001,ANN201,ANN202,ANN204,BLE001,C901 --statistics llm_registry`.
- Fix size: S

### B1c-025 — Two cost columns, with readers split between them
- Severity: Info
- Confidence: Confirmed
- Category: code-quality
- Where:
  - The recorder writes both `cost` and `cost_usd` (`recorder.py:75-76`).
  - `cost` is read by `usage.py:78`, the admin list (`admin.py:195`) and `tests/live/golden.py:300,305` (`CostChecks`).
  - `cost_usd` is read by `CostReport` (`golden.py:343`) and `audit_spend` (B1e).
- Impact: none today (the figures are equal). The roadmap (Phase M) plans to remove the legacy columns, and every `cost` reader must move first, or the admin page and the live budget check silently read 0.
- Recommended fix: move `UsageReport`, `ModelCallAdmin.list_display` and `CostChecks` to `cost_usd` now, then drop `cost` in the Phase M change (and B1c-002 first).
- Related: product brief §7 (remove legacy cost columns), B1c-002

### B1c-026 — The breaker's refusal count is a non-atomic read-modify-write
- Severity: Info
- Confidence: Likely
- Category: design
- Where: `backend/llm_registry/breaker.py:27-32`
- Impact: two workers refused at once can both write `count=1`, which only delays opening by one refusal. Harmless, but `cache.add` plus `cache.incr` (as `CacheWindowRateLimiter` already does) is the same amount of code.
- Recommended fix: `add(key, 0, cooldown)` then `incr`, and test with the existing `FakeTtlCache` extended with `incr`.
- Fix size: S

### B1c-027 — The admin forms omit the Phase M strategy fields
- Severity: Info
- Confidence: Confirmed
- Category: ux (staff)
- Where: `llm_registry/admin.py:57-73` (`LLMModelAdmin.fieldsets` lacks `tier`, `status`, `shutdown_on`, `reasoning_levels`, `reasoning_off`, `strict_structured`, `max_request_tokens`, `min_cache_tokens`); `:98-107` (`BindingInline.fields` lacks `max_output_tokens`, `timeout_s`, `structured_mode`, `fall_through_on`)
- Impact: not destructive (fields not on the form are kept on save), but model-registry.md §Admin still presents the admin as a way to tune the registry, and the settings that decide Groq's request cap and strict mode are invisible there. The console is the real editor.
- Recommended fix: add the fields, or say in model-registry.md that the console is the editor for strategy settings.

---

## What's good (keep these)

- **Gateway as Facade with injected collaborators** (factory, limiter, retry policy, recorder, adapters, tracing, breaker, profiles), each a small port with a production default. The offline proofs in this report were possible only because of this.
- **Strategy plus registry everywhere a variant exists:** `OutputAdapters`, `ProviderProfiles` (no `if kind ==` in the gateway), `StrictSchemas.RULES`, `TracingProviders`, `CapabilityProbe`s and the fake's `FailureModes`.
- **Snapshots as Memento:** `RegistrySnapshot` frozen per lesson, `ResolvedModel` and `ResolvedNode` frozen dataclasses, and a cache-aside resolver invalidated by thin signal receivers.
- **Secrets never stored or shown:** `Redactor` (env values plus key patterns) is applied to `ModelCall.error`, `AllModelsFailed`, events, probe results and refused outputs. Only env variable *names* live in the registry. `FakeLLMSafety` refuses the fake outside DEBUG.
- **Money arithmetic in Decimal from text** (`PriceBook.entry` takes strings, `CallPricer`, quantised to the column, `Rupees` with `ROUND_HALF_UP`), dated `ModelPrice` windows with sources, and "never guess a price" (`FillReport.unpriced`).
- **"Logging must never break a run":** the recorder and `RejectedOutputs` catch, log and return None/False, and the tests prove it.
- **The resolver skips the layers that can only fail** (no key, `max_request_tokens`) at resolve time, not per call.
- **The fake LLM server and `FailurePlan`:** real gateway, real client and real validators over loopback, with failure injection as data.
- Test headers with use-case lists are kept consistently; the provider factory tests build every real client offline.

## Coverage ledger

| Unit | Status |
|---|---|
| `backend/llm_registry/gateway.py` | reviewed |
| `backend/llm_registry/outputs.py` | reviewed |
| `backend/llm_registry/profiles.py` | reviewed |
| `backend/llm_registry/providers.py` | reviewed |
| `backend/llm_registry/retry.py` | reviewed |
| `backend/llm_registry/breaker.py` | reviewed |
| `backend/llm_registry/ratelimit.py` | reviewed |
| `backend/llm_registry/recorder.py` | reviewed |
| `backend/llm_registry/redaction.py` | reviewed |
| `backend/llm_registry/rejections.py` | reviewed |
| `backend/llm_registry/costing.py` | reviewed |
| `backend/llm_registry/prices.py` | reviewed |
| `backend/llm_registry/usage.py` | reviewed |
| `backend/llm_registry/models.py` | reviewed |
| `backend/llm_registry/resolver.py` | reviewed |
| `backend/llm_registry/node_specs.py` | reviewed |
| `backend/llm_registry/node_configs.py` | reviewed |
| `backend/llm_registry/signals.py`, `apps.py`, `__init__.py` files | reviewed |
| `backend/llm_registry/strict_schema.py` | reviewed |
| `backend/llm_registry/tracing.py` | reviewed |
| `backend/llm_registry/checks.py` (system checks W001–W003, W010–W012, I001, E001–E002) | reviewed |
| `backend/llm_registry/probes.py` | reviewed |
| `backend/llm_registry/seed.py` (4 profiles) | reviewed |
| `backend/llm_registry/serialization.py` | reviewed |
| `backend/llm_registry/admin.py` | reviewed |
| `backend/llm_registry/management/commands/{seed_registry,probe_models,export_registry}.py` | reviewed |
| `backend/llm_registry/migrations/0001–0010` | partial — 0003, 0007 (operations list), 0008, 0009, 0010 read; 0001, 0002, 0004–0006 checked by operation type only (schema-only, no data or index risk) |
| `backend/graph/context.py` | reviewed |
| `backend/graph/schemas/nullable.py` | reviewed |
| `tests/e2e/fake_llm_server.py` (reference) | reviewed |
| `tests/e2e/fake_failures.py` (reference) | reviewed |
| `tests/e2e/fake_registry.json` (reference) | partial — provider, model and first node entries read; the rest is the same binding repeated per node |
| `tests/e2e/canned_lesson.py` (reference) | partial — structure and builder methods read; widget TSX templates skimmed (graph content, slices i and j) |
| `tests/llm_registry/conftest.py` and every `tests/llm_registry/test_*.py` (28 files) and `management/commands/test_probe_models.py` | reviewed |
| `tests/e2e/test_fake_llm_failure_modes.py`, `test_fake_llm_gateway.py`, `test_fake_failures.py`, `test_fake_llm_coverage.py` | reviewed |
| `tests/live/conftest.py`, `usage_payloads.py`, `test_usage_payloads.py`, `test_usage_payload_checks.py` | reviewed (offline checks only) |
| `tests/live/golden.py`, `test_golden_checks.py`, `test_golden_topics.py`, `test_golden_questions.py` | partial — cost checks and report read in full; lesson and question content checks read by structure (graph quality, slices h–j, and L1) |
| `tests/support/fakes.py`, `tests/support/fake_llm.py` | reviewed |
| Installed `langchain_openai` / `langchain_groq` / `langchain_google_genai` / `openai` / `groq` / `google.genai` parse and error paths (read-only) | partial — `with_structured_output`, `_generate`, error wrapping and the Responses parse read; the OpenAI Responses path not executed (no proof run) |
| Rules LLM-01 … LLM-07 | LLM-01: B1c-014; LLM-02: B1c-007 (Gemini gap); LLM-03, LLM-04 (+ B1c-002), LLM-05, LLM-07: reviewed, no design finding; LLM-06: reviewed (B1c-014 cost gap on the raise path, B1c-025) |

No continuation is needed.

## Commands run (no secret output)

- `git rev-parse HEAD 'audit-baseline-2026-11-21^{commit}'`, `git diff --stat audit-baseline-2026-11-21`, `git status --short`
- `find`/`wc -l` over the slice; `grep -rn` for callers (`fall_through_on`, `.prepare(`, `has_api_key`, `apply_reasoning`, `ResolvedModel(`, `os.environ`, `finish_reason`, `ModelPrice`, `Gateway()`, `AllModelsFailed`, event kinds), and for `LANGSMITH`/`LLM_TRACING` names in `settings.py` and `.env.example` (names only; `.env` was never read)
- Read-only reads of the installed packages under `backend/.venv/lib/python3.12/site-packages/` (`langchain_openai`, `langchain_groq`, `langchain_google_genai`, `langchain_core/utils/json.py`, `langchain_core/exceptions.py`, `openai/lib/_parsing/_completions.py`, `groq/types/shared/error_object.py`, `google/genai/errors.py`)
- Offline probes, run with `backend/.venv/bin/python -I` and an in-memory Django configuration, with no database, network or keys (dummy key strings only):
  - `B1c/classify_probe.py` → `classify_probe.out`
  - `B1c/groq_repair_probe.py` and `groq_repair_probe2.py` → `groq_repair_probe.out`
  - `B1c/openai_compat_probe.py` → `openai_compat_probe.out`
  - `B1c/gemini_repair_probe.py` → `gemini_repair_probe.out`
  - an inline `apply_reasoning` check → `ollama_apply_reasoning.out`
- `backend/.venv/bin/ruff check llm_registry graph/context.py graph/schemas/nullable.py ../tests/llm_registry ../tests/e2e ../tests/live ../tests/support/fakes.py` (all passed)
- `ruff check --select C901,BLE001,ANN001,ANN201,ANN202,ANN204,TRY003 --statistics …` → `B1c/ruff_extra_rules.txt`; `ruff check --select C901 --config 'lint.mccabe.max-complexity=8' llm_registry`
- `uvx --offline radon` (not in the cache; ruff McCabe used instead); mypy not configured, not run
- No test suite run (the probes cover what this slice needed, and the suite needs the docker Postgres, which this stage may not start)
