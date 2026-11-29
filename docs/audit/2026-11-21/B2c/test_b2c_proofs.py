"""B2c audit proofs (throwaway worktree only; never merged). Each test PASSES on the baseline, and its passing is the
defect: the assertion states what the code does today, which the spec says it should not.

- B2c-001: a provider key set after the registry was first resolved is never picked up (the cache has no expiry and
  key presence is baked into it), so the skipped layer stays skipped across restarts until a registry row is saved
- B2c-002: an attempt that raised with a reply the provider billed (LengthFinishReasonError carries the usage) is
  logged with no tokens and no cost; the doc says an attempt whose reply did not match the schema is billed
- B2c-003: a Groq reply cut off at the output cap (finish_reason "length") is logged `ok` and returned to the graph
- B2c-004: the breaker opens on refusals that were not "in a row" (another error, and a 200 reply that failed its
  schema, sit between them)
- B2c-005: a layer's own output cap may sit far below the node's minimum output, and `problems()` does not see it
- B2c-007: a Retry-After written as an HTTP date (RFC 9110 allows it) is ignored
- B2c-008: a wait that ran out (RateLimitWaitExceeded after real sleeping) is logged with rate_limit_wait_ms 0
"""

import httpx
import pytest
from langchain_core.messages import HumanMessage
from langchain_groq import ChatGroq
from langchain_openai import ChatOpenAI
from pydantic import BaseModel

from llm_registry.breaker import ProviderBreaker
from llm_registry.gateway import AllModelsFailed, Gateway
from llm_registry.models import ModelCall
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


def completion(content, finish="stop"):
    return {"id": "x", "object": "chat.completion", "created": 0, "model": "m",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": finish}],
            "usage": {"prompt_tokens": 1000, "completion_tokens": 500, "total_tokens": 1500}}  # fmt: skip


def test_b2c_001_a_key_set_after_the_first_resolve_is_never_picked_up(monkeypatch, bind, flash, llama):
    monkeypatch.delenv("GROQ_API_KEY")
    bind("learner.assess", llama, priority=0)
    bind("learner.assess", flash, priority=1)
    before = [m.provider_key for m in RegistryResolver().resolve()["learner.assess"].chain]

    monkeypatch.setenv("GROQ_API_KEY", "now-set")  # the operator adds the key and restarts the containers
    after = [m.provider_key for m in RegistryResolver().resolve()["learner.assess"].chain]

    assert before == ["gemini"]
    assert after == ["gemini"]  # still skipped: only a registry save (or a Redis flush) brings Groq back


def test_b2c_002_a_billed_reply_that_raised_is_logged_without_tokens_or_cost(resolved_model, make_snapshot):
    transport = httpx.MockTransport(lambda r: httpx.Response(200, json=completion('{"value": 7, "no', "length")))
    chat = ChatOpenAI(model="m", api_key="k-not-real", base_url="http://fake.lan/v1", max_retries=0,
                      http_client=httpx.Client(transport=transport))  # fmt: skip
    model = resolved_model("m", provider_kind="openai_compatible", input_cost_per_mtok=1.0, output_cost_per_mtok=4.0)
    snapshot = make_snapshot("learner.assess", "structured", [model])

    with pytest.raises(AllModelsFailed, match="LengthFinishReasonError"):
        Gateway(lambda m, t: chat, sleep=lambda s: None, limiter=NoLimit()).invoke(
            "learner.assess", [HumanMessage("hi")], snapshot=snapshot, schema=Answer
        )

    row = ModelCall.objects.get()
    assert row.status == "fatal_error" and "prompt_tokens=1000" in row.error  # the usage was right there
    assert (row.input_tokens, row.output_tokens, row.cost_usd) == (None, None, None)


def test_b2c_003_a_groq_reply_cut_off_at_the_cap_is_logged_ok(resolved_model, make_snapshot):
    cut = completion('{"value": 7, "note": "the explanation stops mid-sen', "length")
    transport = httpx.MockTransport(lambda r: httpx.Response(200, json=cut))
    chat = ChatGroq(model="m", api_key="k-not-real", max_retries=0, http_client=httpx.Client(transport=transport))
    snapshot = make_snapshot("learner.assess", "structured", [resolved_model("m", provider_kind="groq")])

    result = Gateway(lambda m, t: chat, sleep=lambda s: None, limiter=NoLimit()).invoke(
        "learner.assess", [HumanMessage("hi")], snapshot=snapshot, schema=Answer
    )

    assert result.output.note == "the explanation stops mid-sen"
    assert list(ModelCall.objects.values_list("status", flat=True)) == ["ok"]


class Refused(Exception):
    status_code = 401


class Busy(Exception):
    status_code = 429


def test_b2c_004_the_breaker_opens_on_refusals_that_were_not_in_a_row():
    breaker = ProviderBreaker()
    breaker.record_failure("groq", Refused())
    breaker.record_failure("groq", Busy())  # another error in between
    breaker.record_failure("groq", Refused())
    # (a 200 reply that failed its schema calls neither record_failure nor record_success)
    breaker.record_failure("groq", Refused())

    assert breaker.is_open("groq")


def test_b2c_005_a_layer_cap_below_the_nodes_minimum_output_is_not_a_problem(bind, llama):
    binding = bind("diagnostic.generate", llama, max_output_tokens=1000)  # the spec needs 8192

    assert binding.node.spec.min_output_tokens == 8192
    assert binding.problems() == []


class WithHeaders(Exception):
    status_code = 429

    def __init__(self, headers):
        super().__init__("busy")
        self.response = type("R", (), {"headers": headers})()


def test_b2c_007_a_retry_after_written_as_a_date_is_ignored():
    policy = ExponentialBackoffPolicy(jitter=lambda: 1.0)
    as_date = WithHeaders({"retry-after": "Sun, 22 Nov 2026 10:00:20 GMT"})
    as_ms = WithHeaders({"retry-after-ms": "20000"})

    assert policy.delay(1, as_date) == 1.0  # the base backoff, not the server's time
    assert policy.delay(1, as_ms) == 1.0


class FullCache:
    """A window that is always full: every take is over the limit."""

    def add(self, key, value, timeout=None):
        return True

    def incr(self, key):
        return 99

    def set(self, key, value, timeout=None):
        pass


def test_b2c_008_a_wait_that_ran_out_is_logged_with_no_wait(resolved_model, make_snapshot, FakeChat):
    slept = []
    limiter = CacheWindowRateLimiter(cache=FullCache(), sleep=slept.append, clock=lambda: 30.0, max_wait_s=40)
    snapshot = make_snapshot("learner.assess", "structured", [resolved_model("m", provider_rpm=1, max_retries=0)])

    with pytest.raises(AllModelsFailed, match="RateLimitWaitExceeded"):
        Gateway(lambda m, t: FakeChat(), sleep=lambda s: None, limiter=limiter).invoke(
            "learner.assess", [HumanMessage("hi")], snapshot=snapshot, schema=Answer
        )

    assert slept and slept[0] > 30  # it stood in line for a window before giving up
    assert ModelCall.objects.get().rate_limit_wait_ms == 0
