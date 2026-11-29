"""B3d-006 / B3d-007: what a learner can read when a provider call fails or a draft is rejected. In-process only: no
server, no database, no network. The "provider text" below is a CANARY, not a real message.
Run:  cd /tmp && backend/.venv/bin/python -I docs/audit/2026-11-21/B3d/learner_visible_errors_probe.py"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..", "backend"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django  # noqa: E402

django.setup()

from graph.sandbox import SandboxError  # noqa: E402
from graph.validators.diagnostic import DiagnosticValidator  # noqa: E402  (name checked below)
from lessons.events import RunEventTranslator  # noqa: E402
from lessons.runner import FailureMessage  # noqa: E402
from llm_registry.gateway import AllModelsFailed  # noqa: E402

CANARY = "CANARY-provider-text: quota metric free_tier_requests, limit 20, organization org_CANARY123, model gpt-oss-120b"

print("1. what the run, the lesson and the SSE `error` event carry after every model failed:")
print("  ", FailureMessage().of(AllModelsFailed("diagnostic.generate", [f"groq/gpt-oss-120b: RateLimitError: {CANARY}"])))

print("2. the SSE `model` event when the gateway falls back (what the browser's EventStream shows):")
chunk = {"type": "fallback_model", "node": "diagnostic.generate", "model": "gemini/flash", "fallback_index": 1,
         "reason": f"groq/gpt-oss-120b: RateLimitError: {CANARY}"}  # gateway.py:126-127 builds `reason` from call.errors[-1]
print("  ", RunEventTranslator().translate("custom", chunk)[0].to_sse().strip())

print("3. a sandbox failure (stderr tail, up to 1,500 characters, goes into Lesson.error):")
print("  ", FailureMessage().of(SandboxError("render-check.mjs failed: Error: ENOENT /app/sandbox/dist/runtime.js\n    at ...")))

print("4. a draft Quick check whose question 2 mentions question 1's answer: the validator's first problem is streamed as")
print("   the `reason` of a `retrying` node event (base.py:155 -> events.py:62-69):")
quiz = [
    {"id": "q1", "band": "easy", "question": "Which process makes glucose in leaves?", "options": ["photosynthesis", "digestion", "fission", "erosion"], "correct_index": 0},
    {"id": "q2", "band": "easy", "question": "Name the stage of photosynthesis that needs light.", "options": ["light reaction", "a", "b", "c"], "correct_index": 0},
]
print("  ", DiagnosticValidator._independence(quiz)[0])
