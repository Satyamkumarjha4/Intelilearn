"""B3d-001 / B3d-003 candidate probe, over HTTP against the LOCAL mock-mode stack (`make audit-up MODE=mock`). NOT RUN:
this slice was told not to start the stack. Needs `httpx` (use the backend venv). Talks to localhost only.

    PERSONA_EMAIL=audit-<persona>@example.test PERSONA_PASSWORD=... \
    backend/.venv/bin/python docs/audit/2026-11-21/B3d/probe_cancel_race_http.py --base http://localhost:3000 --rounds 12

The persona's email and password come from the environment (the password is in `docs/audit/2026-11-21/personas.local`,
which this script never reads and never prints). Use a persona with at least 10 credits (the "new learner" has 30).

What it does, for each offset in --offsets (milliseconds):
  1. starts a self-rated lesson (`entry: self_rating`, 10 credits held at once, committed at `ready`);
  2. follows `GET /api/runs/{id}/events`; when the node `persist_lesson` reports `running`, waits <offset> ms and sends
     `POST /api/runs/{id}/cancel` (that is: a Stop timed against the last write of the build);
  3. reads the lesson and the wallet afterwards.
A round is a WIN for the learner when the lesson is `ready` and `balance + reserved` did not drop by 10, i.e. the lesson
was delivered and its credits came back (B3d-001). A round where the lesson is `failed` costs nothing and is retried
with `POST /api/lessons/{id}/retry` up to --retries times, from the checkpoint (that is the "cheap loop" the finding
describes). Output: one line per attempt, then the win rate per offset. In mock mode the fake LLM is fast, so the
persist step is the same code path with a shorter run before it.

It only ever touches the persona's own lessons and removes them at the end (DELETE /api/lessons/{id}).
"""

import argparse
import os
import sys
import time

import httpx


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://localhost:3000")
    parser.add_argument("--rounds", type=int, default=12)
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--offsets", default="0,20,40,80,120,200", help="milliseconds after persist_lesson starts")
    args = parser.parse_args()
    email, password = os.environ.get("PERSONA_EMAIL"), os.environ.get("PERSONA_PASSWORD")
    if not email or not password:
        print("Set PERSONA_EMAIL and PERSONA_PASSWORD in the environment.")
        return 2
    if "localhost" not in args.base and "127.0.0.1" not in args.base:
        print("Refusing to probe anything but this machine.")
        return 2

    client = httpx.Client(base_url=args.base, timeout=60.0)
    client.get("/api/auth/csrf")

    def csrf():
        return {"X-CSRFToken": client.cookies.get("csrftoken", "")}

    login = client.post("/api/auth/login", json={"email": email, "password": password}, headers=csrf())
    if login.status_code != 200:
        print("login failed:", login.status_code)  # never print the body: it can carry a ticket
        return 1
    client.get("/api/auth/csrf")

    def money():
        wallet = client.get("/api/credits/wallet").json()
        return wallet["balance"] + wallet["reserved"]

    def follow_and_stop(run_id: str, offset_ms: int) -> str:
        """Follow the stream; stop the run `offset_ms` after persist_lesson starts. → the terminal event name."""
        seen_running = False
        with client.stream("GET", f"/api/runs/{run_id}/events", headers={"Accept": "text/event-stream"}) as stream:
            event = ""
            for line in stream.iter_lines():
                if line.startswith("event:"):
                    event = line.split(":", 1)[1].strip()
                elif line.startswith("data:") and event == "node" and not seen_running:
                    if '"persist_lesson"' in line and '"running"' in line:
                        seen_running = True
                        time.sleep(offset_ms / 1000)
                        client.post(f"/api/runs/{run_id}/cancel", headers=csrf())
                elif line == "" and event in ("done", "error", "cancelled", "awaiting_input"):
                    return event
        return "stream ended"

    offsets = [int(x) for x in args.offsets.split(",")]
    table: dict[int, list[bool]] = {offset: [] for offset in offsets}
    for round_no in range(args.rounds):
        offset = offsets[round_no % len(offsets)]
        before = money()
        started = client.post(
            "/api/lessons",
            json={"topic": f"Probe topic {round_no}", "entry": "self_rating", "self_rating": 3},
            headers=csrf(),
        )
        if started.status_code != 202:
            print(f"round {round_no}: start refused {started.status_code}")
            continue
        lesson_id, run_id = started.json()["lesson_id"], started.json()["run_id"]
        end = follow_and_stop(run_id, offset)
        for retry in range(args.retries + 1):
            lesson = client.get(f"/api/lessons/{lesson_id}").json()
            if lesson["stage"] != "failed" or retry == args.retries:
                break
            retried = client.post(f"/api/lessons/{lesson_id}/retry", headers=csrf())  # re-holds the credits
            if retried.status_code != 202:
                break
            end = follow_and_stop(retried.json()["run_id"], offset)
        free = lesson["stage"] == "ready" and money() >= before  # delivered, and the credits are back
        table[offset].append(free)
        print(f"round {round_no:>2} offset {offset:>3} ms -> {end:<10} stage={lesson['stage']:<8} free_lesson={free}")
        client.delete(f"/api/lessons/{lesson_id}", headers=csrf())

    print("\nwin rate per offset (lesson delivered, credits back):")
    for offset, results in table.items():
        print(f"  {offset:>3} ms: {sum(results)}/{len(results)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
