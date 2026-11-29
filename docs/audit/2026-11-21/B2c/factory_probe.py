"""B2c scratch (offline): what the real chat-model factory builds for each provider kind: the timeout and retry settings
that reach the client (the gateway owns retries; a client that retries by itself multiplies latency and hides 429s)."""
import os, sys
sys.path.insert(0, "/app")
import django
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()
from llm_registry.providers import LangChainChatModelFactory
from llm_registry.resolver import ResolvedModel

env = {"K": "k-not-real"}
def rm(kind, name, **kw):
    base = dict(provider_key=kind, provider_kind=kind, model_name=name, params={"max_tokens": 777}, reasoning={},
                reasoning_effort="none", structured_output_method="json_schema", api_key_env="K", base_url="", max_retries=2)
    base.update(kw)
    return ResolvedModel(**base)

f = LangChainChatModelFactory(environ=env)
for kind, name, kw in [("groq", "openai/gpt-oss-20b", {}), ("google_genai", "gemini-3.6-flash", {}),
                       ("openai_compatible", "m", {"base_url": "http://fake.lan/v1"}), ("openai", "gpt-6-luna", {})]:
    c = f(rm(kind, name, **kw), 4)
    attrs = {a: getattr(c, a, "-") for a in ("timeout", "request_timeout", "max_retries", "max_tokens", "max_output_tokens", "n")}
    print(kind, type(c).__name__, attrs)
