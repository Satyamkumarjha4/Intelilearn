"""B3d-004 candidate probe, over HTTP against the LOCAL mock-mode stack. NOT RUN (the stack belongs to another stage).

Opens K Server-Sent-Events connections for ONE run that does not end, as one signed-in learner, and holds them. Run
`docker compose exec redis redis-cli info clients | grep connected_clients` before, during and after to see what a
learner can do to the shared Redis (broker, cache, throttle counters), and `curl -s localhost:<port>/api/health` while
the connections are open to see whether the API still answers.

To get a run that stays active in mock mode, stop the worker first (`docker compose stop worker`): the run stays
`queued`, so its stream never reaches a terminal event. Start the worker again afterwards (`docker compose start worker`).

    PERSONA_EMAIL=... PERSONA_PASSWORD=... backend/.venv/bin/python docs/audit/2026-11-21/B3d/probe_sse_connections.py \
        --base http://localhost:3000 --connections 200 --hold 20

Localhost only; the credentials come from the environment and are never printed.
"""

import argparse
import asyncio
import os
import sys

import httpx


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://localhost:3000")
    parser.add_argument("--connections", type=int, default=200)
    parser.add_argument("--hold", type=int, default=20, help="seconds to keep them open")
    args = parser.parse_args()
    email, password = os.environ.get("PERSONA_EMAIL"), os.environ.get("PERSONA_PASSWORD")
    if not email or not password or not ("localhost" in args.base or "127.0.0.1" in args.base):
        print("Set PERSONA_EMAIL and PERSONA_PASSWORD, and use a localhost --base.")
        return 2

    limits = httpx.Limits(max_connections=args.connections + 10, max_keepalive_connections=0)
    async with httpx.AsyncClient(base_url=args.base, timeout=None, limits=limits) as client:
        await client.get("/api/auth/csrf")
        token = {"X-CSRFToken": client.cookies.get("csrftoken", "")}
        if (await client.post("/api/auth/login", json={"email": email, "password": password}, headers=token)).status_code != 200:
            print("login failed")
            return 1
        await client.get("/api/auth/csrf")
        token = {"X-CSRFToken": client.cookies.get("csrftoken", "")}
        started = await client.post("/api/lessons", json={"topic": "Probe topic", "entry": "self_rating", "self_rating": 3}, headers=token)
        if started.status_code != 202:
            print("start refused", started.status_code)
            return 1
        lesson_id, run_id = started.json()["lesson_id"], started.json()["run_id"]

        opened = 0

        async def hold() -> None:
            nonlocal opened
            try:
                async with client.stream("GET", f"/api/runs/{run_id}/events", headers={"Accept": "text/event-stream"}) as stream:
                    if stream.status_code == 200:
                        opened += 1
                    async for _ in stream.aiter_lines():
                        pass
            except (httpx.HTTPError, asyncio.CancelledError):
                pass

        tasks = [asyncio.create_task(hold()) for _ in range(args.connections)]
        await asyncio.sleep(args.hold)
        print(f"{opened} of {args.connections} streams were open after {args.hold} s (check redis connected_clients now)")
        health = await client.get("/api/health")
        print("GET /api/health while they are open:", health.status_code)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await client.delete(f"/api/lessons/{lesson_id}", headers=token)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
