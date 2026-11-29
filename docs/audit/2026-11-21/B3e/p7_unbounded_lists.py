"""Info note (no finding): collections the quiz serializers accept with no length limit. In-process only (sockets blocked, no database, no
request): it times what DRF does with a body that fits Django's 2.5 MB body limit (B3d/body_cap_probe.out: 1 MB passes,
5 MB is refused).

Run:  cd /tmp && /path/to/backend/.venv/bin/python -I p7_unbounded_lists.py
"""

import json
import os
import socket
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "..", "backend"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")


def _blocked(*args, **kwargs):
    raise OSError("network blocked by the audit probe")


socket.socket.connect = _blocked

import django  # noqa: E402

django.setup()

from lessons.serializers import AttemptSubmitSerializer  # noqa: E402
from quizzes.serializers import QuizCreateSerializer  # noqa: E402

LIMIT = 2_621_440  # settings.DATA_UPLOAD_MAX_MEMORY_SIZE: the biggest body Django reads

# 1. POST /api/quick-quizzes: `types` is a list of CharField with no max_length
n = 600_000
types = ["x"] * n
body = {
    "source": {"type": "topic", "topic": "Algebra"},
    "num_questions": 10,
    "types": types,
    "level": {"mode": "self_rating", "rating": 3},
}
size = len(json.dumps(body))
started = time.perf_counter()
serializer = QuizCreateSerializer(data=body)
valid = serializer.is_valid()
took = time.perf_counter() - started
print(f"QuizCreateSerializer: {n:,} entries in `types` ({size / 1e6:.2f} MB of JSON, limit {LIMIT / 1e6:.2f} MB): "
      f"is_valid() = {valid} after {took:.1f} s of one thread holding the GIL")

# 2. POST .../attempts/{id}/submit: `answers` is a dict of JSONField with no size limit
n = 120_000
answers = {f"k{i}": None for i in range(n)}
size = len(json.dumps({"answers": answers}))
started = time.perf_counter()
serializer = AttemptSubmitSerializer(data={"answers": answers})
valid = serializer.is_valid()
took = time.perf_counter() - started
print(f"AttemptSubmitSerializer: {n:,} keys in `answers` ({size / 1e6:.2f} MB): is_valid() = {valid} after {took:.1f} s")
