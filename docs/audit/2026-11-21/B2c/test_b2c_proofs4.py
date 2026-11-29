"""B2c audit proofs, fourth batch (written by THIS run, 2026-11-22; throwaway worktree only, never merged). As in the
earlier batches, each test PASSES on the baseline, and its passing is the defect (the assertion states what the code does
today). Real LangChain clients over httpx.MockTransport, nothing leaves the machine.

- B2c-015: text-mode nodes (page.compile, code.repair, runtime.repair) accept a reply cut off at the output cap, and an
  empty reply, as `ok` on the Groq, OpenAI-compatible and Gemini clients
- B2c-016: a Gemini reply the provider blocked (finishReason SAFETY, no parts) on a structured node
- B2c-017: the rate limiter takes the provider's slot in the window it is already in, then waits for the *model*
  scope's next window; the request is sent in the next window and is counted there against neither scope
- B2c-018: a Retry-After of "nan" reaches time.sleep (ValueError out of invoke), same root cause as B2c-012
- B2c-019: a saved Ollama binding makes `RegistryResolver().resolve()` raise TypeError for every node (reproduces B1c-004
  at the resolver, with a database)
- B2c-020: a real Redis cache: the limiter works against it, and a down Redis surfaces as a redis ConnectionError out of
  `Gateway.invoke` (the unit tests use LocMem only: `settings.CACHES` switches on TESTING)
"""

import threading

import httpx
import pytest
from django.conf import settings
from langchain_core.messages import HumanMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq
from langchain_openai import ChatOpenAI
from pydantic import BaseModel

from llm_registry.gateway import AllModelsFailed, Gateway
from llm_registry.models import LLMModel, ModelCall, Provider
from llm_registry.ratelimit import CacheWindowRateLimiter
from llm_registry.resolver import RegistryResolver
from llm_registry.retry import ExponentialBackoffPolicy

pytestmark = pytest.mark.django_db


class Answer(BaseModel):
    value: int
    note: str


class NoLimit:
    def acquire(self, limits):
        return 0


def oai(content, finish="stop"):
    return {"id": "x", "object": "chat.completion", "created": 0, "model": "m",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": finish}],
            "usage": {"prompt_tokens": 1000, "completion_tokens": 500, "total_tokens": 1500}}  # fmt: skip


def gem(parts, finish="STOP"):
    cand = {"finishReason": finish, "index": 0}
    if parts is not None:
        cand["content"] = {"parts": parts, "role": "model"}
    return {"candidates": [cand], "usageMetadata": {"promptTokenCount": 1000, "candidatesTokenCount": 500,
                                                    "totalTokenCount": 1500}, "modelVersion": "g"}  # fmt: skip


def client(kind, reply):
    if kind == "gemini":
        t = httpx.MockTransport(lambda r: httpx.Response(200, json=reply))
        return ChatGoogleGenerativeAI(model="gemini-test", google_api_key="k-not-real", max_retries=0, timeout=5,
                                      client_args={"transport": t})  # fmt: skip
    t = httpx.MockTransport(lambda r: httpx.Response(200, json=reply))
    http = httpx.Client(transport=t)
    if kind == "groq":
        return ChatGroq(model="m", api_key="k-not-real", max_retries=0, http_client=http)
    return ChatOpenAI(model="m", api_key="k-not-real", max_retries=0, base_url="http://fake.lan/v1", http_client=http)


@pytest.mark.parametrize("kind", ["groq", "openai_compatible", "gemini"])
@pytest.mark.parametrize("label", ["cut off at the cap", "empty"])
def test_b2c_015_a_text_node_accepts_a_cut_off_or_empty_reply_as_ok(kind, label, resolved_model, make_snapshot):
    text = "export default function Page() { return <div className=" if label.startswith("cut") else ""
    if kind == "gemini":
        reply = gem([{"text": text}] if text else [], "MAX_TOKENS" if text else "STOP")
    else:
        reply = oai(text, "length" if text else "stop")
    snapshot = make_snapshot("page.compile", "text", [resolved_model("m", provider_kind="groq", max_retries=0)])

    result = Gateway(lambda m, t: client(kind, reply), sleep=lambda s: None, limiter=NoLimit()).invoke(
        "page.compile", [HumanMessage("hi")], snapshot=snapshot
    )

    assert result.fallback_index == 0 and result.output == text  # handed to the graph as the compiled page
    assert list(ModelCall.objects.values_list("status", flat=True)) == ["ok"]


