"""PROBE (not run): B3e-005. Does an anonymous flood of GET /api/health hold the API's worker threads, and what does the
body say?  Local audit stack only.

    cd docs/audit/2026-11-21/B3e && ../../../../backend/.venv/bin/python p3_health_flood.py [parallel=16]

1. prints the keys of the public body and which of them hold a version string (values are server versions, not secrets);
2. times 10 calls of a cheap, public, sync endpoint (`GET /api/auth/providers`) with the API idle;
3. starts `parallel` threads that call /api/health in a loop for 20 s, and times the same cheap calls again.
Expect, if B3e-005 holds: every health call takes about 1 s (the Celery broadcast waits its full timeout), the flood is
never answered 429, and each in-flight call holds its own Postgres connection (Django's ASGI handler gives every request
its own thread, so there is no shared pool to saturate; the shared resource is Postgres `max_connections`, 100 by
default). Try 16 first, then 120 on the throwaway stack: with 120 expect `code 0` / 500 answers (and "too many clients"
in the backend log) for the cheap call too. While it runs, from another shell:
    docker compose -p socra-audit exec db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c \
      "select count(*) from pg_stat_activity"
Run it when nothing else uses the stack (it slows every request). Stop and `make audit-down` afterwards.
"""

import statistics
import sys
import threading
import time

import httpx

BACK = "http://127.0.0.1:7210"
PARALLEL = int(sys.argv[1]) if len(sys.argv) > 1 else 16


def cheap_timings(n=10):
    out = []
    with httpx.Client(base_url=BACK, timeout=60) as client:
        for _ in range(n):
            started = time.perf_counter()
            client.get("/api/auth/providers")
            out.append(time.perf_counter() - started)
            time.sleep(0.2)
    return out


body = httpx.get(f"{BACK}/api/health", timeout=30).json()
print("public body keys:", sorted(body))
for name, part in body.items():
    if isinstance(part, dict):
        print(f"  {name}: ok={part.get('ok')} latency_ms={part.get('latency_ms')} detail={part.get('detail')!r}")

idle = cheap_timings()
print(f"idle: cheap call median {statistics.median(idle) * 1000:.0f} ms, max {max(idle) * 1000:.0f} ms")

stop = threading.Event()
codes: dict[int, int] = {}
lock = threading.Lock()


def flood():
    with httpx.Client(base_url=BACK, timeout=60) as client:
        while not stop.is_set():
            try:
                code = client.get("/api/health").status_code
            except httpx.HTTPError:
                code = 0
            with lock:
                codes[code] = codes.get(code, 0) + 1


threads = [threading.Thread(target=flood, daemon=True) for _ in range(PARALLEL)]
for thread in threads:
    thread.start()
time.sleep(2)
loaded = cheap_timings()
time.sleep(max(0, 20 - 2 - len(loaded) * 0.2))
stop.set()
for thread in threads:
    thread.join(timeout=70)
print(f"under {PARALLEL} parallel /api/health loops: cheap call median {statistics.median(loaded) * 1000:.0f} ms, "
      f"max {max(loaded) * 1000:.0f} ms")
print("health answers during the flood (status: count):", dict(sorted(codes.items())))
