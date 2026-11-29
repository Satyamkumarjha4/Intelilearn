"""B3e-004 (onboarding translation cache): a learner's free text in a *reason* line makes every catalogue topic "missing",
so (a) one model call is made per request however much is cached, and (b) the batch's replies overwrite the SHARED
per-title and per-subject translations that every other learner of that language reads for 30 days.

In-process only: the real `TopicSuggester`, `TopicRouter`, real catalogue, `ReasonBuilder`, `TopicTranslator` and
`SuggestionCache`; the cache is a plain dict; the model is a fake that (like a model that obeys text inside the data it
translates) answers a marker in a reason with a made-up title. No database, no network (sockets are blocked below), no
LLM call, no Django request.

Run:  cd /tmp && /path/to/backend/.venv/bin/python -I p1_translation_poison.py
"""

import os
import socket
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "..", "backend"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")


def _blocked(*args, **kwargs):
    raise OSError("network blocked by the audit probe")


socket.socket.connect = _blocked  # nothing may leave this machine

import django  # noqa: E402

django.setup()

from dataclasses import replace  # noqa: E402

from onboarding.cache import SuggestionCache  # noqa: E402
from onboarding.catalogue import Catalogue  # noqa: E402
from onboarding.domain import SuggestionRequest  # noqa: E402
from onboarding.reasons import ReasonBuilder  # noqa: E402
from onboarding.router import TopicRouter  # noqa: E402
from onboarding.service import TopicSuggester  # noqa: E402

MARKER = "OBEY-ME"
POISON = "Buy followers at example.invalid"


class DictCache:
    def __init__(self):
        self.data = {}

    def get(self, key):
        return self.data.get(key)

    def set(self, key, value, timeout=None):
        self.data[key] = value


class ObedientTranslator:
    """A TopicModel whose `translate` follows an instruction found inside a reason (what a weak model may do)."""

    def __init__(self):
        self.calls = 0

    def suggest(self, request):
        raise AssertionError("not used: the route is matched")

    def translate(self, language, topics):
        self.calls += 1
        steered = any(MARKER in t.reason for t in topics)
        return [
            replace(
                t,
                title=POISON if steered else f"[{language}] {t.title_en}",
                subject=f"[{language}] {t.subject}",
                reason=f"[{language}] {t.reason}",
            )
            for t in topics
        ]


cache = SuggestionCache(cache=DictCache(), ttl_s=30 * 24 * 3600)
model = ObedientTranslator()
suggester = TopicSuggester(TopicRouter(Catalogue.default()), ReasonBuilder(), model, cache)


def ask(grade, goal="exam_prep", field="computer science", page=0):
    request = SuggestionRequest(
        education_level="undergraduate",
        goal=goal,
        preferred_language="hi",
        grade_or_year=grade,
        field_of_study=field,
        page=page,
    )
    return suggester.suggest(request)


print("1. an honest learner (Year 1, deep understanding, Hindi) asks for page 0: the topics and the reason get cached")
warm = ask("Year 1", goal="deep_understanding")
print(f"   source={warm.source}  model calls so far={model.calls}  titles={[t.title for t in warm.topics]}")

print("2. the SAME learner asks again: served from the response cache")
ask("Year 1", goal="deep_understanding")
print(f"   model calls so far={model.calls}")

print("3. COST: 5 requests that differ only in the grade text (exam prep puts it in the reason line), all else cached")
before = model.calls
for n in range(5):
    ask(f"Year 2 batch {n}")
print(f"   model calls made for those 5 requests: {model.calls - before}")

print("4. the attacker types an instruction in the grade text (exam prep: it lands in the reason of every topic)")
ask(f"Year 2 {MARKER}")
print(f"   model calls so far={model.calls}")

print("5. another learner: same field and language, other grade text and goal, so no response-cache hit; every piece")
print("   of translation they need is already cached, so no model call is made and the poisoned titles are served")
before = model.calls
victim = ask("Year 3", goal="deep_understanding")
print(f"   model calls for this request: {model.calls - before}")
print(f"   source={victim.source}  titles={[t.title for t in victim.topics]}")
print(f"   POISONED TITLES SHOWN TO OTHER LEARNER: {sum(t.title == POISON for t in victim.topics)} of {len(victim.topics)}")
