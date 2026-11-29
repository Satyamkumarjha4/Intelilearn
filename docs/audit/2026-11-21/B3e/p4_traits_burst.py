"""PROBE (not run): B3e-001. How many request-time model calls can one account make with unique topics, and does the
per-user throttle hold under parallel requests?  Local audit stack, MODE=mock only (the fake LLM answers).

    cd docs/audit/2026-11-21/B3e && ../../../../backend/.venv/bin/python p4_traits_burst.py

1. 200 parallel POST /api/quick-quizzes/topic-traits, every topic unique (no cache hit possible), within about 2 s.
   The documented limit is 60/min/user: count the 200s against the 429s (DRF's throttle reads and writes a list, so a
   parallel burst may pass more than 60).
2. the same topic twice: the second must say source=cache.
3. prints how to count what it cost (run these yourself, they only count rows):
     docker compose -p socra-audit exec backend python manage.py shell -c \
       "from llm_registry.models import ModelCall as M; print(M.objects.filter(node_key='topic.traits').count())"
   and the shared provider window the lesson workers use:
     docker compose -p socra-audit exec backend python manage.py shell -c \
       "from django.core.cache import cache; import time; w=int(time.time()//60); \
        print({k: cache.get(f'llm_rpm:{k}:{w}') for k in ['provider:fake','provider:groq','provider:gemini']})"
"""

import collections
import threading
import uuid

from probe_lib import Learner

learner = Learner("new-learner")
results = collections.Counter()
sources = collections.Counter()
lock = threading.Lock()


def one(n):
    topic = f"synthetic topic {uuid.uuid4().hex[:12]}"
    reply = learner.post("/api/quick-quizzes/topic-traits", {"topic": topic})
    with lock:
        results[reply.status_code] += 1
        if reply.status_code == 200:
            sources[reply.json().get("source")] += 1


threads = [threading.Thread(target=one, args=(n,)) for n in range(200)]
for t in threads:
    t.start()
for t in threads:
    t.join()
print("200 parallel unique topics, status counts:", dict(results), "| source of the 200s:", dict(sources))

again = learner.post("/api/quick-quizzes/topic-traits", {"topic": "Algebra of synthetic things"})
again = learner.post("/api/quick-quizzes/topic-traits", {"topic": "Algebra of synthetic things"})
print("same topic twice (second reply):", again.status_code, again.json().get("source") if again.status_code == 200 else "")
