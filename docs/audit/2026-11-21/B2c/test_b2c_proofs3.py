"""B2c audit proofs, third batch (written by the resumed B2c run; throwaway worktree only, never merged). As in the
first batches, each test PASSES on the baseline, and its passing is the defect.

- B2c-006: a binding's own output cap may be above the model's maximum (the registry accepts and routes it)
- B2c-012: a Retry-After that is negative makes the gateway raise a bare ValueError out of `invoke` (no fallback)
- B2c-013: the text of an invalid reply is kept in `ModelCall.error` (up to 4,000 characters) and survives the
  refused-output purge that is meant to empty what the model wrote
- B2c-014: with the cache down, `Gateway.invoke` raises the cache's own error before any model is tried, and a cache
  that fails right after a good reply throws that (billed) reply away
"""

from datetime import timedelta

import httpx
import pytest
from django.utils import timezone
from langchain_core.messages import HumanMessage
from langchain_groq import ChatGroq
from pydantic import BaseModel

from llm_registry.breaker import ProviderBreaker
from llm_registry.gateway import AllModelsFailed, Gateway
from llm_registry.models import ModelCall
from llm_registry.rejections import RejectedOutputs
from llm_registry.resolver import RegistryResolver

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


def test_b2c_006_a_layer_cap_above_the_models_own_maximum_is_accepted_and_sent(bind, llama):
    binding = bind("learner.assess", llama, max_output_tokens=500_000)  # llama's maximum is 32,768

    assert llama.max_output_tokens == 32_768
    assert binding.problems() == []
    binding.full_clean()
    layer = RegistryResolver().resolve()["learner.assess"].chain[0]
    assert layer.params["max_tokens"] == 500_000  # what the provider will be asked for: a 400 on every call


class Busy(Exception):
    status_code = 503

    def __init__(self, retry_after):
        super().__init__("busy")
        self.response = type("R", (), {"headers": {"retry-after": retry_after}})()


class Flaky:
    def __init__(self, error):
        self.error = error

    def with_structured_output(self, schema, **kw):
        return self

    def invoke(self, messages, config=None):
        raise self.error


def test_b2c_012_a_negative_retry_after_raises_a_bare_valueerror_out_of_invoke(resolved_model, make_snapshot):
    snapshot = make_snapshot("learner.assess", "structured", [resolved_model("a"), resolved_model("b")])

    with pytest.raises(ValueError, match="sleep length must be non-negative"):  # the real time.sleep
        Gateway(lambda m, t: Flaky(Busy("-5")), limiter=NoLimit()).invoke(
            "learner.assess", [HumanMessage("hi")], snapshot=snapshot, schema=Answer
        )

    assert ModelCall.objects.count() == 1  # the second layer was never tried


def test_b2c_013_the_text_of_an_invalid_reply_lives_in_the_error_column_past_the_purge(resolved_model, make_snapshot):
    secret_topic = "MY-LEARNERS-PRIVATE-ESSAY-TEXT " * 20
    transport = httpx.MockTransport(lambda r: httpx.Response(200, json=completion(secret_topic)))
    chat = ChatGroq(model="m", api_key="k-not-real", max_retries=0, http_client=httpx.Client(transport=transport))
    snapshot = make_snapshot("learner.assess", "structured", [resolved_model("m", provider_kind="groq", max_retries=0)])

    with pytest.raises(AllModelsFailed):
        Gateway(lambda m, t: chat, sleep=lambda s: None, limiter=NoLimit()).invoke(
            "learner.assess", [HumanMessage("hi")], snapshot=snapshot, schema=Answer
        )

    rows = list(ModelCall.objects.all())
    assert [r.status for r in rows] == ["invalid_output", "invalid_output"]
    assert all("MY-LEARNERS-PRIVATE-ESSAY-TEXT" in r.error for r in rows)  # the reply, in the log, not in rejected_output

    RejectedOutputs().forget_before(timezone.now() + timedelta(days=365))  # what the daily purge does after 14 days
    assert all("MY-LEARNERS-PRIVATE-ESSAY-TEXT" in ModelCall.objects.get(pk=r.pk).error for r in rows)


class DownCache:
    """A cache whose server is gone."""

    def __init__(self, fail_on):
        self.fail_on = fail_on

    def get(self, key, default=None):
        if "get" in self.fail_on:
            raise ConnectionError("Error 111 connecting to redis:6379. Connection refused.")
        return None

    def set(self, key, value, timeout=None):
        pass

    def delete(self, key):
        if "delete" in self.fail_on:
            raise ConnectionError("Error 111 connecting to redis:6379. Connection refused.")


def test_b2c_014_a_cache_that_is_down_escapes_invoke_before_any_model_and_after_a_good_reply(
    resolved_model, make_snapshot, FakeChat
):
    snapshot = make_snapshot("learner.assess", "structured", [resolved_model("a"), resolved_model("b")])
    reply = {"raw": __import__("langchain_core.messages", fromlist=["AIMessage"]).AIMessage(content="{}"),
             "parsed": Answer(value=1, note="x"), "parsing_error": None}  # fmt: skip

    chat = FakeChat()
    with pytest.raises(ConnectionError):  # not AllModelsFailed: the layers are never tried
        Gateway(lambda m, t: chat, limiter=NoLimit(), breaker=ProviderBreaker(cache=DownCache({"get"}))).invoke(
            "learner.assess", [HumanMessage("hi")], snapshot=snapshot, schema=Answer
        )
    assert chat.calls == [] and ModelCall.objects.count() == 0

    chat = FakeChat(reply)  # the model answers, and is billed, but the success is then recorded in the dead cache
    with pytest.raises(ConnectionError):
        Gateway(lambda m, t: chat, limiter=NoLimit(), breaker=ProviderBreaker(cache=DownCache({"delete"}))).invoke(
            "learner.assess", [HumanMessage("hi")], snapshot=snapshot, schema=Answer
        )
    assert len(chat.calls) == 1 and ModelCall.objects.count() == 0  # the answer is lost and not even logged
