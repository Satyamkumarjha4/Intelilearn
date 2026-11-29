"""B2c scratch (offline, no network, no database): the real Gateway with the real LangChain clients behind
httpx.MockTransport, for each provider adapter path, on every failure the B2c brief names. Layer 0 is the client under
test (max_retries=2); layer 1 is a stub that always answers, so a fall-through is visible. The recorder is a stub that
keeps what the real ModelCallRecorder would write (attempt, status, tokens, cost with the real CallCosts). The breaker is
the real ProviderBreaker on a LocMem cache.

Run: backend/.venv/bin/python -I docs/audit/2026-11-21/B2c/gateway_matrix_probe.py  (from the repo root, PYTHONPATH=backend)
"""

import json
import sys
from dataclasses import asdict
from decimal import Decimal

sys.path.insert(0, "/home/satyamkumarjha/WebDev/Lesson Crafter/backend")

import django
from django.conf import settings

settings.configure(
    INSTALLED_APPS=["llm_registry"],
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}},
    LLM_TRACING="none",
    LLM_REASONING_BUDGETS={"low": 1, "medium": 2, "high": 3},
    USE_TZ=True,
)
django.setup()

import httpx  # noqa: E402
from django.core.cache import cache  # noqa: E402
from langchain_core.messages import AIMessage, HumanMessage  # noqa: E402
from langchain_google_genai import ChatGoogleGenerativeAI  # noqa: E402
from langchain_groq import ChatGroq  # noqa: E402
from langchain_openai import ChatOpenAI  # noqa: E402
from pydantic import BaseModel  # noqa: E402

from llm_registry.breaker import ProviderBreaker  # noqa: E402
from llm_registry.costing import CallCosts, RateCard, TokenUsage  # noqa: E402
from llm_registry.gateway import AllModelsFailed, Gateway  # noqa: E402
from llm_registry.resolver import RegistrySnapshot, ResolvedModel, ResolvedNode  # noqa: E402


class Answer(BaseModel):
    value: int
    note: str


GOOD = '{"value": 7, "note": "fine"}'


# ---- reply builders per wire format -------------------------------------------------------------------------------
def oai_completion(content, finish="stop", model="m"):
    return {"id": "x", "object": "chat.completion", "created": 0, "model": model,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": finish}],
            "usage": {"prompt_tokens": 1000, "completion_tokens": 500, "total_tokens": 1500,
                      "prompt_tokens_details": {"cached_tokens": 400}}}


def oai_error(status, message, code, headers=None):
    return httpx.Response(status, json={"error": {"message": message, "type": "x", "code": code}}, headers=headers or {})


def gem_reply(text, finish="STOP"):
    return {"candidates": [{"content": {"parts": [{"text": text}], "role": "model"}, "finishReason": finish,
                            "index": 0}],
            "usageMetadata": {"promptTokenCount": 1000, "candidatesTokenCount": 300, "thoughtsTokenCount": 200,
                              "cachedContentTokenCount": 400, "totalTokenCount": 1500},
            "modelVersion": "gemini-test"}


def gem_error(status, message, google_status, details=None):
    return httpx.Response(status, json={"error": {"code": status, "message": message, "status": google_status,
                                                  "details": details or []}})


TIMEOUT = object()  # the handler raises httpx.ReadTimeout


class Kind:
    def __init__(self, name, provider_kind, build, ok, reply, error):
        self.name, self.provider_kind, self.build, self.ok, self.reply, self.error = (
            name, provider_kind, build, ok, reply, error)


def oai_build(transport):
    return ChatOpenAI(model="m", api_key="test-key-not-real", max_retries=0, base_url="http://fake.lan/v1",
                      timeout=5, http_client=httpx.Client(transport=transport))


def groq_build(transport):
    return ChatGroq(model="openai/gpt-oss-20b", api_key="test-key-not-real", max_retries=0, timeout=5,
                    http_client=httpx.Client(transport=transport))


def gem_build(transport):
    return ChatGoogleGenerativeAI(model="gemini-test", google_api_key="test-key-not-real", max_retries=0, timeout=5,
                                  client_args={"transport": transport})


