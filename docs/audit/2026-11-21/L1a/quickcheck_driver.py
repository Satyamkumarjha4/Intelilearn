"""L1a Phase 2: Quick checks on the live Groq-only audit stack, through the API, one at a time, with the day caps.
Usage: python -I quickcheck_driver.py runs.json   (each run: {id, persona, topic, profile, user_context?})"""
import json, pathlib, subprocess, sys, time
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from api import Api

ROOT = pathlib.Path(__file__).resolve().parents[3]
C = ["docker", "compose", "-p", "socra-audit", "-f", "docker-compose.yml", "-f", "docker-compose.audit.yml",
     "-f", "docs/audit/2026-11-21/L1a/docker-compose.l1a-groq-only.yml"]
STOP = {"openai/gpt-oss-120b": 170_000, "openai/gpt-oss-20b": 170_000}
PROGRESS = pathlib.Path(__file__).parent / "live" / "progress.jsonl"


def stats():
    src = (pathlib.Path(__file__).parent / "stats.py").read_text()
    out = subprocess.run(C + ["exec", "-T", "-e", "L1A_SINCE", "backend", "python", "manage.py", "shell"], input=src, capture_output=True, text=True, cwd=ROOT)
    line = next(l for l in out.stdout.splitlines() if l.startswith("STATS "))
    return json.loads(line[6:])


def log(**kw):
    kw["at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    with PROGRESS.open("a") as f:
        f.write(json.dumps(kw, ensure_ascii=False) + "\n")
    print(json.dumps(kw, ensure_ascii=False)[:400], flush=True)


def main(spec_path):
    runs = json.loads(pathlib.Path(spec_path).read_text())
    done = {json.loads(l).get("run") for l in PROGRESS.read_text().splitlines()} if PROGRESS.exists() else set()
    sessions = {}
    for run in runs:
        if run["id"] in done:
            continue
        s = stats()
        if s["non_groq_rows"]:
            log(event="abort", why="a non-Groq ModelCall row exists", stats=s); return
        over = [m for m, v in s["models"].items() if v["counted"] >= STOP[m] - run.get("budget", 15000) or v["daily_quota_rows"]]
        if over:
            log(event="stop", why="day cap", next=run["id"], stats=s["models"]); return
        a = sessions.get(run["persona"]) or sessions.setdefault(run["persona"], Api(run["persona"]))
        p = a.patch("/profile", run["profile"])
        r = a.post("/lessons", {"topic": run["topic"], "entry": "diagnostic", "user_context": run.get("user_context", "")}, idem=True)
        if r.status_code != 202:
            log(event="refused", run=run["id"], status=r.status_code, body=r.text[:300]); return
        lid = r.json()["lesson_id"]
        body, secs = a.wait_lesson(lid, {"awaiting_diagnostic", "failed"}, 1200)
        s2 = stats()
        used = {m: s2["models"][m]["counted"] - s["models"][m]["counted"] for m in STOP}
        log(event="run", run=run["id"], lesson_id=lid, run_id=r.json()["run_id"], topic=run["topic"], profile=run["profile"],
            profile_status=p.status_code, stage=body.get("stage"), error=(body.get("error") or "")[:600], secs=round(secs),
            tokens=used, today=s2["models"])
        time.sleep(20)


if __name__ == "__main__":
    main(sys.argv[1])
