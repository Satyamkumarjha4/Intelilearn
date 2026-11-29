"""P6: the usage CSV export against formula payloads. The only learner-influenced text in the export is `error` (a provider's
message); node, provider and model come from the registry. Each payload is written to the newest ModelCall row's error
(then put back), the export is fetched over HTTP and parsed, and what a spreadsheet would see as the cell is printed."""
import csv, io, sys
sys.path.insert(0, ".")
from lib import Session, django

PAYLOADS = ["=1+1", "+1+1", "-1+1", "@SUM(A1)", "\t=1+1", "\r=1+1", " =1+1", "\n=1+1", "'=1+1", "＝1+1", "−=1+1", "=cmd|' /C calc'!A0", 'x"\n=1+1', "ok=1", "0x=1", '|=1+1', "%=1"]
staff = Session.persona("staff")
row = django("from llm_registry.models import ModelCall; r=ModelCall.objects.order_by('-created_at','-id').first(); print(r.pk); print(repr(r.error))").splitlines()
pk, original = row[0], row[1]
print("row", pk, "original error", original)
for p in PAYLOADS:
    django(f"from llm_registry.models import ModelCall; ModelCall.objects.filter(pk={pk}).update(error={p!r})")
    r = staff.get("/api/console/usage/export.csv", params={"range": "30d"})
    rows = list(csv.reader(io.StringIO(r.text)))
    cell = rows[-1][-1]
    first = cell[:1]
    risky = first in ("=", "+", "-", "@", "\t", "\r")
    print(f"{p!r:28} -> cell {cell!r:30} starts-with-trigger={risky}")
django(f"from llm_registry.models import ModelCall; ModelCall.objects.filter(pk={pk}).update(error={eval(original)!r})")
print("headers:", {k: v for k, v in r.headers.items() if k.lower() in ("content-type", "content-disposition", "cache-control")})
print("columns:", rows[0])
print("custom range of 366 days allowed:", staff.get("/api/console/usage/export.csv", params={"range": "custom", "start": "2025-11-20", "end": "2026-11-20"}).status_code,
      "| 367:", staff.get("/api/console/usage/export.csv", params={"range": "custom", "start": "2025-11-19", "end": "2026-11-20"}).status_code)