OAI_DAILY = ("Rate limit reached for model `m` in organization `org` service tier `on_demand` on requests per day "
             "(RPD): Limit 1000, Used 1000, Requested 1. Please try again in 1m26.4s.")
GEM_DAILY = ("You exceeded your current quota, please check your plan and billing details. Quota exceeded for metric: "
             "generativelanguage.googleapis.com/generate_content_free_tier_requests, limit: 20")
GEM_DAILY_DETAILS = [
    {"@type": "type.googleapis.com/google.rpc.QuotaFailure",
     "violations": [{"quotaMetric": "generativelanguage.googleapis.com/generate_content_free_tier_requests",
                     "quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]},
    {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "43s"},
]

KINDS = [
    Kind("openai_compatible", "openai_compatible", oai_build,
         lambda: httpx.Response(200, json=oai_completion(GOOD)),
         lambda text, finish="stop": httpx.Response(200, json=oai_completion(text, finish)),
         {
             "429 per-minute": lambda: oai_error(429, "Rate limit reached; retry shortly.", "rate_limit_exceeded",
                                                 {"retry-after": "1"}),
             "429 daily quota": lambda: oai_error(429, OAI_DAILY, "rate_limit_exceeded", {"retry-after": "86"}),
             "401": lambda: oai_error(401, "Incorrect API key provided.", "invalid_api_key"),
             "500": lambda: oai_error(500, "internal", "server_error"),
         }),
    Kind("groq", "groq", groq_build,
         lambda: httpx.Response(200, json=oai_completion(GOOD)),
         lambda text, finish="stop": httpx.Response(200, json=oai_completion(text, finish)),
         {
             "429 per-minute": lambda: oai_error(429, "Rate limit reached; retry shortly.", "rate_limit_exceeded",
                                                 {"retry-after": "1"}),
             "429 daily quota": lambda: oai_error(429, OAI_DAILY, "rate_limit_exceeded", {"retry-after": "86"}),
             "401": lambda: oai_error(401, "Invalid API Key", "invalid_api_key"),
             "500": lambda: oai_error(500, "internal", "server_error"),
             "400 json_validate_failed": lambda: httpx.Response(400, json={"error": {
                 "message": "Failed to generate JSON. See 'failed_generation' for more details.",
                 "type": "invalid_request_error", "code": "json_validate_failed",
                 "failed_generation": '{"value": "seven"}'}}),
         }),
    Kind("google_genai", "google_genai", gem_build,
         lambda: httpx.Response(200, json=gem_reply(GOOD)),
         lambda text, finish="STOP": httpx.Response(200, json=gem_reply(text, {"stop": "STOP", "length": "MAX_TOKENS"}
                                                                       .get(finish, finish))),
         {
             "429 per-minute": lambda: gem_error(429, "Resource has been exhausted (e.g. check quota).",
                                                 "RESOURCE_EXHAUSTED",
                                                 [{"@type": "type.googleapis.com/google.rpc.RetryInfo",
                                                   "retryDelay": "1s"}]),
             "429 daily quota": lambda: gem_error(429, GEM_DAILY, "RESOURCE_EXHAUSTED", GEM_DAILY_DETAILS),
             "401": lambda: gem_error(401, "API key not valid. Please pass a valid API key.", "UNAUTHENTICATED"),
             "500": lambda: gem_error(500, "Internal error encountered.", "INTERNAL"),
         }),
]


class Prices:
    def card(self, provider_key, model_name, day):
        return RateCard(Decimal("1"), Decimal("4"), cached_input=Decimal("0.1"))


class Recorder:
    def __init__(self):
        self.rows = []
        self._costs = CallCosts(prices=Prices())

    def record(self, **f):
        usage = getattr(f.get("message"), "usage_metadata", None) or {}
        tokens = TokenUsage.from_metadata(usage)
        cost = self._costs.cost(f["model"], tokens, None)
        self.rows.append({"layer": f["fallback_index"], "attempt": f["attempt"], "status": str(f["status"]),
                          "tokens": None if tokens is None else (tokens.input_tokens, tokens.output_tokens,
                                                                 tokens.cached_input_tokens),
                          "cost": None if cost is None else float(cost),
                          "error": (f.get("error") or "")[:70]})
        return len(self.rows)


class Backup:
    """Layer 1: always answers (a stand-in for the next model)."""

    calls = 0

    def with_structured_output(self, schema, **kw):
        return self

    def invoke(self, messages, config=None):
        Backup.calls += 1
        return {"raw": AIMessage(content=GOOD), "parsed": Answer(value=1, note="backup"), "parsing_error": None}


class NoLimit:
    def acquire(self, limits):
        return 0


def resolved(kind, name, key):
    return ResolvedModel(provider_key=key, provider_kind=kind, model_name=name, params={}, reasoning={},
                         reasoning_effort="none", structured_output_method="json_schema", api_key_env="",
                         base_url="", max_retries=2)


def run(kind: Kind, first, *, then_ok=True, breaker=None):
    """`first` is the reply (or TIMEOUT) to every call on layer 0 until `then_ok` lets the second call through."""
    seen = []

    def handler(request):
        seen.append(request)
        if then_ok and len(seen) > 1:
            return kind.ok()
        if first is TIMEOUT:
            raise httpx.ReadTimeout("timed out", request=request)
        return first()

    chat = kind.build(httpx.MockTransport(handler))
    chain = [resolved(kind.provider_kind, "under-test", kind.name), resolved("openai", "backup", "backup")]
    node = ResolvedNode("learner.assess", True, "structured", 2, None, 30, chain)
    snapshot = RegistrySnapshot({"learner.assess": asdict(node)})
    rec, sleeps, events = Recorder(), [], []
    gw = Gateway(lambda m, t: chat if m.model_name == "under-test" else Backup(), sleep=sleeps.append,
                 limiter=NoLimit(), recorder=rec, breaker=breaker or ProviderBreaker(cache=cache))
    try:
        result = gw.invoke("learner.assess", [HumanMessage("hi")], snapshot=snapshot, schema=Answer,
                           on_event=events.append)
        out = f"layer {result.fallback_index}: {result.output!r}"
    except AllModelsFailed as exc:
        out = f"AllModelsFailed {str(exc)[:80]}"
    repair = any(b"did not match the required schema" in r.content for r in seen[1:])
    return {"http": len(seen), "repair_sent": repair, "sleeps": [round(s, 2) for s in sleeps],
            "events": [e["type"] for e in events], "rows": rec.rows, "result": out}


SCENARIOS = {
    "prose (not JSON)": lambda k: (lambda: k.reply("Sorry, I cannot help with that.")),
    "JSON, wrong shape": lambda k: (lambda: k.reply('{"nope": 1}')),
    "empty reply": lambda k: (lambda: k.reply("")),
    "truncated, required keys present": lambda k: (lambda: k.reply('{"value": 7, "note": "the reply was cu', "length")),
    "truncated, a required key missing": lambda k: (lambda: k.reply('{"value": 7, "no', "length")),
    "timeout": lambda k: TIMEOUT,
}


def main():
    for kind in KINDS:
        print(f"\n=== {kind.name} ===")
        for label, make in SCENARIOS.items():
            cache.clear()
            r = run(kind, make(kind))
            print(f"-- {label}: {json.dumps(r, default=str)}")
        for label, make in kind.error.items():
            cache.clear()
            r = run(kind, make)
            print(f"-- {label} once: {json.dumps(r, default=str)}")
            if label.startswith("429") or label == "500":
                cache.clear()
                r = run(kind, make, then_ok=False)
                print(f"-- {label} every call: {json.dumps(r, default=str)}")
        # the breaker: three invocations that each get a 401, then a fourth
        cache.clear()
        breaker = ProviderBreaker(cache=cache)
        statuses = []
        for _ in range(4):
            r = run(kind, kind.error["401"], then_ok=False, breaker=breaker)
            statuses.append((r["http"], r["result"][:40]))
        print(f"-- breaker after 401 x4 (http calls, result per invoke): {statuses}; open={breaker.is_open(kind.name)}")


main()
