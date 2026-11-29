"""B1c scratch (read-only, no network): the real Gateway with the real ChatGroq client behind an httpx.MockTransport.
Three scripted Groq replies for one structured call:
  A) 200 whose content is not JSON          -> does the gateway make its in-place repair?
  B) 400 json_validate_failed (server-side) -> does the gateway make its in-place repair?
Recorder and limiter are stubs, so no database is touched."""
import json

import django
from django.conf import settings

settings.configure(
    INSTALLED_APPS=["llm_registry"],
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}},
    LLM_TRACING="none",
    LLM_REASONING_BUDGETS={"low": 1, "medium": 2, "high": 3},
)
django.setup()

import httpx
from langchain_core.messages import HumanMessage
from langchain_groq import ChatGroq
from pydantic import BaseModel

from llm_registry.gateway import AllModelsFailed, Gateway
from llm_registry.resolver import ResolvedModel, RegistrySnapshot, ResolvedNode
from dataclasses import asdict


class Answer(BaseModel):
    value: int


def completion(content):
    return {"id": "x", "object": "chat.completion", "created": 0, "model": "openai/gpt-oss-20b",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}}


def run(first_reply):
    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        if len(seen) == 1:
            return first_reply
        return httpx.Response(200, json=completion('{"value": 7}'))

    chat = ChatGroq(model="openai/gpt-oss-20b", api_key="test-key-not-real", max_retries=0,
                    http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    model = ResolvedModel(provider_key="groq", provider_kind="groq", model_name="openai/gpt-oss-20b", params={},
                          reasoning={}, reasoning_effort="none", structured_output_method="json_schema",
                          api_key_env="", base_url="", max_retries=0)
    node = ResolvedNode("learner.assess", True, "structured", 2, None, 30, [model])
    snapshot = RegistrySnapshot({"learner.assess": asdict(node)})

    class Recorder:
        rows = []
        def record(self, **f):
            self.rows.append((f["attempt"], f["status"]))
            return None

    rec = Recorder()

    class NoLimit:
        def acquire(self, limits):
            return 0

    gw = Gateway(lambda m, t: chat, sleep=lambda s: None, limiter=NoLimit(), recorder=rec)
    try:
        out = gw.invoke("learner.assess", [HumanMessage("hi")], snapshot=snapshot, schema=Answer).output
    except AllModelsFailed as exc:
        out = f"AllModelsFailed: {str(exc)[:110]}"
    repaired = len(seen) > 1 and "did not match the required schema" in json.dumps(seen[1]["messages"][-1])
    return {"http_calls": len(seen), "logged": rec.rows, "repair_prompt_sent": repaired, "result": out}


print("A) 200 not JSON         ", run(httpx.Response(200, json=completion('{"value": 7'))))
print("B) 400 json_validate_failed", run(httpx.Response(400, json={"error": {
    "message": "Failed to generate JSON. Please adjust your prompt. See 'failed_generation' for more details.",
    "type": "invalid_request_error", "code": "json_validate_failed", "failed_generation": '{"value": "seven"}'}})))
