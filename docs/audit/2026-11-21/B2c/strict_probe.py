"""B2c scratch (offline): (1) which output schemas the gateway would send strictly to Groq/OpenAI (`Gateway._strict`), and
(2) what the strict request looks like on the wire for ChatGroq (response_format, strict, additionalProperties).
No network: httpx.MockTransport. No database."""

import inspect
import json
import sys

sys.path.insert(0, "/home/satyamkumarjha/WebDev/Lesson Crafter/backend")

import django
from django.conf import settings

settings.configure(
    INSTALLED_APPS=["llm_registry"],
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}},
    LLM_TRACING="none",
    LLM_REASONING_BUDGETS={"low": 1, "medium": 2, "high": 3},
)
django.setup()

import httpx  # noqa: E402
from langchain_core.messages import HumanMessage  # noqa: E402
from langchain_groq import ChatGroq  # noqa: E402
from pydantic import BaseModel  # noqa: E402

import graph.schemas as schemas  # noqa: E402
from llm_registry.strict_schema import StrictSchemas  # noqa: E402

models = sorted(
    {obj for _, obj in inspect.getmembers(schemas) if inspect.isclass(obj) and issubclass(obj, BaseModel)},
    key=lambda c: c.__name__,
)
groq = StrictSchemas.for_kind("groq")
print("schema -> strict-eligible on groq (problems count)")
for model in models:
    problems = groq.problems(model)
    print(f"  {model.__name__:<28} {'strict' if not problems else 'best effort'} ({len(problems)})"
          + (f"  e.g. {problems[0]}" if problems else ""))


def keywords(node, found):
    if isinstance(node, dict):
        for k, v in node.items():
            if k in ("minItems", "maxItems", "minLength", "maxLength", "pattern", "minimum", "maximum", "format",
                     "exclusiveMinimum", "exclusiveMaximum", "default", "enum", "const", "anyOf", "oneOf", "allOf"):
                found.add(k)
            keywords(v, found)
    elif isinstance(node, list):
        for v in node:
            keywords(v, found)
    return found


print("\nJSON-schema keywords inside each strict-eligible schema (what Groq's strict decoder must accept)")
for model in models:
    if not groq.problems(model):
        print(f"  {model.__name__:<28} {sorted(keywords(model.model_json_schema(), set()))}")

seen = []


def handler(request):
    seen.append(json.loads(request.content))
    return httpx.Response(400, json={"error": {"message": "stop", "type": "x", "code": "x"}})


chat = ChatGroq(model="openai/gpt-oss-20b", api_key="test-key-not-real", max_retries=0,
                http_client=httpx.Client(transport=httpx.MockTransport(handler)))


class Answer(BaseModel):
    value: int


for strict in (True, False):
    seen.clear()
    try:
        chat.with_structured_output(Answer, method="json_schema", include_raw=True, strict=strict).invoke(
            [HumanMessage("hi")])
    except Exception:
        pass
    print(f"\nChatGroq json_schema strict={strict}: response_format =", json.dumps(seen[0].get("response_format")))
