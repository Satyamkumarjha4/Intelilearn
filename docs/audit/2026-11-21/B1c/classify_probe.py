"""B1c scratch (read-only): how ExponentialBackoffPolicy and ProviderBreaker classify the exceptions the installed
provider clients raise. No network: exceptions are constructed locally."""
import django
from django.conf import settings

settings.configure(CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}})
django.setup()

import httpx
import groq
from langchain_google_genai.chat_models import GoogleRateLimitError, GoogleAuthenticationError, GoogleInvalidRequestError
from llm_registry.retry import ExponentialBackoffPolicy
from llm_registry.breaker import ProviderBreaker

policy = ExponentialBackoffPolicy(jitter=lambda: 0.0)
req = httpx.Request("POST", "https://api.groq.example/openai/v1/chat/completions")

def groq_error(status, body, headers=None):
    resp = httpx.Response(status, json=body, headers=headers or {}, request=req)
    cls = {400: groq.BadRequestError, 401: groq.AuthenticationError, 429: groq.RateLimitError}[status]
    return cls(body["error"]["message"], response=resp, body=body)

cases = {
    "gemini 429 daily quota (GoogleRateLimitError)": GoogleRateLimitError(
        "Error calling model 'gemini-3.6-flash' (RESOURCE_EXHAUSTED): 429 RESOURCE_EXHAUSTED. quotaId: "
        "GenerateRequestsPerDayPerProjectPerModel-FreeTier"),
    "gemini 401 (GoogleAuthenticationError)": GoogleAuthenticationError("Error calling model (UNAUTHENTICATED): 401"),
    "gemini 400 (GoogleInvalidRequestError)": GoogleInvalidRequestError("Error calling model (INVALID_ARGUMENT): 400"),
    "groq 429 daily quota": groq_error(429, {"error": {"message": "Rate limit reached on tokens per day (TPD)",
                                              "type": "tokens", "code": "rate_limit_exceeded"}}, {"retry-after": "900"}),
    "groq 400 json_validate_failed": groq_error(400, {"error": {"message": "Failed to generate JSON.",
        "type": "invalid_request_error", "code": "json_validate_failed", "failed_generation": "{\"x\": 1"}}),
    "groq 401": groq_error(401, {"error": {"message": "Invalid API Key", "type": "invalid_request_error",
                                           "code": "invalid_api_key"}}),
}
for name, exc in cases.items():
    status = ExponentialBackoffPolicy._status_code(exc)
    print(f"{name:52} status={status!s:5} retryable={policy.is_retryable(exc)!s:5} "
          f"delay1={policy.delay(1, exc):.1f}s breaker_counts={status in ProviderBreaker.REFUSED}")
