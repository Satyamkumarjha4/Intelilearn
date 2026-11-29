import sys, json, time, requests
sys.path.insert(0,".")
from p import session, BASE, PROBES
def follow(persona, run_id, save, maxs=240):
    s,_ = session(persona)
    r = s.get(f"{BASE}/api/runs/{run_id}/events", stream=True, timeout=maxs)
    events=[]; name=None; t=time.time()
    try:
        for line in r.iter_lines(decode_unicode=True):
            if line is None: continue
            if line.startswith("event:"): name=line[6:].strip()
            elif line.startswith("data:"):
                try: data=json.loads(line[5:])
                except Exception: data=line[5:]
                events.append({"name":name,"data":data})
                if name in ("done","error","cancelled"): break
            elif line.startswith(":") : events.append({"name":"_comment","data":line})
            if time.time()-t>maxs: break
    except Exception as e:
        events.append({"name":"_exc","data":str(e)})
    (PROBES/f"{save}.json").write_text(json.dumps({"request":f"GET /api/runs/{run_id}/events","status":r.status_code,"headers":{"content-type":r.headers.get("content-type")},"response":events},indent=1))
    return events
if __name__=="__main__":
    ev=follow(sys.argv[1],sys.argv[2],sys.argv[3], int(sys.argv[4]) if len(sys.argv)>4 else 240)
    from collections import Counter
    print(Counter(e["name"] for e in ev)); print(ev[0]); print(ev[-1])
