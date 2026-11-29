"""In-container: today's tokens per model (UTC day; rows with no usage and not a 429 count 6,000), last-minute tokens,
non-Groq rows. Prints one JSON line."""
import json, time
from datetime import UTC, datetime
from django.db.models import Sum
from llm_registry.models import ModelCall
import os
start = datetime.fromisoformat(os.environ["L1A_SINCE"]) if os.environ.get("L1A_SINCE") else datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
out = {"since": start.isoformat(), "non_groq_rows": ModelCall.objects.exclude(provider_key="groq").count(), "models": {}}
for name in ("openai/gpt-oss-120b", "openai/gpt-oss-20b"):
    rows = ModelCall.objects.filter(model_name=name, created_at__gte=start)
    s = rows.aggregate(i=Sum("input_tokens"), o=Sum("output_tokens"), r=Sum("reasoning_tokens"))
    blind = rows.filter(input_tokens__isnull=True).exclude(status="retryable_error").count()
    minute = ModelCall.objects.filter(model_name=name, created_at__gte=datetime.fromtimestamp(time.time() - 60, UTC)).aggregate(i=Sum("input_tokens"), o=Sum("output_tokens"))
    daily = sum(1 for e in rows.exclude(status="ok").values_list("error", flat=True) if any(m in (e or "").lower() for m in ("per day", "(tpd)", "(rpd)")))
    out["models"][name] = {"calls": rows.count(), "in": s["i"] or 0, "out": s["o"] or 0, "reasoning": s["r"] or 0, "blind_rows": blind,
                           "counted": (s["i"] or 0) + (s["o"] or 0) + 6000 * blind, "last_minute": (minute["i"] or 0) + (minute["o"] or 0), "daily_quota_rows": daily}
print("STATS " + json.dumps(out))