def test_b2c_016_a_blocked_gemini_reply_on_a_structured_node(resolved_model, make_snapshot):
    snapshot = make_snapshot("learner.assess", "structured", [resolved_model("g", provider_kind="google_genai",
                                                                            max_retries=0)])  # fmt: skip
    try:
        Gateway(lambda m, t: client("gemini", gem(None, "SAFETY")), sleep=lambda s: None, limiter=NoLimit()).invoke(
            "learner.assess", [HumanMessage("hi")], snapshot=snapshot, schema=Answer
        )
    except AllModelsFailed:
        pass
    rows = list(ModelCall.objects.values_list("status", "output_tokens", "error"))
    print("B2c-016 rows:", [(s, o, e[:90]) for s, o, e in rows])
    assert rows and rows[0][0] in {"invalid_output", "fatal_error"}


def test_b2c_017_the_provider_slot_is_taken_in_a_window_the_request_is_not_sent_in():
    from django.core.cache import cache

    cache.clear()
    now = [30.0]  # second 30 of window 0

    def sleep(seconds):
        now[0] += seconds

    limiter = CacheWindowRateLimiter(cache=cache, sleep=sleep, clock=lambda: now[0], max_wait_s=120)
    cache.set("llm_rpm:model:g/m:0", 5, 120)  # the model's own window 0 is already full (limit 1)

    waited = limiter.acquire({"provider:g": 100, "model:g/m": 1})

    assert waited > 29 and now[0] > 60  # the request goes out in window 1
    assert cache.get("llm_rpm:provider:g:0") == 1  # ...but the provider's slot was spent in window 0
    assert cache.get("llm_rpm:provider:g:1") is None  # and window 1, where it is sent, has no trace of it


class Busy(Exception):
    status_code = 503

    def __init__(self, retry_after):
        super().__init__("busy")
        self.response = type("R", (), {"headers": {"retry-after": retry_after}})()


def test_b2c_018_a_retry_after_of_nan_gives_a_nan_delay():
    delay = ExponentialBackoffPolicy().delay(1, Busy("nan"))
    assert delay != delay  # NaN: time.sleep(nan) raises ValueError out of Gateway.invoke
    with pytest.raises(ValueError):
        __import__("time").sleep(delay)


def test_b2c_019_a_saved_ollama_binding_breaks_the_resolver_for_every_node(bind, node_configs):
    ollama = Provider.objects.create(key="local", kind="ollama", base_url="http://ollama.lan:11434")
    model = LLMModel.objects.create(provider=ollama, name="llama3", supports_structured_output=True,
                                    context_window=131_072, max_output_tokens=32_768)  # fmt: skip
    bind("learner.assess", model)  # passes NodeModelBinding.problems(): staff can save it
    RegistryResolver().invalidate()

    with pytest.raises(TypeError, match="unexpected keyword argument 'levels'"):
        RegistryResolver().resolve()


def real_redis():
    from django.core.cache.backends.redis import RedisCache

    base = settings.REDIS_URL.rsplit("/", 1)[0]
    return RedisCache(f"{base}/6", {})


def test_b2c_020_the_limiter_against_a_real_redis():
    cache = real_redis()
    cache.clear()
    limiter = CacheWindowRateLimiter(cache=cache, sleep=lambda s: None, clock=lambda: 30.0, max_wait_s=0)
    outcomes = []

    def take():
        try:
            limiter.acquire({"model:x": 5})
            outcomes.append("ok")
        except Exception as exc:
            outcomes.append(type(exc).__name__)

    threads = [threading.Thread(target=take) for _ in range(12)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    cache.clear()

    assert outcomes.count("ok") == 5  # exactly the limit, across threads, on real Redis
    assert outcomes.count("RateLimitWaitExceeded") == 7


def test_b2c_020b_a_down_redis_escapes_invoke_as_a_redis_error(resolved_model, make_snapshot, FakeChat):
    from django.core.cache.backends.redis import RedisCache

    from llm_registry.breaker import ProviderBreaker

    dead = RedisCache("redis://127.0.0.1:1/0", {})  # nothing listens here
    snapshot = make_snapshot("learner.assess", "structured", [resolved_model("a"), resolved_model("b")])
    chat = FakeChat()

    with pytest.raises(Exception) as caught:
        Gateway(lambda m, t: chat, limiter=NoLimit(), breaker=ProviderBreaker(cache=dead)).invoke(
            "learner.assess", [HumanMessage("hi")], snapshot=snapshot, schema=Answer
        )

    assert type(caught.value).__module__.startswith("redis") and not isinstance(caught.value, AllModelsFailed)
    assert chat.calls == []  # no model was tried
