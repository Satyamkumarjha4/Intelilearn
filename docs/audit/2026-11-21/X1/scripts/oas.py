import json, re, pathlib, copy, sys
from jsonschema import Draft202012Validator
RUN = pathlib.Path("/home/satyamkumarjha/WebDev/Lesson Crafter/docs/audit/2026-11-21/X1")
D = json.load(open(RUN / "openapi.json"))
SCH = D["components"]["schemas"]

def conv(o):
    if isinstance(o, dict):
        o = {k: conv(v) for k, v in o.items() if k not in ("readOnly", "writeOnly", "example", "examples")}
        if o.get("nullable") is True:
            o.pop("nullable")
            o = {"anyOf": [o, {"type": "null"}]}
        if "$ref" in o and isinstance(o["$ref"], str):
            o["$ref"] = o["$ref"]
        if "type" in o and o.get("type") == "object" and "additionalProperties" not in o:
            pass
        return o
    if isinstance(o, list): return [conv(x) for x in o]
    return o

SCHEMAS = {k: conv(v) for k, v in SCH.items()}
def validator(schema):
    s = dict(conv(schema))
    s["$defs"] = SCHEMAS
    def fix(o):
        if isinstance(o, dict):
            return {k: (v.replace("#/components/schemas/", "#/$defs/") if k == "$ref" and isinstance(v, str) else fix(v)) for k, v in o.items()}
        if isinstance(o, list): return [fix(x) for x in o]
        return o
    s = fix(s)
    s["$defs"] = fix(SCHEMAS)
    return Draft202012Validator(s)

TEMPL = []
for path, item in D["paths"].items():
    rx = "^" + re.sub(r"\{[^}]+\}", r"[^/]+", path) + "$"
    TEMPL.append((re.compile(rx), path, item))

def op_for(method, url):
    url = url.split("?")[0]
    cands = [(p, i) for rx, p, i in TEMPL if rx.match(url)]
    # prefer templates with fewer params (literal segments win)
    cands.sort(key=lambda c: c[0].count("{"))
    for p, i in cands:
        if method.lower() in i: return p, i[method.lower()]
    return None, None

def response_schema(op, status):
    r = op.get("responses", {}).get(str(status))
    if not r: return None
    c = r.get("content", {}).get("application/json")
    return c.get("schema") if c else None

def check_probe(rec):
    method, url = rec["request"].split(" ", 1)
    p, op = op_for(method, url)
    if not op: return ("nopath", p, [])
    sch = response_schema(op, rec["status"])
    if sch is None: return ("nodoc", p, [f"status {rec['status']} not documented (documented: {sorted(op.get('responses', {}))})"])
    v = validator(sch)
    errs = sorted({f"{'/'.join(map(str, e.absolute_path)) or '$'}: {e.message[:140]}" for e in v.iter_errors(rec["response"])})
    return ("ok" if not errs else "bad", p, errs)

if __name__ == "__main__":
    for f in sorted(p for p in (RUN / "probes").glob("*.json") if not p.name.startswith("sse-")):
        rec = json.load(open(f))
        st, p, errs = check_probe(rec)
        print(f"[{st}] {f.stem} {rec['request']} -> {p}")
        for e in errs[:8]: print("     ", e)
