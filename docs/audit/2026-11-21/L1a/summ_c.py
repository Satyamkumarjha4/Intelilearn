import json, sys, collections
rows=[json.loads(l) for f in sys.argv[1:] for l in open(f) if l.startswith("{")]
cases=collections.defaultdict(list); tok=0; ev=[]
for r in rows:
    if r["event"]!="case": ev.append(r); continue
    for c in r["calls"]: tok+=(c["input_tokens"] or 0)+(c["output_tokens"] or 0)
    for qid,v in r["verdict"].items(): cases[(r["case"],qid)].append((v["awarded"],v["pass"],v["flags"],v["feedback"][:110],r["graph_attempts"],len(r["calls"]),[c["status"] for c in r["calls"]], r["error"][:80]))
for e in ev: print("EVENT",json.dumps(e)[:250])
fails=0; incons=0
for (case,qid),runs in cases.items():
    aw=[x[0] for x in runs]; ok=all(x[1] for x in runs); same=len(set(aw))==1
    fails+= not ok; incons+= not same
    mark="" if ok else " <<FAIL "+str([x[2] for x in runs])
    print(f"{case:34} {qid:4} awards={aw} {'consistent' if same else 'INCONSISTENT'}{mark} | {runs[0][3]} | calls={[x[5] for x in runs]} {runs[0][7]}")
print("cases",len(cases),"fail",fails,"inconsistent",incons,"tokens",tok)
