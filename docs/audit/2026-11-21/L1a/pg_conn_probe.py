"""No-token probe for V2's B3d-004 note: pg_stat_activity before, right after and 90 s after 50 short API requests
(DB_CONN_MAX_AGE at its default). Host side; counts only."""
import json, subprocess, sys, time, pathlib
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from api import Api
ROOT = pathlib.Path(__file__).resolve().parents[3]
C = ["docker", "compose", "-p", "socra-audit", "-f", "docker-compose.yml", "-f", "docker-compose.audit.yml", "-f", "docs/audit/2026-11-21/L1a/docker-compose.l1a-groq-only.yml"]
SQL = "select state, count(*) from pg_stat_activity where datname = current_database() group by state order by state"
def count():
    out = subprocess.run(C + ["exec", "-T", "db", "sh", "-c", f'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc "{SQL}"'], capture_output=True, text=True, cwd=ROOT).stdout
    return dict(l.split("|") for l in out.split() if "|" in l)
env = subprocess.run(C + ["exec", "-T", "backend", "sh", "-c", 'echo "${DB_CONN_MAX_AGE:-<default>}"'], capture_output=True, text=True, cwd=ROOT).stdout.strip()
a = Api("pro-plus")
before = count()
def hit(i):
    return a.get("/credits/balance").status_code if i % 2 else a.get("/lessons", params={"page_size": 5}).status_code
t0 = time.time()
with ThreadPoolExecutor(10) as ex:
    codes = list(ex.map(hit, range(50)))
after = count(); time.sleep(90); later = count(); time.sleep(60); later150 = count()
print(json.dumps({"DB_CONN_MAX_AGE": env, "requests": len(codes), "statuses": {c: codes.count(c) for c in set(codes)}, "burst_s": round(time.time() - t0 - 150, 1),
                  "before": before, "right_after": after, "after_90s": later, "after_150s": later150}))
