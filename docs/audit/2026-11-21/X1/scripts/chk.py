import json, sys, tsconf, pathlib
P = pathlib.Path("/home/satyamkumarjha/WebDev/Lesson Crafter/docs/audit/2026-11-21/X1/probes")
def R(name, *args): return ("ref", name, list(args))
def chk(f, node, label=None, status=200):
    d = json.load(open(P / (f + ".json")))
    if d["status"] != status and status is not None:
        print(f"{f}: status {d['status']} (wanted {status})"); 
    v = d["response"]
    errs = tsconf.Checker().check(v, node, "$")
    ex = tsconf.extras(v, node)
    print(f"[{'MISMATCH' if errs else 'ok'}] {f} vs {label or node[1]}")
    for e in errs[:20]: print("     ", e)
    if ex: print("      extra keys not in TS:", ex[:14])
if __name__ == "__main__":
    pass
